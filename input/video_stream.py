"""
Video Stream Module
====================
Unified video source handler for webcam, video files, RTSP streams, and HTTP MJPEG streams.
Wraps OpenCV VideoCapture or custom Python HTTP stream parser with frame skipping.
"""

import logging
import time
import urllib.request
import cv2
import numpy as np

import config

logger = logging.getLogger(__name__)


class VideoStream:
    """
    Unified video input handler.

    Supports:
        - Webcam (integer index: 0, 1, ...)
        - Video file (string path)
        - RTSP stream (string URL starting with rtsp://)
        - HTTP/HTTPS MJPEG stream (string URL starting with http:// or https://)
    
    Includes built-in frame skipping for performance optimization.
    Uses a native Python socket/HTTP demuxer for MJPEG HTTP streams to bypass
    crashing bugs in OpenCV's FFmpeg C library wrapper.
    """

    def __init__(self, source=None, frame_skip=None, resize_width=None):
        """
        Initialize the video stream.

        Args:
            source: Video source — webcam index (int), file path (str),
                or RTSP/HTTP URL (str). Defaults to config.VIDEO_SOURCE.
            frame_skip (int, optional): Process every Nth frame.
                Defaults to config.FRAME_SKIP.
            resize_width (int, optional): Resize frame width.
                Defaults to config.RESIZE_WIDTH.
        """
        self.source = source if source is not None else config.VIDEO_SOURCE
        self.frame_skip = frame_skip or config.FRAME_SKIP
        self.resize_width = resize_width or config.RESIZE_WIDTH

        # Frame counter for skip logic
        self._frame_count = 0

        # Determine source type for logging
        if isinstance(self.source, int):
            self._source_type = "webcam"
        elif isinstance(self.source, str) and self.source.startswith("rtsp"):
            self._source_type = "rtsp"
        elif isinstance(self.source, str) and (self.source.startswith("http://") or self.source.startswith("https://")):
            self._source_type = "http"
        else:
            self._source_type = "file"

        logger.info(
            f"Opening video source: {self.source} (type: {self._source_type})"
        )

        self._frame_width = 640
        self._frame_height = 480
        self._fps = 25.0

        if self._source_type == "http":
            self._cap = None
            self._http_stream = None
            self._http_buffer = b""
            if not self._connect_http_stream():
                raise RuntimeError(
                    f"Failed to connect to HTTP stream: {self.source}"
                )
        else:
            self._cap = cv2.VideoCapture(self.source)
            if not self._cap.isOpened():
                raise RuntimeError(
                    f"Failed to open video source: {self.source}. "
                    f"Check that the file exists or camera is connected."
                )

        logger.info(
            f"Video stream opened: {self.frame_width}x{self.frame_height} "
            f"@ {self.fps:.1f} FPS"
        )

    def _connect_http_stream(self):
        """Establish connection to HTTP MJPEG stream."""
        logger.info(f"Connecting to HTTP stream: {self.source}")
        try:
            if self._http_stream:
                try:
                    self._http_stream.close()
                except Exception:
                    pass
            req = urllib.request.Request(
                self.source,
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            )
            import ssl
            context = ssl._create_unverified_context()
            self._http_stream = urllib.request.urlopen(req, timeout=8, context=context)
            self._http_buffer = b""
            logger.info("Successfully connected to HTTP video stream (unverified SSL context).")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to HTTP video stream: {e}")
            self._http_stream = None
            return False

    def _read_http_frame(self):
        """Parse MJPEG stream bytes in Python to extract next JPEG frame."""
        if not self._http_stream:
            if not self._connect_http_stream():
                return False, None

        start_time = time.time()
        try:
            # Look for JPEG start and end bytes in buffer
            while time.time() - start_time < 5.0:
                chunk = self._http_stream.read(4096)
                if not chunk:
                    logger.warning("Empty chunk received from HTTP stream.")
                    break
                
                self._http_buffer += chunk
                
                a = self._http_buffer.find(b'\xff\xd8')  # SOI (Start of Image)
                b = self._http_buffer.find(b'\xff\xd9')  # EOI (End of Image)
                
                if a != -1 and b != -1:
                    if a < b:
                        jpg_bytes = self._http_buffer[a:b+2]
                        self._http_buffer = self._http_buffer[b+2:]
                        
                        frame = cv2.imdecode(
                            np.frombuffer(jpg_bytes, dtype=np.uint8),
                            cv2.IMREAD_COLOR
                        )
                        if frame is not None:
                            return True, frame
                    else:
                        # Skip corrupted prefix up to SOI
                        self._http_buffer = self._http_buffer[a:]
        except Exception as e:
            logger.warning(f"Error reading HTTP stream bytes: {e}")

        # Attempt reconnect on error / timeout
        logger.warning("HTTP read failed. Reconnecting HTTP video stream...")
        if self._connect_http_stream():
            try:
                self._http_buffer = b""
                # Read initial chunk to get back on track
                chunk = self._http_stream.read(8192)
                if chunk:
                    self._http_buffer += chunk
                    a = self._http_buffer.find(b'\xff\xd8')
                    b = self._http_buffer.find(b'\xff\xd9')
                    if a != -1 and b != -1 and a < b:
                        jpg_bytes = self._http_buffer[a:b+2]
                        self._http_buffer = self._http_buffer[b+2:]
                        frame = cv2.imdecode(
                            np.frombuffer(jpg_bytes, dtype=np.uint8),
                            cv2.IMREAD_COLOR
                        )
                        if frame is not None:
                            return True, frame
            except Exception as e2:
                logger.warning(f"Failed to read post-reconnect: {e2}")

        return False, None

    @property
    def fps(self):
        """Frames per second of the source."""
        if self._source_type == "http":
            return self._fps
        try:
            val = self._cap.get(cv2.CAP_PROP_FPS)
            return val if val and val > 0 else 30.0
        except Exception:
            return 30.0

    @property
    def frame_width(self):
        """Original frame width in pixels."""
        if self._source_type == "http":
            return self._frame_width
        try:
            val = self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)
            return int(val) if val and val > 0 else 640
        except Exception:
            return 640

    @property
    def frame_height(self):
        """Original frame height in pixels."""
        if self._source_type == "http":
            return self._frame_height
        try:
            val = self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
            return int(val) if val and val > 0 else 480
        except Exception:
            return 480

    @property
    def total_frames(self):
        """Total frame count (0 for live sources)."""
        if self._source_type == "http":
            return 0
        try:
            count = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))
            return count if count > 0 else 0
        except Exception:
            return 0

    def is_opened(self):
        """Check if the video source is still open."""
        if self._source_type == "http":
            return self._http_stream is not None
        try:
            return self._cap.isOpened()
        except Exception:
            return False

    def read(self):
        """
        Read the next frame from the video source.

        Implements frame skipping: returns None for skipped frames.
        Resizes frame if resize_width is configured.

        Returns:
            numpy.ndarray or None: BGR frame, or None if skipped or end of stream.
        """
        if self._source_type == "http":
            success, frame = self._read_http_frame()
        else:
            try:
                success, frame = self._cap.read()
            except Exception as e:
                logger.warning(f"OpenCV read exception: {e}")
                success, frame = False, None

            is_network_stream = (self._source_type == "rtsp")

            if not success or frame is None:
                if is_network_stream:
                    logger.warning("RTSP stream failed to read frame. Attempting to reconnect...")
                    try:
                        self._cap.release()
                    except Exception:
                        pass
                    import time
                    time.sleep(2)
                    try:
                        self._cap = cv2.VideoCapture(self.source)
                        if self._cap.isOpened():
                            logger.info("Successfully reconnected to RTSP stream.")
                            success, frame = self._cap.read()
                        else:
                            logger.error("Failed to reconnect to RTSP stream.")
                            return None
                    except Exception as re_err:
                        logger.error(f"Failed to reconnect/read: {re_err}")
                        return None
                
                if not success or frame is None:
                    return None

        if frame is not None:
            self._frame_height, self._frame_width = frame.shape[:2]

        self._frame_count += 1

        # ── Frame skip logic ──
        if self._frame_count % self.frame_skip != 0:
            return None

        # ── Resize for performance ──
        try:
            if self.resize_width and frame.shape[1] != self.resize_width:
                aspect_ratio = frame.shape[0] / frame.shape[1]
                new_height = int(self.resize_width * aspect_ratio)
                frame = cv2.resize(frame, (self.resize_width, new_height))
        except Exception as rsz_err:
            logger.error(f"Failed to resize frame: {rsz_err}")
            return None

        return frame

    def read_raw(self):
        """
        Read frame without skipping or resizing.
        Useful for saving original frames.

        Returns:
            tuple: (success: bool, frame: numpy.ndarray or None)
        """
        if self._source_type == "http":
            return self._read_http_frame()
        try:
            return self._cap.read()
        except Exception as e:
            logger.warning(f"OpenCV read_raw exception: {e}")
            return False, None

    def get_frame_count(self):
        """Return the number of frames read so far."""
        return self._frame_count

    def release(self):
        """Release the video source and free resources."""
        if self._source_type == "http":
            if self._http_stream:
                try:
                    self._http_stream.close()
                except Exception:
                    pass
                self._http_stream = None
            logger.info("HTTP stream closed.")
        else:
            if self._cap is not None:
                self._cap.release()
                logger.info("Video stream released.")

    def get_info(self):
        """Return metadata about the video source."""
        return {
            "source": str(self.source),
            "type": self._source_type,
            "resolution": f"{self.frame_width}x{self.frame_height}",
            "fps": round(self.fps, 1),
            "total_frames": self.total_frames,
            "frame_skip": self.frame_skip,
            "resize_width": self.resize_width,
        }

    def __del__(self):
        """Ensure resources are freed on garbage collection."""
        self.release()
