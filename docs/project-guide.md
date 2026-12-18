# Project guide

This is the technical hand-in for **Gestion des Projets**. The existing application manages companies, teams, projects, and project details. Its **DevOps Control Center** at `/devops` brings together build, security, deployment, monitoring, and validation evidence.

- [Start the application and open the dashboards](#start-the-application)
- [Architecture and release flow](#architecture)
- [Reproduce the tests](test-scenarios.md)
- [Presentation and screenshots](../control-center/demo.md)
- [Current verification status](#verification-status)

## Start the application

The classroom environment uses an **Ubuntu VM under VirtualBox, managed by Vagrant**. The repository does not contain the classroom Vagrantfile. The commands below assume that VM already exists and has Docker Engine and Compose. The Compose-only demo uses no Jenkins, K3s, or external account to display the archived Validation Lab.

### Windows PowerShell or CMD

In the folder containing your classroom `Vagrantfile`, start the VM and open an Ubuntu shell.

```powershell
vagrant up
vagrant ssh
```

### Ubuntu inside the VM

Go to the checkout of your fork and select the project branch. If the VM needs a fresh checkout, run `git clone -b devops-platform https://github.com/raghed1/4actuariat_Raghed-Selmi.git` first. Run the Git commands in a clean checkout so local lab changes are preserved.

```sh
git switch devops-platform
git pull --ff-only origin devops-platform
docker compose version
```

On first setup only, create the ignored `.env` file from `.env.example`. Set `APP_PORT=8081` because Jenkins uses VM port 8080. Set distinct values for `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD`, and `GRAFANA_ADMIN_PASSWORD`. Keep the default `APP_BIND_ADDRESS=127.0.0.1` for tunnel access.

```sh
test -f .env || cp .env.example .env
chmod 600 .env
nano .env
```

Start the presentation stack. The first build may spend several minutes downloading dependencies. On a small VM, building one service at a time reduces resource contention.

```sh
export COMPOSE_PARALLEL_LIMIT=1
docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.control-center.yaml up -d --build --wait --wait-timeout 300
docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.control-center.yaml ps
curl -f http://127.0.0.1:8081/api/entreprise/all
curl -f http://127.0.0.1:8081/api/control-center/evidence
```

The app should return a JSON list for companies and a catalog object with `checks` for `/evidence`. Prometheus, Alertmanager, and Grafana use the Compose network. Jenkins, SonarQube, Kubernetes, and Argo CD use the configured read-only integrations. The [integration configuration](../control-center/README.md) lists their variables and permissions. An unconfigured adapter appears as **Non configuré** while the historical evidence remains browsable.

### Open the pages from Windows

In another Windows terminal in the Vagrantfile folder, leave this tunnel running while using the browser. The table uses the ports in the standard Compose launch above. The isolated validation run used VM port 18088 for the app.

```powershell
vagrant ssh -- -N -L 8081:127.0.0.1:8081 -L 18080:127.0.0.1:8080 -L 13000:127.0.0.1:3000 -L 19090:127.0.0.1:9090 -L 19093:127.0.0.1:9093
```

| Page | Address from Windows | What to look for |
| --- | --- | --- |
| Existing application | [Companies](http://127.0.0.1:8081/entreprises) | CRUD and navigation to teams and projects |
| Control Center | [Dashboard](http://127.0.0.1:8081/devops) | Platform health, evidence counts, tools, recent results |
| Validation Lab | [Validation Lab](http://127.0.0.1:8081/devops/validation) | Search, status filters, and proof details |
| Jenkins | [Jenkins](http://127.0.0.1:18080/) | Build stages, reports, logs, and archived artifacts when Jenkins is running |
| Grafana | [Backend observability](http://127.0.0.1:13000/d/project-backend) | Use `admin` and the password set in `.env` |
| Prometheus | [Targets](http://127.0.0.1:19090/targets) | Check the `backend` scrape target |
| Alertmanager | [Alerts](http://127.0.0.1:19093/) | Current alert groups and states |

If a port refuses connections, first check it from inside Ubuntu with `curl`, then check the tunnel. `docker compose logs --tail=100 backend frontend` from the checkout identifies startup and API-routing errors. If Grafana shows no HTTP samples, use the application to generate requests and wait for a scrape. The [test guide](test-scenarios.md#monitoring-and-alert-delivery) gives direct checks.

## Architecture

### Runtime and observability

```mermaid
flowchart LR
    browser[Windows browser] --> tunnel[Vagrant SSH tunnel]
    subgraph vm[Ubuntu classroom VM]
        tunnel --> nginx[Nginx serves Angular]
        nginx -->|/api| spring[Spring Boot REST and Control Center API]
        spring --> mysql[(MySQL persistent volume)]
        prom[Prometheus] -->|scrape internal port 8082| spring
        grafana[Grafana] --> prom
        prom --> am[Alertmanager]
        am --> receiver[Incident report receiver]
        receiver --> ollama[Local Ollama]
        receiver --> reports[JSON and Markdown reports]
        spring -->|Read-only integration APIs| tools[Jenkins, SonarQube, K3s and Argo CD]
        spring -->|Metrics and alerts| prom
        spring --> am
        spring --> evidence[Historical evidence catalog]
    end
```

| Component | Role and implementation |
| --- | --- |
| Angular 22 and Nginx | Angular provides the application and dashboard. Nginx serves the SPA, forwards same-origin `/api/` calls, and compresses sufficiently large JSON responses. |
| Spring Boot 4 and Java 17 | Spring MVC implements the REST API. Spring Data JPA and Hibernate persist entities in MySQL. Actuator and Micrometer expose backend health and Prometheus metrics on the internal management port. |
| MySQL 8.4 | Compose keeps data in a named volume. K3s uses a StatefulSet and a persistent volume in a data namespace. The staging and demo databases use separate namespaces and secrets. |
| Control Center API | Spring performs bounded, read-only requests to configured tools. The browser receives projected data and evidence records. The backend environment holds integration credentials. The Kubernetes reader uses scoped RBAC and TLS verification. |
| Evidence catalog | The packaged `evidence.json` is generated from collected artifacts. It records provenance, expected and observed results, hashes, and selected excerpts. A historical result retains its original outcome even if the current tool is offline. |
| Alerts and AIOps | Prometheus evaluates rules. Alertmanager delivers firing and resolved events to the receiver, which deduplicates repeat delivery and persists evidence. Ollama chooses from validated evidence and predefined runbook actions. The fallback still saves a report when the model is unavailable. |

### Build, security, and deployment

```mermaid
flowchart LR
    git[Git checkout] --> job[Jenkins pipeline]
    job --> tests[Maven, Angular and Playwright]
    tests --> scan[Build images, generate SBOMs, scan with Trivy]
    scan --> sonar[SonarQube quality gate]
    sonar --> bundle[Verified bundle and reports]
    bundle --> local[Classroom registry and Cosign verification]
    bundle -. Configured main release .-> hub[Docker Hub]
    local --> revision[GitOps values pinned by digest]
    revision --> argo[Argo CD renders Helm]
    argo --> policy[Admission checks digest and signature]
    policy --> k3s[K3s staging or demo]
    k3s --> rollout[Argo Rollouts and Prometheus analysis]
```

- **Jenkins** builds the Java and Angular projects, publishes test reports, exercises the app in Compose, and archives image and security artifacts. SonarQube gates release publication after those checks. The `ci/` scripts verify archive checksums and image identity before loading images.
- **Trivy and Syft** inspect image packages and produce scan reports and CycloneDX inventories. **Cosign** signs immutable digests. Kubernetes admission checks the image reference and Kyverno verifies classroom signatures. Docker Hub publication is an opt-in `main` pipeline stage and requires Jenkins credentials.
- **K3s, Helm, and Argo CD** run the Kubernetes demo. Argo CD reconciles staging from Git. The demo environment has its own Application and namespaces. The promotion script validates the approved staging revision and advances the demo branch without rewriting staging.
- **Argo Rollouts and Traefik** evaluate candidate traffic. Prometheus checks request volume, 5xx ratio, and p95 latency. A successful analysis, insufficient traffic, and a failed candidate are separate cases in the Validation Lab.
- **Recovery tests** verify pod replacement and a first recovered HTTP response. The MySQL drill restores into a separate schema and compares counts and checksums. The single-node environment can demonstrate workload recovery and database restore. Node failover requires another node.
- **MLflow** records an offline comparison of a rolling median/MAD baseline and Isolation Forest. The VM incident was held out, and the healthy training and calibration traces were synthetic. The registered model remains a candidate. It does not control deployment or infrastructure actions.

### Repository map

| Path | Purpose |
| --- | --- |
| `backend/` and `frontend/` | Spring Boot service, Angular UI, runtime images, and tests |
| `Jenkinsfile`, `ci/` | CI pipeline, artifact verification, scan, signing, and publication scripts |
| `infra/ansible/`, `infra/helm/`, `infra/gitops/` | K3s provisioning, workload manifests, and environment synchronization |
| `infra/kyverno/`, `infra/rollouts/`, `infra/control-center/` | Admission policies, canary analysis, and read-only Kubernetes access |
| `monitoring/`, `mlops/` | Prometheus rules, Grafana dashboard, alert delivery, model evaluation, and incident explanations |
| `performance/`, `recovery/` | Controlled load, pod recovery, and MySQL restore scripts |
| `control-center/` | Evidence import, adapter setup, and the presentation checklist |

## Verification status

- The nine Control Center pages and the separate company CRUD flow were exercised on the Ubuntu VM. Jenkins, Prometheus, Grafana, and Alertmanager returned live data during that run. Tool availability can change between sessions.
- The historical Jenkins run, SonarQube gate, Trivy/SBOM artifacts, signing/admission cases, canary behavior, recovery tests, and AIOps runs are available through the Validation Lab. Click a result to inspect its date where known, expected outcome, observed outcome, and proof excerpt.
- The paired 800-record k6 test recorded about **226,670 to 7,508 bytes per request** and **76.5 to 64.3 ms median p95**, with zero HTTP errors and dropped iterations. It measures a specific Compose route and workload.
- The **final clean Jenkins run and SonarQube quality gate** still need confirmation. The previous SonarQube database failed to start, and the replacement was still initializing during the last check. The demo Argo CD application was created and sync requested, but its healthy synchronization and the live K3s adapter still need confirmation after API timeouts.
- Docker Hub publication awaits credentials. The Operations page is read-only, and the anomaly model is a candidate pending more real telemetry.

See the [microservices and migration guide](microservices.md) before upgrading a Compose deployment with existing project data.
