"""Write the OpenAPI spec for the backend team to ../docs/ai-service-openapi.json.

Run from the ai-service folder:  python scripts/export_openapi.py
"""

import json
import sys
from pathlib import Path

service_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(service_dir))

from app.main import app  # noqa: E402

out = service_dir.parent / "docs" / "ai-service-openapi.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(app.openapi(), indent=2), encoding="utf-8")
print("wrote", out)
