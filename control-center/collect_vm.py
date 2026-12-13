"""Read the classroom Jenkins archives and K3s state without exporting credentials."""

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree


def table(title, columns, rows):
    return {"title": title, "columns": columns, "rows": [[str(item) for item in row] for row in rows]}


def command_json(command):
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=15)
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def kube(*args):
    return command_json(["k3s", "kubectl", "--request-timeout=6s", "get", *args, "-o", "json"])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def admission_condition(resource, kind):
    return next((item.get("status", "Unknown") for item in resource.get("status", {}).get("conditions", [])
                 if item.get("type") == kind), "Unknown")


def cluster():
    output = []
    specs = (
        (("nodes",), "Nœuds", ["Nom", "État Ready", "Kubelet"], lambda row: (
            row["metadata"]["name"], admission_condition(row, "Ready"), row.get("status", {}).get("nodeInfo", {}).get("kubeletVersion", "—"))),
        (("pods", "-n", "gestion-projets-release"), "Pods du déploiement", ["Pod", "Phase", "Prêt"], lambda row: (
            row["metadata"]["name"], row.get("status", {}).get("phase", "—"), admission_condition(row, "Ready"))),
        (("deployments", "-n", "gestion-projets-release"), "Déploiements", ["Nom", "Disponibles", "Révision"], lambda row: (
            row["metadata"]["name"], row.get("status", {}).get("availableReplicas", 0),
            row["metadata"].get("annotations", {}).get("deployment.kubernetes.io/revision", "—"))),
        (("services", "-n", "gestion-projets-release"), "Services", ["Nom", "Type"], lambda row: (
            row["metadata"]["name"], row.get("spec", {}).get("type", "—"))),
        (("rollouts", "-n", "gestion-projets-release"), "Argo Rollouts", ["Nom", "Phase", "Réplicas prêts"], lambda row: (
            row["metadata"]["name"], row.get("status", {}).get("phase", "—"), row.get("status", {}).get("readyReplicas", 0))),
    )
    for args, label, columns, row in specs:
        data = kube(*args)
        if data is not None:
            output.append(table(label, columns, [row(item) for item in data.get("items", [])[:50]]))
    helm = command_json(["helm", "--kubeconfig", "/etc/rancher/k3s/k3s.yaml", "list", "-A", "-o", "json"])
    if isinstance(helm, list):
        output.append(table("Releases Helm", ["Release", "Namespace", "Révision", "Statut"],
                            [(row["name"], row["namespace"], row["revision"], row["status"]) for row in helm]))
    return output


def argo():
    app = kube("application", "gestion-projets", "-n", "argocd")
    if not app:
        return []
    status = app.get("status", {})
    return [
        table("Application Argo CD", ["Nom", "Synchronisation", "Santé déclarée"], [
            ("gestion-projets", status.get("sync", {}).get("status", "—"), status.get("health", {}).get("status", "—"))]),
        table("Historique de déploiement", ["Date", "Révision", "ID"], [
            (row.get("deployedAt", "—"), row.get("revision", "—"), row.get("id", "—")) for row in status.get("history", [])]),
    ]


def builds(root):
    records = []
    if not root.is_dir():
        return records
    for directory in sorted((p for p in root.iterdir() if p.name.isdigit()), key=lambda p: int(p.name), reverse=True)[:20]:
        build_file = directory / "build.xml"
        if not build_file.is_file():
            continue
        tree = ElementTree.parse(build_file).getroot()
        timestamp = tree.findtext("startTime") or tree.findtext("timestamp")
        started = datetime.fromtimestamp(int(timestamp) / 1000, timezone.utc).isoformat() if timestamp else None
        duration = tree.findtext("duration")
        junit = []
        for action in tree.findall("./actions/*"):
            if action.tag.endswith("TestResultAction"):
                junit.append({key: int(action.findtext(key)) for key in ("totalCount", "failCount", "skipCount")
                              if action.findtext(key) is not None})
        records.append({"number": int(directory.name), "result": tree.findtext("result") or "—",
                        "date": started, "durationMs": int(duration) if duration else None, "junit": junit,
                        "sha256": digest(build_file)})
    return records


def scans(root, build):
    artifacts = root / str(build) / "archive/security-reports"
    vulnerability_rows = []
    sboms = []
    for service in ("backend", "frontend"):
        for kind in ("os", "libraries"):
            path = artifacts / f"{service}.{kind}.trivy.json"
            if not path.is_file():
                continue
            report = json.loads(path.read_text())
            if "SchemaVersion" not in report:
                continue
            vulnerabilities = [vuln for item in report.get("Results") or [] for vuln in item.get("Vulnerabilities") or []]
            counts = Counter(vuln.get("Severity", "UNKNOWN") for vuln in vulnerabilities)
            samples = sorted({vuln.get("VulnerabilityID", "") for vuln in vulnerabilities if vuln.get("VulnerabilityID")})[:8]
            vulnerability_rows.append({"name": path.name, "counts": counts, "samples": samples, "sha256": digest(path)})
        sbom = artifacts / f"{service}.cdx.json"
        if sbom.is_file():
            report = json.loads(sbom.read_text())
            if report.get("bomFormat") == "CycloneDX":
                sboms.append({"name": sbom.name, "format": report.get("specVersion"),
                              "components": len(report.get("components", [])), "sha256": digest(sbom)})
    return {"build": build, "scans": vulnerability_rows, "sboms": sboms}


def quality_gate(root, build):
    directory = root / str(build)
    log = directory / "log"
    if not log.is_file():
        return None
    pattern = re.compile(r"QUALITY GATE STATUS:\s*(PASSED|FAILED)|Quality gate is '(OK|ERROR)'", re.I)
    state = None
    with log.open(encoding="utf-8", errors="replace") as source:
        for line in source:
            match = pattern.search(line)
            if match:
                state = (match[1] or match[2]).upper()
    if state is None:
        return None
    result = {"result": state, "build": build, "sha256": digest(log)}
    report = directory / "archive/backend/target/site/jacoco/jacoco.xml"
    if report.is_file():
        counter = ElementTree.parse(report).getroot().find("counter[@type='LINE']")
        if counter is not None:
            result["linesCovered"] = int(counter.get("covered"))
            result["linesTotal"] = result["linesCovered"] + int(counter.get("missed"))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=int, default=9)
    args = parser.parse_args()
    job = Path("/var/lib/jenkins/jobs/devops-gestion-projets-ci/builds")
    data = {"collectedAt": datetime.now(timezone.utc).isoformat(), "builds": builds(job), "security": scans(job, args.build),
            "qualityGate": quality_gate(job, args.build),
            "cluster": cluster(), "argo": argo()}
    print(json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    main()
