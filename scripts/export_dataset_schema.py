from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from secure_robot_navigation.data_schema import authoritative_schema_document


def main() -> None:
    output = ROOT / "schemas" / "authoritative_dataset_schemas.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(authoritative_schema_document(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(output)


if __name__ == "__main__":
    main()
