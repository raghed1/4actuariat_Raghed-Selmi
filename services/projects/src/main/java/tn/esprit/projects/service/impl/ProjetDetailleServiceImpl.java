package tn.esprit.projects.service.impl;

import lombok.AllArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import tn.esprit.projects.entity.Projet;
import tn.esprit.projects.entity.ProjetDetaille;
import tn.esprit.projects.repository.ProjetDetailleRepository;
import tn.esprit.projects.repository.ProjetRepository;
import tn.esprit.projects.service.IProjetDetailleService;

import java.util.List;

@Service
@AllArgsConstructor
public class ProjetDetailleServiceImpl implements IProjetDetailleService {

    ProjetDetailleRepository projetDetailleRepository;
    ProjetRepository projetRepository;

    @Override
    @Transactional
    public ProjetDetaille addProjetDetaille(ProjetDetaille projetDetaille) {
        projetDetaille.setId(null);
        if (projetDetaille.getProjet() != null) {
            projetDetaille.setProjet(findProject(projetDetaille.getProjet().getId()));
        }
        return projetDetailleRepository.save(projetDetaille);
    }

    @Override
    @Transactional
    public ProjetDetaille updateProjetDetaille(ProjetDetaille projetDetaille) {
        if (projetDetaille.getId() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Identifiant du détail requis");
        }
        ProjetDetaille existing = projetDetailleRepository.findById(projetDetaille.getId())
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Détail introuvable"));
        existing.setDescription(projetDetaille.getDescription());
        existing.setTechnologie(projetDetaille.getTechnologie());
        existing.setCoutProvisoire(projetDetaille.getCoutProvisoire());
        existing.setDateDebut(projetDetaille.getDateDebut());
        existing.setProjet(projetDetaille.getProjet() == null ? null : findProject(projetDetaille.getProjet().getId()));
        return existing;
    }

    @Override
    public void deleteProjetDetaille(Long id) {
        projetDetailleRepository.deleteById(id);
    }

    @Override
    public ProjetDetaille getProjetDetailleById(Long id) {
        return projetDetailleRepository.findById(id).orElse(null);
    }

    @Override
    public List<ProjetDetaille> getAllProjetsDetailles() {
        return projetDetailleRepository.findAll();
    }

    @Override
    public List<ProjetDetaille> getProjetDetaillesByProjet(Long projetId) {
        return projetDetailleRepository.findByProjetId(projetId);
    }

    @Override
    @Transactional
    public ProjetDetaille assignProjetDetailleToProjet(Long projetDetailleId, Long projetId) {
        ProjetDetaille projetDetaille = projetDetailleRepository.findById(projetDetailleId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Détail introuvable"));
        projetDetaille.setProjet(findProject(projetId));
        return projetDetailleRepository.save(projetDetaille);
    }

    private Projet findProject(Long id) {
        if (id == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Identifiant du projet requis");
        }
        return projetRepository.lockById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Projet introuvable"));
    }
}
