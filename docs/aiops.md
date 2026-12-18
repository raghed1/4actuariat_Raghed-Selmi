# AIOps et fiabilité · guide de démonstration

La page `/devops/aiops` rapproche deux observations distinctes. Isolation Forest repère un comportement de ressources inhabituel. Le budget d’erreur mesure les réponses HTTP 5xx. Une consommation CPU inhabituelle peut survenir sans panne. Inversement, un défaut métier peut produire des erreurs avec peu de CPU.

## Parcours en soutenance

1. Ouvrir **AIOps & fiabilité**. Sélectionner Organisations puis Projets. Vérifier l’heure de collecte de la VM. Les scores des deux modèles ont leurs propres seuils.
2. Déplacer le curseur sur la série. Le score est sans unité. Chaque barre représente un échantillon, les espaces correspondent aux mesures absentes. Le bandeau d’état décrit la dernière mesure et le curseur explore l’historique.
3. Déplier **Traçabilité du modèle**. Relever l’identifiant MLflow, la version, la date de fin de calibration et l’empreinte des données. Les deux versions 1 proviennent de registres distincts.
4. Consulter le budget et la latence p95. Si le trafic est insuffisant, lancer la lecture contrôlée ci-dessous. Attendre deux collectes, puis exporter la preuve JSON de chaque service. Vérifier les champs `service.slo`, `service.model.run`, `service.points` et `episodes`.
5. Comparer avec **Recovery & AIOps**. L’ancienne expérience évalue le délai sur une panne rejouée avec des sondes HTTP. Son délai de 1,026 s ne mesure pas ces nouveaux détecteurs de ressources.

### Lecture contrôlée sous PowerShell

À exécuter uniquement contre la pile de démonstration locale. Ce scénario effectue 250 lectures sans modifier les données. Le trafic métier traverse Organisations pour accéder à Projets. Le nombre observé par chaque microservice peut donc différer du nombre de lectures lancées. Prometheus extrapole les compteurs sur la fenêtre de cinq minutes.

```powershell
$base = 'http://127.0.0.1:18090'
1..125 | ForEach-Object {
  foreach ($resource in 'entreprise','projet') {
    (Invoke-WebRequest "$base/api/$resource/all" -UseBasicParsing -TimeoutSec 8).StatusCode
    Start-Sleep -Milliseconds 380
  }
}
```

## Détection en observation seule

- Prometheus collecte les deux cibles toutes les 15 secondes. `mlops/telemetry.py` aligne les séries CPU du processus et mémoire du tas JVM par service. Il exclut les collectes en échec, absentes ou périmées.
- `mlops/train_shadow.py` exige au moins 40 mesures par service, triées dans le temps. Les premiers 75 % entraînent 64 arbres. Le reste calibre le seuil au quantile empirique supérieur de 95 %. Sur un petit jeu, ce seuil peut être le maximum de calibration. La télémétrie réelle reste non étiquetée et peut inclure une montée en charge ou des incidents.
- MLflow conserve les paramètres, le jeu de mesures, son SHA-256 et les arbres JSON. Les modèles `resource-shadow-backend` et `resource-shadow-projects` restent candidats. Avant export, chaque score est comparé à la référence scikit-learn avec une tolérance absolue de 1e-12.
- `mlops/live.py` utilise uniquement la bibliothèque standard dans la VM. Il relit 30 minutes de télémétrie, exclut la période de calibration et ne confirme une anomalie qu’après deux scores supérieurs au seuil à 15 secondes d’intervalle. Une interruption remet le compteur à zéro. Les épisodes sont reconstruits dans cette fenêtre.
- La dérive compare les médianes des 12 dernières observations consécutives à celles de l’entraînement. L’écart absolu est divisé par 1,4826 fois la déviation absolue médiane, avec des planchers de 0,5 point de CPU et 1 Mio. Une distance de 3 déclenche une indication à examiner. C’est une heuristique.
- Le navigateur consulte Spring à l’adresse `/api/control-center/aiops`. Le collecteur ne publie aucun port sur l’hôte. Les observations âgées de 60 secondes ou plus sont refusées. Les conseils du tableau sont déterministes. Le circuit Ollama des alertes reste optionnel. Aucun modèle ne pilote le déploiement.
- Une promotion exigerait des périodes indépendantes labellisées, plusieurs incidents et une évaluation des faux positifs. La calibration actuelle ne donne aucune mesure de précision indépendante.

## Objectif de fiabilité du laboratoire

Le SLO porte sur les requêtes instrumentées hors Actuator. Il exige 99 % de réponses sans erreur 5xx sur cinq minutes. Une réponse 4xx compte comme sans erreur serveur. Il faut au moins 100 requêtes estimées et 18 collectes réussies sur la fenêtre. Un service inaccessible peut ne produire aucune réponse. Les alertes de disponibilité gardent donc leur rôle.

`budget restant (%) = 100 × (1 − taux de 5xx / 0,01)`

Un taux de 0,5 % laisse 50 % du budget. À 2 %, le budget restant est de −100 %. Les alertes **BackendErrorBudgetExhausted** et **ProjectsErrorBudgetExhausted** exigent un dépassement continu d’une minute. Prometheus alimente Alertmanager. Le profil de base conserve les alertes localement. La livraison externe et les e-mails dépendent de leur propre configuration.

## Reproduire sur une pile Compose neuve

Exécuter ces commandes à la racine du dépôt sur Ubuntu avec un fichier `.env` configuré, Docker Compose et Python 3.12 ou 3.13. Réutiliser le même nom de projet Compose à chaque étape. Sur une pile déjà en service, conserver ses fichiers de surcharge et son port.

```sh
base() {
  docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.control-center.yaml "$@"
}
base up -d --build --wait
# Attendre au moins 40 collectes valides par service, idéalement plusieurs heures.
python3 -m venv output/shadow/venv
output/shadow/venv/bin/python -m pip install -r mlops/requirements.txt
python3 mlops/telemetry.py --minutes 60 > output/shadow/telemetry.json
output/shadow/venv/bin/python mlops/train_shadow.py output/shadow/telemetry.json output/shadow
base -f compose.aiops.yaml up -d --wait
```

Le collecteur utilise le fichier `output/shadow/candidate.json` monté en lecture seule. Si l’entraînement a lieu sur Windows, conserver le registre SQLite et les artefacts sur Windows et transférer seulement ce fichier dans la VM. Lors d’un changement de modèle, conserver l’ancienne copie et recréer le service `aiops` pour relire le nouveau fichier. Pour revenir en arrière, restaurer la copie précédente et recréer uniquement ce service. Les données du registre et les preuves locales restent hors Git.

## Vérifications

Pour auditer un export, utiliser la machine qui possède le registre et le jeu de données d’origine. Remplacer `preuve.json` par le fichier téléchargé et conserver le fichier d’entraînement octet pour octet. L’audit vérifie les identifiants MLflow, le SHA-256 des données d’entraînement, l’ordre chronologique et le recalcul de chaque score. Il ne certifie ni l’origine des mesures brutes ni le taux d’erreur HTTP.

```sh
output/shadow/venv/bin/python mlops/verify_shadow.py preuve.json output/shadow/telemetry.json
```

```sh
python3 -m unittest discover -s mlops -v
promtool test rules monitoring/prometheus/rules.test.yml
E2E_BASE_URL=http://127.0.0.1:18090 E2E_LIVE_AIOPS=1 npm --prefix frontend run test:e2e -- --workers=1
```

Le test Playwright en direct nécessite des points postérieurs à la calibration. Le scénario d’indisponibilité simule une réponse 503 dans le navigateur. Les tests Prometheus injectent des séries de test, sans provoquer de panne sur la pile réelle.
