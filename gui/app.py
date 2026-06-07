"""
Salon AI — Main Tkinter Application
=======================================
Root window that orchestrates the camera panel, settings panel,
status bar, and the background detection pipeline.
"""

import os
import sys
import time
import json
import logging
import threading
import queue
import signal
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

import cv2
import numpy as np

import config
from gui.theme import (
    BG_PRIMARY, BG_SECONDARY, BG_CARD, BORDER_GLASS,
    TEXT_PRIMARY, TEXT_SECONDARY, ACCENT_CYAN,
    FONT_HEADING, FONT_BODY,
    apply_dark_theme
)
from gui.camera_panel import CameraPanel
from gui.settings_panel import SettingsPanel
from gui.status_bar import StatusBar
from gui.terminal_panel import TerminalPanel, RedirectedStream

from core.detection import PersonDetector
from core.tracking import CentroidTracker
from core.counting import LineCrossingCounter
from core.chair_detection import ChairDetector
from input.video_stream import VideoStream
from storage.local_storage import LocalStorage

logger = logging.getLogger("salon_ai")


class SalonAIApp:
    """
    Main Tkinter application for the Salon AI Monitoring System.

    Layout:
        ┌──────────────────────────────────────────────┐
        │  Menu Bar                                    │
        ├────────────────────┬─────────────────────────┤
        │                    │                         │
        │   Camera Preview   │   Settings Panel        │
        │   (Canvas)         │   (Tabbed Notebook)     │
        │                    │                         │
        ├────────────────────┴─────────────────────────┤
        │  Status Bar (FPS, Counts, Start/Stop)        │
        └──────────────────────────────────────────────┘
    """

    def __init__(self):
        """Initialize the application."""
        self.root = tk.Tk()
        self.root.title("Salon AI — Monitoring System")
        self.root.geometry("1280x760")
        self.root.minsize(960, 600)

        # Set window icon (use text-based icon since we don't have an .ico)
        try:
            self.root.iconname("Salon AI")
        except Exception:
            pass

        # Apply dark theme
        apply_dark_theme(self.root)

        # ── Pipeline state ──
        self._pipeline_running = False
        self._pipeline_thread = None
        self._stop_event = threading.Event()

        # ── Pipeline modules (initialized on start) ──
        self._stream = None
        self._detector = None
        self._tracker = None
        self._counter = None
        self._chair_detector = None
        self._storage = None
        self._firebase_storage = None

        # ── Frame data (thread-safe) ──
        self._current_frame = None
        self._current_tracked = {}
        self._current_bboxes = {}
        self._frame_lock = threading.Lock()

        # ── FPS tracking ──
        self._fps = 0.0
        self._frame_count = 0

        # ── Log queue and stdout/stderr redirection ──
        self._log_queue = queue.Queue()
        self._stdout_original = sys.stdout
        self._stderr_original = sys.stderr
        self.terminal_panel = None

        sys.stdout = RedirectedStream(self._log_queue, "stdout", self._stdout_original)
        sys.stderr = RedirectedStream(self._log_queue, "stderr", self._stderr_original)

        # Register custom LogQueueHandler with the root logger to capture all system status logs
        from gui.terminal_panel import LogQueueHandler
        self._log_handler = LogQueueHandler(self._log_queue)
        self._log_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S"))
        logging.getLogger().addHandler(self._log_handler)

        # Start periodic log check
        self._check_log_queue()

        # ── Build UI ──
        self._build_ui()
        self._build_menu()

        # ── Load counting lines ──
        self._load_counting_lines()

        # ── Load chair zones ──
        self._refresh_chair_list()

        # ── Graceful shutdown ──
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # ── Start the UI update loop ──
        self._update_ui()

    def _build_ui(self):
        """Build the main application layout."""
        # ── Header ──
        header = ttk.Frame(self.root, style="Secondary.TFrame")
        header.pack(fill=tk.X)

        header_inner = ttk.Frame(header, style="Secondary.TFrame")
        header_inner.pack(fill=tk.X, padx=12, pady=6)

        # Logo
        ttk.Label(
            header_inner, text="◉  Salon AI",
            style="Heading.TLabel"
        ).pack(side=tk.LEFT)

        ttk.Label(
            header_inner, text="Monitoring System",
            style="Muted.TLabel"
        ).pack(side=tk.LEFT, padx=(10, 0))

        # Clock
        self._clock_label = ttk.Label(
            header_inner, text="", style="Muted.TLabel"
        )
        self._clock_label.pack(side=tk.RIGHT, padx=(10, 0))
        self._update_clock()

        # Separator
        sep = tk.Frame(self.root, height=1, bg=BORDER_GLASS)
        sep.pack(fill=tk.X)

        # ── Main content area ──
        content = ttk.Frame(self.root, style="TFrame")
        content.pack(fill=tk.BOTH, expand=True)

        # PanedWindow for resizable split
        self._paned = ttk.PanedWindow(content, orient=tk.HORIZONTAL)
        self._paned.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        # Camera Panel (left)
        self.camera_panel = CameraPanel(self._paned, app_ref=self)
        self._paned.add(self.camera_panel, weight=3)

        # Settings Panel (right)
        self.settings_panel = SettingsPanel(self._paned, app_ref=self)
        self._paned.add(self.settings_panel, weight=1)

        # ── Bottom separator ──
        sep2 = tk.Frame(self.root, height=1, bg=BORDER_GLASS)
        sep2.pack(fill=tk.X)

        # ── Status Bar ──
        self.status_bar = StatusBar(
            self.root,
            on_start=self.start_pipeline,
            on_stop=self.stop_pipeline
        )
        self.status_bar.pack(fill=tk.X)

    def _build_menu(self):
        """Build the application menu bar."""
        menubar = tk.Menu(self.root, bg=BG_SECONDARY, fg=TEXT_PRIMARY,
                          activebackground=ACCENT_CYAN, activeforeground="#000",
                          borderwidth=0)

        # File menu
        file_menu = tk.Menu(menubar, tearoff=0, bg=BG_CARD, fg=TEXT_PRIMARY,
                            activebackground=ACCENT_CYAN, activeforeground="#000")
        file_menu.add_command(label="Apply Settings", command=self._apply_settings)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_close)
        menubar.add_cascade(label="File", menu=file_menu)

        # Tools menu
        tools_menu = tk.Menu(menubar, tearoff=0, bg=BG_CARD, fg=TEXT_PRIMARY,
                             activebackground=ACCENT_CYAN, activeforeground="#000")
        tools_menu.add_command(label="Reset Counters", command=self._reset_counters)
        tools_menu.add_command(label="Save Counting Lines", command=self._save_counting_lines)
        tools_menu.add_command(label="Save Chair Config", command=self._save_chair_config)
        tools_menu.add_separator()
        tools_menu.add_command(label="Open Dashboard in Browser", command=self._open_dashboard)
        menubar.add_cascade(label="Tools", menu=tools_menu)

        # Help menu
        help_menu = tk.Menu(menubar, tearoff=0, bg=BG_CARD, fg=TEXT_PRIMARY,
                            activebackground=ACCENT_CYAN, activeforeground="#000")
        help_menu.add_command(label="About", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.root.config(menu=menubar)

    def _update_clock(self):
        """Update the header clock."""
        now = datetime.now().strftime("%I:%M:%S %p")
        self._clock_label.configure(text=now)
        self.root.after(1000, self._update_clock)

    # ─────────────────────────────────────────────
    # PIPELINE CONTROL
    # ─────────────────────────────────────────────

    def start_pipeline(self):
        """Start the detection pipeline in a background thread."""
        if self._pipeline_running:
            return

        # Apply current settings
        self.settings_panel.apply_to_config()

        self._stop_event.clear()
        self._pipeline_thread = threading.Thread(
            target=self._run_pipeline,
            daemon=True, name="detection-pipeline"
        )
        self._pipeline_running = True
        self._pipeline_thread.start()

        self.status_bar.set_running(True)
        logger.info("Pipeline started from GUI.")

    def stop_pipeline(self):
        """Stop the detection pipeline."""
        if not self._pipeline_running:
            return

        self._stop_event.set()
        self._pipeline_running = False
        self.status_bar.set_running(False)
        logger.info("Pipeline stop requested.")

    def _run_pipeline(self):
        """
        Background thread: runs the detection → tracking → counting loop.
        Stores results for the UI thread to read.
        """
        try:
            # ── Initialize modules ──
            source = config.VIDEO_SOURCE
            try:
                source = int(source)
            except (ValueError, TypeError):
                pass

            self._stream = VideoStream(source=source)
            self._detector = PersonDetector()
            self._tracker = CentroidTracker()

            # Get frame dimensions
            test_frame = None
            for _ in range(config.FRAME_SKIP + 1):
                test_frame = self._stream.read()
                if test_frame is not None:
                    break

            if test_frame is not None:
                frame_height = test_frame.shape[0]
                frame_width = test_frame.shape[1]
            else:
                frame_height = 480
                frame_width = 640

            self._counter = LineCrossingCounter(frame_height=frame_height, frame_width=frame_width)

            self._chair_detector = None
            if config.CHAIR_DETECTION_ENABLED:
                self._chair_detector = ChairDetector()

            self._storage = LocalStorage()

            # Optional Firebase
            self._firebase_storage = None
            if config.FIREBASE_ENABLED:
                try:
                    from storage.firebase_storage import FirebaseStorage
                    self._firebase_storage = FirebaseStorage()
                    if not self._firebase_storage.is_available():
                        self._firebase_storage = None
                except Exception as e:
                    logger.warning(f"Firebase init failed: {e}")

            # ── Optional: Start Flask dashboard ──
            if config.DASHBOARD_AUTOSTART:
                try:
                    from dashboard.app import start_dashboard, set_storage
                    set_storage(self._storage)
                    dash_thread = threading.Thread(
                        target=start_dashboard,
                        kwargs={"host": "0.0.0.0", "port": config.DASHBOARD_PORT},
                        daemon=True, name="dashboard-thread"
                    )
                    dash_thread.start()
                    logger.info(f"Dashboard: http://localhost:{config.DASHBOARD_PORT}")
                except Exception as e:
                    logger.warning(f"Dashboard start failed: {e}")

            logger.info(f"Pipeline initialized. Source: {source}")

            # ── Main loop ──
            last_save_time = time.time()
            fps_start = time.time()
            fps_count = 0

            while not self._stop_event.is_set() and self._stream.is_opened():
                frame = self._stream.read()
                if frame is None:
                    if self._stream.total_frames > 0:
                        remaining = self._stream.total_frames - self._stream.get_frame_count()
                        if remaining <= 0:
                            logger.info("End of video file.")
                            break
                    continue

                fps_count += 1

                # ── Detect ──
                detections = self._detector.detect(frame)

                tracked_objects = {}
                bboxes = {}
                entries, exits = 0, 0

                if config.ENABLE_TRACKING:
                    tracked_objects = self._tracker.update(detections)
                    bboxes = self._tracker.get_bboxes()
                    entries, exits = self._counter.update(tracked_objects)
                else:
                    for i, det in enumerate(detections):
                        bboxes[i] = det[:4]

                counts = self._counter.get_counts()

                # ── Chair detection ──
                chair_count = 0
                if config.CHAIR_DETECTION_ENABLED and self._chair_detector:
                    newly_counted = self._chair_detector.update(bboxes)
                    chair_count = self._chair_detector.get_counts()

                    if newly_counted:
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

                total_customers = entries + chair_count

                # ── Update dashboard live data ──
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
                except Exception:
                    pass

                # ── Store frame data for UI ──
                with self._frame_lock:
                    self._current_frame = frame.copy()
                    self._current_tracked = dict(tracked_objects)
                    self._current_bboxes = dict(bboxes)

                # ── FPS ──
                now = time.time()
                elapsed = now - fps_start
                if elapsed >= 1.0:
                    self._fps = fps_count / elapsed
                    fps_count = 0
                    fps_start = now

                self._frame_count += 1

                # ── Periodic save ──
                if config.ENABLE_TRACKING and now - last_save_time >= config.SAVE_INTERVAL:
                    self._storage.save_count(
                        entries=entries, exits=exits,
                        chair_count=chair_count,
                        total_customers=total_customers
                    )
                    if self._firebase_storage:
                        self._firebase_storage.save_count(
                            entries=entries, exits=exits,
                            chair_count=chair_count,
                            total_customers=total_customers
                        )
                    last_save_time = now

        except Exception as e:
            logger.error(f"Pipeline error: {e}", exc_info=True)
            err_msg = f"Error: {e}"
            self.root.after(0, lambda: self.status_bar.set_error(err_msg))

        finally:
            # ── Cleanup ──
            if self._counter and config.ENABLE_TRACKING:
                counts = self._counter.get_counts()
                chair_cnt = self._chair_detector.get_counts() if self._chair_detector else 0
                tot_cust = counts["entered"] + chair_cnt
                if self._storage:
                    self._storage.save_count(
                        entries=counts["entered"],
                        exits=counts["exited"],
                        chair_count=chair_cnt,
                        total_customers=tot_cust
                    )
                if self._firebase_storage:
                    self._firebase_storage.save_count(
                        entries=counts["entered"],
                        exits=counts["exited"],
                        chair_count=chair_cnt,
                        total_customers=tot_cust
                    )

            if self._stream:
                self._stream.release()

            self._pipeline_running = False
            self.root.after(0, lambda: self.status_bar.set_running(False))
            logger.info("Pipeline thread exited.")

    def _check_log_queue(self):
        """Periodically process any logs enqueued by background threads or standard streams."""
        try:
            for _ in range(100):
                if self._log_queue.empty():
                    break
                level, text = self._log_queue.get_nowait()
                if hasattr(self, "terminal_panel") and self.terminal_panel:
                    self.terminal_panel.log_message(level, text)
                self._log_queue.task_done()
        except Exception:
            pass
        finally:
            self.root.after(50, self._check_log_queue)

    # ─────────────────────────────────────────────
    # UI UPDATE LOOP
    # ─────────────────────────────────────────────

    def _update_ui(self):
        """
        Periodic UI update — called from the main thread via after().
        Pulls the latest frame from the pipeline thread and updates canvas.
        """
        if self._pipeline_running:
            with self._frame_lock:
                frame = self._current_frame
                tracked = self._current_tracked.copy() if self._current_tracked else {}
                bboxes = self._current_bboxes.copy() if self._current_bboxes else {}

            if frame is not None:
                # Get counting lines for overlay
                lines = self._counter.get_lines() if self._counter else []
                # Get chair zones
                chair_zones = self._chair_detector.get_zones() if self._chair_detector else []
                chair_states = self._chair_detector.get_states() if self._chair_detector else {}

                self.camera_panel.update_frame(
                    frame, tracked, bboxes,
                    lines, chair_zones, chair_states
                )

                # Update status bar
                self.status_bar.update_fps(self._fps)
                self.status_bar.update_frame_count(self._frame_count)

                counts = self._counter.get_counts() if self._counter else {}
                chair_count = self._chair_detector.get_counts() if self._chair_detector else 0
                self.status_bar.update_counts(
                    entered=counts.get("entered", 0),
                    exited=counts.get("exited", 0),
                    inside=counts.get("inside", 0),
                    chairs=chair_count,
                    total=counts.get("entered", 0) + chair_count
                )

                # Refresh chair list in settings
                if self._chair_detector:
                    self.settings_panel.refresh_chairs_list(
                        self._chair_detector.get_zones(),
                        self._chair_detector.get_states()
                    )

        # Schedule next update (~30 FPS UI refresh)
        self.root.after(33, self._update_ui)

    # ─────────────────────────────────────────────
    # COUNTING LINES MANAGEMENT
    # ─────────────────────────────────────────────

    def _load_counting_lines(self):
        """Load counting lines from JSON and update the settings panel."""
        lines_path = config.COUNTING_LINES_PATH
        if os.path.exists(lines_path):
            try:
                with open(lines_path, "r") as f:
                    lines = json.load(f)
                self._counting_lines = lines
            except Exception as e:
                logger.warning(f"Failed to load counting lines: {e}")
                self._counting_lines = self._default_lines()
        else:
            self._counting_lines = self._default_lines()
            self._save_counting_lines()

        self.settings_panel.refresh_lines_list(self._counting_lines)

    def _default_lines(self):
        """Return default counting lines config."""
        return [{
            "id": 1,
            "name": "Main Entrance",
            "y_position": 0.5,
            "direction": "both",
            "color": "#f59e0b",
            "movement_threshold": 20,
            "enabled": True
        }]

    def _save_counting_lines(self):
        """Save counting lines to JSON."""
        try:
            with open(config.COUNTING_LINES_PATH, "w") as f:
                json.dump(self._counting_lines, f, indent=4)
            logger.info(f"Saved {len(self._counting_lines)} counting lines.")
        except Exception as e:
            logger.error(f"Failed to save counting lines: {e}")

    def add_counting_line(self, name, position, orientation="horizontal", direction="both"):
        """Add a new counting line."""
        new_id = 1
        if self._counting_lines:
            new_id = max(l["id"] for l in self._counting_lines) + 1

        line = {
            "id": new_id,
            "name": name or f"Line {new_id}",
            "orientation": orientation,
            "direction": direction,
            "color": "#f59e0b",
            "movement_threshold": int(self.settings_panel.get_setting("movement_threshold") or 20),
            "enabled": True
        }
        if orientation == "horizontal":
            line["y_position"] = position
        else:
            line["x_position"] = position

        self._counting_lines.append(line)
        self._save_counting_lines()
        self.settings_panel.refresh_lines_list(self._counting_lines)

        # Update running counter
        if self._counter:
            self._counter.load_lines(self._counting_lines)

        logger.info(f"Added {orientation} counting line: {name} at {position:.0%}")

    def remove_line(self, line_id):
        """Remove a counting line by ID."""
        self._counting_lines = [l for l in self._counting_lines if l["id"] != line_id]
        self._save_counting_lines()
        self.settings_panel.refresh_lines_list(self._counting_lines)
        if self._counter:
            self._counter.load_lines(self._counting_lines)

    def clear_all_lines(self):
        """Remove all counting lines."""
        self._counting_lines = []
        self._save_counting_lines()
        self.settings_panel.refresh_lines_list(self._counting_lines)
        if self._counter:
            self._counter.load_lines(self._counting_lines)

    def rename_line(self, line_id, new_name):
        """Rename a counting line."""
        for line in self._counting_lines:
            if line["id"] == line_id:
                line["name"] = new_name
                break
        self._save_counting_lines()
        self.settings_panel.refresh_lines_list(self._counting_lines)

    def cycle_line_direction(self, line_id):
        """Cycle direction: both → entry → exit → both."""
        directions = ["both", "entry", "exit"]
        for line in self._counting_lines:
            if line["id"] == line_id:
                idx = directions.index(line.get("direction", "both"))
                line["direction"] = directions[(idx + 1) % 3]
                break
        self._save_counting_lines()
        self.settings_panel.refresh_lines_list(self._counting_lines)
        if self._counter:
            self._counter.load_lines(self._counting_lines)

    def toggle_line_enabled(self, line_id):
        """Toggle the enabled state of a counting line."""
        for line in self._counting_lines:
            if line["id"] == line_id:
                line["enabled"] = not line.get("enabled", True)
                break
        self._save_counting_lines()
        self.settings_panel.refresh_lines_list(self._counting_lines)
        if self._counter:
            self._counter.load_lines(self._counting_lines)

    # ─────────────────────────────────────────────
    # CHAIR ZONES MANAGEMENT
    # ─────────────────────────────────────────────

    def add_chair_zone(self, x1, y1, x2, y2):
        """Add a new chair zone."""
        if self._chair_detector is None:
            self._chair_detector = ChairDetector()
        self._chair_detector.add_zone(x1, y1, x2, y2)
        self._refresh_chair_list()

    def remove_chair_zone(self, zone_id):
        """Remove a chair zone by ID."""
        if self._chair_detector:
            self._chair_detector.zones = [
                z for z in self._chair_detector.zones if z["id"] != zone_id
            ]
            self._chair_detector._init_states()
            self._chair_detector.save_config()
            self._refresh_chair_list()

    def clear_all_chairs(self):
        """Remove all chair zones."""
        if self._chair_detector:
            self._chair_detector.clear_zones()
            self._chair_detector.save_config()
        self._refresh_chair_list()

    def _refresh_chair_list(self):
        """Refresh the chair zones list in settings."""
        if self._chair_detector:
            self.settings_panel.refresh_chairs_list(
                self._chair_detector.get_zones(),
                self._chair_detector.get_states()
            )
        else:
            # Load from file if detector not yet initialized
            if os.path.exists(config.CHAIR_CONFIG_PATH):
                try:
                    with open(config.CHAIR_CONFIG_PATH, "r") as f:
                        zones = json.load(f)
                    self.settings_panel.refresh_chairs_list(zones)
                except Exception:
                    self.settings_panel.refresh_chairs_list([])
            else:
                self.settings_panel.refresh_chairs_list([])

    def _save_chair_config(self):
        """Save chair config from menu."""
        if self._chair_detector:
            self._chair_detector.save_config()
            messagebox.showinfo("Saved", "Chair configuration saved.")
        else:
            messagebox.showinfo("Info", "No chair detector active.")

    # ─────────────────────────────────────────────
    # MISC ACTIONS
    # ─────────────────────────────────────────────

    def _restore_streams(self):
        """Restore original stdout and stderr streams and logging handlers."""
        if hasattr(self, "_stdout_original"):
            sys.stdout = self._stdout_original
        if hasattr(self, "_stderr_original"):
            sys.stderr = self._stderr_original
        if hasattr(self, "_log_handler"):
            logging.getLogger().removeHandler(self._log_handler)

    def reconnect_source(self):
        """Reconnect to the video source."""
        if self._pipeline_running:
            self.stop_pipeline()
            self.root.after(500, self.start_pipeline)
        else:
            self.start_pipeline()

    def _apply_settings(self):
        """Apply current settings to config."""
        self.settings_panel.apply_to_config()
        messagebox.showinfo("Settings", "Settings applied to config.")

    def _reset_counters(self):
        """Reset all counters."""
        if messagebox.askyesno("Reset", "Reset all counters?"):
            if self._counter:
                self._counter.reset()
            if self._tracker:
                self._tracker.reset()
            if self._chair_detector:
                self._chair_detector.reset()
            logger.info("All counters reset from GUI.")

    def _open_dashboard(self):
        """Open the web dashboard in the default browser."""
        import webbrowser
        webbrowser.open(f"http://localhost:{config.DASHBOARD_PORT}")

    def _show_about(self):
        """Show About dialog."""
        messagebox.showinfo(
            "About Salon AI",
            "Salon AI Monitoring System\n\n"
            "Lightweight • Modular • Production-Ready\n\n"
            "Features:\n"
            "  • YOLOv8 person detection\n"
            "  • Multi-line crossing counter\n"
            "  • Chair-based customer tracking\n"
            "  • Firebase cloud storage\n"
            "  • Real-time web dashboard"
        )

    def _on_close(self):
        """Handle window close — stop pipeline and exit."""
        self._restore_streams()
        if self._pipeline_running:
            self.stop_pipeline()
            # Give pipeline thread a moment to clean up
            self.root.after(500, self._force_close)
        else:
            self.root.destroy()

    def _force_close(self):
        """Force close after pipeline stop."""
        self._restore_streams()
        self.root.destroy()

    def run(self):
        """Start the Tkinter main loop."""
        self.root.mainloop()
