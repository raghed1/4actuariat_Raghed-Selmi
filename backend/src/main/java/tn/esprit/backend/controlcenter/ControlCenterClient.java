package tn.esprit.backend.controlcenter;

import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.security.cert.CertificateFactory;
import java.time.Duration;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManagerFactory;
import org.springframework.core.env.Environment;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

@Component
class ControlCenterClient {
    private static final int LIMIT = 16 * 1024 * 1024;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();
    private final Environment environment;
    private final ObjectMapper json;
    private final HttpClient kubernetesHttp;

    ControlCenterClient(Environment environment, ObjectMapper json) {
        this.environment = environment;
        this.json = json;
        var ca = setting("kubernetes.ca-file");
        this.kubernetesHttp = ca.isBlank() ? http : clusterClient(ca);
    }

    String setting(String key) {
        return environment.getProperty("control-center." + key, "").strip();
    }

    JsonNode read(String tool, String path) {
        var base = setting(tool + ".url");
        if (base.isBlank()) {
            throw new IntegrationFailure("Source non configurée.");
        }
        try {
            var uri = URI.create(base.replaceAll("/+$", "") + path);
            if (!ListOfHttpSchemes.accepts(uri)) {
                throw new IntegrationFailure("Adresse d’intégration invalide.");
            }
            var request = HttpRequest.newBuilder(uri).timeout(Duration.ofSeconds(4))
                    .header("Accept", "application/json").GET();
            var token = setting(tool + ".token");
            if (!token.isBlank()) {
                var user = setting(tool + ".user");
                var authorization = user.isBlank() ? "Bearer " + token : "Basic " +
                        java.util.Base64.getEncoder().encodeToString((user + ":" + token).getBytes(StandardCharsets.UTF_8));
                request.header("Authorization", authorization);
            }
            var connection = tool.equals("kubernetes") ? kubernetesHttp : http;
            if (connection == null) throw new IntegrationFailure("Autorité TLS Kubernetes illisible.");
            var response = connection.send(request.build(), HttpResponse.BodyHandlers.ofInputStream());
            try (InputStream body = response.body()) {
                if (response.statusCode() != 200) {
                    throw new IntegrationFailure("La source a répondu HTTP " + response.statusCode() + ".");
                }
                return boundedJson(body);
            }
        } catch (InterruptedException ex) {
            Thread.currentThread().interrupt();
            throw new IntegrationFailure("Lecture de la source interrompue.");
        } catch (IOException | IllegalArgumentException ex) {
            throw new IntegrationFailure("Source inaccessible ou réponse illisible.");
        }
    }

    private static HttpClient clusterClient(String path) {
        try (var bundle = Files.newInputStream(Path.of(path))) {
            var certificates = CertificateFactory.getInstance("X.509").generateCertificates(bundle);
            if (certificates.isEmpty()) return null;
            var trust = KeyStore.getInstance(KeyStore.getDefaultType());
            trust.load(null);
            int index = 0;
            for (var certificate : certificates) trust.setCertificateEntry("cluster-" + index++, certificate);
            var managers = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
            managers.init(trust);
            var context = SSLContext.getInstance("TLS");
            context.init(null, managers.getTrustManagers(), null);
            return HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).sslContext(context).build();
        } catch (IOException | GeneralSecurityException | IllegalArgumentException ex) {
            return null;
        }
    }

    JsonNode boundedJson(InputStream input) throws IOException {
        var bytes = input.readNBytes(LIMIT + 1);
        if (bytes.length > LIMIT) {
            throw new IntegrationFailure("La réponse dépasse la taille maximale.");
        }
        try {
            var result = json.readTree(bytes);
            if (result == null || (!result.isObject() && !result.isArray())) {
                throw new IntegrationFailure("Format de réponse inattendu.");
            }
            return result;
        } catch (tools.jackson.core.JacksonException ex) {
            throw new IntegrationFailure("Format de réponse inattendu.");
        }
    }

    static String encoded(String value) {
        return URLEncoder.encode(value, StandardCharsets.UTF_8).replace("+", "%20");
    }

    private static class ListOfHttpSchemes {
        static boolean accepts(URI uri) {
            return ("http".equals(uri.getScheme()) || "https".equals(uri.getScheme()))
                    && uri.getHost() != null && uri.getUserInfo() == null;
        }
    }

    static class IntegrationFailure extends RuntimeException {
        IntegrationFailure(String message) { super(message); }
    }
}
