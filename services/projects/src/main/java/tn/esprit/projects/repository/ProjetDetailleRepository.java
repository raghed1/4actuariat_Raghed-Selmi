package tn.esprit.projects.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import tn.esprit.projects.entity.ProjetDetaille;

import java.util.List;

public interface ProjetDetailleRepository extends JpaRepository<ProjetDetaille, Long> {
    List<ProjetDetaille> findByProjetId(Long projetId);
}
