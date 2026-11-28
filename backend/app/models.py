"""Imports every model module so Alembic and tests see the full metadata."""

from app import state  # noqa: F401
from app.assistant import models as chat_models  # noqa: F401
from app.channels import models as channel_models  # noqa: F401
from app.classification import models as classification_models  # noqa: F401
from app.jobs import models as job_models  # noqa: F401
from app.llm import models as llm_models  # noqa: F401
from app.tags import models as tag_models  # noqa: F401
from app.videos import models as video_models  # noqa: F401
from app.videos import scoring as scoring_models  # noqa: F401
from app.videos import state as video_state  # noqa: F401
from app.watch import models as watch_models  # noqa: F401
from app.youtube import models as youtube_models  # noqa: F401
