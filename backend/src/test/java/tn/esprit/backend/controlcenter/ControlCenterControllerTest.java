package tn.esprit.backend.controlcenter;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import tools.jackson.databind.json.JsonMapper;

class ControlCenterControllerTest {
    private HttpServer upstream;
    private MockMvc mvc;

    @BeforeEach
    void setUp() throws Exception {
        upstream = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        upstream.start();
        var environment = new MockEnvironment();
        for (var id : new String[]{"jenkins", "sonar", "prometheus", "alertmanager", "grafana", "kubernetes"}) {
            environment.setProperty("control-center." + id + ".url", "http://127.0.0.1:" + upstream.getAddress().getPort());
        }
        environment.setProperty("control-center.aiops.url", "http://127.0.0.1:" + upstream.getAddress().getPort());
        var client = new ControlCenterClient(environment, JsonMapper.builder().findAndAddModules().build());
        mvc = MockMvcBuilders.standaloneSetup(new ControlCenterController(client, new PipelineView(client), new PlatformView(client))).build();
    }

    @AfterEach
    void stop() {
        upstream.stop(0);
    }

    @Test
    void rejectsStaleInference() throws Exception {
        when("/snapshot", "{\"observedAt\":1,\"services\":[{},{}]}");
        mvc.perform(get("/control-center/aiops")).andExpect(status().isServiceUnavailable());
    }

    @Test
    void readsLatestInference() throws Exception {
        when("/snapshot", "{\"observedAt\":" + java.time.Instant.now().getEpochSecond()
                + ",\"services\":[{\"job\":\"backend\"},{\"job\":\"projects\"}]}");
        mvc.perform(get("/control-center/aiops")).andExpect(status().isOk())
                .andExpect(jsonPath("$.services[1].job").value("projects"));
    }

    @Test
    void showsRealPipelineFieldsAndKeepsMissingStagesExplicit() throws Exception {
        when("/job/devops-gestion-projets-ci/api/json", """
                {"builds":[{"number":9,"result":"SUCCESS","timestamp":1797140000000,"duration":10000}]}
                """);
        when("/job/devops-gestion-projets-ci/9/api/json", """
                {"number":9,"result":"SUCCESS","artifacts":[{"fileName":"backend.os.trivy.json","relativePath":"security-reports/backend.os.trivy.json"}]}
                """);
        when("/job/devops-gestion-projets-ci/9/testReport/api/json", """
                {"totalCount":1,"failCount":0,"skipCount":0,"suites":[{"name":"Playwright","cases":[{"status":"PASSED"}]}]}
                """);
        when("/job/devops-gestion-projets-ci/9/artifact/security-reports/backend.os.trivy.json", """
                {"SchemaVersion":2,"Results":[{"Vulnerabilities":[{"Severity":"HIGH","VulnerabilityID":"test-id"}]}]}
                """);
        mvc.perform(get("/control-center/tools/jenkins")).andExpect(status().isOk())
                .andExpect(jsonPath("$.tables[0].rows[0][0]").value("9"));
        mvc.perform(get("/control-center/builds/9")).andExpect(status().isOk())
                .andExpect(jsonPath("$.tables[1].columns[0]").value("Disponibilité"))
                .andExpect(jsonPath("$.tables[2].rows[1][0]").value("Playwright"))
                .andExpect(jsonPath("$.tables[3].rows[0][1]").value("HIGH"));
    }

    @Test
    void handlesQualityGateClusterAndArgoStatesIndependently() throws Exception {
        when("/api/qualitygates/project_status", "{\"projectStatus\":{\"status\":\"ERROR\"}}");
        when("/api/measures/component", "{\"component\":{\"measures\":[{\"metric\":\"coverage\",\"value\":\"7.1\"}]}}");
        when("/api/v1/nodes", """
                {"items":[{"metadata":{"name":"vm"},"status":{"conditions":[{"type":"Ready","status":"False"}]}}]}
                """);
        when("/apis/argoproj.io/v1alpha1/namespaces/argocd/applications/gestion-projets", """
                {"metadata":{"name":"gestion-projets"},"status":{"sync":{"status":"Synced"},"health":{"status":"Healthy"}}}
                """);
        mvc.perform(get("/control-center/tools/sonar")).andExpect(jsonPath("$.health").value("critical"))
                .andExpect(jsonPath("$.tables[1].rows[0][1]").value("7.1"));
        mvc.perform(get("/control-center/tools/kubernetes")).andExpect(jsonPath("$.health").value("critical"));
        mvc.perform(get("/control-center/tools/argo")).andExpect(jsonPath("$.message").value("Synced · Healthy"));
    }

    @Test
    void missingSamplesStayMissingAndAlertmanagerReportsCriticalAlerts() throws Exception {
        when("/api/v1/query_range", """
                {"status":"success","data":{"result":[{"values":[[1000,"NaN"],[1030,"12.4"]]}]}}
                """);
        when("/api/v1/query", "{\"status\":\"success\",\"data\":{\"result\":[]}}");
        when("/api/v2/alerts", "[{\"labels\":{\"alertname\":\"BackendMetricsUnavailable\",\"severity\":\"critical\"}}]");
        when("/api/health", "{\"database\":\"ok\",\"version\":\"12.3.0\"}");
        mvc.perform(get("/control-center/tools/prometheus")).andExpect(jsonPath("$.health").value("unknown"));
        mvc.perform(get("/control-center/metrics/requests")).andExpect(jsonPath("$.history.length()").value(1))
                .andExpect(jsonPath("$.value").value(12.4));
        mvc.perform(get("/control-center/tools/alertmanager")).andExpect(jsonPath("$.health").value("critical"));
        mvc.perform(get("/control-center/tools/grafana")).andExpect(jsonPath("$.health").value("healthy"));
    }

    @Test
    void returnsUnavailableAndRejectsUnknownIntegrationsAndMetricRanges() throws Exception {
        mvc.perform(get("/control-center/tools/sonar")).andExpect(jsonPath("$.source").value("unavailable"));
        mvc.perform(get("/control-center/tools/unknown")).andExpect(status().isNotFound());
        mvc.perform(get("/control-center/metrics/requests?minutes=999")).andExpect(status().isBadRequest());
        mvc.perform(get("/control-center/evidence")).andExpect(status().isOk())
                .andExpect(jsonPath("$.checks").isArray());
    }

    private void when(String path, String json) {
        upstream.createContext(path, exchange -> {
            byte[] data = json.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, data.length);
            try (var response = exchange.getResponseBody()) { response.write(data); }
        });
    }
}
