"""FFmpeg-based publisher used to push frames to WVP."""

from __future__ import annotations

import subprocess
import threading
from typing import Iterable, Optional

import numpy as np

from config import WVPConfig
from log import create_logger

LOGGER = create_logger(__name__, 'FFmpegPublisher')


class FFmpegPublisher:
    """Manage an ffmpeg process that receives raw frames via stdin."""

    def __init__(
        self,
        url: str,
        *,
        config: WVPConfig,
        width: int = 640,
        height: int = 480,
        fps: int = 30,
        pixel_format: str = "bgr24",
        video_codec: str = "libx264",
        preset: str = "veryfast",
        tune: str = "zerolatency",
    ) -> None:
        self.url = url
        self.config = config
        self.width = width
        self.height = height
        self.fps = fps
        self.pixel_format = pixel_format
        self.video_codec = video_codec
        self.preset = preset
        self.tune = tune

        self._process: Optional[subprocess.Popen[bytes]] = None
        self._lock = threading.Lock()
        self._logger = LOGGER
        self._restart_attempts = 0

    # ------------------------------------------------------------------

    def start(self) -> None:
        """Spawn ffmpeg if not already running."""

        with self._lock:
            if self._process and self._process.poll() is None:
                return
            self._spawn_process()

    def stop(self) -> None:
        with self._lock:
            if not self._process:
                return
            self._logger.info("Stopping ffmpeg push -> %s", self.url)
            try:
                if self._process.stdin:
                    self._process.stdin.close()
            except Exception:
                pass
            self._terminate_process()
            self._process = None
            self._restart_attempts = 0

    def write_frame(self, frame: np.ndarray) -> None:
        if frame is None:
            return
        if frame.shape[0] != self.height or frame.shape[1] != self.width:
            self._logger.debug(
                "Frame size mismatch (expected %sx%s, got %s)",
                self.width,
                self.height,
                frame.shape,
            )
        with self._lock:
            if not self._process or self._process.poll() is not None:
                self._spawn_process()
            proc = self._process
        if not proc or proc.stdin is None:
            return
        try:
            proc.stdin.write(frame.tobytes())
        except BrokenPipeError:
            self._logger.warning("ffmpeg pipe broken, scheduling restart")
            self._handle_failure()
        except Exception as exc:
            self._logger.warning("Failed to write frame: %s", exc)
            self._handle_failure()

    # ------------------------------------------------------------------

    def _spawn_process(self) -> None:
        self._terminate_process()
        command = list(self._build_command())
        self._logger.info("Starting ffmpeg push -> %s", self.url)
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE, # STDOUT
            )
            self._restart_attempts = 0
        except FileNotFoundError:
            self._logger.error("ffmpeg executable not found at %s", self.config.ffmpeg_path)
            self._process = None
        except Exception as exc:
            self._logger.error("Unable to start ffmpeg: %s", exc)
            self._process = None

    def _build_command(self) -> Iterable[str]:
        output_format = "flv"
        extra_args = []
        if self.url.lower().startswith("rtsp://"):
            output_format = "rtsp"
            extra_args.extend(["-rtsp_transport", "tcp"])
        return [
            self.config.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "warning",
            "-f",
            "rawvideo",
            "-pix_fmt",
            self.pixel_format,
            "-s",
            f"{self.width}x{self.height}",
            "-r",
            str(self.fps),
            "-i",
            "-",
            "-an",
            "-c:v",
            self.video_codec,
            "-preset",
            self.preset,
            "-tune",
            self.tune,
            *extra_args,
            "-f",
            output_format,
            self.url,
        ]

    def _terminate_process(self) -> None:
        if not self._process:
            return
        try:
            if self._process.poll() is None:
                self._process.terminate()
                self._process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self._process.kill()
        except Exception:
            pass

    def _handle_failure(self) -> None:
        with self._lock:
            self._restart_attempts += 1
            if self._restart_attempts > self.config.reconnect_limit > 0:
                self._logger.error("Exceeded ffmpeg restart limit, giving up")
                self._terminate_process()
                self._process = None
            else:
                self._logger.info(
                    "Restarting ffmpeg (attempt %s/%s)",
                    self._restart_attempts,
                    self.config.reconnect_limit,
                )
                self._spawn_process()

    @property
    def active(self) -> bool:
        return bool(self._process and self._process.poll() is None)


__all__ = ["FFmpegPublisher"]

