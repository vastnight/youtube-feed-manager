"""Video-level AI arrives in a later phase."""

from sqlalchemy.orm import Session

from app.classification.common import Estimate
from app.settings.service import get_app_settings


def estimate_videos(
    db: Session, channel_ids: list[str], video_ids: list[str], rerun: bool
) -> Estimate:
    return Estimate(0, 0, 0, 0.0, get_app_settings(db).currency)
