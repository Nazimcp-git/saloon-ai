"""
Salon AI — Settings Panel (Tabbed)
=====================================
Right-side panel with 7 tabs for configuring all system parameters.
Changes are applied immediately to the running config module.
"""

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json

import config
from gui.theme import (
    BG_PRIMARY, BG_CARD, BG_SECONDARY, BG_INPUT, BORDER_GLASS,
    TEXT_PRIMARY, TEXT_SECONDARY, TEXT_MUTED,
    ACCENT_CYAN, ACCENT_GREEN, ACCENT_RED, ACCENT_ORANGE,
    FONT_BODY, FONT_SMALL, FONT_SUBHEADING, FONT_TINY
)


class SettingsPanel(ttk.Frame):
    """
    Tabbed settings panel for configuring the Salon AI system.

    Tabs:
        1. Video Source
        2. Detection
        3. Counting Lines
        4. Tracking
        5. Chair Detection
        6. Storage & Firebase
        7. Display
    """

    def __init__(self, parent, app_ref=None, **kwargs):
        """
        Args:
            parent: Parent widget.
            app_ref: Reference to the main SalonAIApp for callbacks.
        """
        super().__init__(parent, style="TFrame", **kwargs)
        self.app_ref = app_ref

        # Track tkinter variables for settings
        self._vars = {}

        self._build_ui()

    def _build_ui(self):
        """Build the tabbed notebook with all settings tabs."""
        # Header
        header = ttk.Frame(self, style="TFrame")
        header.pack(fill=tk.X, padx=12, pady=(12, 6))
        ttk.Label(header, text="⚙  Settings", style="Heading.TLabel").pack(
            side=tk.LEFT
        )

        # Notebook
        self._notebook = ttk.Notebook(self)
        self._notebook.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        # Build each tab
        self._build_video_tab()
        self._build_detection_tab()
        self._build_lines_tab()
        self._build_tracking_tab()
        self._build_chair_tab()
        self._build_storage_tab()
        self._build_display_tab()
        self._build_terminal_tab()

    # ─────────────────────────────────────────────
    # HELPER: Create a scrollable tab frame
    # ─────────────────────────────────────────────

    def _create_tab(self, title):
        """Create a scrollable tab frame and add it to the notebook."""
        outer = ttk.Frame(self._notebook, style="TFrame")
        self._notebook.add(outer, text=f"  {title}  ")

        canvas = tk.Canvas(outer, bg=BG_PRIMARY, highlightthickness=0)
        scrollbar = ttk.Scrollbar(outer, orient=tk.VERTICAL, command=canvas.yview)

        inner = ttk.Frame(canvas, style="TFrame")
        inner.bind("<Configure>",
                    lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Mousewheel scrolling
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind("<Enter>",
                    lambda e: canvas.bind_all("<MouseWheel>", _on_mousewheel))
        canvas.bind("<Leave>",
                    lambda e: canvas.unbind_all("<MouseWheel>"))

        return inner

    def _add_section_header(self, parent, text):
        """Add a styled section header label."""
        frame = ttk.Frame(parent, style="TFrame")
        frame.pack(fill=tk.X, pady=(16, 4), padx=12)
        ttk.Label(frame, text=text, style="Subheading.TLabel").pack(
            side=tk.LEFT
        )
        sep = tk.Frame(frame, height=1, bg=BORDER_GLASS)
        sep.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(10, 0), pady=1)

    def _add_field(self, parent, label, widget_type="entry", var_name=None,
                   default=None, options=None, from_=None, to=None,
                   increment=1, width=None, command=None):
        """
        Add a labeled input field.

        Returns the variable associated with the field.
        """
        frame = ttk.Frame(parent, style="TFrame")
        frame.pack(fill=tk.X, padx=12, pady=4)

        ttk.Label(frame, text=label, style="TLabel", width=22, anchor=tk.W).pack(
            side=tk.LEFT
        )

        if widget_type == "entry":
            var = tk.StringVar(value=str(default) if default is not None else "")
            entry = ttk.Entry(frame, textvariable=var, width=width or 28)
            entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
            if command:
                var.trace_add("write", lambda *_: command())

        elif widget_type == "spinbox":
            var = tk.StringVar(value=str(default) if default is not None else "0")
            spinbox = ttk.Spinbox(
                frame, from_=from_ or 0, to=to or 100,
                increment=increment, textvariable=var, width=width or 10,
                command=command
            )
            spinbox.pack(side=tk.LEFT)

        elif widget_type == "combobox":
            var = tk.StringVar(value=str(default) if default is not None else "")
            combo = ttk.Combobox(
                frame, textvariable=var, values=options or [],
                state="readonly", width=width or 20
            )
            combo.pack(side=tk.LEFT)
            if command:
                combo.bind("<<ComboboxSelected>>", lambda e: command())

        elif widget_type == "checkbox":
            var = tk.BooleanVar(value=bool(default))
            check = ttk.Checkbutton(frame, variable=var, text="",
                                    command=command)
            check.pack(side=tk.LEFT)

        elif widget_type == "scale":
            var = tk.DoubleVar(value=float(default) if default is not None else 0.0)
            scale_frame = ttk.Frame(frame, style="TFrame")
            scale_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

            val_label = ttk.Label(scale_frame, text=f"{var.get():.2f}",
                                  style="TLabel", width=6)
            val_label.pack(side=tk.RIGHT, padx=(4, 0))

            scale = ttk.Scale(
                scale_frame, from_=from_ or 0.0, to=to or 1.0,
                variable=var, orient=tk.HORIZONTAL,
                command=lambda v: (
                    val_label.configure(text=f"{float(v):.2f}"),
                    command() if command else None
                )
            )
            scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        else:
            var = tk.StringVar(value="")

        if var_name:
            self._vars[var_name] = var

        return var

    def _add_browse_field(self, parent, label, var_name, default="",
                          filetypes=None, is_directory=False):
        """Add a file/directory browser field."""
        frame = ttk.Frame(parent, style="TFrame")
        frame.pack(fill=tk.X, padx=12, pady=4)

        ttk.Label(frame, text=label, style="TLabel", width=22, anchor=tk.W).pack(
            side=tk.LEFT
        )

        var = tk.StringVar(value=str(default))
        self._vars[var_name] = var

        entry = ttk.Entry(frame, textvariable=var, width=22)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))

        def browse():
            if is_directory:
                path = filedialog.askdirectory(initialdir=default)
            else:
                path = filedialog.askopenfilename(
                    initialdir=os.path.dirname(default) if default else ".",
                    filetypes=filetypes or [("All Files", "*.*")]
                )
            if path:
                var.set(path)

        ttk.Button(frame, text="Browse", style="Ghost.TButton",
                   command=browse).pack(side=tk.LEFT)

        return var

    # ─────────────────────────────────────────────
    # TAB 1: VIDEO SOURCE
    # ─────────────────────────────────────────────

    def _build_video_tab(self):
        tab = self._create_tab("Video")

        self._add_section_header(tab, "Video Source")

        self._add_field(
            tab, "Source:", widget_type="entry",
            var_name="video_source", default=config.VIDEO_SOURCE
        )

        # Info text
        info = ttk.Label(
            tab,
            text="  Webcam: 0, 1, 2...  │  File: path/to/video.mp4  │  RTSP: rtsp://...",
            style="Muted.TLabel"
        )
        info.pack(fill=tk.X, padx=12, pady=(0, 8))

        # Browse button for video files
        browse_frame = ttk.Frame(tab, style="TFrame")
        browse_frame.pack(fill=tk.X, padx=12, pady=4)

        def browse_video():
            path = filedialog.askopenfilename(
                filetypes=[
                    ("Video Files", "*.mp4 *.avi *.mkv *.mov *.mjpg"),
                    ("All Files", "*.*")
                ]
            )
            if path:
                self._vars["video_source"].set(path)

        ttk.Button(browse_frame, text="📂  Browse Video File",
                   style="Ghost.TButton", command=browse_video).pack(
            side=tk.LEFT
        )

        ttk.Button(browse_frame, text="🔄  Reconnect",
                   style="Ghost.TButton",
                   command=self._reconnect_source).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        self._add_section_header(tab, "Performance")

        self._add_field(
            tab, "Frame Skip:", widget_type="spinbox",
            var_name="frame_skip", default=config.FRAME_SKIP,
            from_=1, to=30
        )

        self._add_field(
            tab, "Resize Width:", widget_type="spinbox",
            var_name="resize_width", default=config.RESIZE_WIDTH,
            from_=160, to=1920, increment=80
        )

    def _reconnect_source(self):
        """Signal the app to reconnect to the video source."""
        if self.app_ref:
            self.app_ref.reconnect_source()

    # ─────────────────────────────────────────────
    # TAB 2: DETECTION
    # ─────────────────────────────────────────────

    def _build_detection_tab(self):
        tab = self._create_tab("Detection")

        self._add_section_header(tab, "YOLO Model")

        self._add_field(
            tab, "Model:", widget_type="combobox",
            var_name="yolo_model", default=config.YOLO_MODEL,
            options=["yolov8n.pt", "yolov8s.pt", "yolov8m.pt"]
        )

        self._add_field(
            tab, "Confidence:", widget_type="scale",
            var_name="confidence", default=config.CONFIDENCE_THRESHOLD,
            from_=0.1, to=1.0
        )

        info = ttk.Label(
            tab,
            text="  Higher confidence → fewer detections but more accurate",
            style="Muted.TLabel"
        )
        info.pack(fill=tk.X, padx=12, pady=(0, 8))

    # ─────────────────────────────────────────────
    # TAB 3: COUNTING LINES
    # ─────────────────────────────────────────────

    def _build_lines_tab(self):
        tab = self._create_tab("Lines")

        self._add_section_header(tab, "Counting Lines")

        info = ttk.Label(
            tab,
            text="  Click '+ Horiz. Line' or '+ Vert. Line' then draw on the camera preview.",
            style="Muted.TLabel"
        )
        info.pack(fill=tk.X, padx=12, pady=(0, 8))

        # Buttons
        btn_frame = ttk.Frame(tab, style="TFrame")
        btn_frame.pack(fill=tk.X, padx=12, pady=4)

        ttk.Button(btn_frame, text="✚  Horiz. Line",
                   style="Accent.TButton",
                   command=self._start_draw_line_horiz).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(btn_frame, text="✚  Vert. Line",
                   style="Accent.TButton",
                   command=self._start_draw_line_vert).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(btn_frame, text="🗑  Clear All",
                   style="Danger.TButton",
                   command=self._clear_all_lines).pack(
            side=tk.LEFT
        )

        # Lines list (Treeview)
        tree_frame = ttk.Frame(tab, style="TFrame")
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

        self._lines_tree = ttk.Treeview(
            tree_frame,
            columns=("name", "position", "direction", "enabled"),
            show="headings", height=6
        )
        self._lines_tree.heading("name", text="Name")
        self._lines_tree.heading("position", text="Position")
        self._lines_tree.heading("direction", text="Direction")
        self._lines_tree.heading("enabled", text="Enabled")

        self._lines_tree.column("name", width=100)
        self._lines_tree.column("position", width=70)
        self._lines_tree.column("direction", width=70)
        self._lines_tree.column("enabled", width=60)

        self._lines_tree.pack(fill=tk.BOTH, expand=True)

        # Context menu for lines
        self._lines_menu = tk.Menu(self._lines_tree, tearoff=0,
                                   bg=BG_CARD, fg=TEXT_PRIMARY,
                                   activebackground=ACCENT_CYAN)
        self._lines_menu.add_command(label="Edit Name", command=self._edit_line_name)
        self._lines_menu.add_command(label="Change Direction", command=self._change_line_direction)
        self._lines_menu.add_command(label="Toggle Enabled", command=self._toggle_line_enabled)
        self._lines_menu.add_separator()
        self._lines_menu.add_command(label="Delete", command=self._delete_selected_line)

        self._lines_tree.bind("<Button-3>", self._show_line_context_menu)

        # Default movement threshold
        self._add_section_header(tab, "Defaults")
        self._add_field(
            tab, "Movement Threshold:", widget_type="spinbox",
            var_name="movement_threshold", default=20,
            from_=5, to=100
        )

    def _start_draw_line_horiz(self):
        """Switch camera canvas to horizontal line drawing mode."""
        if self.app_ref:
            self.app_ref.camera_panel.set_mode("draw_line_horiz")

    def _start_draw_line_vert(self):
        """Switch camera canvas to vertical line drawing mode."""
        if self.app_ref:
            self.app_ref.camera_panel.set_mode("draw_line_vert")

    def _clear_all_lines(self):
        """Clear all counting lines after confirmation."""
        if messagebox.askyesno("Clear Lines",
                               "Remove all counting lines?"):
            if self.app_ref:
                self.app_ref.clear_all_lines()

    def _show_line_context_menu(self, event):
        """Show right-click context menu for counting lines."""
        item = self._lines_tree.identify_row(event.y)
        if item:
            self._lines_tree.selection_set(item)
            self._lines_menu.post(event.x_root, event.y_root)

    def _edit_line_name(self):
        """Edit the name of the selected counting line."""
        selected = self._lines_tree.selection()
        if not selected:
            return
        item = selected[0]
        values = self._lines_tree.item(item, "values")
        current_name = values[0]

        dialog = tk.Toplevel(self)
        dialog.title("Edit Line Name")
        dialog.geometry("300x100")
        dialog.configure(bg=BG_PRIMARY)
        dialog.transient(self)
        dialog.grab_set()

        ttk.Label(dialog, text="Line Name:", style="TLabel").pack(
            padx=12, pady=(12, 4), anchor=tk.W
        )
        name_var = tk.StringVar(value=current_name)
        entry = ttk.Entry(dialog, textvariable=name_var, width=30)
        entry.pack(padx=12, fill=tk.X)
        entry.select_range(0, tk.END)
        entry.focus_set()

        def save():
            new_name = name_var.get().strip()
            if new_name and self.app_ref:
                line_id = self._lines_tree.item(item, "tags")[0]
                self.app_ref.rename_line(int(line_id), new_name)
            dialog.destroy()

        ttk.Button(dialog, text="Save", style="Accent.TButton",
                   command=save).pack(pady=8)
        entry.bind("<Return>", lambda e: save())

    def _change_line_direction(self):
        """Cycle the direction of the selected line."""
        selected = self._lines_tree.selection()
        if not selected or not self.app_ref:
            return
        item = selected[0]
        line_id = int(self._lines_tree.item(item, "tags")[0])
        self.app_ref.cycle_line_direction(line_id)

    def _toggle_line_enabled(self):
        """Toggle enabled state of the selected line."""
        selected = self._lines_tree.selection()
        if not selected or not self.app_ref:
            return
        item = selected[0]
        line_id = int(self._lines_tree.item(item, "tags")[0])
        self.app_ref.toggle_line_enabled(line_id)

    def _delete_selected_line(self):
        """Delete the selected counting line."""
        selected = self._lines_tree.selection()
        if not selected or not self.app_ref:
            return
        item = selected[0]
        line_id = int(self._lines_tree.item(item, "tags")[0])
        self.app_ref.remove_line(line_id)

    def refresh_lines_list(self, lines):
        """
        Refresh the lines treeview with updated data.

        Args:
            lines: List of line config dicts.
        """
        self._lines_tree.delete(*self._lines_tree.get_children())
        for line in lines:
            orientation = line.get("orientation", "horizontal")
            pos_val = line.get("y_position") if orientation == "horizontal" else line.get("x_position")
            pos_str = f"{pos_val:.0%}" if pos_val is not None else "—"
            self._lines_tree.insert(
                "", tk.END,
                values=(
                    line.get("name", f"Line {line['id']}"),
                    f"{orientation.capitalize()} ({pos_str})",
                    line.get("direction", "both"),
                    "✓" if line.get("enabled", True) else "✗"
                ),
                tags=(str(line["id"]),)
            )

    # ─────────────────────────────────────────────
    # TAB 4: TRACKING
    # ─────────────────────────────────────────────

    def _build_tracking_tab(self):
        tab = self._create_tab("Tracking")

        self._add_section_header(tab, "Object Tracking")

        self._add_field(
            tab, "Enable Tracking:", widget_type="checkbox",
            var_name="enable_tracking", default=config.ENABLE_TRACKING
        )

        self._add_field(
            tab, "Max Disappeared:", widget_type="spinbox",
            var_name="max_disappeared", default=config.MAX_DISAPPEARED,
            from_=5, to=200
        )

        info1 = ttk.Label(
            tab,
            text="  Consecutive frames before an object is deregistered",
            style="Muted.TLabel"
        )
        info1.pack(fill=tk.X, padx=12, pady=(0, 8))

        self._add_field(
            tab, "Max Match Distance:", widget_type="spinbox",
            var_name="max_match_distance", default=config.MAX_MATCH_DISTANCE,
            from_=10, to=500
        )

        info2 = ttk.Label(
            tab,
            text="  Max pixel distance to match a detection to existing track",
            style="Muted.TLabel"
        )
        info2.pack(fill=tk.X, padx=12, pady=(0, 8))

    # ─────────────────────────────────────────────
    # TAB 5: CHAIR DETECTION
    # ─────────────────────────────────────────────

    def _build_chair_tab(self):
        tab = self._create_tab("Chairs")

        self._add_section_header(tab, "Chair-Based Detection")

        self._add_field(
            tab, "Enable Chairs:", widget_type="checkbox",
            var_name="chair_enabled", default=config.CHAIR_DETECTION_ENABLED
        )

        self._add_field(
            tab, "Min Sitting Time (s):", widget_type="spinbox",
            var_name="chair_min_time", default=config.CHAIR_MIN_SITTING_TIME,
            from_=10, to=600, increment=10
        )

        # Buttons
        btn_frame = ttk.Frame(tab, style="TFrame")
        btn_frame.pack(fill=tk.X, padx=12, pady=8)

        ttk.Button(btn_frame, text="✚  Add Chair Zone",
                   style="Accent.TButton",
                   command=self._start_draw_chair).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(btn_frame, text="🗑  Clear All Zones",
                   style="Danger.TButton",
                   command=self._clear_chair_zones).pack(
            side=tk.LEFT
        )

        # Chair zones list
        tree_frame = ttk.Frame(tab, style="TFrame")
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=4)

        self._chairs_tree = ttk.Treeview(
            tree_frame,
            columns=("id", "position", "status"),
            show="headings", height=5
        )
        self._chairs_tree.heading("id", text="Zone ID")
        self._chairs_tree.heading("position", text="Coordinates")
        self._chairs_tree.heading("status", text="Status")

        self._chairs_tree.column("id", width=60)
        self._chairs_tree.column("position", width=140)
        self._chairs_tree.column("status", width=80)

        self._chairs_tree.pack(fill=tk.BOTH, expand=True)

        # Delete button for individual chair
        ttk.Button(tab, text="Delete Selected Zone",
                   style="Ghost.TButton",
                   command=self._delete_selected_chair).pack(
            padx=12, pady=4, anchor=tk.W
        )

    def _start_draw_chair(self):
        """Switch camera canvas to chair zone drawing mode."""
        if self.app_ref:
            self.app_ref.camera_panel.set_mode("draw_chair")

    def _clear_chair_zones(self):
        """Clear all chair zones."""
        if messagebox.askyesno("Clear Zones",
                               "Remove all chair zones?"):
            if self.app_ref:
                self.app_ref.clear_all_chairs()

    def _delete_selected_chair(self):
        """Delete the selected chair zone."""
        selected = self._chairs_tree.selection()
        if not selected or not self.app_ref:
            return
        item = selected[0]
        zone_id = int(self._chairs_tree.item(item, "values")[0])
        self.app_ref.remove_chair_zone(zone_id)

    def refresh_chairs_list(self, zones, states=None):
        """
        Refresh the chair zones treeview.

        Args:
            zones: List of chair zone dicts.
            states: Optional dict of zone states.
        """
        self._chairs_tree.delete(*self._chairs_tree.get_children())
        for zone in zones:
            zid = zone["id"]
            coords = f"({zone['x1']},{zone['y1']}) → ({zone['x2']},{zone['y2']})"
            status = "—"
            if states and zid in states:
                s = states[zid]
                if s.get("counted"):
                    status = "Counted"
                elif s.get("occupied"):
                    status = "Occupied"
                else:
                    status = "Empty"
            self._chairs_tree.insert(
                "", tk.END,
                values=(zid, coords, status)
            )

    # ─────────────────────────────────────────────
    # TAB 6: STORAGE & FIREBASE
    # ─────────────────────────────────────────────

    def _build_storage_tab(self):
        tab = self._create_tab("Storage")

        self._add_section_header(tab, "Local Storage")

        self._add_field(
            tab, "Save Interval (s):", widget_type="spinbox",
            var_name="save_interval", default=config.SAVE_INTERVAL,
            from_=5, to=300, increment=5
        )

        self._add_field(
            tab, "Data Directory:", widget_type="entry",
            var_name="data_dir", default=config.DATA_DIR
        )

        self._add_section_header(tab, "Firebase")

        self._add_field(
            tab, "Enable Firebase:", widget_type="checkbox",
            var_name="firebase_enabled", default=config.FIREBASE_ENABLED
        )

        self._add_field(
            tab, "Database URL:", widget_type="entry",
            var_name="firebase_db_url",
            default=getattr(config, "FIREBASE_DATABASE_URL", "")
        )

        self._add_browse_field(
            tab, "Key File:", var_name="firebase_key",
            default=config.FIREBASE_KEY_PATH,
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")]
        )

        self._add_field(
            tab, "Collection:", widget_type="entry",
            var_name="firebase_collection",
            default=config.FIREBASE_COLLECTION
        )

    # ─────────────────────────────────────────────
    # TAB 7: DISPLAY
    # ─────────────────────────────────────────────

    def _build_display_tab(self):
        tab = self._create_tab("Display")

        self._add_section_header(tab, "Overlay Options")

        self._add_field(
            tab, "Show Bounding Boxes:", widget_type="checkbox",
            var_name="show_bboxes", default=True
        )
        self._add_field(
            tab, "Show Centroids:", widget_type="checkbox",
            var_name="show_centroids", default=True
        )
        self._add_field(
            tab, "Show Counting Lines:", widget_type="checkbox",
            var_name="show_lines", default=True
        )
        self._add_field(
            tab, "Show Chair Zones:", widget_type="checkbox",
            var_name="show_chairs", default=True
        )
        self._add_field(
            tab, "Show Labels:", widget_type="checkbox",
            var_name="show_labels", default=True
        )

        self._add_section_header(tab, "Logging")

        self._add_field(
            tab, "Verbose Logging:", widget_type="checkbox",
            var_name="verbose", default=config.VERBOSE
        )

    # ─────────────────────────────────────────────
    # PUBLIC: Get/Set settings
    # ─────────────────────────────────────────────

    def get_setting(self, name):
        """Get the current value of a setting variable."""
        var = self._vars.get(name)
        if var is None:
            return None
        if isinstance(var, tk.BooleanVar):
            return var.get()
        elif isinstance(var, tk.DoubleVar):
            return var.get()
        else:
            return var.get()

    def apply_to_config(self):
        """
        Apply current GUI settings to the config module.
        Called before starting the pipeline or on Apply button.
        """
        # Video
        source = self.get_setting("video_source")
        if source is not None:
            try:
                config.VIDEO_SOURCE = int(source)
            except ValueError:
                config.VIDEO_SOURCE = source

        # Detection
        model = self.get_setting("yolo_model")
        if model:
            config.YOLO_MODEL = model

        conf = self.get_setting("confidence")
        if conf is not None:
            config.CONFIDENCE_THRESHOLD = float(conf)

        skip = self.get_setting("frame_skip")
        if skip is not None:
            config.FRAME_SKIP = int(skip)

        resize = self.get_setting("resize_width")
        if resize is not None:
            config.RESIZE_WIDTH = int(resize)

        # Tracking
        tracking = self.get_setting("enable_tracking")
        if tracking is not None:
            config.ENABLE_TRACKING = tracking

        max_dis = self.get_setting("max_disappeared")
        if max_dis is not None:
            config.MAX_DISAPPEARED = int(max_dis)

        max_dist = self.get_setting("max_match_distance")
        if max_dist is not None:
            config.MAX_MATCH_DISTANCE = int(max_dist)

        # Chair detection
        chair_en = self.get_setting("chair_enabled")
        if chair_en is not None:
            config.CHAIR_DETECTION_ENABLED = chair_en

        chair_time = self.get_setting("chair_min_time")
        if chair_time is not None:
            config.CHAIR_MIN_SITTING_TIME = int(chair_time)

        # Storage
        save_int = self.get_setting("save_interval")
        if save_int is not None:
            config.SAVE_INTERVAL = int(save_int)

        fb_en = self.get_setting("firebase_enabled")
        if fb_en is not None:
            config.FIREBASE_ENABLED = fb_en

        fb_key = self.get_setting("firebase_key")
        if fb_key:
            config.FIREBASE_KEY_PATH = fb_key

        fb_coll = self.get_setting("firebase_collection")
        if fb_coll:
            config.FIREBASE_COLLECTION = fb_coll

        fb_url = self.get_setting("firebase_db_url")
        if fb_url is not None:
            config.FIREBASE_DATABASE_URL = fb_url

        # Display
        verbose = self.get_setting("verbose")
        if verbose is not None:
            config.VERBOSE = verbose

    def _build_terminal_tab(self):
        """Build the Terminal tab frame and add it to the settings notebook."""
        tab = ttk.Frame(self._notebook, style="TFrame")
        self._notebook.add(tab, text="  Terminal  ")

        from gui.terminal_panel import TerminalPanel
        self.terminal_panel = TerminalPanel(tab, app_ref=self.app_ref)
        self.terminal_panel.pack(fill=tk.BOTH, expand=True)

        if self.app_ref:
            self.app_ref.terminal_panel = self.terminal_panel
