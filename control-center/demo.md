# Démonstration du projet DevOps

Ouvrir le Control Center depuis le menu de l’application. Commencer par la vue globale, puis ouvrir les preuves détaillées dans le Validation Lab.

Pour vérifier les connexions avant la démonstration, remplacer l’adresse par celle du frontend et exécuter depuis la racine du dépôt

```sh
python control-center/check_live.py http://127.0.0.1:18090 > sources.json
```

Le rapport conserve les sept observations horodatées lorsqu’elles sont disponibles. Le programme renvoie 1 si une source requise ne répond pas en direct. Pour une démonstration partielle, ajouter par exemple `--require prometheus grafana alertmanager` avant la redirection. Les autres sources restent visibles dans le rapport. Une connexion réussie peut signaler un état critique. Vérifier séparément le champ `health` et la révision du build affiché.

| Passage | Écran à montrer | Preuve attendue |
| --- | --- | --- |
| 1 | Vue d’ensemble | Distinguer les états des intégrations en direct du catalogue historique. |
| 2 | CI/CD | Ouvrir le build Jenkins final s’il est terminé, puis comparer avec le build archivé nº 9. Montrer la durée, les étapes et les rapports publiés. |
| 3 | Sécurité | Afficher Trivy et CycloneDX, puis les preuves Cosign et Kyverno. Montrer un digest signé accepté et un digest non signé refusé. |
| 4 | Kubernetes & GitOps | Vérifier l’état des nœuds. Comparer l’application de staging et l’application de démo dans Argo CD. Ouvrir la preuve de correction du ConfigMap. |
| 5 | Monitoring | Afficher une série Prometheus et la liste d’alertes. Ouvrir dans le Validation Lab le test où Alertmanager a livré l’alerte et le rapport de secours à sa résolution. |
| 6 | Canary & k6 | Montrer la pause sans trafic, l’analyse de la révision saine, le retour au routage sain et les mesures k6. Comparer les essais appariés lorsque le rapport est disponible. |
| 7 | Recovery & AIOps | Ouvrir le délai de reprise du pod, la restauration MySQL et la comparaison des détecteurs. Vérifier les faux épisodes et la version candidate MLflow. |

Pour les captures, afficher le statut et la date quand ils sont disponibles. Dans un rapport de validation, déplier l’extrait et l’empreinte SHA-256. Conserver les résultats en échec dans la présentation lorsque le seuil n’a pas été atteint.

## Ordre des captures à joindre au rapport

Utiliser le même onglet et la même largeur de navigateur. À 100 % de zoom, cadrer le titre, le contexte de la mesure et le résultat dans chaque image. Pour une page longue, faire deux captures lisibles. Les chemins ci-dessous sont relatifs à l’adresse de la pile Compose ou du tunnel ouvert sur Windows.

| Fichier | Chemin et cadrage | Légende à adapter au résultat affiché |
| --- | --- | --- |
| `01-control-center.png` | `/devops`. Inclure l’en-tête, les indicateurs et la zone Intégrations. | Vue globale et sources en direct au moment de la capture. |
| `02-application.png` | `/entreprises`. Montrer une entreprise de test après rechargement, puis supprimer cette ligne de test. | Persistance vérifiée lors du parcours utilisateur. |
| `03-jenkins-build.png` | `/devops/ci`. Ouvrir un build et cadrer son numéro, son état et ses tests. | Résultat du build affiché et provenance Jenkins. |
| `04-securite.png` | `/devops/security`. Cadrer les rapports Trivy et CycloneDX avec le numéro de build. Pour une seconde capture, ouvrir une preuve Cosign ou Kyverno. | Résultats du scan et vérification de l’admission. |
| `05-kubernetes-gitops.png` | `/devops/gitops`. Inclure la santé de l’application et l’origine des données. | Instantané Kubernetes et état Argo CD observé. |
| `06-monitoring.png` | `/devops/monitoring`. Choisir le débit ou le p95 après avoir généré quelques requêtes. | Mesure Prometheus sur la période affichée. |
| `07-livraison-alerte.png` | `/devops/validation/alert-lifecycle`. Déplier les éléments de preuve disponibles. | Livraison à l’ouverture et à la résolution de l’alerte. |
| `08-canary-performance.png` | `/devops/delivery`. Cadrer les mesures de compression et les conditions du test. Ajouter la preuve de canary si nécessaire. | Comparaison appariée k6 et décision de livraison progressive. |
| `09-recovery-aiops.png` | `/devops/recovery`. Montrer les délais de détection et la référence MLflow. Ajouter les fiches de reprise du pod et de restauration. | Récupération vérifiée et comparaison des détecteurs sur leurs données d’évaluation. |
| `10-validation-preuve.png` | `/devops/validation/mysql-restore`. Déplier `mysql-proof.txt`. | Attendu, résultat observé, SHA-256 et provenance de la preuve. |

Conserver les mentions **Historique**, **En direct** et **Non vérifié** dans le cadrage. Avant de partager une capture ou une trace, vérifier l’absence de jetons, mots de passe, et chaînes de connexion.

## Publication et promotion

Le pipeline publie vers Docker Hub uniquement sur `main`, après les étapes de qualité et de sécurité, lorsque `PUBLISH_DOCKER_HUB` est activé. Le job reçoit `DOCKER_HUB_REPOSITORY` au format `compte/dépôt`. Le dépôt prévu est `raghed1/raghedselmi_4actuariat_projetdevops`. Les tags commencent par `organisations-`, `projects-` ou `frontend-` et contiennent le numéro Jenkins et le commit. Ajouter les identifiants Jenkins `docker-hub-publisher`, `release-cosign-private-key`, `release-cosign-public-key` et `release-cosign-password`. Jenkins archive les digests et preuves de vérification après publication.

Pour la démo GitOps, le script de promotion accepte la révision approuvée de `staging`. Il avance la branche `demo` et refuse un retour en arrière. L’application `gestion-projets-demo` utilise des espaces de noms et secrets distincts. Vérifier le digest et la capacité du cluster, puis synchroniser depuis Argo CD.

## Rejouer le benchmark apparié

Démarrer deux passerelles vers le même backend et la même base, avec la configuration de référence sur la première et la compression JSON sur la seconde. Depuis un générateur séparé, exécuter le même scénario sur les deux passerelles.

```sh
python performance/compare-gateways.py --baseline http://127.0.0.1:18089 --candidate http://127.0.0.1:18088 --output backend/target/performance/comparison --trials 2 --rate 20 --duration 20s --change 'Nginx gzip compression for JSON responses'
```

Le test garde les journaux et les seuils de chaque exécution. Le scénario de compression utilise 800 entreprises synthétiques importées dans la base de démonstration, puis retirées. Les deux configurations négocient gzip et interrogent les mêmes données. Dans l’essai précédent, la configuration Nginx de référence conservait déjà des connexions amont et l’écart de latence était trop faible pour conclure.
