"""Validation of YouTube IDs. Every URL the app builds goes through these (plan §9a)."""

import re

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")


def is_video_id(value: str) -> bool:
    return bool(VIDEO_ID_RE.match(value))


def is_channel_id(value: str) -> bool:
    return bool(CHANNEL_ID_RE.match(value))


def require_channel_id(value: str) -> str:
    if not is_channel_id(value):
        raise ValueError(f"Invalid channel id: {value!r}")
    return value


def require_video_id(value: str) -> str:
    if not is_video_id(value):
        raise ValueError(f"Invalid video id: {value!r}")
    return value


def uploads_playlist_id(channel_id: str) -> str:
    return "UU" + require_channel_id(channel_id)[2:]


def shorts_playlist_id(channel_id: str) -> str:
    """Unofficial sibling playlist that lists only a channel's Shorts (plan §4.3)."""
    return "UUSH" + require_channel_id(channel_id)[2:]
