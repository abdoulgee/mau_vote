"""Write the OpenAPI schema to stdout (used to generate frontend types).

Needs no database or secrets: placeholders are set only if absent.
"""

import json
import os
import sys

os.environ.setdefault("MV_DATABASE_URL", "postgresql+psycopg://unused@localhost/unused")
os.environ.setdefault("MV_CSRF_SECRET", "x" * 32)
os.environ.setdefault("MV_ENV", "development")

from app.main import create_app

json.dump(create_app().openapi(), sys.stdout, indent=2, sort_keys=True)
sys.stdout.write("\n")
