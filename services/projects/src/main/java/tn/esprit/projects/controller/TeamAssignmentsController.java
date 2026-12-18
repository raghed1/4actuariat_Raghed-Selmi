package tn.esprit.projects.controller;

import org.springframework.http.HttpStatus;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import tn.esprit.projects.repository.ProjetRepository;

@RestController
@RequestMapping("/internal")
public class TeamAssignmentsController {
    private final ProjetRepository projects;

    public TeamAssignmentsController(ProjetRepository projects) {
        this.projects = projects;
    }

    @PutMapping("/projects/{projectId}/teams/{teamId}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Transactional
    public void assign(@PathVariable Long projectId, @PathVariable Long teamId) {
        var project = projects.lockById(projectId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Projet introuvable"));
        project.getTeamIds().add(teamId);
    }

    @DeleteMapping("/teams/{teamId}/assignments")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Transactional
    public void remove(@PathVariable Long teamId) {
        projects.removeTeamAssignments(teamId);
    }
}
