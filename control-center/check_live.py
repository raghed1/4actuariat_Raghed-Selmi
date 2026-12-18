"""Check the sources visible to the browser without exporting credentials or logs."""
import argparse
import json
from datetime import datetime, timezone
from urllib.request import urlopen


TOOLS = ("jenkins", "sonar", "kubernetes", "argo", "prometheus", "alertmanager", "grafana")


def observe(base, tool):
    try:
        with urlopen(f"{base}/api/control-center/tools/{tool}", timeout=25) as response:
            data = json.load(response)
        if not isinstance(data, dict) or data.get("id") != tool:
            raise ValueError("unexpected tool")
        result = {key: data.get(key) for key in ("id", "source", "health", "observedAt")}
        if result["source"] == "live" and not result["observedAt"]:
            raise ValueError("missing observation time")
        return result
    except (ValueError, OSError) as exc:
        return dict(id=tool, source="unavailable", health="unknown",
                    observedAt=None, error=type(exc).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    parser.add_argument("--require", nargs="+", choices=TOOLS, default=TOOLS,
                        help="Sources that must respond with a dated live observation")
    args = parser.parse_args()
    observations = [observe(args.base_url.rstrip("/"), name) for name in TOOLS]
    missing = [row["id"] for row in observations
               if row["id"] in args.require and row["source"] != "live"]
    print(json.dumps(dict(checkedAt=datetime.now(timezone.utc).isoformat(),
                          observations=observations, missing=missing), indent=2))
    return int(bool(missing))


if __name__ == "__main__":
    raise SystemExit(main())
