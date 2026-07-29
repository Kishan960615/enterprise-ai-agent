import argparse
import json
from pathlib import Path

from enterprise_agent.main import app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = Path("../docs/openapi.json")
    rendered = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not path.exists() or path.read_text() != rendered:
            raise SystemExit("OpenAPI snapshot is missing or stale; run without --check")
    else:
        path.write_text(rendered)


if __name__ == "__main__":
    main()
