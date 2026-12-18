package tn.esprit.backend.controlcenter;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.JsonNode;
import tn.esprit.backend.controlcenter.ControlCenterData.Metric;

@RestController
@RequestMapping("/control-center")
class ControlCenterController {
    private static final Map<String, String> NAMES = Map.of("jenkins", "Jenkins", "sonar", "SonarQube",
            "kubernetes", "Kubernetes", "argo", "Argo CD", "prometheus", "Prometheus",
            "alertmanager", "Alertmanager", "grafana", "Grafana");
    private final ControlCenterClient client;
    private final PipelineView pipelines;
    private final PlatformView platform;

    ControlCenterController(ControlCenterClient client, PipelineView pipelines, PlatformView platform) {
        this.client = client;
        this.pipelines = pipelines;
        this.platform = platform;
    }

    @GetMapping("/evidence")
    JsonNode evidence() {
        var external = client.setting("evidence.file");
        try (InputStream source = external.isBlank() ? new ClassPathResource("control-center/evidence.json").getInputStream()
                : Files.newInputStream(Path.of(external))) {
            var catalog = client.boundedJson(source);
            if (!catalog.path("checks").isArray() || !catalog.path("benchmarks").isArray() || !catalog.path("experiments").isArray()) {
                throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "Format du catalogue de preuves invalide.");
            }
            return catalog;
        } catch (IOException | ControlCenterClient.IntegrationFailure ex) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "Catalogue de preuves indisponible.");
        }
    }

    @GetMapping("/tools/{id}")
    ControlCenterData tool(@PathVariable String id, @RequestParam(defaultValue = "false") boolean details) {
        requireSource(id);
        var configuration = id.equals("argo") && client.setting("argo.url").isBlank() ? "kubernetes" : id;
        if (client.setting(configuration + ".url").isBlank()) {
            return ControlCenterData.unavailable(id, NAMES.get(id), "unconfigured", "Source non configurée.");
        }
        try {
            return switch (id) {
                case "jenkins" -> pipelines.history();
                case "sonar" -> platform.sonar();
                case "kubernetes" -> platform.cluster(details);
                case "argo" -> platform.argo();
                case "prometheus" -> platform.prometheus(details);
                case "alertmanager" -> platform.alertmanager();
                default -> platform.grafana();
            };
        } catch (ControlCenterClient.IntegrationFailure ex) {
            return ControlCenterData.unavailable(id, NAMES.get(id), "unavailable", ex.getMessage());
        }
    }

    @GetMapping("/aiops")
    JsonNode aiops() {
        try {
            var snapshot = client.read("aiops", "/snapshot");
            var observed = snapshot.path("observedAt").asLong(0);
            var age = java.time.Instant.now().getEpochSecond() - observed;
            if (age < 0 || age >= 60 || !snapshot.path("services").isArray()
                    || snapshot.path("services").size() != 2) {
                throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE);
            }
            return snapshot;
        } catch (ControlCenterClient.IntegrationFailure ex) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "Collecteur AIOps indisponible.");
        }
    }

    @GetMapping("/builds/{number}")
    ControlCenterData build(@PathVariable int number) {
        if (number <= 0) throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Numéro de build invalide.");
        if (client.setting("jenkins.url").isBlank()) {
            return ControlCenterData.unavailable("jenkins", "Jenkins", "unconfigured", "Source non configurée.");
        }
        try { return pipelines.details(number); }
        catch (ControlCenterClient.IntegrationFailure ex) {
            return ControlCenterData.unavailable("jenkins", "Jenkins", "unavailable", ex.getMessage());
        }
    }

    @GetMapping("/metrics/{id}")
    Metric metric(@PathVariable String id, @RequestParam(defaultValue = "60") int minutes) {
        if (minutes < 5 || minutes > 360) throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Période invalide.");
        try { return platform.history(id, minutes); }
        catch (IllegalArgumentException ex) { throw new ResponseStatusException(HttpStatus.NOT_FOUND, "Métrique inconnue."); }
        catch (ControlCenterClient.IntegrationFailure ex) { throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, ex.getMessage()); }
    }

    private static void requireSource(String id) {
        if (!NAMES.containsKey(id)) throw new ResponseStatusException(HttpStatus.NOT_FOUND, "Intégration inconnue.");
    }
}
