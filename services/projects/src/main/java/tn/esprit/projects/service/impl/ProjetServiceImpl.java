package tn.esprit.projects.service.impl;

import lombok.AllArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import tn.esprit.projects.entity.Projet;
import tn.esprit.projects.repository.ProjetRepository;
import tn.esprit.projects.service.IProjetService;

import java.util.List;

@Service
@AllArgsConstructor
public class ProjetServiceImpl implements IProjetService {

    ProjetRepository projetRepository;

    @Override
    public Projet addProjet(Projet projet) {
        projet.setId(null);
        return projetRepository.save(projet);
    }

    @Override
    @Transactional
    public Projet updateProjet(Projet projet) {
        if (projet.getId() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Identifiant du projet requis");
        }
        Projet existing = projetRepository.lockById(projet.getId())
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Projet introuvable"));
        existing.setSujet(projet.getSujet());
        return existing;
    }

    @Override
    @Transactional
    public void deleteProjet(Long id) {
        projetRepository.lockById(id).ifPresent(project -> {
            if (!project.getProjetsDetailles().isEmpty()) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "Supprimez d’abord les détails du projet");
            }
            projetRepository.delete(project);
        });
    }

    @Override
    public Projet getProjetById(Long id) {
        return projetRepository.findById(id).orElse(null);
    }

    @Override
    public List<Projet> getAllProjets() {
        return projetRepository.findAll();
    }
}
