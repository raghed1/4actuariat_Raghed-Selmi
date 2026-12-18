# DevOps Control Center

Ouvrir `/devops` dans l’application. Le menu donne accès à dix pages.
La page [AIOps & fiabilité](../docs/aiops.md) suit les modèles candidats et le budget d’erreur de chaque service.
Le [parcours de démonstration](demo.md) regroupe les écrans et les preuves à présenter.
**Validation Lab** regroupe les vérifications par catégorie et permet
d’ouvrir une preuve par URL. Les résultats importés portent la mention
historique. Une date ou une durée manquante reste vide. Les critères
k6 en échec gardent leur état d’origine.

## Sources et état de l’intégration

| Source | Données collectées | Condition d’accès |
| --- | --- | --- |
| Jenkins | Historique, durée, résultat, rapport JUnit publié, étapes et artefacts par build | API du job `devops-gestion-projets-ci`. Les étapes utilisent `wfapi` lorsqu’il existe. Le catalogue livre aussi l’historique extrait de la VM. |
| SonarQube | Quality Gate, conditions, couverture, anomalies et mesures du projet | API du projet `devops-gestion-projets`. |
| Trivy et Syft | Sévérités et exemples Trivy, version et nombre de composants CycloneDX | Artefacts connus du build Jenkins. |
| Cosign et Kyverno | Digests vérifiés, cas d’admission acceptés et refusés | Extraits avec SHA-256 dans le catalogue. |
| Kubernetes et Helm | Nœuds, pods, services, déploiements, digests, CPU et mémoire lorsqu’ils sont exposés | API K3s en lecture. L’instantané VM conserve les releases Helm et leurs révisions. |
| Argo CD et Rollouts | Application, santé, synchronisation, révisions et état des rollouts | API Argo CD ou ressources Kubernetes. Les preuves de self-healing et décisions canary sont historiques. |
| Prometheus | Requêtes, latence moyenne, p95/p99, taux d’erreurs, CPU, mémoire JVM, disponibilité de collecte | API Prometheus avec le label `job="backend"`. Une série absente laisse la mesure vide. |
| Alertmanager et Grafana | Alertes actives et état de Grafana | APIs internes de la pile de surveillance. Les graphiques du module utilisent Prometheus. |
| k6, récupération et MLflow | Mesures de référence, vérification de restauration, délais de détection et références des exécutions | Catalogue exporté à partir des résultats locaux. |

Le tableau de bord présente l’état déclaré par chaque source. Par exemple,
un nœud Kubernetes indisponible et une application Argo CD déclarée saine
apparaissent comme deux observations distinctes. L’interface fédère les
lectures avec le backend Spring Boot. Les intégrations indisponibles,
les accès refusés et les rapports absents ont chacun un état visible.

## Démarrer dans la VM

Préparer `.env` comme pour la pile Compose de l’application, puis lancer
la pile de surveillance avec les paramètres du Control Center.

```sh
docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.control-center.yaml up -d --build
```

Prometheus, Alertmanager et Grafana utilisent les noms de services
Compose. Pour Jenkins, SonarQube, K3s et Argo CD, fournir les adresses
accessibles **depuis le backend** et les comptes de lecture. Garder les
valeurs dans l’environnement du backend ou dans le fichier `.env` ignoré.
Le frontend ne reçoit ni adresse interne configurée ni jeton.
La surcharge ajoute `host.docker.internal` pour les services qui écoutent
sur l’hôte de la VM. Par exemple, utiliser `http://host.docker.internal:8080`
si Jenkins écoute sur le port 8080 et accepte les connexions du réseau Docker.

| Variable | Usage |
| --- | --- |
| `CONTROL_CENTER_JENKINS_URL`, `CONTROL_CENTER_JENKINS_JOB` | Adresse Jenkins et nom du job simple. |
| `CONTROL_CENTER_JENKINS_USER`, `CONTROL_CENTER_JENKINS_TOKEN` | Identité de lecture Jenkins et jeton API. |
| `CONTROL_CENTER_SONAR_URL`, `CONTROL_CENTER_SONAR_PROJECT`, `CONTROL_CENTER_SONAR_TOKEN` | Adresse, clé et jeton de lecture SonarQube. |
| `CONTROL_CENTER_KUBERNETES_URL`, `CONTROL_CENTER_KUBERNETES_TOKEN`, `CONTROL_CENTER_KUBERNETES_CA_FILE` | Adresse TLS présente sur le certificat K3s, jeton de lecture, et chemin de la CA K3s montée dans le backend. |
| `CONTROL_CENTER_ARGO_URL`, `CONTROL_CENTER_ARGO_APPLICATION`, `CONTROL_CENTER_ARGO_TOKEN` | API Argo CD. Lorsque l’adresse est absente, le backend lit la ressource Application dans `argocd` via K3s. |
| `CONTROL_CENTER_PROMETHEUS_URL`, `CONTROL_CENTER_ALERTMANAGER_URL`, `CONTROL_CENTER_GRAFANA_URL` | Adresses de surveillance, configurées par défaut dans la surcharge Compose. |

Limiter le compte Kubernetes à la liste des nœuds et des métriques des
nœuds, à la lecture des pods de `gestion-projets-release` et
`gestion-projets-data`, des services, Deployments et Rollouts de
`gestion-projets-release`, et à la lecture de l’Application de démonstration
dans `argocd`. La page Opérations indique les actions envisagées. Leur
activation nécessite une authentification, des permissions de serveur,
un journal d’audit et une confirmation pour les exercices destructifs.
Le manifeste `infra/control-center/readers.yaml` crée ce compte et ses
permissions. Émettre un jeton temporaire avec `kubectl create token` et
renouveler le jeton à l’expiration. Le certificat public de l’autorité
K3s doit être monté en lecture seule.

## Actualiser les preuves historiques

Depuis la racine du dépôt, générer le catalogue après avoir sauvegardé les
rapports du lab. Le script projette les champs nécessaires et calcule le
SHA-256 du fichier source. Il garde une vérification sans preuve à l’état
non vérifié. Vérifier la différence du catalogue avant de le publier.

Sur la VM, les archives du job Jenkins et l’état K3s peuvent être exportés
sans recopier les fichiers de configuration ni les journaux complets.

```sh
mkdir -p backend/target
sudo -n python3 control-center/collect_vm.py --build 9 > backend/target/vm-evidence.json
```

Après avoir récupéré cet instantané et les preuves du lab dans l’espace de
travail, générer le catalogue.

```sh
python control-center/export_evidence.py --artifacts backend/target --vm-snapshot backend/target/vm-evidence.json
```

Le catalogue livré avec le backend permet de présenter les preuves lorsque
les outils de la VM ne sont pas joignables. Pour servir un catalogue
différent, `CONTROL_CENTER_EVIDENCE_FILE` peut pointer vers un fichier
JSON contrôlé et monté en lecture seule dans le backend.
