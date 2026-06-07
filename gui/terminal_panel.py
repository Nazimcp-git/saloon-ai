"""
Salon AI — Terminal & System Logs Panel
=======================================
A custom Tkinter widget that embeds a terminal console directly in the GUI.
Redirects stdout and stderr thread-safely to display log messages and status updates.
"""

import os
import sys
import queue
import logging
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime

from gui.theme import (
    BG_PRIMARY, BG_SECONDARY, BG_CARD, BG_INPUT, BG_HOVER, BORDER_GLASS,
    TEXT_PRIMARY, TEXT_SECONDARY, TEXT_MUTED,
    ACCENT_BLUE, ACCENT_CYAN, ACCENT_GREEN, ACCENT_ORANGE, ACCENT_RED,
    FONT_MONO, FONT_BODY, FONT_SMALL, FONT_STATUS
)

logger = logging.getLogger("salon_ai")


class RedirectedStream:
    """
    A file-like object that intercepts writes to stdout/stderr and puts them into a queue.
    Also writes them to the original stream to maintain terminal output.
    """
    def __init__(self, q, stream_name, original_stream):
        self.q = q
        self.stream_name = stream_name
        self.original_stream = original_stream
        self._line_buffer = ""

    def write(self, text):
        # Print to actual terminal/shell
        if self.original_stream:
            self.original_stream.write(text)
            
        self._line_buffer += text
        while "\n" in self._line_buffer:
            line, self._line_buffer = self._line_buffer.split("\n", 1)
            self._enqueue_line(line + "\n")

    def _enqueue_line(self, line):
        # Determine log level
        level = "STDOUT" if self.stream_name == "stdout" else "STDERR"
        
        # Parse typical Python logging formats in line to color-code
        if "[INFO]" in line or "INFO:" in line:
            level = "INFO"
        elif "[WARNING]" in line or "WARNING:" in line:
            level = "WARNING"
        elif "[ERROR]" in line or "ERROR:" in line:
            level = "ERROR"
        elif "[CRITICAL]" in line or "CRITICAL:" in line:
            level = "CRITICAL"
        elif "[DEBUG]" in line or "DEBUG:" in line:
            level = "DEBUG"
        elif "Traceback" in line or "Exception" in line or ("Error" in line and self.stream_name == "stderr"):
            level = "ERROR"
            
        self.q.put((level, line))

    def flush(self):
        if self.original_stream:
            self.original_stream.flush()


class LogQueueHandler(logging.Handler):
    """
    A logging handler that redirects log records to a queue thread-safely.
    """
    def __init__(self, q):
        super().__init__()
        self.q = q

    def emit(self, record):
        try:
            msg = self.format(record)
            self.q.put((record.levelname, msg + "\n"))
        except Exception:
            self.handleError(record)


class TerminalPanel(ttk.Frame):
    """
    Togglable panel containing a scrolling console terminal.
    Displays thread-safe captured log outputs, standard output, and standard error.
    """
    def __init__(self, parent, app_ref=None, **kwargs):
        super().__init__(parent, style="TFrame", **kwargs)
        self.app_ref = app_ref
        self.all_logs = []
        
        self._build_ui()

    def _build_ui(self):
        # ── Header / Controls ──
        header = ttk.Frame(self, style="Secondary.TFrame", padding=(8, 4))
        header.pack(fill=tk.X)

        # Title
        ttk.Label(
            header, text="🖥️  Terminal Console",
            style="Status.TLabel", foreground=ACCENT_CYAN
        ).pack(side=tk.LEFT, padx=4)

        # Status Light / Soft Indicator
        self._status_label = ttk.Label(
            header, text="  │  Logs Connected",
            style="Muted.TLabel"
        )
        self._status_label.pack(side=tk.LEFT)

        # Autoscroll
        self._autoscroll_var = tk.BooleanVar(value=True)
        autoscroll_chk = ttk.Checkbutton(
            header, text="Autoscroll",
            variable=self._autoscroll_var,
            style="TCheckbutton"
        )
        autoscroll_chk.pack(side=tk.RIGHT, padx=10)

        # Export Button
        export_btn = ttk.Button(
            header, text="💾 Export Log",
            style="Ghost.TButton",
            command=self.export_log
        )
        export_btn.pack(side=tk.RIGHT, padx=4)

        # Clear Button
        clear_btn = ttk.Button(
            header, text="🗑️ Clear",
            style="Ghost.TButton",
            command=self.clear_log
        )
        clear_btn.pack(side=tk.RIGHT, padx=4)

        # Filter Dropdown
        ttk.Label(header, text="Filter:", style="Muted.TLabel").pack(side=tk.RIGHT, padx=(10, 2))
        
        self._filter_var = tk.StringVar(value="All")
        filter_combo = ttk.Combobox(
            header, textvariable=self._filter_var,
            values=["All", "INFO", "WARNING", "ERROR"],
            width=8, state="readonly"
        )
        filter_combo.pack(side=tk.RIGHT, padx=4)
        filter_combo.bind("<<ComboboxSelected>>", self._on_filter_change)

        # ── Separator ──
        sep = tk.Frame(self, height=1, bg=BORDER_GLASS)
        sep.pack(fill=tk.X)

        # ── Terminal Log Text Area ──
        text_frame = ttk.Frame(self, style="TFrame")
        text_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=(4, 8))

        # Text widget
        self.text_widget = tk.Text(
            text_frame,
            bg=BG_INPUT, fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            font=FONT_MONO, relief=tk.FLAT,
            borderwidth=0, padx=8, pady=8,
            state=tk.DISABLED
        )
        self.text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Scrollbar
        scrollbar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL, style="Vertical.TScrollbar", command=self.text_widget.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.text_widget.configure(yscrollcommand=scrollbar.set)

        # Configure tags for log levels
        self.text_widget.tag_configure("DEBUG", foreground=TEXT_MUTED)
        self.text_widget.tag_configure("INFO", foreground="#a5f3fc")       # Bright cyan-ish
        self.text_widget.tag_configure("STDOUT", foreground=TEXT_PRIMARY)   # Off-white
        self.text_widget.tag_configure("WARNING", foreground=ACCENT_ORANGE) # Amber/Yellow
        self.text_widget.tag_configure("ERROR", foreground=ACCENT_RED)      # Soft red
        self.text_widget.tag_configure("CRITICAL", foreground=ACCENT_RED, font=(FONT_MONO[0], FONT_MONO[1], "bold"))
        self.text_widget.tag_configure("STDERR", foreground=ACCENT_RED)     # Soft red

    def log_message(self, level, text):
        """
        Record a log message, store it, and insert it if it matches the current filter.
        Called from the main thread thread-safely.
        """
        self.all_logs.append((level, text))
        
        # Prevent runaway memory consumption by capping at 2000 entries
        if len(self.all_logs) > 2000:
            self.all_logs = self.all_logs[-1500:]
            
        if self._should_display(level):
            self.text_widget.configure(state=tk.NORMAL)
            self.text_widget.insert(tk.END, text, level)
            
            # Clamp display count in the widget itself to preserve performance
            num_lines = float(self.text_widget.index('end-1c')).split('.')[0]
            if int(num_lines) > 2000:
                self.text_widget.delete('1.0', '500.0')
                
            self.text_widget.configure(state=tk.DISABLED)
            
            if self._autoscroll_var.get():
                self.text_widget.see(tk.END)

    def _should_display(self, level):
        curr_filter = self._filter_var.get()
        if curr_filter == "All":
            return True
        if curr_filter == "INFO":
            return level in ["INFO", "WARNING", "ERROR", "CRITICAL", "STDOUT", "STDERR"]
        if curr_filter == "WARNING":
            return level in ["WARNING", "ERROR", "CRITICAL", "STDERR"]
        if curr_filter == "ERROR":
            return level in ["ERROR", "CRITICAL", "STDERR"]
        return True

    def _on_filter_change(self, event=None):
        """Refresh the visible text when the filter dropdown changes."""
        self.text_widget.configure(state=tk.NORMAL)
        self.text_widget.delete("1.0", tk.END)
        for level, text in self.all_logs:
            if self._should_display(level):
                self.text_widget.insert(tk.END, text, level)
        self.text_widget.configure(state=tk.DISABLED)
        if self._autoscroll_var.get():
            self.text_widget.see(tk.END)

    def clear_log(self):
        """Clears the console buffer."""
        self.all_logs.clear()
        self.text_widget.configure(state=tk.NORMAL)
        self.text_widget.delete("1.0", tk.END)
        self.text_widget.configure(state=tk.DISABLED)

    def export_log(self):
        """Saves current logs to a text file."""
        file_path = filedialog.asksaveasfilename(
            defaultextension=".log",
            filetypes=[("Log Files", "*.log"), ("Text Files", "*.txt"), ("All Files", "*.*")],
            title="Export Terminal Logs"
        )
        if file_path:
            try:
                with open(file_path, "w", encoding="utf-8") as f:
                    for level, text in self.all_logs:
                        f.write(text)
                messagebox.showinfo("Export Successful", f"Logs saved to:\n{file_path}")
            except Exception as e:
                messagebox.showerror("Export Error", f"Failed to save logs to file:\n{e}")
