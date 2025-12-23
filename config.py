"""
    @project: DAS (数据采集平台)
    @author: pengjie, yurun
    @file: config.py
    @desc: 数据采集平台数据传输服务 Python SDK 配置参数
    @date: 2025:08:22 14:23:05
"""

import os
from dataclasses import dataclass
from typing import Optional

BROKER = "192.168.10.60"
BROKER_PORT = 1883
QOS_1 = 1
QOS_2 = 2
# 系统分配的topic
DEFAULT_TOPIC = "/consumer/camera"
# 命令交互的topic
COMMAND_TOPIC = f"{DEFAULT_TOPIC}/command"
READY = "ready"
CHUNK_SIZE = 10*1024*1024 # 10*1024*1024 per discussion on 11/3
MAX_SIZE = 300*1024*1024 #300*1024*1024 # the max at java is 500 MB
JAVA_IP = "192.168.10.60"
JAVA_PORT = "8086"
LOGIN_USER = "admin"
LOGIN_PASS = "admin"
MQTT_CLIENT_ID = "camera_controller1"
# 后台上传目录
COMPATIBLE_UPLOAD = f"http://{JAVA_IP}:{JAVA_PORT}/sys/web/task/uploadVideo"
UPLOAD_URL = f"http://{JAVA_IP}:{JAVA_PORT}/sys/web/task/fileUpload" 
CHUNK_UPLOAD = f"http://{JAVA_IP}:{JAVA_PORT}/sys/upload/chunkUpload"
#CHECK_CHUNK = f"http://{JAVA_IP}:{JAVA_PORT}/sys/web/task/getFileUploadChunkNum"  
COMPATIBLE_CHECK_CHUNK = f"http://{JAVA_IP}:{JAVA_PORT}/sys/upload/checkChunks"
# UPLOAD_URL = "http://192.168.10.46:8086/sys/upload/uploadFile"
FILE_CONFIRM =  f"http://{JAVA_IP}:{JAVA_PORT}/sys/web/task/fileConfirm"
RESET_UPLOAD = f"http://{JAVA_IP}:{JAVA_PORT}/sys/web"

FPS = 30
WIDTH = 640
HEIGHT = 480

MAX_RETRIES = 10
RETRY_BACKOFF = 1.5
# should be camera_controller_1 and /consumer/camera for the one camera one, camera_controller and /sys/camera for the 3 camera one



def _get_env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _get_env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value in (None, ""):
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _get_env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value in (None, ""):
        return default
    try:
        return float(value)
    except ValueError:
        return default


@dataclass
class WVPConfig:
    """WVP/ZLM """

    enabled: bool = True
    # REST 服务器地址
    base_url: str = "http://192.168.10.60:8080"
    username: str = ""
    password: str = ""

    # 流媒体服务器地址
    stream_host: str = "192.168.10.60"
    default_protocol: str = "rtmp"  # rtmp  rtsp
    rtmp_port: int = 1935
    rtsp_port: int = 554
    app_prefix: str = "realsense"
    stream_prefix: str = ""
    push_key: str = ""
    default_media_server_id: str = ""

    ffmpeg_path: str = "C:\\app\\ffmpeg\\ffmpeg-2025-11-27-git-61b034a47c-full_build\\bin\\ffmpeg.exe"
    reconnect_limit: int = 3
    reconnect_delay: float = 3.0

    # Redis
    redis_host: str = "192.168.10.60"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: Optional[str] = None
    redis_tls: bool = False


def load_wvp_config() -> WVPConfig:
    """WVP 配置"""

    cfg = WVPConfig()

    cfg.enabled = _get_env_bool("DAP_WVP_ENABLED", cfg.enabled)
    cfg.base_url = os.getenv("DAP_WVP_BASE_URL", cfg.base_url)
    cfg.username = os.getenv("DAP_WVP_USERNAME", cfg.username)
    cfg.password = os.getenv("DAP_WVP_PASSWORD", cfg.password)

    cfg.stream_host = os.getenv("DAP_WVP_STREAM_HOST", cfg.stream_host)
    cfg.default_protocol = os.getenv("DAP_WVP_PROTOCOL", cfg.default_protocol)
    cfg.rtmp_port = _get_env_int("DAP_WVP_RTMP_PORT", cfg.rtmp_port)
    cfg.rtsp_port = _get_env_int("DAP_WVP_RTSP_PORT", cfg.rtsp_port)
    cfg.app_prefix = os.getenv("DAP_WVP_APP_PREFIX", cfg.app_prefix)
    cfg.stream_prefix = os.getenv("DAP_WVP_STREAM_PREFIX", cfg.stream_prefix)
    cfg.push_key = "3e80d1762a324d5b0ff636e0bd16f1e3"
    cfg.default_media_server_id = os.getenv(
        "DAP_WVP_MEDIA_SERVER_ID", cfg.default_media_server_id
    )

    cfg.ffmpeg_path = os.getenv("DAP_FFMPEG_PATH", cfg.ffmpeg_path)
    cfg.reconnect_limit = _get_env_int("DAP_WVP_RECONNECT_LIMIT", cfg.reconnect_limit)
    cfg.reconnect_delay = _get_env_float(
        "DAP_WVP_RECONNECT_DELAY", cfg.reconnect_delay
    )

    cfg.redis_host = os.getenv("DAP_WVP_REDIS_HOST", cfg.redis_host)
    cfg.redis_port = _get_env_int("DAP_WVP_REDIS_PORT", cfg.redis_port)
    cfg.redis_db = _get_env_int("DAP_WVP_REDIS_DB", cfg.redis_db)
    redis_password = os.getenv("DAP_WVP_REDIS_PASSWORD", cfg.redis_password or "")
    cfg.redis_password = redis_password or None
    cfg.redis_tls = _get_env_bool("DAP_WVP_REDIS_TLS", cfg.redis_tls)

    return cfg
