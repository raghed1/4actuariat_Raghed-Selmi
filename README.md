# Gestion des projets · Raghed Selmi · 4ACTUARIAT

Le [guide du projet](docs/project-guide.md) couvre le lancement, l’architecture
et l’état des vérifications. Le [guide des scénarios](docs/test-scenarios.md)
détaille les commandes, les résultats attendus et les preuves à conserver.
Le [guide des microservices](docs/microservices.md) explique la séparation des données et la migration d’une pile existante.
Le [guide AIOps et fiabilité](docs/aiops.md) décrit les modèles MLflow, la détection en direct et le budget d’erreur.

Ce dépôt contient deux services métier **Spring Boot** et un frontend **Angular** utilisés dans le cadre du module **DevOps**.
Il sert de support pratique pour mettre en œuvre un pipeline Jenkins basé sur l'intégration continue (CI) et la livraison continue (CD).

L'objectif principal est de permettre aux étudiants de :
- Configurer un pipeline **SCM** (Source Code Management) avec Jenkins
- Automatiser le **build** du projet (Maven + npm)
- Exécuter des **tests unitaires** (si disponibles)
- Générer un **livrable** déployable

---

## 📁 Structure du projet

```
DevOps-AppGestionDesProjets/
├── backend/          # API Spring Boot Organisations et passerelle REST (Java 17, Maven)
│   ├── src/
│   │   └── main/java/tn/esprit/backend/
│   │       ├── entity/
│   │       ��── repository/
│   │       ├── service/
│   │       └── controller/
│   └── pom.xml
├── frontend/         # Application Angular 22 (Node.js, npm)
│   ├── src/
│   │   └── app/
│   │       ��── models/
│   │       ├── services/
│   │       ├── components/
│   │       └── pages/
│   └── package.json
├── services/projects/ # API Spring Boot Projets et détails
└── README.md
```

---

## 🧩 Modèle de données

Le projet simule une application de gestion de projets pour une organisation composée d'entreprises, d'équipes et de projets.

| Entité | Description |
|---|---|
| `Entreprise` | Possède un nom et une adresse, regroupe plusieurs équipes |
| `Equipe` | Appartient à une entreprise, a un nom et une spécialité, travaille sur plusieurs projets |
| `Projet` | Sujet de travail partagé entre plusieurs équipes |
| `ProjetDetaille` | Détails techniques d'un projet : technologie, coût provisoire, date de début |

---

## Démarrage avec Docker Compose

Le dépôt GitHub est [4actuariat_Raghed-Selmi](https://github.com/raghed1/4actuariat_Raghed-Selmi).
Le nom demandé `RaghedSelmi_4actuariat_projetdevops` se traduit en minuscules dans le dépôt Docker.
Compose construit trois images avec des tags distincts.

- `raghed1/raghedselmi_4actuariat_projetdevops:organisations-local`
- `raghed1/raghedselmi_4actuariat_projetdevops:projects-local`
- `raghed1/raghedselmi_4actuariat_projetdevops:frontend-local`


Le schéma du sujet présente Ubuntu sous VMware. Le projet utilise la VM
Ubuntu de TP sous **VirtualBox, pilotée par Vagrant**, avec Docker Engine,
Compose et Jenkins. Depuis CMD, dans le dossier du `Vagrantfile`, exécuter
`vagrant up` puis `vagrant ssh`. Les commandes ci-dessous s’exécutent dans
le dépôt **à l’intérieur de la VM**.
`backend/` et `services/projects/` sont des projets Maven indépendants.
Pour une pile qui contient déjà des projets, suivre d’abord la procédure de [migration](docs/microservices.md).

1. Vérifier le moteur avec `docker info` et le plugin avec `docker compose version`.
2. Copier `.env.example` vers `.env` et renseigner deux mots de passe distincts pour `MYSQL_PASSWORD` et `MYSQL_ROOT_PASSWORD`.
   Sur la VM de TP, définir `APP_PORT=8081` dans `.env` puisque Jenkins utilise déjà le port 8080.
3. À la racine du dépôt, exécuter `docker compose up --build --wait`.
4. Ouvrir l’application à l’adresse `http://127.0.0.1:<APP_PORT>/` dans le navigateur de la VM.
   Pour accéder à l’application de TP depuis Windows, exécuter
   `vagrant ssh -- -N -L 8081:127.0.0.1:8081` depuis le dossier du
   `Vagrantfile`, puis ouvrir [l’application](http://127.0.0.1:8081/).

Nginx sert Angular et achemine les requêtes `/api/` vers Organisations. Les routes Projet et ProjetDetaille sont relayées vers Projets. Chaque service stocke ses données dans sa propre instance MySQL avec un volume nommé.
Pour arrêter les services en conservant les données, exécuter `docker compose down`.

### Supervision sur la VM

Renseigner `GRAFANA_ADMIN_PASSWORD` dans `.env`, puis démarrer la pile
avec `docker compose -f compose.yaml -f compose.monitoring.yaml up -d --build --wait`.
Depuis Windows, lancer `vagrant ssh -- -N -L 13000:127.0.0.1:3000 -L 19090:127.0.0.1:9090 -L 19093:127.0.0.1:9093`
dans le dossier du `Vagrantfile`. Ouvrir le tableau de bord [Grafana](http://127.0.0.1:13000/d/project-backend)
avec le compte `admin`, les cibles [Prometheus](http://127.0.0.1:19090/targets)
ou les alertes [Alertmanager](http://127.0.0.1:19093/).

Le tableau de bord affiche la disponibilité de la collecte, le débit HTTP, le
taux de réponses 5xx et la latence p95. Le port de gestion Spring 8082 reste
sur le réseau Docker. Les seuils initiaux sont 5 % d’erreurs et 500 ms de p95,
avec un minimum de 20 requêtes sur cinq minutes pour évaluer ces seuils.
Alertmanager affiche les alertes localement. Son destinataire par défaut
n’envoie aucune notification externe.

### Tests automatisés

| Test | Commande | Prérequis |
|---|---|---|
| Spring et MySQL | Dans `backend/`, `./mvnw verify` (Ubuntu) ou `.\mvnw.cmd verify` (PowerShell) | Java 17+, Docker actif pour Testcontainers |
| Angular | Dans `frontend/`, `npm ci` puis `npm test -- --watch=false` | Node.js 24.16+ sur la branche 24 |
| Parcours navigateur | Dans `frontend/`, `npx playwright install chromium` puis `npm run test:e2e` | L’application Compose démarrée, Chromium et ses dépendances système |

Le test navigateur crée une entreprise, vérifie qu’elle est encore présente après
rechargement et supprime sa donnée de test. Il cible `http://127.0.0.1:8080`
par défaut. Définir `E2E_BASE_URL` si le port ou l’hôte diffère.

---

## ⚙️ Prérequis

Le [DevOps Control Center](control-center/README.md) s’ouvre depuis le menu
de l’application. Il réunit les intégrations de lecture et le Validation Lab.

Avant de lancer le projet, vérifier que les outils suivants sont installés :

| Outil | Version minimale | Vérification |
|---|---|---|
| Java JDK | 17 | `java -version` |
| Maven | 3.8+ | `mvn -version` |
| Node.js | 24.16+ (branche 24) | `node -v` |
| npm | 11.13+ | `npm -v` |
| Angular CLI | 22+ | `ng version` |
| MySQL | 8.0+ | `mysql --version` |

---

## 🗄️ Configuration de la base de données

Le backend se connecte à une base de données **MySQL**.  
Pour un lancement hors Compose, définir les variables `SPRING_DATASOURCE_USERNAME`
et `SPRING_DATASOURCE_PASSWORD` avec les identifiants MySQL locaux. L’URL par
défaut cible `test_db` sur `localhost:3306`. La variable
`SPRING_DATASOURCE_URL` permet de définir une autre URL JDBC.

---

## 🚀 Lancer le projet

### 1. Backend — Spring Boot

```bash
cd backend

# Compiler et lancer
./mvnw spring-boot:run
```

Le backend démarre sur **http://localhost:8080**

Pour vérifier : ouvrir `http://localhost:8080/entreprise/all` → doit retourner `[]`

### 2. Frontend — Angular

> Ouvrir un **second terminal** sans fermer celui du backend.

```bash
cd frontend

# Installer les dépendances (première fois uniquement)
npm ci

# Lancer le serveur de développement
npm start -- --open
```

L'application s'ouvre automatiquement sur **http://localhost:4200**

---

## 🔌 Endpoints REST disponibles

### Entreprise — `/entreprise`
| Méthode | URL | Description |
|---|---|---|
| GET | `/entreprise/all` | Lister toutes les entreprises |
| GET | `/entreprise/get/{id}` | Obtenir une entreprise par ID |
| POST | `/entreprise/add` | Ajouter une entreprise |
| PUT | `/entreprise/update` | Modifier une entreprise |
| DELETE | `/entreprise/delete/{id}` | Supprimer une entreprise |

### Equipe — `/equipe`
| Méthode | URL | Description |
|---|---|---|
| GET | `/equipe/all` | Lister toutes les équipes |
| GET | `/equipe/get/{id}` | Obtenir une équipe par ID |
| POST | `/equipe/add` | Ajouter une équipe |
| PUT | `/equipe/update` | Modifier une équipe |
| DELETE | `/equipe/delete/{id}` | Supprimer une équipe |
| PUT | `/equipe/assign-entreprise/{equipeId}/{entrepriseId}` | Affecter une équipe à une entreprise |
| PUT | `/equipe/assign-projet/{equipeId}/{projetId}` | Affecter une équipe à un projet |

### Projet — `/projet`
| Méthode | URL | Description |
|---|---|---|
| GET | `/projet/all` | Lister tous les projets |
| GET | `/projet/get/{id}` | Obtenir un projet par ID |
| POST | `/projet/add` | Ajouter un projet |
| PUT | `/projet/update` | Modifier un projet |
| DELETE | `/projet/delete/{id}` | Supprimer un projet |

### Projet Détaillé — `/projet-detaille`
| Méthode | URL | Description |
|---|---|---|
| GET | `/projet-detaille/all` | Lister tous les projets détaillés |
| GET | `/projet-detaille/get/{id}` | Obtenir un projet d��taillé par ID |
| POST | `/projet-detaille/add` | Ajouter un projet détaillé |
| PUT | `/projet-detaille/update` | Modifier un projet détaillé |
| DELETE | `/projet-detaille/delete/{id}` | Supprimer un projet détaillé |
| PUT | `/projet-detaille/assign-projet/{pdId}/{projetId}` | Affecter à un projet |

---

## 🔧 Intégration Jenkins (CI/CD)

Configurer un job **Pipeline script from SCM** avec le [Jenkinsfile](Jenkinsfile)
à la racine du dépôt. L’agent Ubuntu portant le label `ubuntu-docker` a besoin de
Git, Java 17+, Node.js 24.16+ (branche 24), npm, OpenSSL, d’un moteur Docker
accessible localement et du plugin Compose. Préparer les bibliothèques système
de Chromium avec `npx playwright install-deps chromium` dans `frontend/`
après `npm ci`. Jenkins utilise les plugins Pipeline, Git, JUnit, Timestamper
et SonarQube Scanner. Déclarer une installation Jenkins nommée `SonarQube`
avec l’URL du serveur et un jeton d’analyse enregistré dans les identifiants Jenkins.
Sur la VM de TP, le job peut définir le paramètre texte `CI_AGENT_LABEL` avec
la valeur `built-in` pour utiliser l’exécuteur existant.

Le pipeline exécute Maven et les tests Spring/MySQL, puis les tests et la
compilation Angular. Jenkins lance ensuite Compose, Playwright et les contrôles
des images. SonarQube analyse le backend, importe la couverture JaCoCo et renvoie
son Quality Gate avant la publication éventuelle. Compose attribue un port
local et Jenkins supprime les ressources de test après l’exécution.
Jenkins conserve le JAR, la couverture XML, les résultats JUnit et les
traces Playwright en cas d’échec.

Après les tests navigateur, Syft génère un inventaire CycloneDX (SBOM)
pour chacune des deux images testées. Trivy analyse les paquets système
dans les images et les bibliothèques applicatives à partir des SBOM. Jenkins
archive les rapports JSON, les SBOM et les identifiants des images dans
`security-reports/`. Une vulnérabilité HIGH ou CRITICAL avec un correctif
disponible fait échouer le build. Les autres vulnérabilités restent visibles
dans le rapport. L’agent Jenkins a besoin de Python 3 et d’un accès aux
registres du scanner et de ses bases de vulnérabilités.

Un build réussi archive aussi les deux images testées dans `release-images/`
avec leurs identifiants Docker et le fichier `SHA256SUMS`. Depuis la racine
du dépôt, exécuter `sh ci/load-release-images.sh /chemin/vers/release-images`.
Le script vérifie les quatre sommes SHA-256 avant de charger les images et
compare ensuite leurs identifiants Docker à ceux du build Jenkins.
Sur la VM, la démonstration Cosign utilise un registre OCI sur
`127.0.0.1:5000`. Le script compare le digest publié au descripteur OCI
de l’archive Jenkins, signe ce digest puis vérifie la signature avec la
clé publique. Les références par digest, les résultats
de vérification et la clé publique sont enregistrés dans le dossier de preuve.

```sh
sh ci/sign-lab-release.sh /chemin/vers/release-images 9 /chemin/vers/preuve-9
```

Ce script utilise la paire Cosign et le mot de passe dans
`$HOME/.local/share/devops-raghd-release-keys/`. Le registre HTTP local
et la vérification sans journal de transparence sont réservés à cette
démonstration sur la VM.

### Admission Kubernetes sur la VM

Le playbook Ansible lancé depuis Ubuntu provisionne un serveur K3s
mono-nœud et configure containerd pour joindre le registre de la VM.
Le contrôleur Helm intégré installe Kyverno avec un seul réplica
d’admission pour limiter la consommation de mémoire. Traefik et ServiceLB
sont désactivés dans cette configuration.

```sh
ansible-playbook -i localhost, infra/ansible/k3s.yml
sudo k3s kubectl apply -f infra/kyverno/lab-chart.yaml
sudo k3s kubectl -n kube-system wait --for=condition=Complete job/helm-install-kyverno --timeout=720s
sudo k3s kubectl -n kyverno rollout status deployment/kyverno-admission-controller --timeout=300s
sh infra/kyverno/install-lab-policy.sh /chemin/vers/preuve-9/cosign.pub
sudo k3s kubectl wait --for=jsonpath='{.status.conditionStatus.ready}'=true imagevalidatingpolicy/gestion-projets-release-signatures --timeout=90s
```

Les règles s’appliquent à `gestion-projets-release` et `gestion-projets-demo`. Kubernetes exige un
digest issu des dépôts backend et frontend du registre local, puis Kyverno
vérifie les signatures Cosign avec la clé publique de la VM. Le script de
test utilise l’admission côté serveur et vérifie les refus pour un tag, un
autre dépôt, une image non signée et un init container non signé.

```sh
sh infra/kyverno/check-release-admission.sh /chemin/vers/preuve-9 "$UNSIGNED_BACKEND_DIGEST_REF" jenkins-9
```

### Application Helm sur K3s

Le chart déploie Spring Boot et Angular à partir des digests signés du
build Jenkins indiqué dans `infra/helm/lab-values.yaml`. Nginx utilise le
service Kubernetes du backend. MySQL utilise un volume `local-path` de
2 Gio dans `gestion-projets-data`. Une NetworkPolicy limite ses connexions
entrantes aux pods backend de cette version. Le script crée les mots de
passe de la démonstration dans des Secrets Kubernetes et réutilise les
identifiants existants lors d’une relance.

```sh
sh infra/helm/prepare-lab-secrets.sh
helm lint infra/helm/gestion-projets -f infra/helm/lab-values.yaml
sudo helm upgrade --install gestion-projets infra/helm/gestion-projets \
  --kubeconfig /etc/rancher/k3s/k3s.yaml --namespace gestion-projets-release \
  --values infra/helm/lab-values.yaml --wait --timeout 12m
sudo k3s kubectl -n gestion-projets-release port-forward svc/gestion-projets-frontend 18081:80
```

Après le démarrage du port-forward, le test Playwright peut cibler la
version Kubernetes depuis la VM.

```sh
E2E_BASE_URL=http://127.0.0.1:18081 npm --prefix frontend run test:e2e
```

### Synchronisation GitOps sur la VM

Argo CD Core rend le chart Helm depuis la branche `staging` d’un dépôt Git
de démonstration sur l’interface NAT de la VM. Ce dépôt contient le chart et
les références des images signées. L’accès réseau au dépôt est en lecture
seule. Le projet Argo CD limite la synchronisation aux ressources de
l’application et aux deux espaces de noms de la démonstration.

Depuis la racine du dépôt sur la VM Vagrant, publier le chart puis lancer
le service Git et appliquer la définition de l’application.

```sh
sh infra/gitops/publish-lab-source.sh infra/helm
sudo install -m 0644 infra/gitops/devops-lab-git.service /etc/systemd/system/devops-lab-git.service
sudo systemctl daemon-reload
sudo systemctl enable --now devops-lab-git
sudo helm upgrade --install argocd argo-cd --repo https://argoproj.github.io/argo-helm \
  --version 10.20.9 --kubeconfig /etc/rancher/k3s/k3s.yaml --namespace argocd \
  --create-namespace -f infra/gitops/argocd-lab-values.yaml --wait --timeout 12m
sudo k3s kubectl apply -f infra/gitops/lab-application.yaml
sudo k3s kubectl -n argocd get application gestion-projets
```

Une fois l’application synchronisée, publier les modifications du chart
avec le script Git. Argo CD corrige les écarts par rapport à Git. La
suppression automatique des ressources est désactivée pour cette reprise
du déploiement Helm existant.

### Démonstration canary avec Argo Rollouts

Traefik distribue 25 % du trafic de démonstration à la version candidate
d’un proxy dédié. Ce proxy réutilise l’image Nginx signée et appelle la
route de lecture `/api/entreprise/all` du backend déployé. Un Prometheus
interne collecte les métriques Spring Boot et les compteurs et histogrammes
Traefik associés au service candidat.

L’analyse exige au moins 20 requêtes candidates sur 30 secondes. Une
analyse sans trafic suffisant met le rollout en pause. Avec suffisamment
de données, la promotion exige un taux HTTP 5xx inférieur ou égal à 2 %
et une latence p95 inférieure ou égale à 750 ms. Le test injecte des
réponses 503 seulement sur la route de démonstration, puis vérifie que
Traefik renvoie le trafic vers la version saine.

```sh
sudo helm upgrade --install canary-traefik traefik --repo https://traefik.github.io/charts \
  --version 43.2.0 --kubeconfig /etc/rancher/k3s/k3s.yaml --namespace rollout-system \
  --create-namespace -f infra/rollouts/traefik-values.yaml --wait
sudo helm upgrade --install argo-rollouts argo-rollouts --repo https://argoproj.github.io/argo-helm \
  --version 2.44.0 --kubeconfig /etc/rancher/k3s/k3s.yaml --namespace rollout-system \
  -f infra/rollouts/controller-values.yaml --wait
sudo k3s kubectl apply -f infra/rollouts/prometheus.yaml -f infra/rollouts/analysis.yaml -f infra/rollouts/api-proxy.yaml
sudo k3s kubectl -n rollout-system rollout status deployment/rollout-prometheus --timeout=5m
sh infra/rollouts/check-lab.sh
```

### Mesure de référence avec k6

Depuis la VM, le scénario k6 mesure la lecture des entreprises sur le
service Angular avec son proxy Nginx à 20 puis 50 requêtes par seconde.
Un passage direct sur le service Spring Boot à 20 requêtes par seconde
sert à estimer le coût du proxy à charge égale. Chaque passage mesuré dure
35 secondes. Le test vérifie que la réponse est du JSON HTTP 200, que la
latence p95 reste inférieure à 250 ms et que le taux d’échec reste inférieur
à 1 %. Toute itération abandonnée fait échouer le seuil correspondant.

```sh
mkdir -p backend/target
docker pull grafana/k6:2.4.0@sha256:d41bb79cd8de5a7ad619b53570e3712633e8bff0937010a5c6c57a4747e7a276
sh performance/run-k3s-baseline.sh "backend/target/performance-$(date -u +%Y%m%dT%H%M%SZ)"
```

Les rapports JSON contiennent le débit observé, les percentiles de latence
et les seuils. Les fichiers de ressources et d’environnement conservent
les mesures CPU et mémoire de la VM et des pods, les digests, et le nombre
d’entreprises renvoyées. La mesure s’effectue sur une seule VM et partage
les ressources de la machine avec le générateur de charge.

Pour mesurer avec un générateur séparé, le même scénario peut tourner sur
Windows après l’ouverture du tunnel local vers l’application K3s.

```powershell
$env:BASE_URL = 'http://127.0.0.1:18081'
$env:RATE = '20'
$env:DURATION = '35s'
k6 run performance/companies.js
```

### Reprise du backend et restauration MySQL

Le test de reprise cible le Deployment backend de la VM de démonstration.
Il vérifie l’état initial, supprime son unique pod et attend un nouveau pod
Ready. Les sondes HTTP consignent le statut et l’horodatage de chaque
requête à l’API des entreprises. Le rapport donne le délai jusqu’au nouveau
pod Ready et jusqu’à la première réponse HTTP 200 vérifiée après sa reprise.

```sh
mkdir -p backend/target
sh recovery/pod-drill.sh "backend/target/pod-recovery-$(date -u +%Y%m%dT%H%M%SZ)"
```

Le test MySQL sauvegarde le schéma de l’application avec `mysqldump` et
importe la sauvegarde dans un nouveau schéma de la même instance de
démonstration. Il compare les nombres de lignes et les sommes de contrôle
des tables. Un second aller-retour vérifie la restauration de trois lignes
synthétiques. Les fichiers SQL restent locaux et les schémas de test sont
conservés pour la vérification. Ce test mesure une restauration logique
sur la VM mono-nœud.

```sh
sh recovery/mysql-restore-drill.sh "backend/target/mysql-restore-$(date -u +%Y%m%dT%H%M%SZ)"
```

### Détection d’anomalies et suivi MLflow

Le rejeu compare une référence glissante fondée sur la médiane et le MAD
avec un modèle Isolation Forest. Les deux méthodes utilisent le taux
d’erreurs HTTP et le p95 des durées des cinq dernières sondes terminées.
Deux dépassements consécutifs ouvrent une alerte. Deux observations
consécutives sous le seuil la ferment.

L’entraînement et le calibrage utilisent deux séries normales synthétiques
indépendantes. Le rejeu évalue une troisième série normale, trois incidents
synthétiques et la trace HTTP du test de reprise sur la VM. Le début de
l’incident réel correspond au début de la première sonde en échec. Le
délai s’arrête à la fin de la sonde qui confirme l’alerte. Les quatre sondes
synthétiques fournies au démarrage de chaque rejeu amorcent la fenêtre
et sont exclues des résultats.

Depuis la racine du dépôt sous PowerShell, adapter le chemin de la trace
au dossier de sortie du test de reprise.

```powershell
python -m venv backend/target/mlflow-venv
$anomalyPython = 'backend/target/mlflow-venv/Scripts/python.exe'
& $anomalyPython -m pip install --no-compile -r mlops/requirements.txt
& $anomalyPython mlops/evaluate.py --probe-csv backend/target/recovery/http-probes.csv --output-dir backend/target/anomaly --tracking-db backend/target/anomaly/mlflow.db
```

`summary.json` compare les délais de détection et les faux épisodes
d’alerte sur la série normale. `replay.csv` conserve les scores et les
alertes par sonde. MLflow conserve les paramètres, les résultats des deux
exécutions et une version candidate du modèle avec ses paramètres de
score. Ce rejeu mesure le comportement sur un seul incident réel et sert
à comparer les méthodes hors ligne.

Pour afficher les exécutions et le registre local sur Windows, ouvrir
`http://127.0.0.1:5000` après avoir lancé l’interface depuis la même console.

```powershell
$anomalyDb = (Resolve-Path 'backend/target/anomaly/mlflow.db').Path.Replace('\', '/')
& $anomalyPython -m mlflow ui --backend-store-uri "sqlite:///$anomalyDb" --host 127.0.0.1 --port 5000
```

### Synthèse d’incident avec Ollama

Dans PowerShell sur Windows, lancer le serveur Ollama en mode local dans
une console dédiée. Si Ollama tourne déjà dans la barre des tâches,
quitter cette instance avant de lancer la commande.

```powershell
$env:OLLAMA_NO_CLOUD = '1'
ollama serve
```

Dans une deuxième console, utiliser le journal HTTP et le résumé du rejeu
correspondant.

```powershell
ollama pull qwen2.5:0.5b
python mlops/explain.py --probe-csv backend/target/recovery/http-probes.csv --replay-summary backend/target/anomaly/summary.json --output-dir backend/target/anomaly/incident --require-model
```

Ollama choisit le fait à mettre en avant et la première vérification du
[runbook](mlops/runbook.md). Le script extrait les chiffres des preuves,
vérifie que le rejeu correspond à la même trace et valide la sélection du
modèle avant d’écrire `incident.md` et `incident.json`. Le rapport indique
le moteur utilisé. Si Ollama est indisponible, le script produit le rapport
à partir des preuves et `--require-model` signale cet échec au terminal.
Ajouter `--release-digest` si le digest du backend a été relevé pendant
l’incident. Le rapport propose des vérifications en lecture seule.

Jenkins exécute les tests de validation et de repli. Ils peuvent aussi
être lancés depuis la racine du dépôt.

```powershell
python -m unittest discover -s mlops
```

### Rapports générés par les alertes Prometheus

Sur la VM Ubuntu, activer l’option `compose.alerts.yaml` en plus de la
configuration de surveillance. Alertmanager envoie les événements au
service `alert-explainer` sur le réseau Compose dédié. Chaque rapport
consigne l’état, l’empreinte et les horaires de l’alerte. À l’ouverture,
il inclut la mesure transmise par la règle Prometheus lorsqu’elle est
disponible. Les livraisons répétées conservent un rapport par état et
par occurrence. Ollama écoute sur la boucle locale du service et le
rapport de secours indique quand le modèle est indisponible.

```sh
alerts_compose() {
  docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.alerts.yaml "$@"
}

mkdir -p backend/target/live-alerts
export ALERT_REPORT_UID=$(id -u) ALERT_REPORT_GID=$(id -g)
alerts_compose up -d --wait --wait-timeout 180
alerts_compose exec ollama ollama pull qwen2.5:0.5b
```

Pour tester `BackendMetricsUnavailable` sur la pile Compose de démonstration,
arrêter `backend` pendant au moins 90 secondes. Ouvrir le rapport `firing`
dans `backend/target/live-alerts`, puis relancer le service et attendre le
rapport `resolved`.

```sh
alerts_compose stop backend
# Après vérification du rapport firing
alerts_compose start backend
```

Le pipeline utilise `compose.ci.yaml` avec Compose 2.24.4 ou plus récent.
Cette configuration place les données MySQL des tests en mémoire pour la
durée du build. Le déploiement de démonstration conserve son volume MySQL.

---

## 🛠️ Stack technique

| Couche | Technologie |
|---|---|
| Backend | Spring Boot 4.1.3, Spring Data JPA, Spring Web MVC |
| Base de données | MySQL 8.4 (Compose et tests) |
| ORM | Hibernate |
| Utilitaires | Lombok |
| Frontend | Angular 22 (Standalone Components) |
| HTTP Client | Angular HttpClient |
| Build backend | Apache Maven |
| Build frontend | npm / Angular CLI |
| CI/CD | Jenkins |
| Conteneurisation | Docker Compose |

---

## 👤 Auteur

**ESPRIT — UP ASI**
