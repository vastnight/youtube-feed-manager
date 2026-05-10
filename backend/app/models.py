"""Imports every model module so Alembic and tests see the full metadata."""

from app import state  # noqa: F401
from app.channels import models as channel_models  # noqa: F401
from app.youtube import models as youtube_models  # noqa: F401
