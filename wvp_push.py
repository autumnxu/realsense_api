"""Helpers for constructing WVP push URLs and identifiers."""

from __future__ import annotations

import hashlib
import re
from typing import Optional, Tuple

from config import WVPConfig, load_wvp_config


_STREAM_SANITIZE = re.compile(r"[^0-9a-zA-Z]+")


def sanitize_stream_segment(segment: str) -> str:
    """Convert camera identifiers into safe stream name segments."""

    if not segment:
        return "camera"
    cleaned = _STREAM_SANITIZE.sub("_", segment.strip())
    cleaned = cleaned.strip("_")
    return cleaned.lower() or "camera"


def build_stream_identifiers(serial_number: str, config: Optional[WVPConfig] = None) -> Tuple[str, str]:
    """Return (app, stream) based on config defaults and camera serial."""

    cfg = config or load_wvp_config()
    app = sanitize_stream_segment(cfg.app_prefix) or "realsense"
    serial_part = sanitize_stream_segment(serial_number)
    if cfg.stream_prefix:
        stream = sanitize_stream_segment(cfg.stream_prefix) + f"_{serial_part}"
    else:
        stream = serial_part
    return app, stream


def _choose_base_endpoint(cfg: WVPConfig) -> str:
    if cfg.default_protocol.lower() == "rtsp":
        return f"rtsp://{cfg.stream_host}:{cfg.rtsp_port}"
    return f"rtmp://{cfg.stream_host}:{cfg.rtmp_port}"


def _build_signature(push_key: str, call_id: Optional[str]) -> Optional[str]:
    if not push_key:
        return None
    if call_id:
        source = f"{call_id}_{push_key}"
    else:
        source = push_key
    return hashlib.md5(source.encode()).hexdigest()


def build_push_url(
    app: str,
    stream: str,
    *,
    config: Optional[WVPConfig] = None,
    call_id: Optional[str] = None,
) -> str:
    """Assemble the full RTMP/RTSP push URL with signature parameters."""

    cfg = config or load_wvp_config()
    base_endpoint = _choose_base_endpoint(cfg)
    signature = _build_signature(cfg.push_key, call_id)
    if call_id and signature:
        suffix = f"?callId={call_id}&sign={signature}"
    elif signature:
        suffix = f"?sign={signature}"
    else:
        suffix = ""
    return f"{base_endpoint}/{app}/{stream}{suffix}"


def build_push_url_for_serial(
    serial_number: str,
    *,
    config: Optional[WVPConfig] = None,
    call_id: Optional[str] = None,
) -> Tuple[str, str, str]:
    """Return (app, stream, url) for a camera serial."""

    cfg = config or load_wvp_config()
    app, stream = build_stream_identifiers(serial_number, cfg)
    url = build_push_url(app, stream, config=cfg, call_id=call_id)
    return app, stream, url


__all__ = [
    "build_stream_identifiers",
    "build_push_url",
    "build_push_url_for_serial",
    "sanitize_stream_segment",
]
