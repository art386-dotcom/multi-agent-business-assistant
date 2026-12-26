import argparse
import json
import sys

from .catalog import all_scenarios
from .providers.mock import FAULTS
from .workflows.graph import execute


def main():
    # CLI output includes Korean text and JSON; pipes on Windows may default to a legacy code page.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Local-only business agent demo (no external calls)")
    p.add_argument("--scenario")
    p.add_argument("--list", action="store_true")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--fault", choices=FAULTS, default="none")
    a = p.parse_args()
    if a.list:
        for sc in all_scenarios():
            print(sc.id, sc.title)
        return
    if not a.scenario:
        p.error("--scenario or --list required")
    result = execute(a.scenario, a.fault)
    # CLI previews; it never performs approved writes or export actions.
    print(
        json.dumps(
            {
                "status": "FAILED" if result.get("error") else "PREVIEW_ONLY",
                "error": result.get("error"),
                "events": result["events"],
                "report": result.get("report"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if result.get("error"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
