package tn.esprit.backend.controlcenter;

import static tn.esprit.backend.controlcenter.ControlCenterClient.encoded;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;
import tn.esprit.backend.controlcenter.ControlCenterData.Table;

@Service
class PipelineView {
    private static final String TREE = "number,result,building,timestamp,duration";
    private static final List<String> SCANS = List.of("backend.os.trivy.json", "backend.libraries.trivy.json",
            "frontend.os.trivy.json", "frontend.libraries.trivy.json", "backend.cdx.json", "frontend.cdx.json",
            "projects.os.trivy.json", "projects.libraries.trivy.json", "projects.cdx.json");
    private final ControlCenterClient client;

    PipelineView(ControlCenterClient client) {
        this.client = client;
    }

    ControlCenterData history() {
        var job = jobPath();
        var document = client.read("jenkins", job + "/api/json?tree=" + encoded("builds[" + TREE + "]{0,15}"));
        var builds = document.path("builds");
        var rows = new ArrayList<List<String>>();
        builds.forEach(build -> rows.add(buildRow(build)));
        var latest = builds.path(0);
        return ControlCenterData.live("jenkins", "Jenkins", status(result(latest)),
                rows.isEmpty() ? "Aucune exécution publiée." : "Dernière exécution · " + result(latest),
                new Table("Exécutions Jenkins", List.of("Build", "Statut", "Démarré", "Durée"), rows));
    }

    ControlCenterData details(int number) {
        var buildPath = jobPath() + "/" + number;
        var document = client.read("jenkins", buildPath + "/api/json?tree=" +
                encoded(TREE + ",artifacts[fileName,relativePath]"));
        var tables = new ArrayList<Table>();
        tables.add(new Table("Exécution", List.of("Build", "Statut", "Démarré", "Durée"), List.of(buildRow(document))));
        tables.add(optional(buildPath + "/wfapi/describe", "Étapes du pipeline", List.of("Étape", "Statut", "Durée"),
                json -> {
                    var rows = new ArrayList<List<String>>();
                    json.path("stages").forEach(stage -> rows.add(List.of(text(stage, "name"), text(stage, "status"),
                            duration(stage.path("durationMillis")))));
                    return rows;
                }));
        tables.add(optional(buildPath + "/testReport/api/json?tree=totalCount,failCount,skipCount,suites[name,cases[className,status]]",
                "Rapports de tests publiés", List.of("Suite", "Tests", "Échecs", "Ignorés"), this::testRows));
        var artifacts = new ArrayList<List<String>>();
        var scans = new ArrayList<List<String>>();
        var components = new ArrayList<List<String>>();
        for (var artifact : document.path("artifacts")) {
            String file = text(artifact, "fileName");
            String relativePath = text(artifact, "relativePath");
            String type = artifactType(relativePath);
            if (!type.isEmpty()) {
                artifacts.add(List.of(file, type));
            }
            if (!SCANS.contains(file) || !relativePath.equals("security-reports/" + file)) {
                continue;
            }
            try {
                var report = client.read("jenkins", buildPath + "/artifact/security-reports/" + file);
                if (file.endsWith(".cdx.json")) {
                    if (!"CycloneDX".equals(text(report, "bomFormat"))) {
                        throw new ControlCenterClient.IntegrationFailure("Format CycloneDX manquant.");
                    }
                    components.add(List.of(file, text(report, "specVersion"), Integer.toString(report.path("components").size())));
                } else {
                    scans.addAll(scanRows(file, report));
                }
            } catch (ControlCenterClient.IntegrationFailure ex) {
                artifacts.add(List.of(file, ex.getMessage()));
            }
        }
        tables.add(new Table("Vulnérabilités Trivy", List.of("Rapport", "Sévérité", "Nombre", "Exemples"), scans));
        tables.add(new Table("SBOM CycloneDX", List.of("Rapport", "Version du format", "Composants"), components));
        tables.add(new Table("Artefacts publiés", List.of("Fichier", "Type"), artifacts));
        return ControlCenterData.live("jenkins", "Jenkins", status(result(document)), "Build #" + number,
                tables.toArray(Table[]::new));
    }

    private String jobPath() {
        return "/job/" + encoded(client.setting("jenkins.job").isBlank()
                ? "devops-gestion-projets-ci" : client.setting("jenkins.job"));
    }

    private Table optional(String path, String title, List<String> columns,
                           java.util.function.Function<JsonNode, List<List<String>>> rows) {
        try {
            return new Table(title, columns, rows.apply(client.read("jenkins", path)));
        } catch (ControlCenterClient.IntegrationFailure ex) {
            return new Table(title, List.of("Disponibilité"), List.of(List.of(ex.getMessage())));
        }
    }

    private List<List<String>> testRows(JsonNode document) {
        var rows = new ArrayList<List<String>>();
        rows.add(List.of("Total Jenkins", text(document, "totalCount"), text(document, "failCount"), text(document, "skipCount")));
        for (var suite : document.path("suites")) {
            int failed = 0;
            int skipped = 0;
            for (var testcase : suite.path("cases")) {
                var state = text(testcase, "status");
                if ("FAILED".equals(state) || "REGRESSION".equals(state)) failed++;
                if ("SKIPPED".equals(state)) skipped++;
            }
            rows.add(List.of(text(suite, "name"), Integer.toString(suite.path("cases").size()),
                    Integer.toString(failed), Integer.toString(skipped)));
        }
        return rows;
    }

    private List<List<String>> scanRows(String file, JsonNode report) {
        if (!report.has("SchemaVersion")) {
            throw new ControlCenterClient.IntegrationFailure("Format Trivy manquant.");
        }
        Map<String, Integer> counts = new TreeMap<>();
        Map<String, List<String>> ids = new TreeMap<>();
        for (var result : report.path("Results")) {
            for (var vulnerability : result.path("Vulnerabilities")) {
                var severity = text(vulnerability, "Severity");
                counts.merge(severity, 1, Integer::sum);
                var samples = ids.computeIfAbsent(severity, key -> new ArrayList<>());
                if (samples.size() < 4) samples.add(text(vulnerability, "VulnerabilityID"));
            }
        }
        return counts.isEmpty() ? List.of(List.of(file, "Aucun résultat", "0", "—")) : counts.entrySet().stream()
                .map(entry -> List.of(file, entry.getKey(), entry.getValue().toString(), String.join(", ", ids.get(entry.getKey()))))
                .toList();
    }

    private static String artifactType(String path) {
        if (path.endsWith(".trivy.json")) return "Analyse Trivy";
        if (path.endsWith(".cdx.json")) return "SBOM";
        if (path.endsWith(".cosign.json")) return "Preuve Cosign";
        if (path.endsWith("jacoco.xml")) return "Couverture JaCoCo";
        if (path.startsWith("release-images/")) return "Image candidate / intégrité";
        if (path.startsWith("frontend/test-results/")) return "Preuve Playwright";
        return "";
    }

    private static List<String> buildRow(JsonNode node) {
        return List.of(text(node, "number"), result(node), node.path("timestamp").isNumber()
                ? Instant.ofEpochMilli(node.path("timestamp").asLong()).toString() : "—", duration(node.path("duration")));
    }

    private static String result(JsonNode node) {
        return node.path("building").asBoolean(false) ? "RUNNING" : text(node, "result");
    }

    private static String status(String result) {
        return switch (result) {
            case "SUCCESS" -> "healthy";
            case "FAILURE" -> "critical";
            case "RUNNING", "UNSTABLE", "ABORTED" -> "warning";
            default -> "unknown";
        };
    }

    private static String duration(JsonNode node) {
        return node.isNumber() ? String.format(Locale.ROOT, "%.1f s", node.asLong() / 1000.0) : "—";
    }

    static String text(JsonNode node, String name) {
        return node.path(name).isValueNode() && !node.path(name).isNull() ? node.path(name).asText() : "—";
    }
}
