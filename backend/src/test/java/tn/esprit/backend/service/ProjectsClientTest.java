package tn.esprit.backend.service;

import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.web.server.ResponseStatusException;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertThrows;

class ProjectsClientTest {
    private final AtomicInteger requests = new AtomicInteger();
    private HttpServer server;
    private ProjectsClient client;

    @BeforeEach
    void start() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            requests.incrementAndGet();
            int status = Integer.parseInt(exchange.getRequestURI().getPath().substring(1));
            exchange.sendResponseHeaders(status, -1);
            exchange.close();
        });
        server.start();
        client = new ProjectsClient("http://127.0.0.1:" + server.getAddress().getPort());
    }

    @AfterEach
    void stop() {
        server.stop(0);
    }

    @Test
    void opensAfterThreeFailuresInFiveCalls() {
        for (int code : new int[]{200, 200, 500, 502, 503}) {
            assertThat(client.forward(HttpMethod.GET, "/" + code, null).getStatusCode().value()).isEqualTo(code);
        }
        var failure = assertThrows(ResponseStatusException.class,
                () -> client.forward(HttpMethod.GET, "/200", null));
        assertThat(failure.getStatusCode().value()).isEqualTo(503);
        assertThat(requests.get()).isEqualTo(5);
    }

    @Test
    void missingProjectsDoNotOpenCircuit() {
        for (int i = 0; i < 10; i++) {
            assertThat(client.forward(HttpMethod.GET, "/404", null).getStatusCode().value()).isEqualTo(404);
        }
        assertThat(client.forward(HttpMethod.GET, "/200", null).getStatusCode().value()).isEqualTo(200);
    }
}
