package tn.esprit.backend.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import tn.esprit.backend.entity.Equipe;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;

public interface EquipeRepository extends JpaRepository<Equipe, Long> {
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select e from Equipe e where e.id = :id")
    Optional<Equipe> lockById(@Param("id") Long id);

    List<Equipe> findByEntrepriseId(Long entrepriseId);
}
