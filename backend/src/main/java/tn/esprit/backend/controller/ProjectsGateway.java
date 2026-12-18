package tn.esprit.backend.controller;

import org.springframework.http.HttpMethod;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.CrossOrigin;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
import org.springframework.web.bind.annotation.RestController;
import jakarta.servlet.http.HttpServletRequest;
import tn.esprit.backend.service.ProjectsClient;

@RestController
@CrossOrigin("*")
public class ProjectsGateway {
    private final ProjectsClient projects;

    public ProjectsGateway(ProjectsClient projects) {
        this.projects = projects;
    }

    @RequestMapping(path = {
            "/{resource:projet|projet-detaille}/{operation:add|update|all}",
            "/{resource:projet|projet-detaille}/{operation:get|delete|by-projet}/{id:[0-9]+}",
            "/projet-detaille/assign-projet/{detailId:[0-9]+}/{projectId:[0-9]+}"
    },
            method = {RequestMethod.GET, RequestMethod.POST, RequestMethod.PUT, RequestMethod.DELETE})
    ResponseEntity<byte[]> forward(HttpServletRequest request, @RequestBody(required = false) byte[] body) {
        return projects.forward(HttpMethod.valueOf(request.getMethod()), request.getRequestURI(), body);
    }
}
