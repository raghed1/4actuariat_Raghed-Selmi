# Test scenarios and evidence

Start with the [project guide](project-guide.md#start-the-application). Run commands in the Ubuntu checkout unless the section says PowerShell. The examples assume `APP_PORT=8081` for Compose and a separate port 18081 for the K3s application. Use the port of the environment you actually started.

Do the read-only checks first. Run alert, canary, drift, and deletion exercises only against the classroom demo. Keep every result tied to the run or revision that produced it. Save evidence outside `backend/target` before running Maven `clean` or rebuilding a disposable workspace.

## 1. Application and Control Center

1. Open [Companies](http://127.0.0.1:8081/entreprises). Create a uniquely named test company in Tunis, reload, and confirm it is still present.
2. Edit its city, reload, and confirm the new value. Cancel a deletion and confirm the row remains. Then confirm the deletion of that test record and reload.
3. Open [Validation Lab](http://127.0.0.1:8081/devops/validation) and search for `Restauration MySQL`. Open the result, expand an evidence entry, and verify the SHA-256 fingerprint and evidence excerpt.
4. Use the overview’s failure card to find historical k6 failures. Inspect a build in **CI/CD**, then open **Canary & k6** to see the measured compression comparison.

Expected evidence includes persistence across reload, a successful edit and deletion, working navigation, and historical records whose status and evidence agree. The Operations page is read-only.

Run the automated suites from the repository root.

```sh
(cd backend && sh ./mvnw -B -ntp verify)
npm --prefix frontend ci
npm --prefix frontend test -- --watch=false --reporters=junit --output-file=unit-test-results/junit.xml
npm --prefix frontend run build
(cd frontend && npx playwright install chromium --only-shell)
E2E_BASE_URL=http://127.0.0.1:8081 npm --prefix frontend run test:e2e
python3 -m unittest discover -s mlops -v
```

The full backend suite uses a disposable MySQL Testcontainers instance and requires Docker. For the read-only adapter tests alone, run `sh ./mvnw -B -ntp -Dtest=ControlCenterControllerTest test` inside `backend/`. The browser suite requires the live app and deletes its own test data. Save the backend Surefire XML, JaCoCo report, Angular JUnit report, and Playwright output. On failure, keep the Playwright trace from `frontend/test-results`.

## 2. Jenkins and SonarQube

Open the Jenkins job configured for the final checkout. Verify the target Git revision and agent label before using **Build Now**. Keep `PUBLISH_DOCKER_HUB` disabled for this validation run. Inspect the Maven, Angular, incident explanation, Compose/Playwright and scan, and SonarQube stages. Use the separate classroom job if it already exists.

| Check | Expected evidence |
| --- | --- |
| Tests | JUnit reports after the Maven, Angular, and Playwright runs. Keep existing failed or skipped results visible. |
| SonarQube | The analysis reaches the configured server and the Quality Gate returns a status for the same build. Record the coverage shown for that analysis. |
| Image handoff | Archived `release-images/SHA256SUMS`, image IDs, scan output, and SBOMs. |
| Failed build | Capture the failed or skipped stage and its cause. A completed older build remains historical. |

In the Control Center, compare the final build with archival build `#9`. The archived `PASSED` quality gate and its 5 of 70 covered lines describe that build. They do not establish final coverage.

## 3. DevSecOps and admission

Start with reports for a completed Jenkins build. Use a fresh evidence directory for signing and keep the classroom signing material on the VM. The registry must already be running at `127.0.0.1:5000`.

```sh
sh ci/load-release-images.sh /path/to/release-images
sh ci/sign-lab-release.sh /path/to/release-images 9 /path/to/new-signature-proof
```

Replace `9` with the selected completed build number and use the matching tag in the next command. Review `*.trivy.json` for severity and fix availability, `*.cdx.json` for the CycloneDX inventory, and `*.cosign.json` for verified manifest digests. The pipeline policy rejects a fixable `HIGH` or `CRITICAL` vulnerability.

Once the existing admission policy is ready, use the controlled server-side dry-run helper with a known unsigned lab digest already present in the classroom registry. Set `UNSIGNED_BACKEND_DIGEST_REF` to that recorded candidate first.

```sh
sh infra/kyverno/check-release-admission.sh /path/to/new-signature-proof "$UNSIGNED_BACKEND_DIGEST_REF" jenkins-9
```

Expected results are acceptance of the signed backend and frontend and rejection of a mutable tag, a repository outside policy, an unsigned image, and an unsigned init container. Keep the admissions log and verified digest output. Test publication to Docker Hub only once the opt-in main job and its credentials are configured. The [release setup](../control-center/demo.md#publication-et-promotion) lists the Jenkins credential IDs.

## 4. Kubernetes, Argo CD, and canary

```sh
sudo k3s kubectl get nodes
sudo k3s kubectl -n gestion-projets-release get deployments,pods,services
sudo k3s kubectl -n gestion-projets-data get statefulsets,pvc
sudo k3s kubectl -n argocd get applications
helm lint infra/helm/gestion-projets -f infra/helm/lab-values.yaml
```

Verify node `Ready`, application Deployments available, and the MySQL PVC bound. Verify `Synced` and `Healthy` independently for staging and demo. A created Application or submitted sync request is not evidence of success by itself. Use [the README](../README.md#synchronisation-gitops-sur-la-vm) to provision the lab or [the promotion instructions](../control-center/demo.md#publication-et-promotion) to prepare a demo revision.

For **self-healing**, use the historical ConfigMap proof in the Validation Lab or repeat the lab exercise after verifying staging is healthy and self-heal is enabled. Back up the Nginx ConfigMap outside the repo, add a harmless comment to `nginx.conf` in that live ConfigMap, and verify Argo CD restores the Git version. Record the before, drifted, and reconciled values and the Argo revision. Confirm the app still returns HTTP 200. If self-heal does not restore it, revert via GitOps before any other exercise.

For **canary**, use the prepared Traefik and Rollouts lab with a healthy backend. The scenario uses the dedicated demo gateway.

```sh
sh infra/rollouts/check-lab.sh
```

Capture the pause with too little candidate traffic, the success with sufficient traffic and passing latency and error checks, and the abort with rerouting to the healthy revision after the controlled 503 condition. The laboratory settings require 20 candidate requests, a 5xx ratio at most 2%, and p95 at most 750 ms. Use the historical reports instead of rerunning if the cluster is unstable.

## 5. Monitoring and alert delivery

With the standard stack running, open the [Prometheus targets](http://127.0.0.1:19090/targets), [Grafana](http://127.0.0.1:13000/d/project-backend), and the Control Center’s Monitoring page. Generate backend requests by opening the companies list or running the Playwright test. Verify availability, rate, p95/p99, failures, and runtime resource signals. The Prometheus queries aggregate the `backend` scrape job. Cases with insufficient traffic can leave a chart empty until enough observations are collected.

Validate the rules with `promtool` from inside the Compose Prometheus container.

```sh
docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.control-center.yaml \
  exec -T -w /etc/prometheus prometheus promtool test rules rules.test.yml
```

To verify **actual delivery** rather than just a firing rule, add `compose.alerts.yaml` to the same Compose command. The Ollama model uses local disk and memory. Use the saved firing and resolved reports if the VM lacks resources.

```sh
mkdir -p backend/target/live-alerts
export ALERT_REPORT_UID=$(id -u) ALERT_REPORT_GID=$(id -g)
alerts_compose() {
  docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.control-center.yaml -f compose.alerts.yaml "$@"
}
alerts_compose up -d --wait --wait-timeout 180
alerts_compose exec -T ollama ollama pull qwen2.5:0.5b
```

In the isolated demo stack, stop `backend` with `alerts_compose stop backend`. Wait at least 90 seconds and check Alertmanager for `BackendMetricsUnavailable`. Look in `backend/target/live-alerts` for a `firing` report. Then start the backend again with `alerts_compose start backend` and wait for the matching `resolved` report. Confirm the fingerprint ties the pair together. To exercise fallback, stop only Ollama before the resolution step and restart Ollama afterward. The report should say `alert-fallback` when Ollama was unavailable.

## 6. Performance and compression

On K3s, after pulling the pinned k6 image named in [`performance/run-k3s-baseline.sh`](../performance/run-k3s-baseline.sh), start the baseline in a new results directory.

```sh
sh performance/run-k3s-baseline.sh "backend/target/performance-$(date -u +%Y%m%dT%H%M%SZ)"
```

The script verifies a real JSON response, records backend/frontend images and starting data count, and runs gateway and direct-backend cases. The expected thresholds are valid JSON on at least 99% of checks, HTTP errors below 1%, p95 under 250 ms, and zero dropped iterations. A threshold failure produces evidence worth keeping.

### Paired gzip experiment

Run this against a disposable Compose database with the candidate frontend already built. Start a second gateway from the same frontend image, mounting a copy of `default.conf` with the gzip directives removed. Both gateways use the same backend and database. The benchmark fixture persists for the duration of the two runs, so do not run this against a shared database.

```sh
demo_compose() {
  docker compose -f compose.yaml -f compose.monitoring.yaml -f compose.control-center.yaml "$@"
}
mkdir -p backend/target
sed '/^[[:space:]]*gzip[ _]/d' frontend/default.conf > backend/target/gzip-baseline.conf
demo_compose run -d --no-deps --name devops-gzip-baseline \
  -p 127.0.0.1:18089:80 \
  -v "$PWD/backend/target/gzip-baseline.conf:/etc/nginx/conf.d/default.conf:ro" frontend

db() {
  demo_compose exec -T mysql sh -c 'export MYSQL_PWD="$MYSQL_PASSWORD"; exec mysql -u "$MYSQL_USER" "$MYSQL_DATABASE"'
}
fixture="devops-gzip-$(date -u +%Y%m%d%H%M%S)-$$-"
printf '%s\n' "$fixture" > backend/target/gzip-fixture-prefix.txt
db <<SQL
INSERT INTO entreprises (nom, adresse)
WITH RECURSIVE seq AS (SELECT 1 AS n UNION ALL SELECT n+1 FROM seq WHERE n<800)
SELECT CONCAT('${fixture}', LPAD(n,4,'0')),
       CONCAT(n, ' rue de la démonstration, ', REPEAT('adresse synthétique ',8), 'Tunis')
FROM seq;
SQL
```

In a Windows terminal at the Vagrantfile, forward `18089` to the reference gateway. Keep the normal `8081` tunnel to the candidate open. Run the same k6 test against both from the Windows checkout.

```powershell
vagrant ssh -- -N -L 18089:127.0.0.1:18089
```

```powershell
python performance/compare-gateways.py --baseline http://127.0.0.1:18089 --candidate http://127.0.0.1:8081 --output backend/target/performance/comparison-demo --trials 2 --rate 20 --duration 20s --change 'Nginx gzip compression for JSON responses'
```

The validated result was **226,670 → 7,508 bytes per request** on that fixture, with zero errors and drops. Compare the compression headers, bytes per request, p95, and dropped iterations. Save `comparison.json` and each trial. After the test, clean up from the same Ubuntu session. If the shell has changed, recreate the `demo_compose` and `db` functions above before running cleanup.

```sh
fixture=$(cat backend/target/gzip-fixture-prefix.txt)
printf '%s\n' "$fixture" | grep -Eq '^devops-gzip-[0-9]{14}-[0-9]+-$' || exit 1
db <<SQL
DELETE FROM entreprises WHERE LEFT(nom, LENGTH('${fixture}')) = '${fixture}';
SELECT ROW_COUNT() AS removed_fixture_rows;
SQL
docker stop devops-gzip-baseline
docker rm devops-gzip-baseline
```

## 7. Pod and database recovery

Run these on the disposable K3s demo. The pod drill deletes the live backend pod and briefly interrupts a one-replica deployment. Start with a healthy node and an HTTP 200 response. The MySQL drill restores data into separate schemas for comparison.

```sh
mkdir -p backend/target
sh recovery/pod-drill.sh "backend/target/pod-recovery-$(date -u +%Y%m%dT%H%M%SZ)"
sh recovery/mysql-restore-drill.sh "backend/target/mysql-restore-$(date -u +%Y%m%dT%H%M%SZ)"
```

For the pod, compare the old and new UID, time to Ready, and time to HTTP 200. Keep `http-probes.csv`. For MySQL, record backup and import durations, verify table row counts and checksums, and show the separate non-empty restored fixture. Keep raw SQL backups in the protected lab directory and share only the validation summaries.

## 8. MLflow and AIOps

From Windows PowerShell at the repository root, point `--probe-csv` at the actual output of the recovery drill. Use a separate output directory for each experiment so previous results remain available.

```powershell
python -m venv backend/target/mlflow-venv
$anomalyPython = 'backend/target/mlflow-venv/Scripts/python.exe'
& $anomalyPython -m pip install --no-compile -r mlops/requirements.txt
& $anomalyPython mlops/evaluate.py --probe-csv backend/target/recovery/http-probes.csv --output-dir backend/target/anomaly --tracking-db backend/target/anomaly/mlflow.db
$anomalyDb = (Resolve-Path 'backend/target/anomaly/mlflow.db').Path.Replace('\', '/')
& $anomalyPython -m mlflow ui --backend-store-uri "sqlite:///$anomalyDb" --host 127.0.0.1 --port 5000
```

Open [MLflow](http://127.0.0.1:5000/) and compare both runs. Record detection delay, false alert episodes, the fraction of held-out healthy probes in alert state, and the registered candidate version. The real Kubernetes outage is replay evidence. It is distinct from synthetic calibration and from live Alertmanager rules.

After starting local Ollama with `OLLAMA_NO_CLOUD=1`, run the replay explanation in another console. The Windows [Ollama setup](../README.md#synthèse-dincident-avec-ollama) includes the server command.

```powershell
ollama pull qwen2.5:0.5b
python mlops/explain.py --probe-csv backend/target/recovery/http-probes.csv --replay-summary backend/target/anomaly/summary.json --output-dir backend/target/anomaly/incident --require-model
```

The report should identify the observed failed probes, measured recovery, and a linked read-only check from the project runbook. Keep the Markdown and JSON documents.

## 9. Curate evidence for the hand-in

Follow the [catalog refresh instructions](../control-center/README.md#actualiser-les-preuves-historiques) to import the results from the VM and local artifacts. Open each scenario in the Validation Lab and verify the status against the source. Ask the professor to start with the [presentation sequence](../control-center/demo.md) so historical evidence remains explorable even if a live service is unavailable.
