"""Windows desktop format picker. Run with Python 3.14."""

import os
import queue
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import streams as s
import batch

SCALE = 1.0


def px(value):
    return round(value * SCALE)


NAVY = "#112440"
BLUE = "#2159cf"
BG = "#f5f7fb"
INK = "#182b44"
MUTED = "#526681"
LINE = "#cbd6e6"
WHITE = "#ffffff"
MODES = ("Video + audio", "Video only", "Audio only")
DATA = Path(os.environ["LOCALAPPDATA"]) / "Utube"
PREF = DATA / "save-folder.txt"


def label(parent, text="", size=10, bold=False, color=INK, **kw):
    return tk.Label(
        parent,
        text=text,
        font=("Segoe UI", size, "bold" if bold else "normal"),
        bg=parent["bg"],
        fg=color,
        anchor="w",
        **kw,
    )


def brand(parent):
    badge = tk.PhotoImage(master=parent, file=str(Path(__file__).with_name("brand.png")))
    logo = badge.subsample(max(1, round(badge.width() / px(30))))
    mark = label(parent, "", image=logo, padx=0)
    mark.image = logo
    mark.pack(side="left")
    label(parent, "UTube", 16, True, WHITE).pack(side="left", padx=(px(7), 0))


def button(parent, text, command, primary=False):
    return ttk.Button(parent, text=text, command=command, style="Blue.TButton" if primary else "TButton")


def rate(n):
    return f"{n:,.0f}" if n else s.DASH


def table_values(f, duration):
    common = (f["format_id"],)
    ending = (f["ext"].upper(), s.delivery(f), s.shown_size(f, duration))
    if s.video(f):
        return (
            common
            + (
                f.get("resolution") or f"{f.get('height', '?')}p",
                f"{f['fps']:g}" if f.get("fps") else s.DASH,
                s.codec(f.get("vcodec")),
                f.get("dynamic_range") or s.DASH,
                rate(f.get("vbr") or f.get("tbr")),
                s.codec(f.get("acodec")) if s.audio(f) else "Separate",
            )
            + ending
        )
    lang = f.get("language") or "Default"
    if f.get("language_preference", -1) is not None and (f.get("language_preference") or 0) > 0:
        lang += " •"
    return (
        common
        + (
            s.codec(f.get("acodec")),
            lang,
            rate(f.get("abr") or f.get("tbr")),
            {1: "Mono", 2: "Stereo", 6: "5.1", 8: "7.1"}.get(
                f.get("audio_channels"), f.get("audio_channels") or s.DASH
            ),
            f"{f['asr'] / 1000:g}" if f.get("asr") else s.DASH,
        )
        + ending
    )


class Grid:
    def __init__(self, box, specs, changed):
        self.holder = tk.Frame(box, bg=LINE, padx=1, pady=1)
        self.holder.pack(fill="both", expand=True)
        self.rows = {}
        self.order = None
        self.desc = True
        self.specs = specs
        self.tree = ttk.Treeview(
            self.holder, columns=[x[0] for x in specs], show="headings", selectmode="browse", height=3
        )
        bar = ttk.Scrollbar(self.holder, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.tag_configure("stripe", background="#f5f8fc")
        for key, width in specs:
            self.tree.column(key, width=px(width), minwidth=px(36), anchor="center")
            self.tree.heading(key, text=key, command=lambda k=key: self.sort(k))
        for event in ("<Button-1>", "<KeyPress>"):
            self.tree.bind(event, lambda e: "break" if self.tree.instate(["disabled"]) else None)
        self.tree.bind("<<TreeviewSelect>>", lambda e: changed())

    def sort(self, key):
        self.desc = not self.desc if self.order == key else True
        self.order = key
        for name, _ in self.specs:
            self.tree.heading(name, text=name + ((" ▼" if self.desc else " ▲") if name == key else ""))

        def by(idx):
            f = self.rows[idx]
            value = self.tree.set(idx, key)
            if key == "Size":
                return s.estimate(f, self.duration) or -1
            if key == "Resolution":
                return f.get("height") or 0
            if key in ("FPS", "kbps", "kHz", "ID"):
                match = re.search(r"[\d.]+", value.replace(",", ""))
                return float(match[0]) if match else -1
            return value

        for i, idx in enumerate(sorted(self.rows, key=by, reverse=self.desc)):
            self.tree.move(idx, "", i)
            self.tree.item(idx, tags=("stripe",) if i % 2 else ())
        if self.tree.selection():
            self.tree.see(self.tree.selection()[0])

    def fill(self, rows, duration, current):
        self.duration = duration
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        self.order = None
        for key, _ in self.specs:
            self.tree.heading(key, text=key)
        for i, f in enumerate(rows):
            idx = str(i)
            self.rows[idx] = f
            self.tree.insert(
                "", "end", iid=idx, values=table_values(f, duration), tags=("stripe",) if i % 2 else ()
            )
            if f is current:
                self.tree.selection_set(idx)
                self.tree.focus(idx)
        if self.tree.selection():
            self.tree.see(self.tree.selection()[0])

    def get(self):
        selected = self.tree.selection()
        return self.rows.get(selected[0]) if selected else None


def configure(root):
    global SCALE
    SCALE = max(1.0, round(root.winfo_fpixels("1i") / 96, 2))
    root.title("UTube")
    root.configure(bg=BG)
    icon = Path(__file__).with_name("UTube.ico")
    if icon.is_file():
        root.iconbitmap(str(icon))
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    SCALE = min(SCALE, sw / 925, sh / 720)
    root.tk.call("tk", "scaling", 4 * SCALE / 3)
    root.geometry(f"{min(px(1140), sw - px(36))}x{min(px(855), sh - px(85))}")
    root.minsize(min(px(880), sw - px(36)), min(px(640), sh - px(85)))
    compact = sh < px(900)
    style = ttk.Style(root)
    if style.theme_use() != "clam":
        style.theme_use("clam")
    root.option_add("*TCombobox*Listbox.font", ("Segoe UI", 10))
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectForeground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", "#dceaff")
    root.option_add("*TCombobox*Listbox.selectBorderWidth", 1)
    root.option_add("*TCombobox*Listbox.highlightThickness", px(7))
    root.option_add("*TCombobox*Listbox.highlightBackground", WHITE)
    root.option_add("*TCombobox*Listbox.highlightColor", WHITE)
    style.configure("ComboboxPopdownFrame", bordercolor=LINE)
    for widget in ("TCheckbutton", "TRadiobutton"):
        style.configure(
            widget,
            background=BG,
            foreground=INK,
            indicatorcolor=WHITE,
            indicatormargin=(0, 0, px(8), 0),
            indicatorsize=px(15),
            indicatorbackground=WHITE,
            indicatorforeground=BLUE,
            padding=(0, px(3)),
            focuscolor=LINE,
        )
        style.map(
            widget,
            background=[("active", BG)],
            foreground=[("active", BLUE)],
            indicatorcolor=[("selected", "#dceaff"), ("!selected", WHITE)],
        )
    if "UTube.indicator" not in style.element_names():
        images = []
        for asset in ("unchecked.png", "checked.png"):
            raw = tk.PhotoImage(master=root, file=str(Path(__file__).with_name(asset)))
            images.append(raw.subsample(max(1, round(raw.width() / px(16)))))
        root.checkbox_images = images
        style.element_create("UTube.indicator", "image", images[0], ("selected", images[1]))
        style.layout(
            "UTube.TCheckbutton",
            [
                ("UTube.indicator", {"side": "left", "sticky": "w"}),
                (
                    "Checkbutton.focus",
                    {
                        "side": "left",
                        "children": [
                            (
                                "Checkbutton.padding",
                                {"children": [("Checkbutton.label", {"sticky": "nswe"})]},
                            )
                        ],
                    },
                ),
            ],
        )
    style.configure("UTube.TCheckbutton", padding=(px(7), px(3), 0, px(3)))
    style.configure(
        "TCombobox",
        arrowsize=px(14),
        padding=(px(8), px(6)),
        bordercolor=LINE,
        arrowcolor=MUTED,
        background=WHITE,
    )
    style.map(
        "TCombobox",
        foreground=[("readonly", INK)],
        fieldbackground=[("readonly", WHITE)],
        selectbackground=[("readonly", WHITE)],
        selectforeground=[("readonly", INK)],
    )
    style.configure(
        "Vertical.TScrollbar",
        arrowsize=px(13),
        gripcount=0,
        background="#ced9e8",
        borderwidth=0,
        troughcolor="#f1f5fa",
        arrowcolor=MUTED,
    )
    style.configure(".", font=("Segoe UI", 10), background=BG, foreground=INK)
    style.configure(
        "TButton",
        font=("Segoe UI Semibold", 10),
        padding=(px(12), px(6 if compact else 7)),
        width=0,
        background=WHITE,
        bordercolor=LINE,
        lightcolor=WHITE,
        darkcolor=WHITE,
    )
    style.map(
        "TButton",
        background=[("pressed", "#dceafa"), ("active", "#e9f1fc")],
        bordercolor=[("active", "#a6bbdd")],
        foreground=[("disabled", "#71819a")],
    )
    style.configure(
        "Blue.TButton",
        background=BLUE,
        foreground=WHITE,
        bordercolor=BLUE,
        lightcolor=BLUE,
        darkcolor=BLUE,
    )
    style.map(
        "Blue.TButton",
        background=[("disabled", "#c8d4e5"), ("active", "#1046a8")],
        foreground=[("disabled", "#53677f"), ("!disabled", WHITE)],
    )
    style.configure(
        "Treeview",
        rowheight=px(27 if compact else 32),
        font=("Segoe UI", 10),
        background=WHITE,
        fieldbackground=WHITE,
        borderwidth=0,
    )
    style.configure(
        "Treeview.Heading",
        font=("Segoe UI Semibold", 9),
        padding=(px(3), px(6 if compact else 8)),
        background="#e6edf7",
        borderwidth=0,
        foreground="#3a516e",
    )
    style.map("Treeview", background=[("selected", "#c9e0ff")], foreground=[("selected", "#06367d")])
    style.configure("TEntry", fieldbackground=WHITE, padding=px(7))
    style.configure(
        "Horizontal.TProgressbar", background=BLUE, troughcolor="#dfe7f2", borderwidth=0, thickness=px(6)
    )
    return compact


class App:
    def __init__(self, root, job=None, apply=None):
        self.root = root
        self.compact = configure(root)
        self.job, self.apply = job, apply
        self.info = None
        self.pending = None
        self.busy = ""
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.mode = tk.StringVar(value=MODES[0])
        self.link = tk.StringVar()
        self.folder = Path.home() / "Downloads"
        try:
            prev = Path(PREF.read_text(encoding="utf8"))
            if prev.is_dir():
                self.folder = prev
        except OSError:
            pass
        top = tk.Frame(root, bg=NAVY, padx=px(20), pady=px(6 if self.compact else 11))
        top.pack(fill="x")
        brand(top)
        label(top, "Up to 8 connections   ·   Original quality", 10, color="#c5d6f0").pack(side="right")
        body = tk.Frame(root, bg=BG, padx=px(20), pady=px(9 if self.compact else 16))
        body.pack(fill="both", expand=True)
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x")
        self.entry = ttk.Entry(row, textvariable=self.link, font=("Segoe UI", 11))
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda e: self.scan())
        self.paste = button(row, "Paste link", self.paste_link)
        self.paste.pack(side="left", padx=px(8))
        self.scan_btn = button(row, "Show formats", self.scan, True)
        self.scan_btn.pack(side="left")
        meta = tk.Frame(body, bg=BG, pady=px(4 if self.compact else 8))
        meta.pack(fill="x")
        self.title = label(
            meta, "Paste a YouTube video or Shorts link to get started", 11, True, width=1
        )
        self.title.pack(fill="x")
        self.sub = label(
            meta, "Select a row in each table. Click a column heading to sort.", color=MUTED, width=1
        )
        self.sub.pack(fill="x")
        modes = tk.Frame(body, bg=BG)
        modes.pack(fill="x")
        self.radios = []
        for text in MODES:
            b = ttk.Radiobutton(modes, text=text, variable=self.mode, value=text, command=self.refresh)
            b.pack(side="left", padx=(0, px(14)))
            self.radios.append(b)
        label(modes, "~ Estimated size    ·    Bitrate in kbps", 9, color=MUTED).pack(side="right")
        foot = tk.Frame(body, bg=BG)
        foot.pack(side="bottom", fill="x")
        self.summary = label(foot, "No format selected", 11, True, BLUE, width=1)
        self.summary.pack(fill="x", pady=(px(6 if self.compact else 10), 0))
        self.name = label(foot, "Choose your save folder below.", 9, color=MUTED, width=1)
        self.name.pack(fill="x", pady=(0, px(5 if self.compact else 9)))
        actions = tk.Frame(foot, bg=BG)
        actions.pack(fill="x")
        self.choose = button(actions, "Save to…", self.change_folder)
        self.choose.pack(side="left")
        self.where = label(actions, str(self.folder), 9, color=MUTED, width=1)
        self.where.pack(side="left", fill="x", expand=True, padx=px(9))
        button(actions, "Open folder", self.open_folder).pack(side="left")
        self.resume_btn = button(actions, "Resume…", self.pick_job)
        self.resume_btn.pack(side="left", padx=(px(8), 0))
        self.pause = button(actions, "Pause", self.pause_work)
        self.pause.pack(side="left", padx=px(8))
        self.go = button(actions, "Download", self.start, True)
        self.go.pack(side="left")
        self.bar = ttk.Progressbar(foot, maximum=100, length=100)
        self.bar.pack(fill="x", pady=(px(10), px(4)), ipady=0)
        self.status = label(foot, "Ready", 9, color=MUTED, width=1)
        self.status.pack(fill="x")
        self.panes = tk.PanedWindow(
            body, orient="vertical", bg=BG, bd=0, sashwidth=px(6), sashrelief="flat"
        )
        self.panes.pack(fill="both", expand=True)
        self.vbox = tk.Frame(self.panes, bg=BG)
        self.abox = tk.Frame(self.panes, bg=BG)
        self.vtitle = label(self.vbox, "Video", 10, True)
        self.vtitle.pack(fill="x", pady=(px(4), px(5)))
        self.v = Grid(
            self.vbox,
            [
                ("ID", 74),
                ("Resolution", 120),
                ("FPS", 60),
                ("Codec", 84),
                ("Range", 76),
                ("kbps", 80),
                ("Audio", 111),
                ("File", 67),
                ("Source", 76),
                ("Size", 112),
            ],
            self.refresh,
        )
        self.atitle = label(self.abox, "Audio", 10, True)
        self.atitle.pack(fill="x", pady=(px(4), px(5)))
        self.a = Grid(
            self.abox,
            [
                ("ID", 80),
                ("Codec", 90),
                ("Language", 135),
                ("kbps", 80),
                ("Channels", 90),
                ("kHz", 70),
                ("File", 74),
                ("Source", 80),
                ("Size", 112),
            ],
            self.refresh,
        )
        self.layout = None
        self.link.trace_add("write", lambda *_: self.refresh())
        self.set_busy("")
        self.entry.focus_set()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.timer = root.after(80, self.poll)
        if job:
            root.title("UTube  ·  Choose formats")
            self.folder = Path(job.folder)
            self.where.config(text=job.folder)
            self.link.set(job.url)
            self.pending = job.exact
            self.entry.configure(state="readonly")
            self.paste.pack_forget()
            self.resume_btn.pack_forget()
            self.pause.pack_forget()
            self.go.configure(text="Save to queue")
            self.scan()

    def paste_link(self):
        try:
            self.link.set(self.root.clipboard_get().strip())
        except tk.TclError:
            self.status.config(text="Copy a YouTube link first.")

    def change_folder(self):
        path = filedialog.askdirectory(initialdir=self.folder, title="Choose a download folder")
        if path:
            self.folder = Path(path)
            self.where.config(text=str(self.folder))
            try:
                PREF.parent.mkdir(parents=True, exist_ok=True)
                PREF.write_text(path, encoding="utf8")
            except OSError:
                self.status.config(text="This folder will be used for this session only.")

    def open_folder(self):
        try:
            os.startfile(self.folder)
        except OSError as exc:
            messagebox.showerror("Cannot open folder", str(exc))

    def pick_job(self):
        jobs = s.unfinished(self.folder)
        if not jobs:
            messagebox.showinfo(
                "Resume", "No unfinished downloads here. Use Save to… to check a different folder."
            )
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Resume a download")
        dialog.configure(bg=BG, padx=px(14), pady=px(14))
        dialog.transient(self.root)
        label(dialog, "Unfinished downloads", 13, True).pack(fill="x")
        label(dialog, str(self.folder), 9, color=MUTED).pack(fill="x", pady=(0, px(9)))
        grid = ttk.Treeview(
            dialog,
            columns=("title", "tracks", "size"),
            show="headings",
            height=min(9, len(jobs) + 1),
            selectmode="browse",
        )
        for key, title, width in [
            ("title", "Video", 380),
            ("tracks", "Formats", 130),
            ("size", "Saved", 100),
        ]:
            grid.column(key, width=px(width))
            grid.heading(key, text=title)
        for i, job in enumerate(jobs):
            ids = " + ".join(x for x in [job["video"], job["audio"]] if x)
            if job.get("silent"):
                ids += " (silent)"
            grid.insert("", "end", iid=str(i), values=(job["title"], ids, s.size(job["bytes"])))
        grid.pack(fill="both", expand=True)
        grid.selection_set("0")

        def choose(*args):
            if not grid.selection():
                return
            self.pending = jobs[int(grid.selection()[0])]
            dialog.destroy()
            self.link.set(self.pending["url"])
            self.scan()

        grid.bind("<Double-Button-1>", choose)
        button(dialog, "Load selection", choose, True).pack(anchor="e", pady=(px(9), 0))
        dialog.grab_set()

    def restore(self, job):
        if not job:
            return
        self.mode.set(MODES[2] if not job["video"] else MODES[1] if job.get("silent") else MODES[0])
        for grid, key in ((self.v, "video"), (self.a, "audio")):
            if not job[key]:
                continue
            idx = next((i for i, f in grid.rows.items() if f["format_id"] == job[key]), None)
            if idx is None:
                grid.tree.selection_remove(*grid.tree.selection())
                self.status.config(
                    text="A saved format is no longer available. Choose another to start a new file."
                )
                self.refresh()
                return
            grid.tree.selection_set(idx)
            grid.tree.see(idx)
        self.refresh()
        self.status.config(text="Selection restored. Click Download to continue matching tracks.")

    def set_busy(self, what):
        self.busy = what
        for w in [self.entry, self.paste, self.scan_btn, self.choose, self.resume_btn, *self.radios]:
            w.configure(state="disabled" if what else "normal")
        if self.job:
            self.entry.configure(state="readonly")
        self.pause.configure(state="normal" if what == "download" else "disabled")
        for grid in (self.v, self.a):
            grid.tree.state(["disabled"] if what else ["!disabled"])
        self.refresh()

    def choice(self):
        mode = self.mode.get()
        v = self.v.get() if mode != MODES[2] else None
        silent = mode == MODES[1]
        need = not silent and not (v and s.audio(v))
        a = self.a.get() if need else None
        return v, a, silent, need

    def refresh(self):
        v, a, silent, need = self.choice()
        show_v = self.mode.get() != MODES[2]
        if self.layout != (show_v, need):
            self.layout = (show_v, need)
            for pane in list(self.panes.panes()):
                self.panes.forget(pane)
            if show_v:
                self.panes.add(self.vbox, minsize=px(92), stretch="always", height=px(245))
            if need:
                self.panes.add(self.abox, minsize=px(92), stretch="always", height=px(175))
        if self.info:
            self.vtitle.config(
                text=f"Video  ({len(self.v.rows)})"
                + (
                    "   ·   Sound will be removed"
                    if silent
                    else "   ·   For separate audio, choose a track below"
                    if need
                    else "   ·   Includes audio"
                )
            )
            self.atitle.config(
                text=f"Audio  ({len(self.a.rows)})"
                + ("   ·   Choose a track for your video" if show_v else "   ·   Save only this track")
            )
        valid = self.info and (not show_v or v) and (not need or a)
        if valid:
            try:
                valid = s.youtube_url(self.link.get()) == self.info["url"]
            except ValueError:
                valid = False
        self.go.configure(state="normal" if valid and not self.busy else "disabled")
        if not valid:
            self.summary.config(text="Select a format" if self.info else "No format selected")
            self.name.config(
                text="Use Show formats for a new link."
                if self.info
                else "Choose your save folder below."
            )
            return
        selected = [x for x in (v, a) if x]
        n = [s.estimate(x, self.info["duration"]) for x in selected]
        total = "~" + s.size(sum(n)) if all(n) else "Unknown size"
        bits = []
        if v:
            bits.append(f"{v['format_id']}   {v.get('resolution', 'Video')}  {s.codec(v.get('vcodec'))}")
        if a:
            bits.append(
                f"{a['format_id']}   {s.codec(a.get('acodec'))}  {a.get('language') or ''}".strip()
            )
        elif silent:
            bits.append("No audio")
        else:
            bits.append(s.codec(v.get("acodec")) + " included")
        self.summary.config(
            text=("    ·    " if silent else "    +    ").join(bits)
            + "      →      "
            + s.extension(v, a).upper()
            + "    "
            + total
        )
        self.name.config(text=s.filename(self.info, v, a, silent))

    def populate(self, info):
        self.info = info
        vs = [f for f in info["formats"] if s.video(f)]
        aus = [f for f in info["formats"] if not s.video(f) and s.audio(f)]
        vs.sort(
            key=lambda f: (f.get("height") or 0, s.direct(f), f.get("fps") or 0, f.get("tbr") or 0),
            reverse=True,
        )
        aus.sort(
            key=lambda f: (f.get("language_preference") or -1, s.direct(f), f.get("abr") or 0),
            reverse=True,
        )
        default_v = next((f for f in vs if s.direct(f) and (aus or s.audio(f))), None)
        default_v = default_v or next((f for f in vs if s.audio(f)), vs[0] if vs else None)
        default_a = None
        if aus:
            best_lang = aus[0].get("language")
            default_a = next(
                (
                    f
                    for f in aus
                    if s.codec(f.get("acodec")) == "AAC"
                    and f.get("language") == best_lang
                    and s.direct(f)
                ),
                aus[0],
            )
        self.mode.set(
            MODES[2] if not vs else MODES[1] if not aus and not s.audio(default_v) else MODES[0]
        )
        self.v.fill(vs, info["duration"], default_v)
        self.a.fill(aus, info["duration"], default_a)
        self.title.config(text=info["title"])
        self.sub.config(
            text=f"{info['channel']}    •    {s.clock(info['duration'])}    •    "
            "Direct supports parallel transfers. HLS sizes may vary."
        )
        self.refresh()
        self.status.config(text="Choose your tracks, check the output above, then click Download.")

    def worker(self, kind, fn):
        self.stop.clear()
        self.set_busy(kind)
        self.bar.configure(value=0)
        if kind == "scan":
            self.bar.configure(mode="indeterminate")
            self.bar.start(16)

        def task():
            try:
                result = fn()
                self.events.put((kind, result))
            except s.Paused:
                self.events.put(("paused", None))
            except Exception as e:
                self.events.put(("error", str(e)))

        threading.Thread(target=task, daemon=True).start()

    def scan(self):
        if self.busy:
            return
        try:
            url = s.youtube_url(self.link.get())
        except ValueError as exc:
            self.status.config(text=str(exc))
            return
        self.status.config(text="Reading available formats from YouTube…")
        self.worker("scan", lambda: s.inspect_link(url))

    def start(self):
        if self.busy or self.go.instate(["disabled"]):
            return
        v, a, silent, _ = self.choice()
        info, folder = self.info, self.folder
        if self.job:
            self.apply(info, v, a, silent, folder)
            self.close()
            return
        self.status.config(text="Preparing download…")

        task = batch.Job(info["url"], info["title"], str(folder))
        task.pin(info, v, a, silent)

        def report(event, data):
            if event == "progress":
                self.events.put((event, data))

        self.worker("download", lambda: batch.fetch(task, self.stop, report))

    def pause_work(self):
        self.stop.set()
        self.pause.configure(state="disabled")
        self.status.config(text="Pausing after active requests finish…")

    def poll(self):
        while not self.events.empty():
            event, data = self.events.get()
            if event == "progress":
                if self.stop.is_set():
                    continue
                stage, n, total, speed = data
                self.bar.configure(value=min(100, 100 * n / total) if total else 0)
                if stage.startswith("Saving"):
                    self.pause.configure(state="disabled")
                else:
                    stage += "    ·    " + s.size(n)
                    if total:
                        stage += f" / {s.size(total)}   ({min(100, n / total * 100):.1f}%)"
                    if speed:
                        stage += "    ·    " + s.size(speed) + "/s"
                        if total and total > n:
                            stage += "    ·    ETA " + s.clock((total - n) / speed)
                self.status.config(text=stage)
                continue
            self.bar.stop()
            self.bar.configure(mode="determinate", value=0)
            self.set_busy("")
            pending, self.pending = self.pending, None
            if event == "scan":
                self.populate(data)
                self.restore(pending)
                if self.job:
                    self.status.config(text="Choose the tracks for this video and click Save to queue.")
            elif event == "paused":
                self.status.config(
                    text="Paused. Click Download with the same selection and folder to resume."
                )
            elif event == "download":
                self.bar.configure(value=100)
                self.status.config(
                    text="Saved and verified   ·   "
                    + s.size(data.stat().st_size)
                    + "   ·   "
                    + data.name
                )
            elif event == "error":
                self.status.config(
                    text="Stopped. Refresh formats and retry the same selection to resume."
                )
                messagebox.showerror("UTube", re.sub(r"https?://\S+", "[link]", data)[:750])
        if self.root.winfo_exists():
            self.timer = self.root.after(90, self.poll)

    def close(self):
        if self.busy == "download":
            if messagebox.askyesno(
                "Pause download?", "Pause and close when the current requests finish?"
            ):
                self.pause_work()

                def finish():
                    if self.busy:
                        self.root.after(250, finish)
                    else:
                        self.root.destroy()

                finish()
        else:
            self.root.after_cancel(self.timer)
            self.root.destroy()
