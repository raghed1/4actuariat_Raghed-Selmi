package tn.esprit.backend.service;

import io.github.resilience4j.circuitbreaker.CallNotPermittedException;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerConfig;
import java.net.URI;
import java.net.http.HttpClient;
import java.time.Duration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.server.ResponseStatusException;

@Component
public class ProjectsClient {
    private final CircuitBreaker breaker = CircuitBreaker.of("projects",
            CircuitBreakerConfig.custom()
                    .slidingWindowSize(10)
                    .minimumNumberOfCalls(5)
                    .failureRateThreshold(60)
                    .waitDurationInOpenState(Duration.ofSeconds(15))
                    .permittedNumberOfCallsInHalfOpenState(2)
                    .recordResult(result -> result instanceof ResponseEntity<?> response
                            && response.getStatusCode().is5xxServerError())
                    .build());
    private final RestClient client;
    private final String origin;

    public ProjectsClient(@Value("${projects.service.url:http://localhost:8083}") String origin) {
        this.origin = origin.replaceFirst("/+$", "");
        var factory = new JdkClientHttpRequestFactory(HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(2)).build());
        factory.setReadTimeout(Duration.ofSeconds(5));
        this.client = RestClient.builder().requestFactory(factory).build();
    }

    public ResponseEntity<byte[]> forward(HttpMethod method, String path, byte[] body) {
        try {
            return breaker.executeSupplier(() -> exchange(method, path, body));
        } catch (CallNotPermittedException | ResourceAccessException e) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "Service Projets indisponible", e);
        }
    }

    private ResponseEntity<byte[]> exchange(HttpMethod method, String path, byte[] body) {
        var request = client.method(method).uri(URI.create(origin + path));
        if (body != null && body.length > 0) {
            request.contentType(MediaType.APPLICATION_JSON).body(body);
        }
        return request.exchange((req, response) -> {
            var result = ResponseEntity.status(response.getStatusCode());
            MediaType contentType = response.getHeaders().getContentType();
            if (contentType != null) {
                result.contentType(contentType);
            }
            return result.body(response.getBody().readAllBytes());
        });
    }

    public void assignTeam(Long projectId, Long teamId) {
        requireSuccess(forward(HttpMethod.PUT, "/internal/projects/" + projectId + "/teams/" + teamId, null));
    }

    public void removeTeam(Long teamId) {
        requireSuccess(forward(HttpMethod.DELETE, "/internal/teams/" + teamId + "/assignments", null));
    }

    private void requireSuccess(ResponseEntity<byte[]> result) {
        if (!result.getStatusCode().is2xxSuccessful()) {
            throw new ResponseStatusException(result.getStatusCode(),
                    result.getStatusCode().value() == 404 ? "Projet introuvable" : "Échec de la mise à jour des affectations");
        }
    }
}
