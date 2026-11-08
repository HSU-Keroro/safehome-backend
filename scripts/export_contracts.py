"""Export schemas from executable definitions; run from any working directory."""

import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "server"))

from app.config import Settings
from app.main import create_app
from app.schemas import Intent, InterpretInput, InterpretOutput


def main():
    outputs = {"openapi.json": create_app(Settings()).openapi(),
               "intent.schema.json": Intent.model_json_schema(),
               "interpret-input.schema.json": InterpretInput.model_json_schema(),
               "interpret-output.schema.json": InterpretOutput.model_json_schema()}
    for name, document in outputs.items():
        (root / "contracts" / name).write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {len(outputs)} schemas")


if __name__ == "__main__":
    main()
