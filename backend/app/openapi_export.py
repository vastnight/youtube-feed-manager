"""Write the OpenAPI schema to stdout; the frontend generates its types from it."""

import json
import os
import sys

os.environ.setdefault("SUBFEED_START_SCHEDULER", "false")

from app.main import create_app  # noqa: E402

if __name__ == "__main__":
    json.dump(create_app().openapi(), sys.stdout, indent=1)
