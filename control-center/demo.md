# Démonstration du projet DevOps

Ouvrir le Control Center depuis le menu de l’application. Commencer par la vue globale, puis ouvrir les preuves détaillées dans le Validation Lab.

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

## Publication et promotion

Le pipeline publie vers Docker Hub uniquement sur `main`, après les étapes de qualité et de sécurité, lorsque `PUBLISH_DOCKER_HUB` est activé. Le job reçoit `DOCKER_HUB_REPOSITORY` au format `compte/préfixe`. Les images `préfixe-backend` et `préfixe-frontend` doivent être accessibles au compte de publication. Ajouter les identifiants Jenkins `docker-hub-publisher`, `release-cosign-private-key`, `release-cosign-public-key` et `release-cosign-password`. Jenkins archive les digests et preuves de vérification après publication.

Pour la démo GitOps, le script de promotion accepte la révision approuvée de `staging`. Il avance la branche `demo` et refuse un retour en arrière. L’application `gestion-projets-demo` utilise des espaces de noms et secrets distincts. Vérifier le digest et la capacité du cluster, puis synchroniser depuis Argo CD.

## Rejouer le benchmark apparié

Démarrer deux passerelles vers le même backend et la même base, avec la configuration de référence sur la première et la compression JSON sur la seconde. Depuis un générateur séparé, exécuter le même scénario sur les deux passerelles.

```sh
python performance/compare-gateways.py --baseline http://127.0.0.1:18089 --candidate http://127.0.0.1:18088 --output backend/target/performance/comparison --trials 2 --rate 20 --duration 20s --change 'Nginx gzip compression for JSON responses'
```

Le test garde les journaux et les seuils de chaque exécution. Le scénario de compression utilise 800 entreprises synthétiques importées dans la base de démonstration, puis retirées. Les deux configurations négocient gzip et interrogent les mêmes données. Dans l’essai précédent, la configuration Nginx de référence conservait déjà des connexions amont et l’écart de latence était trop faible pour conclure.
