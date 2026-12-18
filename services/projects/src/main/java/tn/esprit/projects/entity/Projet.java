package tn.esprit.projects.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import jakarta.persistence.*;
import lombok.*;

import java.util.ArrayList;
import java.util.List;
import java.util.HashSet;
import java.util.Set;

@Entity
@Table(name = "projets")
@Getter @Setter @NoArgsConstructor
public class Projet {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private String sujet;

    @JsonIgnore
    @ElementCollection
    @CollectionTable(name = "project_team_assignments", joinColumns = @JoinColumn(name = "project_id"),
            uniqueConstraints = @UniqueConstraint(columnNames = {"project_id", "team_id"}))
    @Column(name = "team_id", nullable = false)
    private Set<Long> teamIds = new HashSet<>();

    @JsonIgnore
    @OneToMany(mappedBy = "projet", fetch = FetchType.LAZY)
    private List<ProjetDetaille> projetsDetailles = new ArrayList<>();
}
