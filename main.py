"""
Salon AI Monitoring System — Main Entry Point
================================================
Orchestrates the full detection → tracking → counting pipeline.
Launches the Tkinter GUI by default, or runs in headless mode.
"""

import os
import sys
import time
import logging
import argparse
import threading
import signal
from datetime import datetime

import cv2
import numpy as np

import config
from core.detection import PersonDetector
from core.tracking import CentroidTracker
from core.counting import LineCrossingCounter
from core.chair_detection import ChairDetector
from input.video_stream import VideoStream
from storage.local_storage import LocalStorage

# Set up logging
logging.basicConfig(
    level=logging.DEBUG if config.VERBOSE else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("salon_ai")


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Salon AI Monitoring System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--source", type=str, default=None,
        help="Video source: file path, webcam index (0,1..), or RTSP URL"
    )
    parser.add_argument(
        "--no-dashboard", action="store_true",
        help="Disable the web dashboard"
    )
    parser.add_argument(
        "--no-display", action="store_true",
        help="Run headless (no Tkinter GUI window)"
    )
    parser.add_argument(
        "--confidence", type=float, default=None,
        help=f"Detection confidence threshold (default: {config.CONFIDENCE_THRESHOLD})"
    )
    parser.add_argument(
        "--frame-skip", type=int, default=None,
        help=f"Process every Nth frame (default: {config.FRAME_SKIP})"
    )
    return parser.parse_args()


def start_dashboard_thread(storage):
    """Start the Flask dashboard in a background daemon thread."""
    from dashboard.app import start_dashboard, set_storage
    set_storage(storage)

    thread = threading.Thread(
        target=start_dashboard,
        kwargs={"host": "0.0.0.0", "port": config.DASHBOARD_PORT},
        daemon=True,
        name="dashboard-thread",
    )
    thread.start()
    logger.info(
        f"Dashboard started: http://localhost:{config.DASHBOARD_PORT}"
    )
    return thread


def run_headless_pipeline(args):
    """Runs the full pipeline in headless mode without any GUI window."""
    source = args.source
    if source is not None:
        try:
            source = int(source)
        except ValueError:
            pass
    else:
        source = config.VIDEO_SOURCE

    if args.confidence is not None:
        config.CONFIDENCE_THRESHOLD = args.confidence
    if args.frame_skip is not None:
        config.FRAME_SKIP = args.frame_skip

    logger.info("=" * 50)
    logger.info("  Salon AI Monitoring System (Headless)")
    logger.info("=" * 50)
    logger.info("Initializing modules...")

    stream = VideoStream(source=source)
    detector = PersonDetector()
    tracker = CentroidTracker()

    # Get frame dimensions
    test_frame = None
    for _ in range(config.FRAME_SKIP + 1):
        test_frame = stream.read()
        if test_frame is not None:
            break

    if test_frame is not None:
        frame_height = test_frame.shape[0]
        frame_width = test_frame.shape[1]
    else:
        frame_height = 480
        frame_width = 640

    counter = LineCrossingCounter(frame_height=frame_height, frame_width=frame_width)
    
    chair_detector = None
    if config.CHAIR_DETECTION_ENABLED:
        chair_detector = ChairDetector()

    storage = LocalStorage()

    firebase_storage = None
    if config.FIREBASE_ENABLED:
        try:
            from storage.firebase_storage import FirebaseStorage
            firebase_storage = FirebaseStorage()
            if firebase_storage.is_available():
                logger.info("Firebase storage active.")
        except Exception as e:
            logger.warning(f"Firebase initialization failed: {e}")

    # Start dashboard if enabled
    if config.DASHBOARD_AUTOSTART and not args.no_dashboard:
        start_dashboard_thread(storage)

    logger.info(f"Video source: {stream.get_info()}")
    logger.info(f"Detector: {detector.get_model_info()}")
    logger.info(f"Frame height: {frame_height}")
    logger.info("Pipeline running in headless mode. Press Ctrl+C to stop.\n")

    last_save_time = time.time()
    running = True

    def signal_handler(sig, frame):
        nonlocal running
        logger.info("Shutdown signal received.")
        running = False

    signal.signal(signal.SIGINT, signal_handler)

    try:
        while running and stream.is_opened():
            frame = stream.read()
            if frame is None:
                if stream.total_frames > 0:
                    remaining = stream.total_frames - stream.get_frame_count()
                    if remaining <= 0:
                        logger.info("End of video file.")
                        break
                continue

            detections = detector.detect(frame)

            tracked_objects = {}
            bboxes = {}
            entries, exits = 0, 0
            counts = {"entered": 0, "exited": 0, "inside": 0}

            if config.ENABLE_TRACKING:
                tracked_objects = tracker.update(detections)
                bboxes = tracker.get_bboxes()
                entries, exits = counter.update(tracked_objects)
                counts = counter.get_counts()
            else:
                for i, det in enumerate(detections):
                    bboxes[i] = det[:4]

            chair_count = 0
            if config.CHAIR_DETECTION_ENABLED and chair_detector:
                newly_counted = chair_detector.update(bboxes)
                chair_count = chair_detector.get_counts()

                if newly_counted:
                    # Save chair capture images if chairs are occupied/counted
                    captures_dir = os.path.join(
                        os.path.dirname(os.path.abspath(__file__)),
                        "dashboard", "static", "captures"
                    )
                    os.makedirs(captures_dir, exist_ok=True)
                    capture_frame = frame.copy()
                    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
                    for zid in newly_counted:
                        filename = f"chair_{zid}_{timestamp_str}.jpg"
                        filepath = os.path.join(captures_dir, filename)
                        cv2.imwrite(filepath, capture_frame)
                        logger.info(f"Headless: Saved capture for chair {zid} at {filepath}")

            total_customers = entries + chair_count

            # Update dashboard live data
            if config.DASHBOARD_AUTOSTART and not args.no_dashboard:
                try:
                    from dashboard.app import update_live_counts
                    update_live_counts(
                        entries=counts["entered"],
                        exits=counts["exited"],
                        in_store=counts["inside"],
                        persons_in_frame=len(tracked_objects) if config.ENABLE_TRACKING else len(detections),
                        chair_count=chair_count,
                        total_customers=total_customers
                    )
                except ImportError:
                    pass

            # Periodic save
            now = time.time()
            if config.ENABLE_TRACKING and now - last_save_time >= config.SAVE_INTERVAL:
                storage.save_count(
                    entries=entries, exits=exits,
                    chair_count=chair_count,
                    total_customers=total_customers
                )
                if firebase_storage and firebase_storage.is_available():
                    firebase_storage.save_count(
                        entries=entries, exits=exits,
                        chair_count=chair_count,
                        total_customers=total_customers
                    )
                last_save_time = now
                logger.info(
                    f"Headless counts: Entered={entries}, Exited={exits}, "
                    f"Inside={counts['inside']}, Chairs={chair_count}, Total={total_customers}"
                )

    except Exception as e:
        logger.error(f"Pipeline error: {e}", exc_info=True)

    finally:
        logger.info("Cleaning up...")
        if config.ENABLE_TRACKING:
            final_counts = counter.get_counts()
            final_chair_count = chair_detector.get_counts() if chair_detector else 0
            final_total = final_counts["entered"] + final_chair_count
            storage.save_count(
                entries=final_counts["entered"],
                exits=final_counts["exited"],
                chair_count=final_chair_count,
                total_customers=final_total
            )
            if firebase_storage and firebase_storage.is_available():
                firebase_storage.save_count(
                    entries=final_counts["entered"],
                    exits=final_counts["exited"],
                    chair_count=final_chair_count,
                    total_customers=final_total
                )
            logger.info(f"Final counts saved: {final_counts}, Chairs: {final_chair_count}")

        stream.release()
        logger.info("Salon AI Monitoring System stopped.")


if __name__ == "__main__":
    args = parse_args()
    
    if args.no_display:
        run_headless_pipeline(args)
    else:
        # Launch the Tkinter GUI App
        # Override config settings from arguments first
        if args.source is not None:
            config.VIDEO_SOURCE = args.source
        if args.confidence is not None:
            config.CONFIDENCE_THRESHOLD = args.confidence
        if args.frame_skip is not None:
            config.FRAME_SKIP = args.frame_skip

        try:
            from gui.app import SalonAIApp
            app = SalonAIApp()
            app.run()
        except Exception as e:
            logger.critical(f"Failed to start Tkinter GUI: {e}", exc_info=True)
            sys.exit(1)
