package tn.esprit.backend;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.web.client.RestClient;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.mysql.MySQLContainer;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

@Testcontainers
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = "spring.jpa.hibernate.ddl-auto=create-only")
class BackendApplicationTests {

    @Container
    static final MySQLContainer mysql = new MySQLContainer("mysql:8.4")
            .withDatabaseName("project_management")
            .withTmpFs(Map.of("/var/lib/mysql", "rw,size=512m"))
            .withStartupTimeoutSeconds(300);

    @DynamicPropertySource
    static void configureDataSource(DynamicPropertyRegistry properties) {
        properties.add("spring.datasource.url", mysql::getJdbcUrl);
        properties.add("spring.datasource.username", mysql::getUsername);
        properties.add("spring.datasource.password", mysql::getPassword);
    }

    @LocalServerPort
    private int port;

    @Test
    void createsAndReadsCompanyThroughHttpAndMySql() {
        RestClient client = RestClient.create("http://127.0.0.1:" + port);
        Company company = new Company(null, "Entreprise de test", "Tunis");

        Company created = client.post()
                .uri("/entreprise/add")
                .body(company)
                .retrieve()
                .body(Company.class);

        assertThat(created).isNotNull();
        assertThat(created.id()).isPositive();

        Company loaded = client.get()
                .uri("/entreprise/get/{id}", created.id())
                .retrieve()
                .body(Company.class);

        assertThat(loaded).isEqualTo(new Company(created.id(), company.nom(), company.adresse()));
    }

    @Test
    void listsUpdatesAndDeletesCompanyThroughHttpAndMySql() {
        RestClient client = RestClient.create("http://127.0.0.1:" + port);
        Company created = client.post().uri("/entreprise/add")
                .body(new Company(null, "Entreprise cycle de vie", "Tunis"))
                .retrieve().body(Company.class);
        assertThat(created).isNotNull();
        Company updated = new Company(created.id(), "Entreprise modifiée", "Sfax");
        try {
            assertThat(client.put().uri("/entreprise/update").body(updated).retrieve().body(Company.class))
                    .isEqualTo(updated);
            assertThat(client.get().uri("/entreprise/all").retrieve().body(Company[].class)).contains(updated);
        } finally {
            client.delete().uri("/entreprise/delete/{id}", created.id()).retrieve().toBodilessEntity();
        }
        assertThat(client.get().uri("/entreprise/all").retrieve().body(Company[].class))
                .noneMatch(company -> company.id().equals(created.id()));
    }

    private record Company(Long id, String nom, String adresse) {}
}
