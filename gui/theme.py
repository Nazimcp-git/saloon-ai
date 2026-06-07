"""
Salon AI — Dark Theme Configuration
======================================
Defines color constants and ttk styles for a premium dark UI
that matches the existing web dashboard aesthetic.
"""

import tkinter as tk
from tkinter import ttk

# ─────────────────────────────────────────────
# COLOR PALETTE
# ─────────────────────────────────────────────

# Backgrounds
BG_PRIMARY = "#0a0e1a"
BG_SECONDARY = "#111827"
BG_CARD = "#1e293b"
BG_INPUT = "#0f172a"
BG_HOVER = "#334155"

# Text
TEXT_PRIMARY = "#f1f5f9"
TEXT_SECONDARY = "#94a3b8"
TEXT_MUTED = "#64748b"
TEXT_DARK = "#1e293b"

# Borders
BORDER_GLASS = "#1e293b"
BORDER_FOCUS = "#3b82f6"

# Accents
ACCENT_BLUE = "#3b82f6"
ACCENT_CYAN = "#06b6d4"
ACCENT_GREEN = "#10b981"
ACCENT_ORANGE = "#f59e0b"
ACCENT_RED = "#ef4444"
ACCENT_PURPLE = "#8b5cf6"

# Counting line default colors
LINE_ENTRY_COLOR = "#10b981"   # Green
LINE_EXIT_COLOR = "#ef4444"    # Red
LINE_BOTH_COLOR = "#f59e0b"    # Yellow/Orange

# Gradients (for canvas elements)
GRADIENT_CYAN = ["#06b6d4", "#0891b2"]
GRADIENT_PURPLE = ["#8b5cf6", "#7c3aed"]


# ─────────────────────────────────────────────
# FONT DEFINITIONS
# ─────────────────────────────────────────────

FONT_FAMILY = "Segoe UI"
FONT_HEADING = (FONT_FAMILY, 14, "bold")
FONT_SUBHEADING = (FONT_FAMILY, 11, "bold")
FONT_BODY = (FONT_FAMILY, 10)
FONT_SMALL = (FONT_FAMILY, 9)
FONT_TINY = (FONT_FAMILY, 8)
FONT_MONO = ("Consolas", 10)
FONT_STATUS = (FONT_FAMILY, 9, "bold")
FONT_LARGE_VALUE = (FONT_FAMILY, 18, "bold")


# ─────────────────────────────────────────────
# TTK STYLE APPLICATION
# ─────────────────────────────────────────────

def apply_dark_theme(root):
    """
    Apply the dark theme to a Tk root window and configure all ttk styles.

    Args:
        root: The tkinter.Tk root window.
    """
    root.configure(bg=BG_PRIMARY)

    style = ttk.Style(root)
    style.theme_use("clam")

    # ── General ──
    style.configure(".", background=BG_PRIMARY, foreground=TEXT_PRIMARY,
                    font=FONT_BODY, borderwidth=0)

    # ── TFrame ──
    style.configure("TFrame", background=BG_PRIMARY)
    style.configure("Card.TFrame", background=BG_CARD)
    style.configure("Secondary.TFrame", background=BG_SECONDARY)

    # ── TLabel ──
    style.configure("TLabel", background=BG_PRIMARY, foreground=TEXT_PRIMARY,
                    font=FONT_BODY)
    style.configure("Heading.TLabel", font=FONT_HEADING, foreground=ACCENT_CYAN)
    style.configure("Subheading.TLabel", font=FONT_SUBHEADING, foreground=TEXT_PRIMARY)
    style.configure("Muted.TLabel", foreground=TEXT_MUTED, font=FONT_SMALL)
    style.configure("Status.TLabel", font=FONT_STATUS)
    style.configure("Card.TLabel", background=BG_CARD, foreground=TEXT_PRIMARY)
    style.configure("CardMuted.TLabel", background=BG_CARD, foreground=TEXT_MUTED,
                    font=FONT_SMALL)
    style.configure("CardValue.TLabel", background=BG_CARD, foreground=ACCENT_CYAN,
                    font=FONT_LARGE_VALUE)
    style.configure("Green.TLabel", foreground=ACCENT_GREEN, font=FONT_STATUS)
    style.configure("Red.TLabel", foreground=ACCENT_RED, font=FONT_STATUS)
    style.configure("Orange.TLabel", foreground=ACCENT_ORANGE, font=FONT_STATUS)
    style.configure("Cyan.TLabel", foreground=ACCENT_CYAN, font=FONT_STATUS)
    style.configure("Purple.TLabel", foreground=ACCENT_PURPLE, font=FONT_STATUS)

    # ── TButton ──
    style.configure("TButton", background=ACCENT_BLUE, foreground=TEXT_PRIMARY,
                    font=FONT_BODY, padding=(12, 6), borderwidth=0)
    style.map("TButton",
              background=[("active", "#2563eb"), ("disabled", BG_HOVER)],
              foreground=[("disabled", TEXT_MUTED)])

    style.configure("Accent.TButton", background=ACCENT_CYAN, foreground=TEXT_DARK,
                    font=(FONT_FAMILY, 10, "bold"), padding=(14, 8))
    style.map("Accent.TButton",
              background=[("active", "#0891b2")])

    style.configure("Danger.TButton", background=ACCENT_RED, foreground=TEXT_PRIMARY,
                    font=FONT_BODY, padding=(12, 6))
    style.map("Danger.TButton",
              background=[("active", "#dc2626")])

    style.configure("Success.TButton", background=ACCENT_GREEN, foreground=TEXT_DARK,
                    font=(FONT_FAMILY, 10, "bold"), padding=(14, 8))
    style.map("Success.TButton",
              background=[("active", "#059669")])

    style.configure("Ghost.TButton", background=BG_SECONDARY, foreground=TEXT_SECONDARY,
                    padding=(10, 5))
    style.map("Ghost.TButton",
              background=[("active", BG_HOVER)],
              foreground=[("active", TEXT_PRIMARY)])

    # ── TEntry ──
    style.configure("TEntry", fieldbackground=BG_INPUT, foreground=TEXT_PRIMARY,
                    insertcolor=TEXT_PRIMARY, borderwidth=1, padding=6)
    style.map("TEntry",
              fieldbackground=[("focus", BG_SECONDARY)],
              bordercolor=[("focus", BORDER_FOCUS)])

    # ── TCombobox ──
    style.configure("TCombobox", fieldbackground=BG_INPUT, foreground=TEXT_PRIMARY,
                    background=BG_INPUT, selectbackground=ACCENT_BLUE,
                    selectforeground=TEXT_PRIMARY, padding=5)
    style.map("TCombobox",
              fieldbackground=[("readonly", BG_INPUT)],
              foreground=[("readonly", TEXT_PRIMARY)])

    # ── TSpinbox ──
    style.configure("TSpinbox", fieldbackground=BG_INPUT, foreground=TEXT_PRIMARY,
                    background=BG_INPUT, arrowcolor=TEXT_SECONDARY, padding=5)

    # ── TCheckbutton ──
    style.configure("TCheckbutton", background=BG_PRIMARY, foreground=TEXT_PRIMARY,
                    font=FONT_BODY, indicatorbackground=BG_INPUT,
                    indicatorforeground=ACCENT_CYAN)
    style.map("TCheckbutton",
              background=[("active", BG_PRIMARY)],
              indicatorbackground=[("selected", ACCENT_CYAN)])
    style.configure("Card.TCheckbutton", background=BG_CARD)
    style.map("Card.TCheckbutton", background=[("active", BG_CARD)])

    # ── TScale (Slider) ──
    style.configure("TScale", background=BG_PRIMARY, troughcolor=BG_INPUT,
                    sliderthickness=16)
    style.configure("Horizontal.TScale", background=BG_PRIMARY)

    # ── TNotebook (Tabs) ──
    style.configure("TNotebook", background=BG_PRIMARY, borderwidth=0)
    style.configure("TNotebook.Tab", background=BG_SECONDARY, foreground=TEXT_MUTED,
                    font=FONT_SMALL, padding=(14, 8), borderwidth=0)
    style.map("TNotebook.Tab",
              background=[("selected", BG_CARD)],
              foreground=[("selected", ACCENT_CYAN)],
              expand=[("selected", [0, 0, 0, 2])])

    # ── Treeview ──
    style.configure("Treeview", background=BG_SECONDARY, foreground=TEXT_PRIMARY,
                    fieldbackground=BG_SECONDARY, borderwidth=0, font=FONT_SMALL,
                    rowheight=28)
    style.configure("Treeview.Heading", background=BG_CARD, foreground=TEXT_SECONDARY,
                    font=(FONT_FAMILY, 9, "bold"), borderwidth=0)
    style.map("Treeview",
              background=[("selected", ACCENT_BLUE)],
              foreground=[("selected", TEXT_PRIMARY)])

    # ── TScrollbar ──
    style.configure("Vertical.TScrollbar", background=BG_SECONDARY,
                    troughcolor=BG_PRIMARY, arrowcolor=TEXT_MUTED,
                    borderwidth=0, width=10)

    # ── TLabelframe ──
    style.configure("TLabelframe", background=BG_CARD, foreground=TEXT_PRIMARY,
                    borderwidth=1, relief="solid")
    style.configure("TLabelframe.Label", background=BG_CARD, foreground=ACCENT_CYAN,
                    font=FONT_SUBHEADING)

    # ── TSeparator ──
    style.configure("TSeparator", background=BORDER_GLASS)

    # ── Progressbar ──
    style.configure("Horizontal.TProgressbar", background=ACCENT_CYAN,
                    troughcolor=BG_INPUT, borderwidth=0, thickness=6)

    # Configure root window
    root.option_add("*TCombobox*Listbox*Background", BG_INPUT)
    root.option_add("*TCombobox*Listbox*Foreground", TEXT_PRIMARY)
    root.option_add("*TCombobox*Listbox*selectBackground", ACCENT_BLUE)
    root.option_add("*TCombobox*Listbox*selectForeground", TEXT_PRIMARY)
