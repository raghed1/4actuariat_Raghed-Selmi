package tn.esprit.projects.service;

import tn.esprit.projects.entity.ProjetDetaille;

import java.util.List;

public interface IProjetDetailleService {
    ProjetDetaille addProjetDetaille(ProjetDetaille projetDetaille);
    ProjetDetaille updateProjetDetaille(ProjetDetaille projetDetaille);
    void deleteProjetDetaille(Long id);
    ProjetDetaille getProjetDetailleById(Long id);
    List<ProjetDetaille> getAllProjetsDetailles();
    List<ProjetDetaille> getProjetDetaillesByProjet(Long projetId);
    ProjetDetaille assignProjetDetailleToProjet(Long projetDetailleId, Long projetId);
}
