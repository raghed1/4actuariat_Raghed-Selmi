package tn.esprit.projects;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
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
    @Autowired tools.jackson.databind.ObjectMapper mapper;

    private long create(String resource, String body) throws Exception {
        var response = mvc.perform(post(resource + "/add").contentType("application/json").content(body))
                .andExpect(status().isOk()).andExpect(jsonPath("$.id").isNumber())
                .andReturn().getResponse();
        return mapper.readTree(response.getContentAsByteArray()).path("id").asLong();
    }

    @Test
    void projectAndDetailLifecycleProtectsLinkedRecords() throws Exception {
        long project = create("/projet", """
                {"sujet":"Alpha"}
                """);
        mvc.perform(put("/projet/update").contentType("application/json").content("""
                {"id":%d,"sujet":"Beta"}
                """.formatted(project))).andExpect(status().isOk());
        mvc.perform(get("/projet/get/{id}", project)).andExpect(jsonPath("$.sujet").value("Beta"));
        mvc.perform(get("/projet/all")).andExpect(jsonPath("$[?(@.id == %d)]", project).isNotEmpty());
        long detail = create("/projet-detaille", """
                {"description":"API"}
                """);
        mvc.perform(put("/projet-detaille/assign-projet/{id}/{project}", detail, project))
                .andExpect(status().isOk());
        mvc.perform(delete("/projet/delete/{id}", project)).andExpect(status().isConflict());
        mvc.perform(put("/projet-detaille/update").contentType("application/json").content("""
                {"id":%d,"description":"API v2","technologie":"Java","coutProvisoire":42,
                 "dateDebut":"2026-12-14","projet":{"id":%d}}
                """.formatted(detail, project))).andExpect(status().isOk());
        mvc.perform(get("/projet-detaille/get/{id}", detail))
                .andExpect(jsonPath("$.description").value("API v2"))
                .andExpect(jsonPath("$.coutProvisoire").value(42.0));
        mvc.perform(get("/projet-detaille/by-projet/{id}", project))
                .andExpect(jsonPath("$[0].id").value((int) detail));
        mvc.perform(get("/projet-detaille/all")).andExpect(jsonPath("$[?(@.id == %d)]", detail).isNotEmpty());
        mvc.perform(delete("/projet-detaille/delete/{id}", detail)).andExpect(status().isOk());
        mvc.perform(delete("/projet/delete/{id}", project)).andExpect(status().isOk());
        assertThat(projects.existsById(project)).isFalse();
    }

    @Test
    void invalidReferencesFailWithoutCreatingOrphans() throws Exception {
        for (String resource : new String[]{"/projet", "/projet-detaille"}) {
            mvc.perform(put(resource + "/update").contentType("application/json").content("{}"))
                    .andExpect(status().isBadRequest());
            mvc.perform(put(resource + "/update").contentType("application/json").content("{\"id\":0}"))
                    .andExpect(status().isNotFound());
        }
        Integer before = jdbc.queryForObject("select count(*) from projets_detailles", Integer.class);
        mvc.perform(post("/projet-detaille/add").contentType("application/json").content("{\"projet\":{}}"))
                .andExpect(status().isBadRequest());
        mvc.perform(post("/projet-detaille/add").contentType("application/json").content("{\"projet\":{\"id\":0}}"))
                .andExpect(status().isNotFound());
        assertThat(jdbc.queryForObject("select count(*) from projets_detailles", Integer.class)).isEqualTo(before);
    }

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
