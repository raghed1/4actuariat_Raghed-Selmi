"""Project verified lab artifacts into the Control Center's shareable catalog."""

import argparse
import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree


def utc(milliseconds):
    return datetime.fromtimestamp(milliseconds / 1000, timezone.utc).isoformat()


def file_proof(path, excerpt):
    return {"name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "excerpt": excerpt}


def add(catalog, identifier, category, title, expected, actual=None, status="unverified", *,
        date=None, duration=None, related=None, proof=None, objective=None):
    catalog["checks"].append({"id": identifier, "category": category, "title": title,
                              "objective": objective or expected, "expected": expected, "actual": actual,
                              "status": status, "source": "historical" if proof else "unverified",
                              "date": date, "durationMs": duration, "related": related, "proof": proof or []})


def playwright(catalog, root):
    report = root / "k3s-app/k3s-playwright.xml"
    details = {}
    if report.is_file():
        xml = ElementTree.parse(report).getroot()
        count = int(xml.get("tests", 0))
        failures = int(xml.get("failures", 0)) + int(xml.get("errors", 0))
        skipped = int(xml.get("skipped", 0))
        if count > skipped:
            actual = f"{count} test(s), {failures} échec(s), {skipped} ignoré(s)."
            details = dict(actual=actual, status="passed" if failures == 0 else "failed",
                           date=xml.find("testsuite").get("timestamp"), duration=round(float(xml.get("time")) * 1000),
                           related="K3s · gestion-projets", proof=[file_proof(report, actual)])
    add(catalog, "playwright-k3s", "End-to-end", "Playwright sur Kubernetes",
        "Créer une entreprise et la retrouver après rechargement.", **details)


def recovery(catalog, root):
    pod = root / "recovery/pod-proof.txt"
    details = {}
    if pod.is_file():
        raw = pod.read_text(encoding="utf-8")
        start = re.search(r"Deletion requested at epoch milliseconds: (\d+)", raw)
        ready = re.search(r"Replacement ready in (\d+) ms", raw)
        api = re.search(r"Companies API after replacement: HTTP 200 in (\d+) ms", raw)
        failed = re.search(r"Non-200 probes before recovery: (\d+)", raw)
        if all((start, ready, api, failed)):
            actual = f"Pod prêt en {int(ready[1]) / 1000:.3f} s. HTTP 200 en {int(api[1]) / 1000:.3f} s. {failed[1]} sondes en échec."
            details = dict(actual=actual, status="passed", date=utc(int(start[1])), duration=int(api[1]),
                           related="K3s · gestion-projets-backend", proof=[file_proof(pod, actual)])
    add(catalog, "pod-recovery", "Reprise des pods", "Remplacement d’un pod backend",
        "Observer un nouveau pod Ready puis une réponse HTTP 200.", **details)

    mysql = root / "recovery/mysql-proof.txt"
    details = {}
    if mysql.is_file():
        raw = mysql.read_text(encoding="utf-8")
        restore = re.search(r"application restored to restore_app_(\d{8}_\d{6})_\w+ in (\d+) ms", raw)
        fixture = re.search(r"rows restore_probe\s+(\d+)", raw)
        if restore and fixture and "Verified application row counts and table checksums" in raw:
            actual = f"Restauration logique en {int(restore[2]) / 1000:.2f} s. Cinq tables de l’application vérifiées. {fixture[1]} lignes synthétiques restaurées dans un test distinct."
            details = dict(actual=actual, status="passed", date=datetime.strptime(restore[1], "%Y%m%d_%H%M%S").replace(tzinfo=timezone.utc).isoformat(),
                           duration=int(restore[2]), related="MySQL · VM de démonstration", proof=[file_proof(mysql, actual)])
    add(catalog, "mysql-restore", "Restauration de base", "Restauration MySQL et contrôle des données",
        "Comparer les nombres de lignes et les sommes de contrôle après restauration.", **details)


def delivery(catalog, root):
    proof_dir = root / "k3s-app"
    cases = (
        ("helm-deploy", "Déploiement Kubernetes", "Déploiement Helm avec images signées", "Vérifier le déploiement Helm et la disponibilité des charges.",
         "k3s-release-proof.txt", ("Status: deployed", '"status":"UP"'), "Helm revision 3, Actuator UP, application et MySQL disponibles au moment du contrôle."),
        ("gitops-heal", "Argo CD", "Correction automatique du ConfigMap", "Argo CD restaure la configuration déclarée dans Git.",
         "gitops-proof.txt", ("Synced Healthy", "restored the original Nginx ConfigMap"), "Synced / Healthy. Le ConfigMap Nginx d’origine a été restauré."),
        ("canary-hold", "Canary", "Trafic insuffisant", "Suspendre la promotion en l’absence d’échantillons.",
         "canary-proof.txt", ("request-volume Inconclusive [0]",), "Analyse inconclusive avec zéro requête."),
        ("canary-promote", "Canary", "Analyse d’une révision saine", "Vérifier les mesures d’erreurs et de latence avant promotion.",
         "canary-proof.txt", ("p95-latency Successful", "http-5xx-ratio Successful [0]", "'healthy:200'"),
         "Mesures d’analyse réussies, ratio d’erreurs 0. La révision saine a répondu HTTP 200."),
        ("canary-abort", "Canary", "Abandon d’une révision en erreur", "Revenir à la révision saine lorsque le taux d’erreurs dépasse le seuil.",
         "canary-proof.txt", ("http-5xx-ratio Failed [1]", "returned traffic to the healthy revision"),
         "Analyse HTTP 5xx en échec avec un ratio de 1. Traefik a restauré le routage vers la révision saine."),
    )
    for identifier, category, title, expected, filename, markers, actual in cases:
        path = proof_dir / filename
        raw = path.read_text(encoding="utf-8") if path.is_file() else ""
        details = {}
        if all(marker in raw for marker in markers):
            revision = re.search(r"Git staging revision ([0-9a-f]{40})", raw)
            excerpts = "\n".join(line for line in raw.splitlines() if any(marker in line for marker in markers))
            details = dict(actual=actual, status="passed", related=(revision[1] if revision else "K3s · démonstration"),
                           proof=[file_proof(path, excerpts)])
        add(catalog, identifier, category, title, expected, **details)


def signatures(catalog, root):
    directory = root / "release-signatures/build-9"
    proofs = []
    for service in ("backend", "frontend"):
        path = directory / f"{service}.cosign.json"
        if not path.is_file():
            continue
        for envelope in json.loads(path.read_text(encoding="utf-8")):
            digest = envelope["critical"]["image"]["docker-manifest-digest"]
            if re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                proofs.append(file_proof(path, f"{service} · {digest}"))
                break
    add(catalog, "cosign", "SBOM et signatures", "Vérification Cosign des images",
        "Vérifier les signatures du backend et du frontend par digest.",
        actual="Deux preuves de vérification Cosign archivées." if len(proofs) == 2 else None,
        status="passed" if len(proofs) == 2 else "unverified", related="Jenkins #9" if proofs else None, proof=proofs)

    path = directory / "kyverno-admission-results.txt"
    raw = path.read_text(encoding="utf-8") if path.is_file() else ""
    for identifier, title, expected, markers in (
            ("admit-signed", "Admission des images signées", "Accepter les digests signés lors du dry-run serveur.",
             ("pod/signed-backend created", "pod/signed-frontend created")),
            ("reject-images", "Refus des images hors politique", "Bloquer les tags, les dépôts hors politique et les digests sans signature.",
             ('"tagged" is invalid', '"other-repository" is invalid', "no signatures found"))):
        if all(marker in raw for marker in markers):
            actual = "\n".join(line for line in raw.splitlines() if any(marker in line for marker in markers))
            add(catalog, identifier, "Politiques Kyverno", title, expected, "Résultat d’admission conforme aux attentes.",
                "passed", related="K3s · Jenkins #9", proof=[file_proof(path, actual)])
        else:
            add(catalog, identifier, "Politiques Kyverno", title, expected)


def performance(catalog, root):
    path = root / "performance/baseline.csv"
    if path.is_file():
        with path.open(encoding="utf-8-sig", newline="") as source:
            for index, row in enumerate(csv.DictReader(source), 1):
                item = {"id": f"k6-{index}", "runner": row["Runner"], "route": row["Route"],
                        "target": float(row["TargetRps"]), "rate": float(row["ObservedRps"]), "p95": float(row["P95Ms"]),
                        "errors": float(row["HttpErrorPercent"]), "dropped": int(row["Dropped"]),
                        "status": "passed" if row["ThresholdsPassed"] == "True" else "failed"}
                catalog["benchmarks"].append(item)
                actual = f"{item['rate']} req/s, p95 {item['p95']} ms, erreurs {item['errors']} %, itérations perdues {item['dropped']}."
                add(catalog, item["id"], "Performance", f"k6 · {item['runner']} · {item['route']} · {item['target']:g} req/s",
                    "Respecter les seuils de latence, d’erreurs, de contrôles et d’itérations perdues.", actual,
                    item["status"], related="K3s · référence de performance", proof=[file_proof(path, actual)])
    comparison = root / "performance/comparison/comparison.json"
    expected = "Rejouer le même scénario après modification et comparer les médianes par configuration."
    if comparison.is_file():
        data = json.loads(comparison.read_text(encoding="utf-8"))
        before, after = (data["summary"][name] for name in ("baseline", "candidate"))
        saved = 100 * (1 - after['bytesPerRequest'] / before['bytesPerRequest'])
        catalog["performanceComparison"] = {
            "bytesBefore": before["bytesPerRequest"], "bytesAfter": after["bytesPerRequest"],
            "p95Before": before["p95Ms"], "p95After": after["p95Ms"], "targetRate": data["rate"],
            "trialsPerVariant": sum(item["variant"] == "candidate" for item in data["measurements"]),
        }
        actual = (f"Octets reçus par requête (médiane) : {before['bytesPerRequest']:.0f} → {after['bytesPerRequest']:.0f} ({saved:.1f} % en moins). "
                  f"p95 médian : {before['p95Ms']:.2f} → {after['p95Ms']:.2f} ms. "
                  f"Débit médian : {before['requestRate']:.2f} → {after['requestRate']:.2f} req/s. "
                  f"Itérations perdues (médiane) : {before['dropped']:g} → {after['dropped']:g}.")
        successful = saved > 0 and all(item["thresholdsPassed"] for item in data["measurements"] if item["variant"] == "candidate")
        proof = [file_proof(comparison, actual)]
        headers = root / "final-validation/compression-deployment.log"
        if headers.is_file():
            observed = [line for line in headers.read_text(encoding="utf-8-sig").splitlines()
                        if re.match(r"^(content-encoding|content-type|vary):", line, re.I)]
            if observed:
                proof.append(file_proof(headers, "\n".join(observed)))
        add(catalog, "k6-optimization", "Performance", "Optimisation avant / après", expected,
            actual, "passed" if successful else "failed", date=data["measurements"][0]["startedAt"],
            related="Compose · passerelle Nginx, backend et base partagés", proof=proof)
    else:
        add(catalog, "k6-optimization", "Performance", "Optimisation avant / après", expected)


def aiops(catalog, root):
    path = root / "anomaly/summary.json"
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        replay = root / "anomaly/replay.csv"
        healthy = {}
        if replay.is_file():
            with replay.open(encoding="utf-8", newline="") as source:
                for row in csv.DictReader(source):
                    if row["scenario"] == "healthy":
                        healthy.setdefault(row["method"], []).append(int(row["alert_active"]))
        for label, scenarios in data["results"].items():
            healthy_samples = healthy.get(label, [])
            experiment = {"method": label, "delayMs": scenarios["pod-recovery"]["detection_delay_ms"],
                          "falseAlerts": scenarios["healthy"]["false_alert_episodes_before_incident"],
                          "healthyProbes": scenarios["healthy"]["probe_count"],
                          "falsePositivePercent": round(100 * sum(healthy_samples) / len(healthy_samples), 3)
                          if len(healthy_samples) == scenarios["healthy"]["probe_count"] else None,
                          "run": data.get("mlflow", {}).get(label, {}).get("run_id"),
                          "version": data.get("mlflow", {}).get(label, {}).get("registered_model_version")}
            catalog["experiments"].append(experiment)
            actual = f"Délai VM {experiment['delayMs']} ms. {experiment['falseAlerts']} faux épisodes sur {experiment['healthyProbes']} sondes synthétiques."
            add(catalog, label, "AIOps", f"Évaluation · {label}", "Détecter l’incident réel en rejeu et mesurer les faux épisodes.",
                actual, "passed" if experiment["delayMs"] is not None else "failed", related=experiment["run"],
                proof=[file_proof(path, actual)])

    alerts = root / "live-alerts"
    candidates = sorted(alerts.glob("verification-*/reports/*.json"))
    groups = {}
    for path in candidates:
        result = json.loads(path.read_text(encoding="utf-8"))
        evidence = result["evidence"]
        groups.setdefault((evidence["fingerprint"], evidence["starts_at"]), {})[evidence["status"]] = (path, result)
    for group in groups.values():
        if "firing" not in group or "resolved" not in group:
            continue
        first, opened = group["firing"]
        last, closed = group["resolved"]
        if opened["engine"] != "ollama" or closed["engine"] != "alert-fallback":
            continue
        add(catalog, "alert-lifecycle", "Monitoring et alertes", "Livraison Alertmanager et repli Ollama",
            "Produire un rapport à l’ouverture et à la résolution de la même alerte.",
            "Rapport Ollama à l’ouverture, rapport de secours à la résolution.", "passed",
            date=opened["evidence"]["starts_at"], related="Prometheus et Alertmanager · test d’intégration local",
            proof=[file_proof(first, opened["headline"]), file_proof(last, closed["headline"])])
        break


def unit_check(catalog, report, identifier, title, expected):
    fields = {}
    if report.is_file():
        root = ElementTree.parse(report).getroot()
        count, failures, errors, skipped = (int(root.get(key, 0)) for key in ("tests", "failures", "errors", "skipped"))
        if count > skipped:
            actual = f"{count} test(s), {failures + errors} échec(s), {skipped} ignoré(s)."
            suite = root.find("testsuite")
            fields = dict(actual=actual, status="passed" if failures + errors == 0 else "failed",
                          date=root.get("timestamp") or (suite.get("timestamp") if suite is not None else None),
                          duration=round(float(root.get("time", "0")) * 1000) if root.get("time") else None,
                          proof=[file_proof(report, actual)])
    add(catalog, identifier, "Backend et frontend", title, expected, **fields)


def import_vm(catalog, snapshot):
    security = snapshot["security"]
    build_id = security["build"]
    build = next((row for row in snapshot["builds"] if row["number"] == build_id), None)
    catalog["vm"] = snapshot
    gate = snapshot.get("qualityGate")
    if gate:
        result = gate["result"]
        actual = f"Quality Gate : {result}."
        if "linesTotal" in gate:
            actual += f" JaCoCo : {gate['linesCovered']}/{gate['linesTotal']} lignes exécutées."
        add(catalog, "sonar-gate", "Qualité du code", "Quality Gate SonarQube",
            "Le Quality Gate accepte le build analysé.", actual, "passed" if result in ("PASSED", "OK") else "failed",
            date=build["date"] if build else None, related=f"Jenkins #{gate['build']}",
            proof=[{"name": "Journal Jenkins · résultat Quality Gate", "sha256": gate["sha256"], "excerpt": actual}])
    if build and build["junit"]:
        report = build["junit"][0]
        if all(key in report for key in ("totalCount", "failCount", "skipCount")):
            actual = f"Jenkins rapporte {report['totalCount']} test(s), {report['failCount']} échec(s), {report['skipCount']} ignoré(s)."
            add(catalog, "jenkins-junit", "Backend et frontend", "Résultat JUnit agrégé Jenkins", "Consulter les résultats publiés par Jenkins.",
                actual, "passed" if report["failCount"] == 0 else "failed", related=f"Jenkins #{build_id}", date=build["date"],
                proof=[{"name": "Métadonnées Jenkins · build.xml", "sha256": build["sha256"], "excerpt": actual}])
    if security["scans"]:
        proof = [{"name": row["name"], "sha256": row["sha256"],
                  "excerpt": " · ".join(f"{key} {value}" for key, value in sorted(row["counts"].items())) or "Aucune vulnérabilité dans ce rapport."}
                 for row in security["scans"]]
        status = "passed" if len(proof) == 4 else "unverified"
        add(catalog, "trivy", "Vulnérabilités", "Génération des rapports Trivy",
            "Archiver les quatre analyses OS et bibliothèques.", f"{len(proof)} rapport(s) Trivy archivé(s).",
            status, date=build["date"] if build else None, related=f"Jenkins #{build_id}", proof=proof)
    if security["sboms"]:
        proof = [{"name": row["name"], "sha256": row["sha256"], "excerpt": f"CycloneDX {row['format']} · {row['components']} composants."}
                 for row in security["sboms"]]
        add(catalog, "sbom", "SBOM et signatures", "Inventaires CycloneDX",
            "Archiver les deux SBOM backend et frontend.", f"{len(proof)} SBOM archivé(s).",
            "passed" if len(proof) == 2 else "unverified", date=build["date"] if build else None, related=f"Jenkins #{build_id}", proof=proof)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=Path("backend/target"))
    parser.add_argument("--output", type=Path, default=Path("backend/src/main/resources/control-center/evidence.json"))
    parser.add_argument("--vm-snapshot", type=Path)
    args = parser.parse_args()
    catalog = {"generatedAt": datetime.now(timezone.utc).isoformat(), "checks": [], "benchmarks": [], "experiments": []}
    if args.vm_snapshot:
        import_vm(catalog, json.loads(args.vm_snapshot.read_text(encoding="utf-8-sig")))
    recorded = {item["id"] for item in catalog["checks"]}
    for identifier, category, title, expected in (
        ("backend-tests", "Backend et frontend", "Tests Maven", "Consulter un rapport JUnit publié par le pipeline."),
        ("sonar-gate", "Qualité du code", "Quality Gate SonarQube", "Vérifier le résultat courant du Quality Gate ou importer une preuve datée."),
        ("trivy", "Vulnérabilités", "Analyses Trivy", "Lire les rapports JSON Trivy archivés par Jenkins."),
        ("sbom", "SBOM et signatures", "Inventaires CycloneDX", "Lire les SBOM archivés et compter les composants.")
    ):
        if identifier not in recorded:
            add(catalog, identifier, category, title, expected)
    unit_check(catalog, Path("frontend/unit-test-results/junit.xml"), "frontend-tests", "Tests unitaires Angular",
               "Exécuter les tests Angular et conserver le résultat JUnit.")
    unit_check(catalog, args.artifacts / "surefire-reports/TEST-tn.esprit.backend.controlcenter.ControlCenterControllerTest.xml",
               "control-center-tests", "Tests API du Control Center",
               "Vérifier les adaptateurs en lecture et l’affichage des sources indisponibles.")
    for importer in (playwright, signatures, delivery, performance, recovery, aiops):
        importer(catalog, args.artifacts)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
