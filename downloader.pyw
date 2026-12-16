"""Desktop queue manager. Run with Python 3.14."""

import ctypes
import os
import queue
import re
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import streams as s
    import batch
    from picker import App, DATA, BG, BLUE, INK, LINE, MUTED, NAVY, brand, button, configure, label, px
except Exception as exc:
    hint = (
        "Download a fresh copy of UTube.exe."
        if getattr(sys, "frozen", False)
        else "Run setup.cmd with Python 3.14 installed."
    )
    messagebox.showerror("UTube", f"{exc}\n{hint}")
    raise


class Manager:
    def __init__(self, root, data=DATA):
        self.root = root
        compact = configure(root)
        self.path = data / "queue.json"
        self.jobs = batch.load(self.path)
        self.by_id = {j.key: j for j in self.jobs}
        self.folder = Path.home() / "Downloads"
        try:
            saved = Path((data / "save-folder.txt").read_text(encoding="utf8"))
            if saved.is_dir():
                self.folder = saved
        except OSError:
            pass
        self.running = self.importing = self.closing = self.dirty = False
        self.active = self.editing = None
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.cancel_import = threading.Event()
        self.expand = tk.BooleanVar(value=False)
        self.profile = tk.StringVar(value=batch.DEFAULT_PROFILE)

        top = tk.Frame(root, bg=NAVY, padx=px(20), pady=px(8 if compact else 12))
        top.pack(fill="x")
        brand(top)
        self.single = button(top, "Single video", lambda: self.picker(None))
        self.single.pack(side="right")
        body = tk.Frame(root, bg=BG, padx=px(20), pady=px(9 if compact else 14))
        body.pack(fill="both", expand=True)

        def row(pady=4):
            frame = tk.Frame(body, bg=BG)
            frame.pack(fill="x", pady=px(pady))
            return frame

        heading = row(2)
        label(heading, "Video and playlist links", 11, True).pack(side="left")
        ttk.Checkbutton(
            heading,
            text="Include the full playlist with video links",
            variable=self.expand,
            style="UTube.TCheckbutton",
        ).pack(side="right")
        entry = row()
        tools = tk.Frame(entry, bg=BG)
        tools.pack(side="right", fill="y", padx=(px(12), 0))
        self.paste = button(tools, "Paste links", self.paste_links)
        self.paste.pack(fill="both", expand=True)
        self.add = button(tools, "Add to queue", self.import_links, True)
        self.add.pack(fill="both", expand=True, pady=(px(8), 0))
        self.text = tk.Text(
            entry,
            height=3 if compact else 4,
            wrap="char",
            foreground=INK,
            insertbackground=BLUE,
            font=("Segoe UI", 10),
            padx=px(8),
            pady=px(6),
            relief="flat",
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=BLUE,
            undo=True,
        )
        scroll = ttk.Scrollbar(entry, command=self.text.yview)
        scroll.pack(side="right", fill="y")
        self.text.configure(yscrollcommand=scroll.set)
        self.text.pack(fill="both", expand=True)
        settings = row(5 if compact else 9)
        label(settings, "Quality", 10, True).pack(side="left", padx=(0, px(9)))
        self.quality = ttk.Combobox(
            settings, textvariable=self.profile, values=batch.PROFILES, width=16, state="readonly"
        )
        self.quality.pack(side="left")
        self.quality.bind("<<ComboboxSelected>>", lambda _: self.quality.selection_clear())
        button(settings, "Apply to selected", self.set_quality).pack(side="left", padx=(px(8), px(15)))
        tk.Frame(settings, width=px(1), bg=LINE).pack(side="left", fill="y", pady=px(5))
        button(settings, "Save to…", self.choose_folder).pack(side="left", padx=(px(15), 0))
        self.where = label(settings, str(self.folder), 9, color=MUTED, width=1)
        self.where.pack(side="left", fill="x", expand=True, padx=px(10))
        button(settings, "Open folder", self.open_folder).pack(side="right")
        counts = row(3 if compact else 6)
        self.count = label(counts, "", 11, True)
        self.count.pack(side="left")
        label(counts, "Double-click a video to choose its formats", 9, color=MUTED).pack(side="right")
        bottom = tk.Frame(body, bg=BG)
        bottom.pack(side="bottom", fill="x")
        grid = tk.Frame(body, bg=LINE, padx=1, pady=1)
        grid.pack(fill="both", expand=True, pady=(px(3), 0))
        specs = [
            ("#", 42),
            ("Video", 315),
            ("Quality and formats", 234),
            ("Size", 95),
            ("Status", 108),
            ("Progress", 135),
        ]
        self.tree = ttk.Treeview(
            grid, columns=[c[0] for c in specs], show="headings", selectmode="extended", height=4
        )
        for i, (name, width) in enumerate(specs):
            self.tree.heading(name, text=name, anchor="w" if i in (1, 2) else "center")
            self.tree.column(
                name, width=px(width), minwidth=px(30), anchor="w" if i in (1, 2) else "center"
            )
        for key, color in [
            ("Failed", "#ac3535"),
            ("Done", "#09734a"),
            ("Downloading", BLUE),
            ("Checking", BLUE),
            ("Paused", "#875b12"),
        ]:
            self.tree.tag_configure(key, foreground=color)
        self.tree.tag_configure("stripe", background="#f5f8fc")
        bar = ttk.Scrollbar(grid, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind(
            "<Double-Button-1>", lambda e: self.edit() if self.tree.identify_row(e.y) else None
        )
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.details())
        self.tree.bind("<Delete>", lambda _: self.remove())
        actions = tk.Frame(bottom, bg=BG)
        actions.pack(fill="x", pady=(px(7 if compact else 12), px(5 if compact else 8)))
        for title, fn in [
            ("Formats…", self.edit),
            ("Move up", lambda: self.move(-1)),
            ("Move down", lambda: self.move(1)),
            ("Pause", self.pause),
            ("Resume / retry", self.retry),
            ("Remove", self.remove),
        ]:
            if title in ("Move up", "Pause", "Remove"):
                tk.Frame(actions, width=px(1), bg=LINE).pack(
                    side="left", fill="y", pady=px(5), padx=(px(3), px(10))
                )
            button(actions, title, fn).pack(side="left", padx=(0, px(7)))
        button(actions, "Clear done", self.clear).pack(side="right")
        self.detail = label(bottom, "", 9, color=MUTED, width=1)
        self.detail.pack(fill="x")
        controls = tk.Frame(bottom, bg=BG)
        controls.pack(fill="x", pady=(px(5 if compact else 8), px(6)))
        self.run_btn = button(controls, "Start queue", self.toggle, True)
        self.run_btn.pack(side="right", padx=(px(8), 0))
        self.current = label(controls, "Ready", 10, True, BLUE, width=1)
        self.current.pack(side="left", fill="x", expand=True)
        self.bar = ttk.Progressbar(bottom, maximum=100)
        self.bar.pack(fill="x")
        self.status = label(
            bottom, "Paste one or more links, then click Add to queue.", 9, color=MUTED, width=1
        )
        self.status.pack(fill="x", pady=(px(4), 0))
        self.draw()
        self.text.focus_set()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.timer = root.after(100, self.poll)

    def selected(self):
        return [self.by_id[k] for k in self.tree.selection() if k in self.by_id]

    def message(self, msg):
        self.status.config(text=msg)

    def write(self):
        try:
            batch.persist(self.path, self.jobs)
            self.dirty = False
            return True
        except OSError as exc:
            self.running = False
            self.message("Cannot save queue. Check free space and permissions. " + str(exc))
            self.dirty = True
            return False

    def draw(self):
        focus = self.tree.selection()
        view = self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        for i, j in enumerate(self.jobs):
            self.tree.insert(
                "",
                "end",
                iid=j.key,
                values=(
                    i + 1,
                    j.title,
                    j.profile,
                    ("~" if j.state != "Done" else "") + s.size(j.estimate) if j.estimate else s.DASH,
                    j.state,
                    "100%" if j.state == "Done" else s.DASH,
                ),
                tags=(j.state, "stripe" if i % 2 else ""),
            )
        self.tree.selection_set([k for k in focus if k in self.by_id])
        if focus:
            self.tree.yview_moveto(view)
        self.count.config(
            text=f"Queue  ·  {len(self.jobs)} {'video' if len(self.jobs) == 1 else 'videos'}"
            + (
                f"  ·  {sum(j.state == 'Done' for j in self.jobs)} done  ·  {sum(j.state == 'Failed' for j in self.jobs)} failed"
                if self.jobs
                else ""
            )
        )
        self.run_btn.config(
            text="Pause queue" if self.running else "Start queue",
            state="disabled" if self.closing else "normal",
        )
        self.single.configure(state="disabled" if self.running or self.active else "normal")
        self.details()

    def details(self):
        rows = self.selected()
        if len(rows) == 1:
            j = rows[0]
            self.detail.config(text=j.detail or j.output or f"{j.title}    •    {j.folder}")
        else:
            self.detail.config(
                text=f"{len(rows)} selected" if rows else "Use Ctrl or Shift to select multiple videos."
            )

    def paste_links(self):
        try:
            value = self.root.clipboard_get()
            self.text.insert(
                "end", ("\n" if self.text.get("1.0", "end").strip() else "") + value.strip()
            )
            self.text.see("end")
        except tk.TclError:
            self.message("Copy one or more links first.")

    def import_links(self):
        if self.closing:
            return
        if self.importing:
            self.cancel_import.set()
            self.message("Stopping import…")
            return
        text = self.text.get("1.0", "end").strip()
        if not text:
            self.message("Paste at least one YouTube video or playlist link.")
            return
        self.input_profile, self.input_folder = self.profile.get(), str(self.folder)
        self.importing = True
        self.add.config(text="Stop import")
        self.text.config(state="disabled")
        self.paste.config(state="disabled")
        self.cancel_import.clear()
        self.added = self.duplicates = self.skipped = 0
        self.last_error = ""
        expand = self.expand.get()
        self.message("Reading links and playlist entries…")

        def work():
            try:
                batch.expand(text, expand, self.cancel_import, self.emit)
            except s.Paused:
                pass
            except Exception as e:
                self.emit("skipped", batch.clean_error(e))
            finally:
                self.emit("imported", None)

        threading.Thread(target=work, daemon=True).start()

    def editable(self):
        return [j for j in self.selected() if j is not self.active and j.state != "Done"]

    def set_quality(self):
        rows = self.editable()
        if not rows:
            self.message("Select queued, paused or failed videos to change quality.")
            return
        for j in rows:
            j.reset(self.profile.get())
        self.write()
        self.draw()

    def choose_folder(self):
        path = filedialog.askdirectory(initialdir=self.folder, title="Save new and selected videos here")
        if path:
            self.folder = Path(path)
            self.where.config(text=path)
            for job in self.editable():
                job.folder = path
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                (self.path.parent / "save-folder.txt").write_text(path, encoding="utf8")
            except OSError:
                self.message("Could not remember the default folder.")
            self.write()
            self.details()

    def open_folder(self):
        rows = self.selected()
        folder = Path(rows[0].folder) if rows else self.folder
        try:
            os.startfile(folder)
        except OSError as e:
            self.message(str(e))

    def picker(self, job):
        if self.editing:
            return
        self.editing = job
        dialog = tk.Toplevel(self.root)
        dialog.transient(self.root)

        def apply(info, v, a, silent, folder):
            job.reset(self.profile.get())
            job.pin(info, v, a, silent)
            job.folder = str(folder)
            self.write()
            self.draw()
            self.message("Saved exact format selection for " + job.title)

        App(dialog, job, apply)
        dialog.grab_set()
        self.root.wait_window(dialog)
        self.editing = None
        self.advance()

    def edit(self):
        if len(self.selected()) == 1 and self.editable():
            self.picker(self.selected()[0])
        else:
            self.message("Select one waiting, paused or failed video to choose its formats.")

    def move(self, direction):
        chosen = {j.key for j in self.selected()}
        order = range(1, len(self.jobs)) if direction < 0 else range(len(self.jobs) - 2, -1, -1)
        for i in order:
            other = i + direction
            if self.jobs[i].key in chosen and self.jobs[other].key not in chosen:
                self.jobs[i], self.jobs[other] = self.jobs[other], self.jobs[i]
        self.write()
        self.draw()
        if self.tree.selection():
            self.tree.see(self.tree.selection()[0])

    def remove(self):
        rows = self.selected()
        if self.active in rows:
            self.message("Pause the active video and wait for it to stop before removing it.")
            return
        self.discard(rows)

    def clear(self):
        self.discard([j for j in self.jobs if j.state == "Done"])

    def discard(self, rows):
        keys = {j.key for j in rows}
        self.jobs = [j for j in self.jobs if j.key not in keys]
        for key in keys:
            self.by_id.pop(key)
        self.write()
        self.draw()
        self.message("Removed from the queue. Saved files and partial downloads are kept.")

    def pause(self):
        for j in self.selected():
            if j is self.active:
                self.stop.set()
                self.message("Pausing the current video…")
            elif j.state == "Queued":
                j.state = "Paused"
        self.write()
        self.draw()

    def retry(self):
        for j in self.editable():
            j.state, j.detail = "Queued", ""
        self.write()
        self.draw()
        self.message(
            "Selected items queued. Start the queue to continue."
            if not self.running
            else "Queued for retry."
        )
        self.advance()

    def toggle(self):
        if self.running:
            self.running = False
            self.stop.set()
            self.message("Queue paused. Start queue to continue.")
        elif self.active:
            self.message("Wait for the current transfer to pause.")
        else:
            self.running = True
            for j in self.jobs:
                if j.state == "Paused" and j.detail == "Queue paused":
                    j.state, j.detail = "Queued", ""
            if not self.write():
                return
            self.advance()
        self.draw()

    def advance(self):
        if not self.running or self.active or self.editing or self.closing:
            return
        job = next((j for j in self.jobs if j.state == "Queued"), None)
        if not job:
            self.running = False
            self.current.config(text="No queued videos left. Resume paused or failed items to run them.")
            self.draw()
            return
        job.state, job.detail = "Checking", ""
        if not self.write():
            job.state = "Queued"
            self.draw()
            return
        self.active = job
        self.stop.clear()
        self.bar.config(value=0)
        self.current.config(text="Checking formats   ·   " + job.title)
        self.draw()
        from dataclasses import replace

        task = replace(job)

        def work():
            try:
                path = batch.fetch(task, self.stop, self.emit)
                self.emit("done", (str(path), path.stat().st_size))
            except s.Paused:
                self.emit("paused", None)
            except Exception as exc:
                self.emit("failed", batch.clean_error(exc))

        threading.Thread(target=work, daemon=True).start()

    def emit(self, event, data):
        self.events.put((event, data))

    def handle(self, event, data):
        job = self.active
        if event == "item":
            url, title = data
            entry = batch.Job(url, title, self.input_folder, self.input_profile)
            if entry.key in self.by_id:
                self.duplicates += 1
            else:
                self.by_id[entry.key] = entry
                self.jobs.append(entry)
                self.added += 1
                self.dirty = True
            self.message(f"Importing   ·   {self.added} added   ·   {self.duplicates} duplicates")
        elif event == "title":
            key, title = data
            if key in self.by_id and self.by_id[key].title == key:
                self.by_id[key].title = title
                self.dirty = True
        elif event == "duplicate":
            self.duplicates += 1
        elif event == "skipped":
            self.skipped += 1
            self.last_error = data
        elif event == "imported":
            self.importing = False
            self.add.config(text="Add to queue")
            self.paste.config(state="normal")
            self.text.config(state="normal")
            if self.added and not self.skipped and not self.cancel_import.is_set():
                self.text.delete("1.0", "end")
            self.message(
                f"{self.added} added   ·   {self.duplicates} duplicates   ·   {self.skipped} skipped   "
                + self.last_error
            )
            self.write()
            self.draw()
        elif event == "resolved":
            job.title, job.profile, job.exact = data.title, data.profile, data.exact
            job.state, job.estimate = "Downloading", data.estimate
            self.write()
            self.draw()
        elif event == "refresh":
            self.current.config(text="Refreshing expired links…")
        elif event == "progress":
            stage, n, total, speed = data
            ratio = min(100, n * 100 / total) if total else 0
            self.bar.config(value=ratio)
            self.tree.set(
                job.key, "Progress", f"{stage.split()[0]}   {ratio:.1f}%" if total else "Working…"
            )
            parts = [stage, s.size(n) + (" / " + s.size(total) if total else "")]
            if speed:
                parts.append(s.size(speed) + "/s")
                if total and total > n:
                    parts.append("ETA " + s.clock((total - n) / speed))
            self.current.config(text="   ·   ".join(parts) + "   ·   " + job.title)
        elif event in ("done", "paused", "failed"):
            self.active = None
            if event == "done":
                job.output, job.estimate = data
                job.state = "Done"
                self.bar.config(value=100)
                self.message("Saved and verified   ·   " + job.title)
            elif event == "paused":
                job.state = "Paused"
                job.detail = "Queue paused" if not self.running else "Paused individually"
            else:
                job.state, job.detail = "Failed", data
                if re.search(
                    r"(?i)\b429\b|too many requests|disk full|space left|disk space|free for the download|winerror 112",
                    data,
                ):
                    self.running = False
                    self.message("Queue stopped. Resolve the issue and retry. " + data)
                else:
                    self.message(data)
            self.current.config(text=job.state + "   ·   " + job.title)
            self.write()
            self.draw()
            self.advance()

    def poll(self):
        progress = None
        for _ in range(500):
            try:
                event, data = self.events.get_nowait()
            except queue.Empty:
                break
            if event == "progress":
                progress = data
            else:
                if event in ("done", "failed", "paused"):
                    progress = None
                self.handle(event, data)
        if progress and self.active:
            self.handle("progress", progress)
        if self.dirty and self.importing:
            self.write()
            self.draw()
        if self.closing and not self.active and not self.importing:
            self.close()
            return
        self.timer = self.root.after(100, self.poll)

    def close(self):
        if self.active or self.importing:
            if not self.closing and not messagebox.askyesno(
                "Close downloader", "Pause downloads and stop importing?"
            ):
                return
            self.running = False
            self.closing = True
            self.stop.set()
            self.cancel_import.set()
            self.draw()
            self.message("Waiting for active requests to finish…")
            return
        if self.dirty and not self.write():
            messagebox.showerror(
                "Queue could not be saved", "Check available disk space before closing."
            )
            self.closing = False
            self.root.after_cancel(self.timer)
            self.timer = self.root.after(100, self.poll)
            return
        self.root.after_cancel(self.timer)
        self.root.destroy()


if __name__ == "__main__":
    import msvcrt

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("UTube.Windows")
    main = tk.Tk()
    main.withdraw()
    if sys.argv[1:2] == ["--self-test"]:
        from diagnostics import check

        sys.exit(check(main, Manager, sys.argv[2:]))
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        with (DATA / "queue.lock").open("a+b") as handle:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                messagebox.showinfo("UTube", "The download queue is already open.")
            else:
                Manager(main)
                main.deiconify()
                main.mainloop()
    except Exception as exc:
        messagebox.showerror("Could not load downloader", f"{exc}\nQueue location: {DATA}")
