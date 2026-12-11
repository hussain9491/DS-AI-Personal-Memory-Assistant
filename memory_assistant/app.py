"""Tkinter user interface for the AI Personal Memory Assistant.

Clean, simple, modern layout:

* **Header** - app title + memory count + Gemini status.
* **Search bar** - keyword / natural-language query + Search + Ask AI.
* **Dashboard** (left) - all saved memories; click to view / edit.
* **Editor** (center top) - create new memories, edit + delete existing ones,
  category + tags, AI keyword extraction, clear feedback.
* **Search results** (center bottom) - matching memories + preview.
* **AI assistant** (right) - chat-style transcript; ask questions; summarize
  a memory; summarize related notes; extract key points.
* **Status bar** - success / error / info feedback for every operation.

Gemini calls run in background threads so the window stays responsive;
results are posted back to Tkinter's event loop safely with ``root.after``.
"""

from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from typing import Callable, TypeVar

from .ai_assistant import AIAssistant, AIUnavailable, EMPTY_RESULTS_MESSAGE
from .keywords import merge_keywords
from .memory_store import MemoryStore, default_storage_path
from .models import Memory, normalize_tags

T = TypeVar("T")

# ----------------------------------------------------------------------
# Theme
# ----------------------------------------------------------------------
BG = "#f5f6fb"             # soft app canvas
CARD = "#ffffff"           # elevated cards
ACCENT = "#635bff"         # modern indigo / violet
ACCENT_HOVER = "#4f46e5"
ACCENT_SOFT = "#eef0ff"
TEXT = "#172033"           # deep slate
MUTED = "#667085"
BORDER = "#e4e7ec"
SUCCESS = "#059669"
ERROR = "#d92d20"
FIELD = "#f8fafc"

FONT = "Segoe UI"
FONT_SEMIBOLD = "Segoe UI Semibold"

CARD_PAD = 14


def _apply_theme(root: tk.Tk) -> ttk.Style:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    # Base
    style.configure(".", font=(FONT, 10), background=BG, foreground=TEXT)
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Card.TLabel", background=CARD, foreground=TEXT)
    style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=(FONT, 9))
    style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=(FONT, 9))

    # Type hierarchy
    style.configure("Title.TLabel", background=BG, foreground=TEXT, font=(FONT, 20, "bold"))
    style.configure("Subtitle.TLabel", background=BG, foreground=MUTED, font=(FONT, 10))
    style.configure("Section.TLabel", background=CARD, foreground=TEXT, font=(FONT_SEMIBOLD, 12))
    style.configure("Status.TLabel", background=BG, foreground=MUTED, font=(FONT, 9))

    # Forms
    style.configure("TEntry", fieldbackground=FIELD, bordercolor=BORDER, padding=7)
    style.map("TEntry", bordercolor=[("focus", ACCENT)])
    style.configure("TCombobox", fieldbackground=FIELD, bordercolor=BORDER, padding=5)
    style.map("TCombobox", bordercolor=[("focus", ACCENT)])

    # Buttons
    style.configure("TButton", padding=(11, 7), background="#eef2f6", foreground=TEXT, borderwidth=0)
    style.map(
        "TButton",
        background=[("active", "#e2e8f0"), ("disabled", "#f3f4f6")],
        foreground=[("disabled", MUTED)],
    )
    style.configure("Accent.TButton", background=ACCENT, foreground="white", padding=(14, 8), borderwidth=0)
    style.map(
        "Accent.TButton",
        background=[("active", ACCENT_HOVER), ("disabled", "#c7c9ff")],
        foreground=[("disabled", "#f5f3ff")],
    )
    style.configure("Ghost.TButton", background=ACCENT_SOFT, foreground=ACCENT, padding=(10, 7), borderwidth=0)
    style.map("Ghost.TButton", background=[("active", "#e0e3ff"), ("disabled", ACCENT_SOFT)])
    style.configure("Danger.TButton", background="#fef3f2", foreground=ERROR, padding=(10, 7), borderwidth=0)
    style.map("Danger.TButton", background=[("active", "#fee4e2"), ("disabled", "#fff7f6")])

    # Tables
    style.configure(
        "Treeview",
        background=CARD,
        fieldbackground=CARD,
        foreground=TEXT,
        rowheight=32,
        borderwidth=0,
        font=(FONT, 10),
    )
    style.configure(
        "Treeview.Heading",
        background="#f2f4f7",
        foreground=MUTED,
        font=(FONT_SEMIBOLD, 9),
        padding=8,
        relief="flat",
    )
    style.map("Treeview", background=[("selected", ACCENT_SOFT)], foreground=[("selected", TEXT)])

    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", padding=(14, 7), font=(FONT, 10))
    style.configure("Horizontal.TPanedwindow", background=BG)
    return style


class MemoryAssistantApp:
    """Main Tkinter application."""

    def __init__(self, root: tk.Tk, store: MemoryStore, ai: AIAssistant) -> None:
        self.root = root
        self.store = store
        self.ai = ai

        self.editing_id: str | None = None
        self._busy = False
        self._ai_widgets: list[tk.Widget] = []
        self._async_queue: queue.Queue = queue.Queue()

        root.title("AI Personal Memory Assistant")
        root.geometry("1320x840")
        root.minsize(1040, 680)
        root.configure(background=BG)

        _apply_theme(root)

        self._build_header()
        self._build_search_bar()
        self._build_main()
        self._build_status_bar()

        self.refresh_dashboard()
        self.refresh_categories()
        self.show_results(self.store.list_memories(), query="")
        self.append_ai(
            "Assistant",
            "Hello! Save memories, search your notes, or ask me questions. "
            "I only answer from what you've saved - nothing is invented.",
        )
        count = self.store.count()
        self._set_status(f"{count} memor{'y' if count == 1 else 'ies'} loaded. Ready.", "info")

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=22, pady=(16, 8))
        header.columnconfigure(1, weight=1)

        # Brand mark + title
        brand = tk.Canvas(header, width=46, height=46, bg=BG, highlightthickness=0)
        brand.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 12))
        brand.create_oval(3, 3, 43, 43, fill=ACCENT, outline="")
        brand.create_text(23, 22, text="\u2726", fill="white", font=(FONT, 19, "bold"))

        title_box = tk.Frame(header, bg=BG)
        title_box.grid(row=0, column=1, sticky="w")
        tk.Label(
            title_box, text="AI Personal Memory Assistant", bg=BG, fg=TEXT, font=(FONT, 20, "bold")
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="Your intelligent second brain - save, organize, search and chat with your memories. Local + private.",
            bg=BG,
            fg=MUTED,
            font=(FONT, 10),
        ).pack(anchor="w", pady=(1, 0))

        # Status pills
        right = tk.Frame(header, bg=BG)
        right.grid(row=0, column=2, rowspan=2, sticky="e")
        self.count_var = tk.StringVar(value="0 memories")
        self.count_pill = tk.Label(
            right, textvariable=self.count_var, bg=ACCENT_SOFT, fg=ACCENT, font=(FONT_SEMIBOLD, 9), padx=12, pady=6
        )
        self.count_pill.pack(side="left", padx=(0, 8))
        self.ai_status_var = tk.StringVar(value=self.ai.status_message())
        ai_ready = bool(getattr(self.ai, "available", False))
        ai_pill_bg = "#ecfdf3" if ai_ready else "#f3f4f6"
        ai_pill_fg = SUCCESS if ai_ready else MUTED
        self.ai_status_label = tk.Label(
            right, textvariable=self.ai_status_var, bg=ai_pill_bg, fg=ai_pill_fg, font=(FONT_SEMIBOLD, 9), padx=12, pady=6
        )
        self.ai_status_label.pack(side="left")

    def _build_search_bar(self) -> None:
        outer = tk.Frame(self.root, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        outer.pack(fill="x", padx=22, pady=(4, 10))
        bar = tk.Frame(outer, bg=CARD)
        bar.pack(fill="x", padx=12, pady=11)
        bar.columnconfigure(1, weight=1)

        tk.Label(bar, text="\U0001f50e", bg=CARD, fg=ACCENT, font=(FONT, 12)).grid(
            row=0, column=0, padx=(4, 8), sticky="w"
        )
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(bar, textvariable=self.search_var, font=(FONT, 11))
        self.search_entry.grid(row=0, column=1, sticky="ew", padx=(0, 10), ipady=4)
        self.search_entry.bind("<Return>", self.on_search)

        self.search_button = ttk.Button(bar, text="Search", command=self.on_search, style="TButton")
        self.search_button.grid(row=0, column=2, padx=4)
        self.ask_button = ttk.Button(bar, text="Ask AI", command=self.on_ask_ai_search, style="Accent.TButton")
        self.ask_button.grid(row=0, column=3, padx=4)
        self.clear_search_button = ttk.Button(bar, text="Clear", command=self.on_clear_search, style="Ghost.TButton")
        self.clear_search_button.grid(row=0, column=4, padx=(4, 0))
        self._ai_widgets.append(self.ask_button)

    def _build_main(self) -> None:
        paned = ttk.PanedWindow(self.root, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=22, pady=(0, 8))

        def card(parent: tk.Widget, weight: int = 1) -> tk.Frame:
            frame = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
            return frame

        # ---------------- Left: dashboard ----------------
        left = card(paned)
        paned.add(left, weight=1)
        self._build_dashboard(left)

        # ---------------- Center: editor + results ----------------
        center = tk.Frame(paned, bg=BG)
        paned.add(center, weight=3)
        center.rowconfigure(1, weight=1)
        center.columnconfigure(0, weight=1)

        editor_card = card(center)
        editor_card.grid(row=0, column=0, sticky="nsew", padx=(10, 10), pady=(0, 10))
        editor_card.columnconfigure(1, weight=1)
        self._build_editor(editor_card)

        results_card = card(center)
        results_card.grid(row=1, column=0, sticky="nsew", padx=(10, 10))
        results_card.rowconfigure(1, weight=1)
        results_card.columnconfigure(0, weight=1)
        self._build_search_results(results_card)

        # ---------------- Right: AI assistant ----------------
        right = card(paned)
        paned.add(right, weight=2)
        self._build_ai_panel(right)

    def _build_dashboard(self, parent: tk.Frame) -> None:
        header = tk.Frame(parent, bg=CARD)
        header.pack(fill="x", padx=14, pady=(12, 8))
        title_box = tk.Frame(header, bg=CARD)
        title_box.pack(side="left", fill="x", expand=True)
        tk.Label(title_box, text="\U0001f4da  Saved Memories", bg=CARD, fg=TEXT, font=(FONT_SEMIBOLD, 12)).pack(anchor="w")
        tk.Label(title_box, text="Everything you've remembered", bg=CARD, fg=MUTED, font=(FONT, 8)).pack(anchor="w")
        new_btn = ttk.Button(header, text="+ New", command=self.on_new_memory, style="Ghost.TButton")
        new_btn.pack(side="right")

        list_frame = tk.Frame(parent, bg=CARD)
        list_frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        columns = ("title", "category", "created")
        self.memory_tree = ttk.Treeview(list_frame, columns=columns, show="headings", selectmode="browse")
        self.memory_tree.heading("title", text="Title")
        self.memory_tree.heading("category", text="Category")
        self.memory_tree.heading("created", text="Created")
        self.memory_tree.column("title", width=180, minwidth=100, anchor="w")
        self.memory_tree.column("category", width=90, minwidth=60, anchor="w")
        self.memory_tree.column("created", width=110, minwidth=80, anchor="w")

        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.memory_tree.yview)
        self.memory_tree.configure(yscrollcommand=scrollbar.set)
        self.memory_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.memory_tree.bind("<<TreeviewSelect>>", self.on_memory_selected)
        self.memory_tree.bind("<Double-1>", self.on_memory_selected)

    def _build_editor(self, parent: tk.Frame) -> None:
        pad = {"padx": 12, "pady": 5}
        tk.Label(parent, text="\u270e  Create / Edit Memory", bg=CARD, fg=TEXT, font=(FONT_SEMIBOLD, 12)).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(12, 6)
        )

        self.title_var = tk.StringVar()
        self.category_var = tk.StringVar(value="General")
        self.tags_var = tk.StringVar()
        self.created_var = tk.StringVar(value="")

        tk.Label(parent, text="Title *", bg=CARD, fg=TEXT).grid(row=1, column=0, sticky="w", **pad)
        self.title_entry = ttk.Entry(parent, textvariable=self.title_var, font=(FONT, 10))
        self.title_entry.grid(row=1, column=1, sticky="ew", **pad)

        tk.Label(parent, text="Category", bg=CARD, fg=TEXT).grid(row=2, column=0, sticky="w", **pad)
        self.category_combo = ttk.Combobox(parent, textvariable=self.category_var, values=["General"])
        self.category_combo.grid(row=2, column=1, sticky="ew", **pad)

        tk.Label(parent, text="Tags", bg=CARD, fg=TEXT).grid(row=3, column=0, sticky="w", **pad)
        self.tags_entry = ttk.Entry(parent, textvariable=self.tags_var)
        self.tags_entry.grid(row=3, column=1, sticky="ew", **pad)
        tk.Label(parent, text="comma-separated, e.g. python, exam, idea", bg=CARD, fg=MUTED, font=(FONT, 8)).grid(
            row=4, column=1, sticky="w", padx=10, pady=(0, 2)
        )

        tk.Label(parent, text="Content *", bg=CARD, fg=TEXT).grid(row=5, column=0, sticky="nw", **pad)
        self.content_text = tk.Text(
            parent,
            height=9,
            wrap="word",
            font=(FONT, 10),
            bg=FIELD,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightbackground=BORDER,
            highlightthickness=1,
            highlightcolor=ACCENT,
            padx=8,
            pady=8,
        )
        self.content_text.grid(row=5, column=1, sticky="ew", **pad)

        created_row = tk.Frame(parent, bg=CARD)
        created_row.grid(row=6, column=1, sticky="w", padx=10, pady=(0, 4))
        tk.Label(created_row, text="Created:", bg=CARD, fg=MUTED, font=(FONT, 9)).pack(side="left")
        tk.Label(created_row, textvariable=self.created_var, bg=CARD, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=4)

        buttons = tk.Frame(parent, bg=CARD)
        buttons.grid(row=7, column=0, columnspan=2, sticky="ew", padx=10, pady=(4, 10))
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)

        self.save_button = ttk.Button(buttons, text="Add Memory", command=self.on_save_memory, style="Accent.TButton")
        self.save_button.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=2)
        self.delete_button = ttk.Button(buttons, text="Delete", command=self.on_delete_memory, style="Danger.TButton")
        self.delete_button.grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=2)
        self.delete_button.state(["disabled"])
        self.keywords_button = ttk.Button(
            buttons, text="AI: Extract Keywords", command=self.on_extract_keywords, style="Ghost.TButton"
        )
        self.keywords_button.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=2)
        self._ai_widgets.append(self.keywords_button)
        self.clear_button = ttk.Button(buttons, text="Clear", command=self.on_new_memory)
        self.clear_button.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=2)

    def _build_search_results(self, parent: tk.Frame) -> None:
        header = tk.Frame(parent, bg=CARD)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(12, 6))
        tk.Label(header, text="\U0001f50d  Search Results", bg=CARD, fg=TEXT, font=(FONT_SEMIBOLD, 12)).pack(side="left")
        self.results_count_var = tk.StringVar(value="")
        self.results_count_label = tk.Label(
            header, textvariable=self.results_count_var, bg=ACCENT_SOFT, fg=ACCENT, font=(FONT_SEMIBOLD, 8), padx=8, pady=3
        )
        self.results_count_label.pack(side="right")

        results_frame = tk.Frame(parent, bg=CARD)
        results_frame.grid(row=1, column=0, sticky="nsew", padx=(10, 4), pady=(0, 10))
        results_frame.rowconfigure(0, weight=1)
        results_frame.columnconfigure(0, weight=1)

        columns = ("title", "category", "tags")
        self.results_tree = ttk.Treeview(results_frame, columns=columns, show="headings", selectmode="browse", height=8)
        self.results_tree.heading("title", text="Title")
        self.results_tree.heading("category", text="Category")
        self.results_tree.heading("tags", text="Tags")
        self.results_tree.column("title", width=200, anchor="w")
        self.results_tree.column("category", width=90, anchor="w")
        self.results_tree.column("tags", width=140, anchor="w")
        results_scroll = ttk.Scrollbar(results_frame, orient="vertical", command=self.results_tree.yview)
        self.results_tree.configure(yscrollcommand=results_scroll.set)
        self.results_tree.grid(row=0, column=0, sticky="nsew")
        results_scroll.grid(row=0, column=1, sticky="ns")
        self.results_tree.bind("<<TreeviewSelect>>", self.on_result_selected)
        self.results_tree.bind("<Double-1>", self.on_result_selected)

        preview_frame = tk.Frame(parent, bg=CARD)
        preview_frame.grid(row=1, column=1, sticky="nsew", padx=(4, 10), pady=(0, 10))
        preview_frame.rowconfigure(0, weight=1)
        preview_frame.columnconfigure(0, weight=1)
        self.result_preview = scrolledtext.ScrolledText(
            preview_frame, wrap="word", font=(FONT, 9), bg=FIELD, fg=TEXT, relief="flat", padx=6, pady=6, width=32
        )
        self.result_preview.grid(row=0, column=0, sticky="nsew")
        self.result_preview.configure(state="disabled")
        parent.columnconfigure(0, weight=2)
        parent.columnconfigure(1, weight=1)

    def _build_ai_panel(self, parent: tk.Frame) -> None:
        header = tk.Frame(parent, bg=CARD)
        header.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(header, text="\u2728  AI Assistant", bg=CARD, fg=TEXT, font=(FONT_SEMIBOLD, 12)).pack(side="left")
        tk.Label(header, text="Gemini", bg=ACCENT_SOFT, fg=ACCENT, font=(FONT_SEMIBOLD, 8), padx=8, pady=3).pack(
            side="right"
        )
        tk.Label(
            parent,
            text="Ask anything about your saved memories. Answers come only from what you saved - nothing invented.",
            bg=CARD,
            fg=MUTED,
            font=(FONT, 8),
            wraplength=320,
            justify="left",
        ).pack(anchor="w", padx=12, pady=(0, 8))

        self.ai_transcript = scrolledtext.ScrolledText(
            parent, wrap="word", font=(FONT, 9), bg=FIELD, fg=TEXT, relief="flat", padx=8, pady=8
        )
        self.ai_transcript.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        self.ai_transcript.configure(state="disabled")

        quick = tk.Frame(parent, bg=CARD)
        quick.pack(fill="x", padx=12, pady=(0, 6))
        quick.columnconfigure(0, weight=1)
        quick.columnconfigure(1, weight=1)
        self.summarize_button = ttk.Button(
            quick, text="Summarize Selected", command=self.on_summarize_selected, style="Ghost.TButton"
        )
        self.summarize_button.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=2)
        self.related_button = ttk.Button(
            quick, text="Summarize Related", command=self.on_summarize_related, style="Ghost.TButton"
        )
        self.related_button.grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=2)
        self.keypoints_button = ttk.Button(quick, text="Key Points", command=self.on_key_points, style="Ghost.TButton")
        self.keypoints_button.grid(row=1, column=0, columnspan=2, sticky="ew", padx=0, pady=2)
        self._ai_widgets.extend([self.summarize_button, self.related_button, self.keypoints_button])

        input_row = tk.Frame(parent, bg=CARD)
        input_row.pack(fill="x", padx=12, pady=(0, 12))
        input_row.columnconfigure(0, weight=1)
        self.ai_input = ttk.Entry(input_row, font=(FONT, 10))
        self.ai_input.grid(row=0, column=0, sticky="ew", padx=(0, 6), ipady=4)
        self.ai_input.bind("<Return>", self.on_ask_ai)
        self.ai_send_button = ttk.Button(input_row, text="Ask AI", command=self.on_ask_ai, style="Accent.TButton")
        self.ai_send_button.grid(row=0, column=1)
        self._ai_widgets.append(self.ai_send_button)

    def _build_status_bar(self) -> None:
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=22, pady=(0, 12))
        inner = tk.Frame(bar, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        inner.pack(fill="x")
        self.status_var = tk.StringVar(value="Ready")
        self.status_dot = tk.Label(inner, text="\u25cf", bg=CARD, fg=MUTED, font=(FONT, 9))
        self.status_dot.pack(side="left", padx=(12, 6), pady=7)
        self.status_label = tk.Label(
            inner,
            textvariable=self.status_var,
            bg=CARD,
            fg=MUTED,
            font=(FONT, 9),
            anchor="w",
            wraplength=1000,
            justify="left",
        )
        self.status_label.pack(side="left", fill="x", expand=True, padx=(0, 12), pady=7)

    # ------------------------------------------------------------------
    # Status + feedback
    # ------------------------------------------------------------------
    def _set_status(self, message: str, kind: str = "info") -> None:
        colors = {"success": SUCCESS, "error": ERROR, "info": MUTED}
        color = colors.get(kind, MUTED)
        self.status_var.set(message)
        self.status_label.configure(fg=color)
        if hasattr(self, "status_dot"):
            self.status_dot.configure(fg=color)

    def set_status(self, message: str, kind: str = "info") -> None:
        self._set_status(message, kind)

    def _set_busy(self, busy: bool, message: str | None = None) -> None:
        self._busy = busy
        for widget in self._ai_widgets:
            try:
                if busy:
                    widget.state(["disabled"])  # type: ignore[attr-defined]
                else:
                    widget.state(["!disabled"])  # type: ignore[attr-defined]
            except tk.TclError:
                pass
        self.root.configure(cursor="watch" if busy else "")
        if message:
            self._set_status(message, "info")

    # ------------------------------------------------------------------
    # Async helper (Gemini calls run off the Tkinter thread)
    # ------------------------------------------------------------------
    def run_async(
        self,
        work: Callable[[], T],
        on_success: Callable[[T], None],
        on_error: Callable[[Exception], None],
        pending_message: str,
    ) -> None:
        if self._busy:
            self._set_status("Please wait - Gemini is still working...", "info")
            return
        self._set_busy(True, pending_message)

        def worker() -> None:
            # Worker threads NEVER touch Tkinter; results go through a queue
            # which the main thread checks (Tkinter is not thread-safe).
            try:
                result = work()
            except Exception as exc:  # noqa: BLE001 - reported to UI
                self._async_queue.put(("error", on_error, exc))
            else:
                self._async_queue.put(("success", on_success, result))

        threading.Thread(target=worker, daemon=True).start()
        # Schedule polling from THIS (main) thread.
        self._schedule_async_check()

    def _schedule_async_check(self, delay_ms: int = 50) -> None:
        """Schedule _check_async_queue; tolerate a window that was closed."""
        try:
            self.root.after(delay_ms, self._check_async_queue)
        except (tk.TclError, RuntimeError):
            pass

    def _check_async_queue(self) -> None:
        """Main-thread poll for completed background work."""
        try:
            _kind, callback, payload = self._async_queue.get_nowait()
        except queue.Empty:
            if self._busy:
                self._schedule_async_check()
            return
        self._finish_async(callback, payload)

    def _finish_async(self, callback: Callable, *args: object) -> None:
        self._set_busy(False)
        try:
            callback(*args)
        except Exception as exc:  # noqa: BLE001 - keep GUI alive
            self._set_status(f"Error: {exc}", "error")

    # ------------------------------------------------------------------
    # AI transcript
    # ------------------------------------------------------------------
    def append_ai(self, speaker: str, message: str) -> None:
        self.ai_transcript.configure(state="normal")
        role = speaker.lower().replace(" ", "_")
        speaker_tag = f"{role}_speaker"
        body_tag = f"{role}_body"
        # Tag styling (created once per role; Tkinter ignores duplicates).
        if speaker == "You":
            color = ACCENT
        elif speaker == "Sources":
            color = MUTED
        else:
            color = SUCCESS
        try:
            self.ai_transcript.tag_configure(speaker_tag, foreground=color, font=(FONT_SEMIBOLD, 9), spacing1=10)
            self.ai_transcript.tag_configure(body_tag, foreground=TEXT, font=(FONT, 9), spacing3=4, lmargin1=4, lmargin2=4)
        except tk.TclError:
            pass
        self.ai_transcript.insert("end", f"\n{speaker}:\n", speaker_tag)
        self.ai_transcript.insert("end", f"{message.strip() or '(no content)'}\n", body_tag)
        self.ai_transcript.see("end")
        self.ai_transcript.configure(state="disabled")

    # ------------------------------------------------------------------
    # Dashboard + results rendering
    # ------------------------------------------------------------------
    def refresh_dashboard(self) -> None:
        memories = self.store.list_memories()
        self.memory_tree.delete(*self.memory_tree.get_children())
        for memory in memories:
            created = memory.created_at.replace("T", " ")
            self.memory_tree.insert(
                "",
                "end",
                iid=memory.id,
                values=(memory.display_title(), memory.category, created),
            )
        count = len(memories)
        self.count_var.set(f"{count} memor{'y' if count == 1 else 'ies'}")
        # Keep selected memory visible if still present.
        if self.editing_id and self.memory_tree.exists(self.editing_id):
            self.memory_tree.selection_set(self.editing_id)

    def refresh_categories(self) -> None:
        values = self.store.categories()
        self.category_combo.configure(values=values)
        if not self.category_var.get().strip():
            self.category_var.set("General")

    def show_results(self, memories: list[Memory], query: str = "") -> None:
        self.results_tree.delete(*self.results_tree.get_children())
        for memory in memories:
            self.results_tree.insert(
                "",
                "end",
                iid=memory.id,
                values=(memory.display_title(), memory.category, ", ".join(memory.tags)),
            )
        label = f"{len(memories)} result(s)"
        if query.strip():
            label += f" for \u201c{query.strip()}\u201d"
        self.results_count_var.set(label)
        self._set_result_preview(memories[0] if memories else None)

    def _set_result_preview(self, memory: Memory | None) -> None:
        self.result_preview.configure(state="normal")
        self.result_preview.delete("1.0", "end")
        if memory is None:
            self.result_preview.insert("1.0", "No memories match. Try different keywords, or add a new memory.")
        else:
            tags = ", ".join(memory.tags) if memory.tags else "(none)"
            preview = (
                f"{memory.title}\n"
                f"Category: {memory.category}   Tags: {tags}\n"
                f"Created: {memory.created_at.replace('T', ' ')}\n"
                f"{'-' * 40}\n{memory.content}"
            )
            self.result_preview.insert("1.0", preview)
        self.result_preview.configure(state="disabled")

    # ------------------------------------------------------------------
    # Editor operations
    # ------------------------------------------------------------------
    def _content(self) -> str:
        return self.content_text.get("1.0", "end-1c").strip()

    def _set_content(self, text: str) -> None:
        self.content_text.delete("1.0", "end")
        self.content_text.insert("1.0", text)

    def on_new_memory(self) -> None:
        self.editing_id = None
        self.title_var.set("")
        self.category_var.set("General")
        self.tags_var.set("")
        self.created_var.set("")
        self._set_content("")
        self.save_button.configure(text="Add Memory")
        self.delete_button.state(["disabled"])
        if self.memory_tree.selection():
            self.memory_tree.selection_remove(self.memory_tree.selection())
        self._set_status("New memory - fill in a title and content, then Add Memory.", "info")

    def on_memory_selected(self, _event: object = None) -> None:
        selection = self.memory_tree.selection()
        if not selection:
            return
        memory_id = selection[0]
        memory = self.store.get_memory(memory_id)
        if memory is None:
            return
        self.load_memory_into_editor(memory)
        self._set_status(f"Viewing \u201c{memory.title}\u201d. Edit and Save Changes, or Delete.", "info")

    def load_memory_into_editor(self, memory: Memory) -> None:
        self.editing_id = memory.id
        self.title_var.set(memory.title)
        self.category_var.set(memory.category or "General")
        self.tags_var.set(", ".join(memory.tags))
        self.created_var.set(memory.created_at.replace("T", " "))
        self._set_content(memory.content)
        self.save_button.configure(text="Save Changes")
        self.delete_button.state(["!disabled"])

    def on_result_selected(self, _event: object = None) -> None:
        selection = self.results_tree.selection()
        if not selection:
            return
        memory = self.store.get_memory(selection[0])
        if memory is None:
            return
        self._set_result_preview(memory)
        self.load_memory_into_editor(memory)
        # Mirror selection in dashboard when possible.
        if self.memory_tree.exists(memory.id):
            self.memory_tree.selection_set(memory.id)
            self.memory_tree.see(memory.id)

    def on_save_memory(self) -> None:
        title = self.title_var.get().strip()
        content = self._content()
        category = self.category_var.get().strip() or "General"
        tags = normalize_tags(self.tags_var.get())

        if not title:
            self._set_status("Error: Title is required.", "error")
            self.title_entry.focus_set()
            return
        if not content:
            self._set_status("Error: Content is required.", "error")
            self.content_text.focus_set()
            return

        try:
            if self.editing_id:
                memory = self.store.update_memory(
                    self.editing_id, title=title, content=content, category=category, tags=tags
                )
                message = f"Memory \u201c{memory.title}\u201d updated."
            else:
                memory = self.store.add_memory(title=title, content=content, category=category, tags=tags)
                message = f"Memory \u201c{memory.title}\u201d saved."
        except (ValueError, KeyError) as exc:
            self._set_status(f"Error: {exc}", "error")
            return
        except Exception as exc:  # noqa: BLE001 - storage errors shown to user
            self._set_status(f"Error saving memory: {exc}", "error")
            return

        self.load_memory_into_editor(memory)
        self.refresh_dashboard()
        self.refresh_categories()
        query = self.search_var.get().strip()
        self.show_results(self.store.search(query), query=query)
        self._set_status(message, "success")

    def on_delete_memory(self) -> None:
        memory_id = self.editing_id
        if not memory_id:
            selection = self.memory_tree.selection()
            memory_id = selection[0] if selection else None
        if not memory_id:
            self._set_status("Error: Select a memory to delete.", "error")
            return

        memory = self.store.get_memory(memory_id)
        name = memory.title if memory else "this memory"
        confirmed = messagebox.askyesno(
            "Delete memory",
            f"Delete \u201c{name}\u201d?\nThis cannot be undone.",
            parent=self.root,
        )
        if not confirmed:
            self._set_status("Delete cancelled.", "info")
            return

        try:
            removed = self.store.delete_memory(memory_id)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Error deleting memory: {exc}", "error")
            return

        if removed:
            self.on_new_memory()
            self.refresh_dashboard()
            self.refresh_categories()
            query = self.search_var.get().strip()
            self.show_results(self.store.search(query), query=query)
            self._set_status(f"Memory \u201c{name}\u201d deleted.", "success")
        else:
            self._set_status("Memory not found.", "error")

    def on_extract_keywords(self) -> None:
        """AI: extract keywords from the current note and merge into Tags."""
        title = self.title_var.get().strip()
        content = self._content()
        if not content and not title:
            self._set_status("Error: Write a title or content first, then extract keywords.", "error")
            return

        existing_tags = normalize_tags(self.tags_var.get())
        source_text = "\n".join([title, content, *existing_tags])

        def work() -> list[str]:
            return self.ai.extract_keywords(source_text, max_keywords=8)

        def on_success(keywords: list[str]) -> None:
            merged = merge_keywords(existing_tags, keywords, max_keywords=24)
            self.tags_var.set(", ".join(merged))
            added = len(merged) - len(existing_tags)
            if added > 0:
                self._set_status(f"Keywords added: {', '.join(keywords)}", "success")
            else:
                self._set_status("No new keywords found.", "info")

        def on_error(exc: Exception) -> None:
            self._set_status(f"Keyword extraction error: {exc}", "error")

        self.run_async(work, on_success, on_error, pending_message="Extracting keywords with Gemini...")

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def on_search(self, _event: object = None) -> None:
        query = self.search_var.get().strip()
        results = self.store.search_keyword(query) if query else self.store.list_memories()
        self.show_results(results, query=query)
        if query:
            self._set_status(f"Found {len(results)} memor{'y' if len(results) == 1 else 'ies'} for \u201c{query}\u201d.", 
                             "success" if results else "info")
        else:
            self._set_status("Showing all saved memories.", "info")

    def on_clear_search(self) -> None:
        self.search_var.set("")
        results = self.store.list_memories()
        self.show_results(results, query="")
        self._set_status("Search cleared - showing all memories.", "info")

    def on_ask_ai_search(self) -> None:
        """Natural-language query from the global search bar -> AI answer."""
        query = self.search_var.get().strip()
        if query:
            # Reuse the AI panel input so transcript + retrieval are consistent.
            self.ai_input.delete(0, "end")
            self.ai_input.insert(0, query)
        self.on_ask_ai()

    # ------------------------------------------------------------------
    # AI assistant operations
    # ------------------------------------------------------------------
    def _ai_error(self, exc: Exception, action: str = "AI request") -> None:
        if isinstance(exc, AIUnavailable):
            message = str(exc)
        else:
            message = f"{action} failed: {exc}"
        self.append_ai("Assistant", message)
        self._set_status(f"Error: {message}", "error")

    def on_ask_ai(self, _event: object = None) -> None:
        query = self.ai_input.get().strip() or self.search_var.get().strip()
        if not query:
            self._set_status("Error: Type a question for the AI assistant.", "error")
            return

        retrieved = self.store.retrieve_for_ai(query, limit=5)
        self.show_results(retrieved, query=query)
        self.append_ai("You", query)
        self.ai_input.delete(0, "end")

        if not retrieved:
            self.append_ai("Assistant", EMPTY_RESULTS_MESSAGE)
            self._set_status("No relevant saved memories found.", "info")
            return

        source_titles = ", ".join(m.title for m in retrieved)

        def work() -> str:
            return self.ai.answer(query, retrieved)

        def on_success(answer: str) -> None:
            self.append_ai("Assistant", answer)
            self.append_ai("Sources", source_titles)
            self._set_status("Answer generated from your saved memories.", "success")

        self.run_async(work, on_success, lambda exc: self._ai_error(exc, "AI request"), 
                       pending_message="Searching your memories + asking Gemini...")

    def get_selected_memory(self) -> Memory | None:
        if self.editing_id:
            memory = self.store.get_memory(self.editing_id)
            if memory is not None:
                return memory
        selection = self.memory_tree.selection()
        if selection:
            return self.store.get_memory(selection[0])
        results_selection = self.results_tree.selection()
        if results_selection:
            return self.store.get_memory(results_selection[0])
        return None

    def on_summarize_selected(self) -> None:
        memory = self.get_selected_memory()
        if memory is None:
            self._set_status("Error: Select a saved memory first.", "error")
            return

        self.append_ai("You", f"Summarize memory: {memory.title}")

        def work() -> str:
            return self.ai.summarize_memory(memory, mode="summary")

        def on_success(summary: str) -> None:
            self.append_ai("Assistant", summary)
            self._set_status("Memory summarized.", "success")

        self.run_async(work, on_success, lambda exc: self._ai_error(exc, "Summarization"), 
                       pending_message="Summarizing memory with Gemini...")

    def on_summarize_related(self) -> None:
        memory = self.get_selected_memory()
        query = self.ai_input.get().strip()

        if memory is not None:
            related = self.store.related(memory.id, limit=5)
            memories = [memory, *related]
            topic = memory.title
        elif query:
            memories = self.store.retrieve_for_ai(query, limit=6)
            topic = query
        else:
            self._set_status("Error: Select a memory or type a topic first.", "error")
            return

        if not memories:
            self.append_ai("Assistant", EMPTY_RESULTS_MESSAGE)
            self._set_status("No related memories found.", "info")
            return

        related_titles = ", ".join(m.title for m in memories)
        self.append_ai("You", f"Summarize related notes about: {topic}")
        self.show_results(memories, query=topic)

        def work() -> str:
            return self.ai.summarize_many(memories, query=topic, mode="summary", max_memories=8)

        def on_success(summary: str) -> None:
            self.append_ai("Assistant", summary)
            self.append_ai("Related notes used", related_titles)
            self._set_status("Related memories summarized.", "success")

        self.run_async(work, on_success, lambda exc: self._ai_error(exc, "Summarization"), 
                       pending_message="Summarizing related memories with Gemini...")

    def on_key_points(self) -> None:
        memory = self.get_selected_memory()
        query = self.ai_input.get().strip()

        if memory is not None:
            related = self.store.related(memory.id, limit=4)
            memories = [memory, *related]
            topic = memory.title
        elif query:
            memories = self.store.retrieve_for_ai(query, limit=6)
            topic = query
        else:
            # Fall back: key points across all saved memories.
            memories = self.store.list_memories()[:8]
            topic = ""

        if not memories:
            self.append_ai("Assistant", EMPTY_RESULTS_MESSAGE)
            self._set_status("No memories to extract key points from.", "info")
            return

        if query or memory is None:
            self.append_ai("You", f"Extract key points: {topic or 'all saved memories'}")
        else:
            self.append_ai("You", f"Extract key points from: {memory.title}")

        def work() -> str:
            return self.ai.summarize_many(memories, query=topic, mode="key_points", max_memories=8)

        def on_success(points: str) -> None:
            self.append_ai("Assistant", points)
            self._set_status("Key points extracted.", "success")

        self.run_async(work, on_success, lambda exc: self._ai_error(exc, "Key point extraction"), 
                       pending_message="Extracting key points with Gemini...")


# ----------------------------------------------------------------------
# Environment + entry point
# ----------------------------------------------------------------------
def load_environment() -> Path:
    """Load .env from the project root (no-op if python-dotenv is absent)."""
    project_root = Path(__file__).resolve().parent.parent
    env_file = project_root / ".env"
    try:
        from dotenv import load_dotenv
    except ImportError:
        _simple_dotenv(env_file)
    else:
        load_dotenv(env_file)
    return env_file


def _simple_dotenv(env_file: Path) -> None:
    """Minimal .env reader fallback (KEY=VALUE lines); does not overwrite existing vars."""
    if not env_file.exists():
        return
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, _, value = line.partition("=")
            name = name.strip()
            value = value.strip().strip('"').strip("'")
            if name and name not in os.environ:
                os.environ[name] = value
    except OSError:
        pass


def main() -> None:
    """Application entry point: `python main.py`."""
    load_environment()

    root = tk.Tk()
    store = MemoryStore(default_storage_path())
    ai = AIAssistant()
    app = MemoryAssistantApp(root, store, ai)

    if store.load_warning:
        app.set_status(store.load_warning, "error")
    elif ai.available:
        app.set_status("Ready - Gemini connected. Local + AI memory search available.", "success")
    else:
        app.set_status(ai.unavailable_reason, "info")

    root.mainloop()


if __name__ == "__main__":
    main()
