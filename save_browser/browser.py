"""TES Observatory save browser. Run with Python 3.12+ on Windows."""
from datetime import datetime
import json
import os
from pathlib import Path
from queue import SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import actions
from header import EXT, inspect, local, restriction

COLUMNS = dict(file="Save file", nation="Nation", turn="Turn", year="Est. year", mod="Mod",
               modified="Modified", size="Size", slot="Slot", revision="Revision", game="Campaign",
               leader="Leader", player="Player", level="Difficulty", speed="Speed", world="Map size",
               script="Map script", reseed="Reseed", mode="Mode", humans="Humans", maximum="Turn limit",
               era="Era", climate="Climate", sea="Sea level", victories="Victories", options="Game options",
               folder="Folder", format="Format", status="Header status")
DEFAULTS = list(COLUMNS)[:7]
PREFS = Path(os.environ["LOCALAPPDATA"]) / "TES-Observatory/save-columns.json"
INK, TEAL, PAPER = "#182f3a", "#11655d", "#f5f6f3"


def preferences(path):
    try:
        cols = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(cols, list) and all(isinstance(k, str) and k in COLUMNS for k in cols):
            return [k for k in COLUMNS if k == "file" or k in cols]
    except (OSError, ValueError):
        pass
    return DEFAULTS.copy()


def display(row, key):
    value = row.get(key)
    if value in ("", None):
        return "—"
    if key == "size":
        return f"{value / 1024:,.0f} KiB"
    if key == "modified":
        try:
            return datetime.fromtimestamp(value / 1e9).strftime("%Y-%m-%d  %H:%M")
        except (ValueError, OSError, OverflowError):
            return "—"
    return str(value)


def scan(paths):
    rows = {}
    for path in paths:
        if path.suffix.casefold() == EXT and path not in rows:
            rows[path] = inspect(path)
    return list(rows.values())


def folder_rows(folder):
    if not local(folder):
        raise ValueError("Choose a local folder without directory links.")
    paths = []
    for root, dirs, files in folder.walk(on_error=raise_io):
        dirs[:] = [name for name in dirs if not (root / name).is_junction()]
        paths.extend(root / name for name in files if name.casefold().endswith(EXT))
    return scan(paths)


def raise_io(exc):
    raise exc


def button(parent, label, cmd, accent=False):
    return tk.Button(parent, text=label, command=cmd, relief="flat", borderwidth=0,
                     cursor="hand2", font=("Segoe UI", 10, "bold"), padx=12, pady=7,
                     background=TEAL if accent else "#e2e8e7",
                     foreground="white" if accent else INK, disabledforeground="#889998",
                     activebackground="#bdddd4", activeforeground=INK)


class Browser:
    def __init__(self, root):
        self.root = root
        root.title("TES Observatory  ·  Save browser  ·  1.1.0")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.geometry("1110x690")
        root.minsize(890, 600)
        root.configure(background=PAPER)
        root.option_add("*Font", "{Segoe UI} 10")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Treeview", rowheight=31, background="white", foreground=INK, borderwidth=0)
        style.configure("Treeview.Heading", foreground=INK, font=("Segoe UI", 9, "bold"), padding=6)
        style.map("Treeview", background=[("selected", "#c5e8de")], foreground=[("selected", INK)])
        self.rows, self.columns = [], preferences(PREFS)
        self.sources = None
        self.busy = False
        self.job = self.reports = None
        self.messages = SimpleQueue()
        self.query = tk.StringVar()
        self.key, self.desc = "modified", True

        top = tk.Frame(root, bg=INK, padx=20, pady=13)
        top.pack(fill="x")
        tk.Label(top, text="TES  /  OBSERVATORY", bg=INK, fg="#9cdbcc",
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Label(top, text="Save browser", bg=INK, fg="white",
                 font=("Segoe UI", 17, "bold")).pack(side="left", padx=20)
        tk.Label(top, text="WTP 4.2.1    ·    1.1.0", bg=INK, fg="white").pack(side="right")

        body = tk.Frame(root, bg=PAPER, padx=18, pady=14)
        body.pack(fill="both", expand=True)
        bar = tk.Frame(body, bg=PAPER)
        bar.pack(fill="x", pady=(0, 12))
        self.selectors = []
        for label, fn in (("Choose saves…", self.choose), ("Open folder…", self.folder),
                          ("Refresh", self.refresh), ("Columns", self.picker)):
            b = button(bar, label, fn, label == "Choose saves…")
            b.pack(side="left", padx=(0, 6))
            self.selectors.append(b)
        search = ttk.Entry(bar, textvariable=self.query, width=24)
        search.pack(side="right", ipady=4)
        self.query.trace_add("write", lambda *_: self.render())
        self.count = tk.Label(bar, bg=PAPER, fg=INK)
        self.count.pack(side="right", padx=9)
        self.search = search

        table = tk.Frame(body)
        table.pack(fill="both", expand=True)
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=list(COLUMNS), show="headings", selectmode="browse", height=7)
        for key in COLUMNS:
            self.tree.heading(key, command=lambda name=key: self.sort(name))
            width = {"file": 241, "mod": 164, "folder": 325, "modified": 163,
                     "turn": 72, "year": 91, "size": 87, "slot": 65}.get(key, 142)
            self.tree.column(key, width=width, minwidth=width, stretch=key in ("file", "nation"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        for orient, row, col, sticky in (("vertical", 0, 1, "ns"), ("horizontal", 1, 0, "ew")):
            name = "y" if row == 0 else "x"
            sb = ttk.Scrollbar(table, orient=orient, command=getattr(self.tree, name+"view"))
            sb.grid(row=row, column=col, sticky=sticky)
            self.tree.configure(**{name+"scrollcommand": sb.set})
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.selected())
        self.tree.bind("<Double-1>", lambda e: self.details() if self.tree.identify_row(e.y) else None)
        self.tree.bind("<Return>", lambda _: self.details())

        box = tk.Frame(body, bg="white", padx=14, pady=10)
        box.pack(side="bottom", before=table, fill="x", pady=(12, 0))
        self.title = tk.Label(box, bg="white", fg=INK, font=("Segoe UI", 12, "bold"), anchor="w")
        self.title.pack(fill="x")
        self.info = tk.Label(box, bg="white", fg=TEAL, anchor="w", justify="left", wraplength=800)
        self.info.pack(fill="x", pady=(3, 10))
        opts = tk.Frame(box, bg="white")
        opts.pack(fill="x")
        self.options = []
        for key, default, width in (("Turns", "5", 4), ("Seed", "0", 10), ("Freight town", "-1", 10)):
            tk.Label(opts, text=key, bg="white", fg=INK).pack(side="left")
            field = ttk.Entry(opts, width=width)
            field.insert(0, default)
            field.pack(side="left", padx=(4, 10), ipady=3)
            self.options.append(field)
        self.ai = button(opts, "Load and simulate…", lambda: self.start(True), True)
        self.play = button(opts, "Load game…", lambda: self.start(False))
        self.more = button(opts, "Details", self.details)
        for b in (self.ai, self.play, self.more):
            b.pack(side="right", padx=(7, 0))
        tk.Label(box, bg="white", fg="#485f68", anchor="w",
                 text="Simulation only   ·   1–200 turns   ·   Seed 0 keeps game policy   ·   Town −1 disables freight tracking").pack(fill="x", pady=(6, 0))
        foot = tk.Frame(body, bg=PAPER)
        foot.pack(side="bottom", before=box, fill="x", pady=(10, 0))
        self.status = tk.Label(foot, bg=PAPER, fg=INK, anchor="w", justify="left", wraplength=530)
        self.status.pack(side="left")
        self.stop = button(foot, "Cancel trial", self.stop_trial)
        self.stop.pack(side="right")
        self.open_reports = button(foot, "Open reports", self.show_reports)
        self.open_reports.pack(side="right", padx=8)
        self.status.config(text="Choose saves to inspect their headers locally.")
        self.render()
        root.update_idletasks()
        # Reserve the actions and status line before allocating the scrollable list.
        min_width = max(890, opts.winfo_reqwidth() + 70, bar.winfo_reqwidth() + 86)
        min_height = max(600, root.winfo_reqheight() - table.winfo_reqheight() + 150)
        root.minsize(min_width, min_height)
        root.geometry(f"{min(1110, root.winfo_screenwidth()-32)}x{min(690, root.winfo_screenheight()-96)}")

    def choose(self):
        names = filedialog.askopenfilenames(parent=self.root, title="Choose one or more local saves",
                                            filetypes=[("Colonization saves", "*.ColonizationSave")])
        if names:
            self.sources = list(map(Path, names))
            self.refresh()

    def folder(self):
        name = filedialog.askdirectory(parent=self.root, title="Choose a folder of saves", mustexist=True)
        if name:
            self.sources = Path(name)
            self.refresh()

    def refresh(self):
        if self.sources:
            fn = folder_rows if isinstance(self.sources, Path) else scan
            self.background("Reading local headers…", lambda: fn(self.sources), self.loaded)

    def loaded(self, rows):
        self.rows = rows
        self.tree.delete(*self.tree.get_children())
        self.query.set("")
        self.status.config(text=f"{len(rows)} saves found. Double-click a row for all fields.")

    def sort(self, key):
        self.desc = not self.desc if self.key == key else False
        self.key = key
        self.render()

    def render(self):
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self.tree.configure(displaycolumns=self.columns)
        for k in self.columns:
            arrow = ("  ▼" if self.desc else "  ▲") if k == self.key else ""
            self.tree.heading(k, text=COLUMNS[k]+arrow)
        term = self.query.get().strip().casefold()
        matches = [i for i, row in enumerate(self.rows)
                   if not term or any(term in display(row, k).casefold() for k in COLUMNS)]
        key = self.key
        present = [i for i in matches if self.rows[i].get(key) is not None]
        present.sort(key=lambda i: self.rows[i][key], reverse=self.desc)
        for i in present + [i for i in matches if self.rows[i].get(key) is None]:
            self.tree.insert("", "end", iid=str(i), values=[display(self.rows[i], k) for k in COLUMNS])
        if keep and self.tree.exists(keep[0]):
            self.tree.selection_set(keep[0])
            self.tree.see(keep[0])
        self.count.config(text=f"{len(matches)} / {len(self.rows)}    ·    Filter")
        self.selected()

    def row(self):
        selected = self.tree.selection()
        return self.rows[int(selected[0])] if selected else None

    def selected(self):
        row = self.row()
        problem = restriction(row) if row else "Select a save to review the campaign."
        text = "Your saves stay on this PC"
        if row:
            text = str(row["path"])
            if not problem:
                text2 = f'{row["nation"]}   ·   Turn {row["turn"]}   ·   Slot {row["slot"]}   ·   {row["mod"]}'
                problem = text2 + ("   ·   Reload may reseed" if row["reseed"] != "Off" else "")
        self.title.config(text=text, wraplength=800, justify="left")
        self.info.config(text=problem)
        for b in (self.play, self.ai):
            b.config(state="normal" if row and not restriction(row) and not self.busy else "disabled")
        self.more.config(state="normal" if row else "disabled")
        self.stop.config(state="normal" if self.job else "disabled")
        self.open_reports.config(state="normal" if self.reports and not self.busy else "disabled")

    def picker(self):
        win = tk.Toplevel(self.root)
        win.title("Visible columns")
        win.transient(self.root)
        win.grab_set()
        fields = {}
        for i, (k, label) in enumerate(COLUMNS.items()):
            fields[k] = tk.BooleanVar(value=k in self.columns)
            tick = ttk.Checkbutton(win, text=label, variable=fields[k])
            tick.grid(row=i % 10, column=i // 10, sticky="w", padx=12, pady=6)
            if k == "file":
                tick.state(["disabled"])

        def defaults():
            for k, flag in fields.items():
                flag.set(k in DEFAULTS)

        def save():
            self.columns = [k for k, flag in fields.items() if flag.get()]
            try:
                PREFS.parent.mkdir(exist_ok=True, parents=True)
                PREFS.write_text(json.dumps(self.columns), encoding="utf-8")
            except OSError:
                self.status.config(text="Columns changed for this session only.")
            win.destroy()
            self.render()

        button(win, "Defaults", defaults).grid(row=10, column=0, pady=10)
        button(win, "Cancel", win.destroy).grid(row=10, column=1)
        button(win, "Apply", save, True).grid(row=10, column=2)

    def details(self):
        row = self.row()
        if not row:
            return
        win = tk.Toplevel(self.root)
        win.title("Save details")
        win.geometry("620x570")
        area = tk.Text(win, wrap="word", padx=18, pady=12, fg=INK)
        scroll = ttk.Scrollbar(win, command=area.yview)
        scroll.pack(side="right", fill="y")
        area.configure(yscrollcommand=scroll.set)
        area.pack(expand=True, fill="both")
        area.tag_configure("label", foreground=TEAL, font=("Segoe UI", 10, "bold"))
        for k, label in COLUMNS.items():
            area.insert("end", label + "    ", "label")
            area.insert("end", display(row, k) + "\n\n")
        area.config(state="disabled")

    def controls(self, enabled):
        for widget in self.selectors:
            widget.config(state="normal" if enabled else "disabled")
        for widget in [*self.options, self.search, self.tree]:
            widget.state(["!disabled" if enabled else "disabled"])
        self.selected()

    def background(self, text, fn, done):
        if self.busy:
            return
        self.busy = True
        self.status.config(text=text)
        self.controls(False)

        def run():
            try:
                self.messages.put(("ok", fn()))
            except Exception as exc:
                self.messages.put(("error", str(exc)))

        Thread(target=run, daemon=False).start()
        self.root.after(100, self.poll, done)

    def poll(self, done):
        if self.messages.empty():
            if self.job:
                try:
                    self.status.config(text=actions.progress(self.job))
                except (ValueError, OSError, KeyError):
                    self.status.config(text="Waiting for Engine status…")
            self.root.after(400, self.poll, done)
            return
        kind, value = self.messages.get()
        if kind == "job":
            self.job = value
            self.selected()
            self.root.after(100, self.poll, done)
            return
        self.busy = False
        self.job = None
        self.controls(True)
        if kind == "error":
            self.status.config(text="Stopped. Review the message before retrying.")
            messagebox.showerror("Observatory", value, parent=self.root)
        else:
            done(value)

    def start(self, simulate):
        row = self.row()
        if self.busy or not row:
            return
        try:
            options = [int(f.get()) for f in self.options] if simulate else []
        except ValueError:
            messagebox.showerror("Simulation settings", "Enter whole numbers for turns, seed and town.")
            return
        self.background("Checking the save, installation and desktop…",
                        lambda: actions.prepare(row, simulate, *options), self.confirm)

    def confirm(self, review):
        ok = messagebox.askyesno("Confirm AI takeover" if review.simulate else "Load game",
                                 review.summary(), parent=self.root, default="no")
        if not ok:
            self.status.config(text="Cancelled. Nothing was started.")
            return
        if review.simulate:
            self.reports = None
            self.background("Rechecking inputs and asking Engine…",
                            lambda: actions.simulate(review, lambda job: self.messages.put(("job", job))),
                            self.completed)
        else:
            self.background("Preparing the play copy…", lambda: actions.play(review),
                            lambda text: self.status.config(text=text))

    def stop_trial(self):
        if self.job and messagebox.askyesno("Cancel this trial?", "Engine will close its private game. "
                                            "There is no handback. Incomplete results cannot be compared.",
                                            default="no", parent=self.root):
            if self.job:
                try:
                    actions.cancel(self.job)
                    self.stop.config(state="disabled")
                except Exception as exc:
                    messagebox.showerror("Cannot request cancellation", str(exc), parent=self.root)

    def completed(self, result):
        text, self.reports = result
        self.status.config(text=text)
        self.selected()

    def show_reports(self):
        try:
            if self.reports and self.reports.is_dir() and local(self.reports):
                os.startfile(str(self.reports))
                return
        except OSError:
            pass
        if self.reports:
            self.status.config(text="The local reports folder is no longer available.")

    def close(self):
        if not self.busy:
            self.root.destroy()
        else:
            self.status.config(text="Wait for the current operation to finish before closing.")


if __name__ == "__main__":
    root = tk.Tk()
    Browser(root)
    root.mainloop()
