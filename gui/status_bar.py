"""
Salon AI — Status Bar Widget
==============================
Bottom status bar showing FPS, frame counts, pipeline status,
and redesigned modern color-coded statistics pills.
"""

import tkinter as tk
from tkinter import ttk

from gui.theme import (
    BG_SECONDARY, BG_CARD, BORDER_GLASS,
    TEXT_PRIMARY, TEXT_SECONDARY, TEXT_MUTED,
    ACCENT_CYAN, ACCENT_GREEN, ACCENT_RED, ACCENT_ORANGE, ACCENT_PURPLE,
    FONT_STATUS, FONT_SMALL, FONT_TINY, FONT_BODY
)


class StatusBar(ttk.Frame):
    """
    Bottom status bar for the main application window.

    Displays:
        - Pipeline status (Running / Stopped / Error)
        - FPS counter
        - Frame count
        - Redesigned pill-badge counters for live counts
        - Start/Stop button
    """

    def __init__(self, parent, on_start=None, on_stop=None, **kwargs):
        """
        Initialize the status bar.

        Args:
            parent: Parent tkinter widget.
            on_start: Callback when Start button is clicked.
            on_stop: Callback when Stop button is clicked.
        """
        super().__init__(parent, style="Secondary.TFrame", **kwargs)

        self._on_start = on_start
        self._on_stop = on_stop
        self._is_running = False

        # Variables for count labels
        self._entered_var = tk.StringVar(value="0")
        self._exited_var = tk.StringVar(value="0")
        self._inside_var = tk.StringVar(value="0")
        self._chairs_var = tk.StringVar(value="0")
        self._total_var = tk.StringVar(value="0")

        self._build_ui()

    def _build_ui(self):
        """Construct all status bar widgets."""
        # Main container with border on top
        self.configure(padding=(12, 6))

        # ── Left: Pipeline Status & Perf ──
        left_frame = ttk.Frame(self, style="Secondary.TFrame")
        left_frame.pack(side=tk.LEFT, fill=tk.Y)

        self._status_indicator = tk.Canvas(
            left_frame, width=10, height=10,
            bg=BG_SECONDARY, highlightthickness=0
        )
        self._status_indicator.pack(side=tk.LEFT, padx=(4, 6))
        self._status_dot = self._status_indicator.create_oval(
            1, 1, 9, 9, fill=ACCENT_RED, outline=""
        )

        self._status_label = ttk.Label(
            left_frame, text="Stopped",
            style="Status.TLabel"
        )
        self._status_label.pack(side=tk.LEFT, padx=(0, 12))

        # ── Separator ──
        sep1 = tk.Frame(left_frame, width=1, height=18, bg=BORDER_GLASS)
        sep1.pack(side=tk.LEFT, padx=6)

        # ── FPS ──
        self._fps_label = ttk.Label(
            left_frame, text="FPS: —",
            style="Status.TLabel"
        )
        self._fps_label.pack(side=tk.LEFT, padx=(0, 12))

        # ── Separator ──
        sep2 = tk.Frame(left_frame, width=1, height=18, bg=BORDER_GLASS)
        sep2.pack(side=tk.LEFT, padx=6)

        # ── Frame Count ──
        self._frame_label = ttk.Label(
            left_frame, text="Frames: 0",
            style="Muted.TLabel"
        )
        self._frame_label.pack(side=tk.LEFT, padx=(0, 12))

        # ── Center: Counts Summary Badges (Pills) ──
        center_frame = ttk.Frame(self, style="Secondary.TFrame")
        center_frame.pack(side=tk.LEFT, expand=True, fill=tk.BOTH, padx=16)

        self._counts_container = ttk.Frame(center_frame, style="Secondary.TFrame")
        self._counts_container.pack(anchor=tk.CENTER)

        # Helper to create a count pill
        def create_pill(parent, label, value_var, style_name):
            pill = ttk.Frame(parent, style="Card.TFrame", padding=(8, 4))
            pill.pack(side=tk.LEFT, padx=4)
            
            lbl = ttk.Label(pill, text=label, style="CardMuted.TLabel")
            lbl.pack(side=tk.LEFT, padx=(2, 2))
            
            val = ttk.Label(pill, textvariable=value_var, style=f"{style_name}.TLabel")
            val.pack(side=tk.LEFT, padx=(2, 2))
            return pill

        create_pill(self._counts_container, "Entered:", self._entered_var, "Green")
        create_pill(self._counts_container, "Exited:", self._exited_var, "Red")
        create_pill(self._counts_container, "Inside:", self._inside_var, "Cyan")
        create_pill(self._counts_container, "Chairs:", self._chairs_var, "Orange")
        create_pill(self._counts_container, "Total Today:", self._total_var, "Purple")

        # ── Right: Start/Stop Button ──
        right_frame = ttk.Frame(self, style="Secondary.TFrame")
        right_frame.pack(side=tk.RIGHT, fill=tk.Y)

        self._toggle_btn = ttk.Button(
            right_frame, text="▶  Start", style="Success.TButton",
            command=self._toggle_pipeline, width=12
        )
        self._toggle_btn.pack(side=tk.RIGHT, padx=(8, 0))

    def _toggle_pipeline(self):
        """Handle start/stop button click."""
        if self._is_running:
            if self._on_stop:
                self._on_stop()
        else:
            if self._on_start:
                self._on_start()

    def set_running(self, is_running):
        """
        Update the status bar to reflect pipeline state.

        Args:
            is_running (bool): True if pipeline is active.
        """
        self._is_running = is_running

        if is_running:
            self._status_indicator.itemconfigure(self._status_dot, fill=ACCENT_GREEN)
            self._status_label.configure(text="Running", foreground=ACCENT_GREEN)
            self._toggle_btn.configure(text="■  Stop", style="Danger.TButton")
        else:
            self._status_indicator.itemconfigure(self._status_dot, fill=ACCENT_RED)
            self._status_label.configure(text="Stopped", foreground=ACCENT_RED)
            self._toggle_btn.configure(text="▶  Start", style="Success.TButton")

    def set_error(self, message="Error"):
        """Show error state in status bar."""
        self._is_running = False
        self._status_indicator.itemconfigure(self._status_dot, fill=ACCENT_ORANGE)
        self._status_label.configure(text=message, foreground=ACCENT_ORANGE)
        self._toggle_btn.configure(text="▶  Start", style="Success.TButton")

    def update_fps(self, fps):
        """Update the FPS display."""
        self._fps_label.configure(text=f"FPS: {fps:.1f}")

    def update_frame_count(self, count):
        """Update the frame count display."""
        self._frame_label.configure(text=f"Frames: {count}")

    def update_counts(self, entered=0, exited=0, inside=0, chairs=0, total=0):
        """
        Update the live counts summary.

        Args:
            entered: Total entries
            exited: Total exits
            inside: Currently inside
            chairs: Chair-based customers
            total: Total customers (all methods)
        """
        self._entered_var.set(str(entered))
        self._exited_var.set(str(exited))
        self._inside_var.set(str(inside))
        self._chairs_var.set(str(chairs))
        self._total_var.set(str(total))
