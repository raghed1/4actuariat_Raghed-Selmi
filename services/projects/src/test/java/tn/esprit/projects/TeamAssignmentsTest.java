package tn.esprit.projects;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.mysql.MySQLContainer;
import tn.esprit.projects.entity.Projet;
import tn.esprit.projects.repository.ProjetRepository;

@SpringBootTest
@AutoConfigureMockMvc
@Testcontainers
class TeamAssignmentsTest {
    @Container
    static final MySQLContainer mysql = new MySQLContainer("mysql:8.4")
            .withStartupTimeoutSeconds(300);

    @DynamicPropertySource
    static void database(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", mysql::getJdbcUrl);
        registry.add("spring.datasource.username", mysql::getUsername);
        registry.add("spring.datasource.password", mysql::getPassword);
    }

    @Autowired MockMvc mvc;
    @Autowired ProjetRepository projects;
    @Autowired JdbcTemplate jdbc;

    @Test
    void assignmentIsIdempotentAndRemovedWithTeam() throws Exception {
        var project = new Projet();
        project.setSujet("Service boundary");
        Long projectId = projects.saveAndFlush(project).getId();

        for (int attempt = 0; attempt < 2; attempt++) {
            mvc.perform(put("/internal/projects/{id}/teams/42", projectId)).andExpect(status().isNoContent());
        }
        assertThat(teamAssignments(projectId)).isEqualTo(1);
        mvc.perform(put("/internal/projects/0/teams/42")).andExpect(status().isNotFound());
        mvc.perform(delete("/internal/teams/42/assignments")).andExpect(status().isNoContent());
        assertThat(teamAssignments(projectId)).isZero();
    }

    private Integer teamAssignments(Long projectId) {
        return jdbc.queryForObject("select count(*) from project_team_assignments where project_id = ?",
                Integer.class, projectId);
    }
}
