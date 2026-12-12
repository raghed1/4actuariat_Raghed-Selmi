import json
import sys
from pathlib import Path


def main(paths):
    blocked = False
    for path in paths:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
        if report["SchemaVersion"] != 2:
            raise ValueError(f"Unsupported Trivy report: {path}")
        results = report.get("Results") or []
        findings = [
            (result["Target"], item)
            for result in results
            for item in result.get("Vulnerabilities") or []
            if item["Severity"] in {"HIGH", "CRITICAL"} and item.get("FixedVersion")
        ]
        print(f"{path}: {len(findings)} fixable HIGH or CRITICAL findings")
        for target, item in findings:
            print(
                f"  {item['Severity']} {item['VulnerabilityID']} in {target} "
                f"({item['PkgName']} {item['InstalledVersion']} -> {item['FixedVersion']})"
            )
        blocked |= bool(findings)
    return int(blocked)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: check-image-vulnerabilities.py REPORT [REPORT ...]")
    raise SystemExit(main(sys.argv[1:]))
