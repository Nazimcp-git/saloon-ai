"""
Salon AI — Camera Preview Panel
==================================
Canvas widget that displays the live camera feed and allows
interactive drawing of horizontal/vertical counting lines and chair zones.

Modes:
    - NORMAL: Display camera feed with overlays
    - DRAW_LINE_HORIZ: Click-and-drag to place a horizontal counting line
    - DRAW_LINE_VERT: Click-and-drag to place a vertical counting line
    - DRAW_CHAIR: Click-and-drag to draw a rectangular chair zone
"""

import tkinter as tk
from tkinter import ttk, simpledialog
import cv2
import numpy as np
from PIL import Image, ImageTk

from gui.theme import (
    BG_PRIMARY, BG_SECONDARY, BG_CARD, BORDER_GLASS,
    TEXT_PRIMARY, TEXT_SECONDARY, TEXT_MUTED,
    ACCENT_CYAN, ACCENT_GREEN, ACCENT_RED, ACCENT_ORANGE, ACCENT_PURPLE,
    LINE_ENTRY_COLOR, LINE_EXIT_COLOR, LINE_BOTH_COLOR,
    FONT_BODY, FONT_SMALL, FONT_TINY, FONT_STATUS
)


class CameraPanel(ttk.Frame):
    """
    Camera preview canvas with interactive overlay drawing.

    Displays the live camera feed from the detection pipeline
    and draws bounding boxes, counting lines, and chair zones.
    Users can interactively draw new counting lines and chair zones.
    """

    # Drawing modes
    MODE_NORMAL = "normal"
    MODE_DRAW_LINE_HORIZ = "draw_line_horiz"
    MODE_DRAW_LINE_VERT = "draw_line_vert"
    MODE_DRAW_CHAIR = "draw_chair"

    def __init__(self, parent, app_ref=None, **kwargs):
        """
        Args:
            parent: Parent widget.
            app_ref: Reference to the main SalonAIApp.
        """
        super().__init__(parent, style="TFrame", **kwargs)
        self.app_ref = app_ref

        self._mode = self.MODE_NORMAL
        self._canvas_width = 640
        self._canvas_height = 480
        self._frame_width = 640
        self._frame_height = 480
        self._scale_x = 1.0
        self._scale_y = 1.0
        self._x_offset = 0
        self._y_offset = 0

        # Drawing state
        self._draw_start = None
        self._draw_current = None
        self._temp_item = None

        # Current photo image reference (must keep reference to prevent GC)
        self._photo = None

        self._build_ui()

    def _build_ui(self):
        """Build the camera preview panel."""
        # ── Mode indicator bar ──
        self._mode_bar = ttk.Frame(self, style="Secondary.TFrame")
        self._mode_bar.pack(fill=tk.X)

        self._mode_label = ttk.Label(
            self._mode_bar, text="  📷  Camera Preview",
            style="Status.TLabel", padding=(8, 4)
        )
        self._mode_label.pack(side=tk.LEFT)

        self._mode_hint = ttk.Label(
            self._mode_bar, text="",
            style="Muted.TLabel", padding=(8, 4)
        )
        self._mode_hint.pack(side=tk.RIGHT)

        # ── Canvas border frame for professional look ──
        self.canvas_border = tk.Frame(self, bg=BORDER_GLASS, bd=1)
        self.canvas_border.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        # ── Canvas ──
        self._canvas = tk.Canvas(
            self.canvas_border, width=self._canvas_width, height=self._canvas_height,
            bg="#070b19", highlightthickness=0, cursor="crosshair"
        )
        self._canvas.pack(fill=tk.BOTH, expand=True)

        # Draw "No Signal" placeholder
        self._draw_no_signal()

        # ── Bind mouse events ──
        self._canvas.bind("<Button-1>", self._on_mouse_down)
        self._canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self._canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self._canvas.bind("<Button-3>", self._on_right_click)
        self._canvas.bind("<Configure>", self._on_resize)
        self._canvas.bind("<Escape>", self._cancel_draw)
        self._canvas.bind("<Key-Escape>", self._cancel_draw)

        # Make canvas focusable for key events
        self._canvas.focus_set()

    def _draw_no_signal(self):
        """Draw 'No Signal' placeholder on the canvas."""
        self._canvas.delete("all")
        cx = self._canvas_width // 2
        cy = self._canvas_height // 2

        self._canvas.create_text(
            cx, cy - 20, text="📷", font=("Segoe UI", 40),
            fill=TEXT_MUTED, tags="placeholder"
        )
        self._canvas.create_text(
            cx, cy + 30, text="No Camera Signal",
            font=("Segoe UI", 14, "bold"), fill=TEXT_MUTED, tags="placeholder"
        )
        self._canvas.create_text(
            cx, cy + 55, text="Click ▶ Start to begin",
            font=("Segoe UI", 10), fill=TEXT_MUTED, tags="placeholder"
        )

    def _on_resize(self, event):
        """Handle canvas resize — update dimensions."""
        self._canvas_width = event.width
        self._canvas_height = event.height

    # ─────────────────────────────────────────────
    # MODE MANAGEMENT
    # ─────────────────────────────────────────────

    def set_mode(self, mode):
        """
        Set the interaction mode.

        Args:
            mode: One of MODE_NORMAL, MODE_DRAW_LINE_HORIZ, MODE_DRAW_LINE_VERT, MODE_DRAW_CHAIR.
        """
        self._mode = mode
        self._draw_start = None
        self._draw_current = None
        self._canvas.focus_set()

        if mode == self.MODE_DRAW_LINE_HORIZ:
            self._mode_label.configure(text="  ✏️  DRAW HORIZ. LINE MODE", foreground=ACCENT_CYAN)
            self._mode_hint.configure(
                text="Click and drag horizontally to place a horizontal counting line  │  Right-click to cancel"
            )
            self._canvas.configure(cursor="sb_v_double_arrow")

        elif mode == self.MODE_DRAW_LINE_VERT:
            self._mode_label.configure(text="  ✏️  DRAW VERT. LINE MODE", foreground=ACCENT_CYAN)
            self._mode_hint.configure(
                text="Click and drag vertically to place a vertical counting line  │  Right-click to cancel"
            )
            self._canvas.configure(cursor="sb_h_double_arrow")

        elif mode == self.MODE_DRAW_CHAIR:
            self._mode_label.configure(text="  ✏️  DRAW CHAIR ZONE", foreground=ACCENT_ORANGE)
            self._mode_hint.configure(
                text="Click and drag to draw a rectangular chair zone  │  Right-click to cancel"
            )
            self._canvas.configure(cursor="cross")

        else:
            self._mode_label.configure(text="  📷  Camera Preview", foreground=TEXT_PRIMARY)
            self._mode_hint.configure(text="")
            self._canvas.configure(cursor="crosshair")

    # ─────────────────────────────────────────────
    # MOUSE EVENTS
    # ─────────────────────────────────────────────

    def _on_mouse_down(self, event):
        """Handle mouse button press."""
        if self._mode == self.MODE_NORMAL:
            return

        self._draw_start = (event.x, event.y)
        self._draw_current = (event.x, event.y)

    def _on_mouse_drag(self, event):
        """Handle mouse drag — update temporary drawing."""
        if self._mode == self.MODE_NORMAL or self._draw_start is None:
            return

        self._draw_current = (event.x, event.y)

        # Remove previous temporary item
        if self._temp_item:
            self._canvas.delete(self._temp_item)

        if self._mode == self.MODE_DRAW_LINE_HORIZ:
            # Draw a horizontal line at the current Y
            y = event.y
            self._temp_item = self._canvas.create_line(
                0, y, self._canvas_width, y,
                fill=ACCENT_CYAN, width=2, dash=(8, 4),
                tags="temp_draw"
            )
            # Show Y position label
            self._canvas.delete("temp_label")
            # Calculate line relative to video image box
            y_rel = y - self._y_offset
            rendered_h = self._frame_height * self._scale_y
            pct = y_rel / max(rendered_h, 1)
            pct = max(0.0, min(1.0, pct))
            self._canvas.create_text(
                10, y - 12, text=f"Y: {pct:.0%}",
                fill=ACCENT_CYAN, anchor=tk.W,
                font=("Segoe UI", 9, "bold"), tags="temp_label"
            )

        elif self._mode == self.MODE_DRAW_LINE_VERT:
            # Draw a vertical line at the current X
            x = event.x
            self._temp_item = self._canvas.create_line(
                x, 0, x, self._canvas_height,
                fill=ACCENT_CYAN, width=2, dash=(8, 4),
                tags="temp_draw"
            )
            # Show X position label
            self._canvas.delete("temp_label")
            # Calculate line relative to video image box
            x_rel = x - self._x_offset
            rendered_w = self._frame_width * self._scale_x
            pct = x_rel / max(rendered_w, 1)
            pct = max(0.0, min(1.0, pct))
            self._canvas.create_text(
                x + 8, 15, text=f"X: {pct:.0%}",
                fill=ACCENT_CYAN, anchor=tk.W,
                font=("Segoe UI", 9, "bold"), tags="temp_label"
            )

        elif self._mode == self.MODE_DRAW_CHAIR:
            # Draw a rectangle
            x1, y1 = self._draw_start
            x2, y2 = event.x, event.y
            self._temp_item = self._canvas.create_rectangle(
                x1, y1, x2, y2,
                outline=ACCENT_ORANGE, width=2, dash=(6, 3),
                tags="temp_draw"
            )

    def _on_mouse_up(self, event):
        """Handle mouse button release — finalize drawing."""
        if self._mode == self.MODE_NORMAL or self._draw_start is None:
            return

        # Clean up temporary drawings
        self._canvas.delete("temp_draw")
        self._canvas.delete("temp_label")
        self._temp_item = None

        if self._mode in [self.MODE_DRAW_LINE_HORIZ, self.MODE_DRAW_LINE_VERT]:
            is_horiz = (self._mode == self.MODE_DRAW_LINE_HORIZ)
            pos = event.y if is_horiz else event.x
            offset = self._y_offset if is_horiz else self._x_offset
            rendered_dim = (self._frame_height * self._scale_y) if is_horiz else (self._frame_width * self._scale_x)

            pos_rel = pos - offset
            fraction = pos_rel / max(rendered_dim, 1)
            fraction = max(0.05, min(0.95, fraction))

            # Ask for line name
            name = simpledialog.askstring(
                "Line Name", f"Enter a name for this {'horizontal' if is_horiz else 'vertical'} counting line:",
                initialvalue="Line",
                parent=self
            )
            if name is None:
                name = "Line"

            # Ask for direction
            direction = self._ask_direction(orientation="horizontal" if is_horiz else "vertical")

            if self.app_ref:
                self.app_ref.add_counting_line(
                    name=name,
                    position=fraction,
                    orientation="horizontal" if is_horiz else "vertical",
                    direction=direction
                )

            self.set_mode(self.MODE_NORMAL)

        elif self._mode == self.MODE_DRAW_CHAIR:
            x1, y1 = self._draw_start
            x2, y2 = event.x, event.y

            # Ignore tiny boxes (accidental clicks)
            if abs(x2 - x1) < 20 or abs(y2 - y1) < 20:
                self._draw_start = None
                return

            # Convert canvas coords to frame coords (subtracting centering offsets first)
            x1_rel = min(x1, x2) - self._x_offset
            y1_rel = min(y1, y2) - self._y_offset
            x2_rel = max(x1, x2) - self._x_offset
            y2_rel = max(y1, y2) - self._y_offset

            # Clamp coordinates to the actual rendered image dimensions
            rendered_w = self._frame_width * self._scale_x
            rendered_h = self._frame_height * self._scale_y

            x1_rel = max(0.0, min(rendered_w, x1_rel))
            y1_rel = max(0.0, min(rendered_h, y1_rel))
            x2_rel = max(0.0, min(rendered_w, x2_rel))
            y2_rel = max(0.0, min(rendered_h, y2_rel))

            fx1 = int(x1_rel / self._scale_x)
            fy1 = int(y1_rel / self._scale_y)
            fx2 = int(x2_rel / self._scale_x)
            fy2 = int(y2_rel / self._scale_y)

            if self.app_ref:
                self.app_ref.add_chair_zone(fx1, fy1, fx2, fy2)

            self.set_mode(self.MODE_NORMAL)

        self._draw_start = None
        self._draw_current = None

    def _on_right_click(self, event):
        """Cancel drawing on right-click."""
        if self._mode != self.MODE_NORMAL:
            self._cancel_draw(event)

    def _cancel_draw(self, event=None):
        """Cancel the current drawing operation."""
        self._canvas.delete("temp_draw")
        self._canvas.delete("temp_label")
        self._temp_item = None
        self._draw_start = None
        self._draw_current = None
        self.set_mode(self.MODE_NORMAL)

    def _ask_direction(self, orientation="horizontal"):
        """Show a simple direction chooser dialog."""
        dialog = tk.Toplevel(self)
        dialog.title("Line Direction")
        dialog.geometry("280x180")
        dialog.configure(bg=BG_PRIMARY)
        dialog.transient(self)
        dialog.grab_set()

        result = tk.StringVar(value="both")

        ttk.Label(dialog, text="Select counting direction:",
                  style="TLabel").pack(padx=16, pady=(16, 8))

        if orientation == "horizontal":
            options = [
                ("both", "↕  Both (Entry + Exit)"),
                ("entry", "↓  Entry Only (Top → Bottom)"),
                ("exit", "↑  Exit Only (Bottom → Top)")
            ]
        else:
            options = [
                ("both", "↔  Both (Left + Right)"),
                ("entry", "→  Entry Only (Left → Right)"),
                ("exit", "←  Exit Only (Right → Left)")
            ]

        for value, text in options:
            ttk.Radiobutton(
                dialog, text=text, variable=result, value=value,
                style="TRadiobutton"
            ).pack(padx=24, pady=2, anchor=tk.W)

        def confirm():
            dialog.destroy()

        ttk.Button(dialog, text="Confirm", style="Accent.TButton",
                   command=confirm).pack(pady=12)

        dialog.wait_window()
        return result.get()

    # ─────────────────────────────────────────────
    # FRAME RENDERING
    # ─────────────────────────────────────────────

    def update_frame(self, frame, tracked_objects=None, bboxes=None,
                     lines=None, chair_zones=None, chair_states=None):
        """
        Update the canvas with a new camera frame and overlays.

        Args:
            frame: BGR numpy array from OpenCV.
            tracked_objects: {id: (cx, cy)} from tracker.
            bboxes: {id: (x1, y1, x2, y2)} from tracker.
            lines: List of counting line configs.
            chair_zones: List of chair zone dicts.
            chair_states: Dict of chair states.
        """
        if frame is None:
            return

        self._frame_height, self._frame_width = frame.shape[:2]

        # Calculate scale factors
        self._scale_x = self._canvas_width / max(self._frame_width, 1)
        self._scale_y = self._canvas_height / max(self._frame_height, 1)

        # Determine uniform scale to maintain aspect ratio
        scale = min(self._scale_x, self._scale_y)
        new_w = int(self._frame_width * scale)
        new_h = int(self._frame_height * scale)

        # Update scale factors based on actual rendered size
        self._scale_x = new_w / max(self._frame_width, 1)
        self._scale_y = new_h / max(self._frame_height, 1)

        # Convert BGR → RGB and resize
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb_frame = cv2.resize(rgb_frame, (new_w, new_h))

        # Convert to PIL Image → PhotoImage
        pil_image = Image.fromarray(rgb_frame)
        self._photo = ImageTk.PhotoImage(pil_image)

        # Clear canvas and draw frame
        self._canvas.delete("all")

        # Center the image on canvas
        self._x_offset = (self._canvas_width - new_w) // 2
        self._y_offset = (self._canvas_height - new_h) // 2

        self._canvas.create_image(
            self._x_offset, self._y_offset, image=self._photo, anchor=tk.NW
        )

        # ── Draw overlays ──
        settings = self.app_ref.settings_panel if self.app_ref else None

        show_bboxes = True
        show_centroids = True
        show_lines = True
        show_chairs = True
        show_labels = True

        if settings:
            show_bboxes = settings.get_setting("show_bboxes") if settings.get_setting("show_bboxes") is not None else True
            show_centroids = settings.get_setting("show_centroids") if settings.get_setting("show_centroids") is not None else True
            show_lines = settings.get_setting("show_lines") if settings.get_setting("show_lines") is not None else True
            show_chairs = settings.get_setting("show_chairs") if settings.get_setting("show_chairs") is not None else True
            show_labels = settings.get_setting("show_labels") if settings.get_setting("show_labels") is not None else True

        # Draw counting lines
        if show_lines and lines:
            self._draw_counting_lines(lines, self._x_offset, self._y_offset, new_w, new_h)

        # Draw chair zones
        if show_chairs and chair_zones:
            self._draw_chair_zones(chair_zones, chair_states, self._x_offset, self._y_offset)

        # Draw bounding boxes and centroids
        if tracked_objects and (show_bboxes or show_centroids):
            self._draw_tracked_objects(
                tracked_objects, bboxes, lines,
                self._x_offset, self._y_offset,
                show_bboxes, show_centroids, show_labels
            )

    def _draw_counting_lines(self, lines, x_off, y_off, w, h):
        """Draw counting lines on the canvas."""
        for line in lines:
            if not line.get("enabled", True):
                continue

            orientation = line.get("orientation", "horizontal")
            direction = line.get("direction", "both")
            name = line.get("name", f"Line {line['id']}")

            # Color based on direction
            if direction == "entry":
                color = LINE_ENTRY_COLOR
            elif direction == "exit":
                color = LINE_EXIT_COLOR
            else:
                color = LINE_BOTH_COLOR

            if orientation == "horizontal":
                y_pix = int(line["y_position"] * self._frame_height * self._scale_y) + y_off
                # Line
                self._canvas.create_line(
                    x_off, y_pix, x_off + w, y_pix,
                    fill=color, width=2, tags="overlay"
                )

                # Label
                self._canvas.create_text(
                    x_off + 8, y_pix - 10,
                    text=f"{name} ({direction.upper()})",
                    fill=color, anchor=tk.W,
                    font=("Segoe UI", 8, "bold"), tags="overlay"
                )

                # Direction arrows
                arrow_x = x_off + w - 40
                if direction in ["entry", "both"]:
                    self._canvas.create_line(
                        arrow_x, y_pix - 16, arrow_x, y_pix + 16,
                        fill=LINE_ENTRY_COLOR, width=2, arrow=tk.LAST,
                        tags="overlay"
                    )
                if direction in ["exit", "both"]:
                    ax = arrow_x - 20 if direction == "both" else arrow_x
                    self._canvas.create_line(
                        ax, y_pix + 16, ax, y_pix - 16,
                        fill=LINE_EXIT_COLOR, width=2, arrow=tk.LAST,
                        tags="overlay"
                    )
            else:
                # Vertical Line
                x_pix = int(line["x_position"] * self._frame_width * self._scale_x) + x_off
                # Line
                self._canvas.create_line(
                    x_pix, y_off, x_pix, y_off + h,
                    fill=color, width=2, tags="overlay"
                )

                # Label
                self._canvas.create_text(
                    x_pix + 8, y_off + 15,
                    text=f"{name} ({direction.upper()})",
                    fill=color, anchor=tk.W,
                    font=("Segoe UI", 8, "bold"), tags="overlay"
                )

                # Direction arrows
                arrow_y = y_off + h - 40
                if direction in ["entry", "both"]:
                    self._canvas.create_line(
                        x_pix - 16, arrow_y, x_pix + 16, arrow_y,
                        fill=LINE_ENTRY_COLOR, width=2, arrow=tk.LAST,
                        tags="overlay"
                    )
                if direction in ["exit", "both"]:
                    ay = arrow_y - 20 if direction == "both" else arrow_y
                    self._canvas.create_line(
                        x_pix + 16, ay, x_pix - 16, ay,
                        fill=LINE_EXIT_COLOR, width=2, arrow=tk.LAST,
                        tags="overlay"
                    )

    def _draw_chair_zones(self, zones, states, x_off, y_off):
        """Draw chair zones on the canvas."""
        import time

        for zone in zones:
            zid = zone["id"]
            x1 = int(zone["x1"] * self._scale_x) + x_off
            y1 = int(zone["y1"] * self._scale_y) + y_off
            x2 = int(zone["x2"] * self._scale_x) + x_off
            y2 = int(zone["y2"] * self._scale_y) + y_off

            # Color coding
            color = ACCENT_RED
            status_text = "EMPTY"
            if states and zid in states:
                s = states[zid]
                if s.get("counted"):
                    color = ACCENT_GREEN
                    status_text = "COUNTED"
                elif s.get("occupied"):
                    color = ACCENT_ORANGE
                    elapsed = int(time.time() - s["timer_started"]) if s.get("timer_started") else 0
                    status_text = f"OCCUPIED ({elapsed}s)"

            self._canvas.create_rectangle(
                x1, y1, x2, y2,
                outline=color, width=2, tags="overlay"
            )
            self._canvas.create_text(
                x1 + 4, y1 - 8,
                text=f"Chair {zid}: {status_text}",
                fill=color, anchor=tk.W,
                font=("Segoe UI", 8, "bold"), tags="overlay"
            )

    def _draw_tracked_objects(self, tracked_objects, bboxes, lines,
                               x_off, y_off,
                               show_bboxes, show_centroids, show_labels):
        """Draw bounding boxes, IDs, and centroids for tracked objects."""
        # Get all horizontal line Y positions for color coding
        line_ys = []
        if lines:
            for line in lines:
                if line.get("enabled", True) and line.get("orientation", "horizontal") == "horizontal":
                    line_ys.append(line["y_position"] * self._frame_height)

        for obj_id, (cx, cy) in tracked_objects.items():
            # Scale coordinates
            scx = int(cx * self._scale_x) + x_off
            scy = int(cy * self._scale_y) + y_off

            # Determine color based on position relative to first line
            if line_ys:
                color = ACCENT_GREEN if cy > line_ys[0] else ACCENT_CYAN
            else:
                color = ACCENT_GREEN

            # Bounding box
            if show_bboxes and bboxes and obj_id in bboxes:
                bbox = bboxes[obj_id]
                bx1 = int(bbox[0] * self._scale_x) + x_off
                by1 = int(bbox[1] * self._scale_y) + y_off
                bx2 = int(bbox[2] * self._scale_x) + x_off
                by2 = int(bbox[3] * self._scale_y) + y_off

                self._canvas.create_rectangle(
                    bx1, by1, bx2, by2,
                    outline=color, width=2, tags="overlay"
                )

                if show_labels:
                    self._canvas.create_text(
                        bx1 + 4, by1 - 6,
                        text=f"ID:{obj_id}",
                        fill=color, anchor=tk.W,
                        font=("Segoe UI", 8, "bold"), tags="overlay"
                    )

            # Centroid
            if show_centroids:
                r = 4
                self._canvas.create_oval(
                    scx - r, scy - r, scx + r, scy + r,
                    fill=ACCENT_RED, outline="", tags="overlay"
                )

    def show_no_signal(self):
        """Show the 'No Signal' placeholder."""
        self._draw_no_signal()
