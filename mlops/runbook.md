# Backend API recovery runbook

Run these checks in the Ubuntu K3s lab. Compare the results with the incident report timestamps.

## Backend readiness

Check pod readiness, restart counts, events and the backend logs. A pod replacement can interrupt requests when the deployment has a single replica.

```sh
sudo k3s kubectl -n gestion-projets-release get pods -l app.kubernetes.io/component=backend -o wide
sudo k3s kubectl -n gestion-projets-release get events --sort-by=.lastTimestamp
sudo k3s kubectl -n gestion-projets-release logs deployment/gestion-projets-backend --since=10m --tail=100
```

## API route

From the K3s VM, probe the same frontend service and companies endpoint as the recovery drill.

```sh
frontend=$(sudo k3s kubectl -n gestion-projets-release get svc gestion-projets-frontend -o jsonpath='{.spec.clusterIP}')
curl -sS --max-time 5 -o /dev/null -w 'HTTP %{http_code} in %{time_total}s\n' "http://$frontend/api/entreprise/all"
```

## Release history

Compare Kubernetes deployment revisions and the current backend image digest with the recorded release. The current digest describes the deployment at the time of the check. Record it during the incident if it will be used as evidence later.

```sh
sudo k3s kubectl -n gestion-projets-release rollout history deployment/gestion-projets-backend
sudo k3s kubectl -n gestion-projets-release get deployment gestion-projets-backend -o jsonpath='{.spec.template.spec.containers[*].image}{"\n"}'
```
