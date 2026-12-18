package tn.esprit.projects.repository;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.Optional;
import tn.esprit.projects.entity.Projet;

public interface ProjetRepository extends JpaRepository<Projet, Long> {
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select p from Projet p where p.id = :id")
    Optional<Projet> lockById(@Param("id") Long id);

    @Modifying
    @Query(value = "delete from project_team_assignments where team_id = :teamId", nativeQuery = true)
    void removeTeamAssignments(@Param("teamId") Long teamId);
}
