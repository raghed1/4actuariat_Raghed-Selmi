package tn.esprit.backend.controlcenter;

import static tn.esprit.backend.controlcenter.ControlCenterClient.encoded;
import static tn.esprit.backend.controlcenter.PipelineView.text;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Function;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;
import tn.esprit.backend.controlcenter.ControlCenterData.Metric;
import tn.esprit.backend.controlcenter.ControlCenterData.Point;
import tn.esprit.backend.controlcenter.ControlCenterData.Table;

@Service
class PlatformView {
    private static final String BACKEND = "{job=\"backend\"}";
    private static final String REQUESTS = "sum(rate(http_server_requests_seconds_count" + BACKEND + "[5m]))";
    private static final List<Query> QUERIES = List.of(
            new Query("requests", "Requêtes HTTP", "req/s", REQUESTS),
            new Query("mean", "Latence moyenne", "ms", "1000 * sum(rate(http_server_requests_seconds_sum" + BACKEND + "[5m])) / " + REQUESTS),
            percentile("p95", "0.95"), percentile("p99", "0.99"),
            new Query("errors", "Erreurs HTTP 5xx", "%", "100 * ((sum(rate(http_server_requests_seconds_count{job=\"backend\",status=~\"5..\"}[5m])) or vector(0)) / " + REQUESTS + ")"),
            new Query("cpu", "CPU du processus", "%", "100 * avg(process_cpu_usage" + BACKEND + ")"),
            new Query("memory", "Mémoire JVM utilisée", "MiB", "sum(jvm_memory_used_bytes" + BACKEND + ") / 1048576"),
            new Query("projects_up", "Projets · disponibilité", "%", "100 * min(up{job=\"projects\"})"),
            new Query("projects_requests", "Projets · débit", "req/s", "sum(rate(http_server_requests_seconds_count{job=\"projects\"}[5m]))"),
            new Query("projects_p95", "Projets · latence p95", "ms", "1000 * histogram_quantile(0.95, sum by (le) (rate(http_server_requests_seconds_bucket{job=\"projects\"}[5m])))"),
            new Query("up", "Disponibilité de collecte", "%", "100 * min(up" + BACKEND + ")"));
    private static final String RELEASE = "/namespaces/gestion-projets-release/";
    private static final String DATA = "/namespaces/gestion-projets-data/";
    private final ControlCenterClient client;

    PlatformView(ControlCenterClient client) {
        this.client = client;
    }

    ControlCenterData sonar() {
        var project = client.setting("sonar.project");
        var key = encoded(project.isBlank() ? "devops-gestion-projets" : project);
        var gate = client.read("sonar", "/api/qualitygates/project_status?projectKey=" + key).path("projectStatus");
        var gateRows = new ArrayList<List<String>>();
        gate.path("conditions").forEach(item -> gateRows.add(List.of(text(item, "metricKey"), text(item, "actualValue"),
                text(item, "errorThreshold"), text(item, "status"))));
        var measures = optional("sonar", "/api/measures/component?component=" + key +
                        "&metricKeys=coverage,bugs,vulnerabilities,code_smells,security_hotspots",
                "Mesures SonarQube", List.of("Mesure", "Valeur"), json -> collect(json.path("component").path("measures"),
                        item -> List.of(text(item, "metric"), text(item, "value"))));
        var state = text(gate, "status");
        return ControlCenterData.live("sonar", "SonarQube", switch (state) {
            case "OK" -> "healthy";
            case "ERROR" -> "critical";
            default -> "unknown";
        }, "Quality Gate · " + state, new Table("Conditions du Quality Gate", List.of("Métrique", "Valeur", "Seuil", "Statut"), gateRows), measures);
    }

    ControlCenterData cluster(boolean details) {
        var nodes = client.read("kubernetes", "/api/v1/nodes").path("items");
        var nodeRows = collect(nodes, node -> List.of(name(node), ready(node) ? "Ready" : "NotReady",
                text(node.path("status").path("nodeInfo"), "kubeletVersion")));
        long ready = nodeRows.stream().filter(row -> row.get(1).equals("Ready")).count();
        var tables = new ArrayList<Table>();
        tables.add(new Table("Nœuds Kubernetes", List.of("Nœud", "État", "Kubelet"), nodeRows));
        if (details) {
            tables.add(optional("kubernetes", "/api/v1" + RELEASE + "pods", "Pods de l’application",
                    List.of("Pod", "Phase", "Prêt", "Redémarrages", "Nœud"), json -> collect(json.path("items"), this::podRow)));
            tables.add(optional("kubernetes", "/api/v1" + DATA + "pods", "Pods de données",
                    List.of("Pod", "Phase", "Prêt", "Redémarrages", "Nœud"), json -> collect(json.path("items"), this::podRow)));
            tables.add(optional("kubernetes", "/apis/apps/v1" + RELEASE + "deployments", "Déploiements et images",
                    List.of("Déploiement", "Réplicas prêts", "Révision", "Images"), json -> collect(json.path("items"), this::deploymentRow)));
            tables.add(optional("kubernetes", "/api/v1" + RELEASE + "services", "Services",
                    List.of("Service", "Type"), json -> collect(json.path("items"), item -> List.of(name(item), text(item.path("spec"), "type")))));
            tables.add(optional("kubernetes", "/apis/metrics.k8s.io/v1beta1/nodes", "Utilisation des nœuds",
                    List.of("Nœud", "CPU", "Mémoire"), json -> collect(json.path("items"), item ->
                            List.of(name(item), text(item.path("usage"), "cpu"), text(item.path("usage"), "memory")))));
            tables.add(optional("kubernetes", "/apis/argoproj.io/v1alpha1" + RELEASE + "rollouts", "Argo Rollouts",
                    List.of("Rollout", "Phase", "Réplicas prêts", "Image candidate"), json -> collect(json.path("items"), item ->
                            List.of(name(item), text(item.path("status"), "phase"), text(item.path("status"), "readyReplicas"),
                                    text(item.path("spec").path("template").path("spec").path("containers").path(0), "image")))));
        }
        return ControlCenterData.live("kubernetes", "Kubernetes", nodeRows.isEmpty() ? "unknown" :
                ready == nodeRows.size() ? "healthy" : "critical", ready + "/" + nodeRows.size() + " nœuds prêts", tables.toArray(Table[]::new));
    }

    ControlCenterData argo() {
        var appName = client.setting("argo.application");
        var name = appName.isBlank() ? "gestion-projets" : appName;
        var app = argoApplication(name);
        var status = app.path("status");
        var sync = text(status.path("sync"), "status");
        var health = text(status.path("health"), "status");
        var history = collect(status.path("history"), item ->
                List.of(text(item, "deployedAt"), text(item, "revision"), text(item, "id")));
        var rows = List.of(List.of(name(app), sync, health, text(app.path("spec").path("syncPolicy").path("automated"), "selfHeal")));
        var operation = status.path("operationState");
        var operations = operation.isObject() ? List.of(List.of(text(operation, "startedAt"), text(operation, "phase"),
                text(operation.path("syncResult"), "revision"))) : List.<List<String>>of();
        var demo = demoApplication(name);
        return ControlCenterData.live("argo", "Argo CD", "Healthy".equals(health) && "Synced".equals(sync)
                        ? "healthy" : "Degraded".equals(health) ? "critical" : "warning", sync + " · " + health,
                new Table("Application GitOps", List.of("Application", "Synchronisation", "Santé déclarée", "Self-heal configuré"), rows),
                new Table("Historique de déploiement", List.of("Déployé à", "Révision", "ID"), history),
                new Table("Dernière opération observée", List.of("Démarrage", "Phase", "Révision"), operations), demo);
    }

    private JsonNode argoApplication(String name) {
        return client.setting("argo.url").isBlank()
                ? client.read("kubernetes", "/apis/argoproj.io/v1alpha1/namespaces/argocd/applications/" + encoded(name))
                : client.read("argo", "/api/v1/applications/" + encoded(name));
    }

    private Table demoApplication(String primary) {
        var demo = client.setting("argo.demo-application");
        if (demo.isBlank()) demo = "gestion-projets-demo";
        try {
            if (primary.equals(demo)) return new Table("Environnement de démonstration", List.of("Application"), List.of(List.of(primary)));
            var status = argoApplication(demo).path("status");
            return new Table("Environnement de démonstration", List.of("Application", "Synchronisation", "Santé déclarée", "Révision"),
                    List.of(List.of(demo, text(status.path("sync"), "status"), text(status.path("health"), "status"),
                            text(status.path("sync"), "revision"))));
        } catch (ControlCenterClient.IntegrationFailure ex) {
            return new Table("Environnement de démonstration", List.of("Disponibilité"), List.of(List.of(ex.getMessage())));
        }
    }

    ControlCenterData alertmanager() {
        var items = client.read("alertmanager", "/api/v2/alerts?active=true&silenced=false&inhibited=false");
        if (!items.isArray()) throw new ControlCenterClient.IntegrationFailure("Format Alertmanager inattendu.");
        var rows = collect(items, alert -> List.of(text(alert.path("labels"), "alertname"),
                text(alert.path("labels"), "severity"), text(alert.path("labels"), "instance"), text(alert, "startsAt"),
                text(alert.path("annotations"), "observed_value")));
        boolean critical = rows.stream().anyMatch(row -> row.get(1).equals("critical"));
        return ControlCenterData.live("alertmanager", "Alertmanager", critical ? "critical" : rows.isEmpty() ? "healthy" : "warning",
                rows.size() + " alerte(s) active(s)", new Table("Alertes actives", List.of("Alerte", "Sévérité", "Instance", "Depuis", "Mesure"), rows));
    }

    ControlCenterData grafana() {
        var health = client.read("grafana", "/api/health");
        var database = text(health, "database");
        return ControlCenterData.live("grafana", "Grafana", "ok".equals(database) ? "healthy" : "unknown",
                "Base Grafana · " + database, new Table("Grafana", List.of("Version", "Base"),
                        List.of(List.of(text(health, "version"), database))));
    }

    ControlCenterData prometheus(boolean details) {
        var metrics = new ArrayList<Metric>();
        var availability = instant(QUERIES.get(QUERIES.size() - 1));
        metrics.add(availability);
        if (details) {
            for (var query : QUERIES.subList(0, QUERIES.size() - 1)) {
                try { metrics.add(instant(query)); }
                catch (ControlCenterClient.IntegrationFailure ex) { metrics.add(new Metric(query.id(), query.label(), query.unit(), null, List.of())); }
            }
        }
        var value = availability.value();
        return new ControlCenterData("prometheus", "Prometheus", "live", value == null ? "unknown" : value == 100 ? "healthy" : "critical",
                value == null ? "Aucun échantillon de disponibilité." : "Collecte backend · " + value.intValue() + "%",
                Instant.now(), List.of(), metrics);
    }

    Metric history(String id, int minutes) {
        var query = QUERIES.stream().filter(item -> item.id().equals(id)).findFirst()
                .orElseThrow(() -> new IllegalArgumentException("Métrique inconnue."));
        long end = Instant.now().getEpochSecond();
        long start = end - minutes * 60L;
        var result = query("/api/v1/query_range?query=" + encoded(query.expression()) + "&start=" + start + "&end=" + end
                + "&step=" + Math.max(15, minutes * 60 / 60)).path(0).path("values");
        var points = new ArrayList<Point>();
        result.forEach(point -> {
            var value = number(point.path(1));
            if (value != null && point.path(0).isNumber()) points.add(new Point(point.path(0).asDouble(), value));
        });
        return new Metric(query.id(), query.label(), query.unit(), points.isEmpty() ? null : points.get(points.size() - 1).value(), points);
    }

    private Metric instant(Query query) {
        var result = query("/api/v1/query?query=" + encoded(query.expression()));
        return new Metric(query.id(), query.label(), query.unit(), number(result.path(0).path("value").path(1)), List.of());
    }

    private JsonNode query(String path) {
        var response = client.read("prometheus", path);
        if (!"success".equals(text(response, "status")) || !response.path("data").path("result").isArray()) {
            throw new ControlCenterClient.IntegrationFailure("Format Prometheus inattendu.");
        }
        return response.path("data").path("result");
    }

    private static Double number(JsonNode value) {
        try {
            double parsed = Double.parseDouble(value.asText());
            return Double.isFinite(parsed) ? parsed : null;
        } catch (NumberFormatException ex) { return null; }
    }

    private Table optional(String tool, String path, String title, List<String> columns,
                           Function<JsonNode, List<List<String>>> transform) {
        try { return new Table(title, columns, transform.apply(client.read(tool, path))); }
        catch (ControlCenterClient.IntegrationFailure ex) {
            return new Table(title, List.of("Disponibilité"), List.of(List.of(ex.getMessage())));
        }
    }

    private static boolean ready(JsonNode item) {
        for (var condition : item.path("status").path("conditions")) {
            if ("Ready".equals(text(condition, "type"))) return "True".equals(text(condition, "status"));
        }
        return false;
    }

    private List<String> podRow(JsonNode pod) {
        int restarts = 0;
        for (var container : pod.path("status").path("containerStatuses")) restarts += container.path("restartCount").asInt(0);
        return List.of(name(pod), text(pod.path("status"), "phase"), ready(pod) ? "Oui" : "Non",
                Integer.toString(restarts), text(pod.path("spec"), "nodeName"));
    }

    private List<String> deploymentRow(JsonNode deployment) {
        var images = new ArrayList<String>();
        deployment.path("spec").path("template").path("spec").path("containers")
                .forEach(container -> images.add(text(container, "image")));
        return List.of(name(deployment), text(deployment.path("status"), "readyReplicas") + "/" + text(deployment.path("spec"), "replicas"),
                text(deployment.path("metadata").path("annotations"), "deployment.kubernetes.io/revision"), String.join(", ", images));
    }

    static List<List<String>> collect(JsonNode array, Function<JsonNode, List<String>> row) {
        var rows = new ArrayList<List<String>>();
        for (var item : array) {
            if (rows.size() == 50) break;
            rows.add(row.apply(item));
        }
        return rows;
    }

    private static String name(JsonNode item) { return text(item.path("metadata"), "name"); }

    private static Query percentile(String name, String fraction) {
        return new Query(name, "Latence " + name, "ms", "1000 * histogram_quantile(" + fraction +
                ", sum by (le) (rate(http_server_requests_seconds_bucket" + BACKEND + "[5m])))");
    }

    private record Query(String id, String label, String unit, String expression) {}
}
