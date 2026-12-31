"""Windows front end. All Tk calls stay on the main thread."""

import os
from pathlib import Path
from queue import Empty, Queue
import re
import threading
import tkinter as tk
from tkinter import filedialog, font, messagebox, ttk

from parchment import INK, RUSSET, Parchment

from warband import VERSION, decompile, rebuild, verify


_TEXT = {
    "source": ("Module ou patch", "Module or patch"),
    "folder": ("Dossier…", "Folder…"),
    "file": ("Fichier…", "File…"),
    "select_file": ("Choisir un fichier TXT Warband", "Select a Warband TXT file"),
    "select_module": ("Choisir le dossier du module Warband", "Select a Warband module folder"),
    "source_hint": ("Dossier du module ou fichier TXT d’un patch.",
                    "Select a module folder or a single file like scripts.txt."),
    "project": ("Projet Python", "Python project"),
    "new": ("Créer…", "Create in…"),
    "existing": ("Existant…", "Existing…"),
    "open_project": ("Ouvrir un projet décompilé", "Open a decompiled project"),
    "project_hint": ("Créez un projet ou ouvrez un projet existant.",
                     "Create a new project or open one to verify or rebuild."),
    "output": ("Sortie TXT", "TXT output"),
    "output_hint": ("La recompilation conserve le module d’origine.",
                    "Rebuild to a separate folder and keep the original intact."),
    "parent": ("Choisir le dossier parent du nouveau dossier", "Choose the parent of the new folder"),
    "decompile": ("Décompiler et vérifier", "Decompile and verify"),
    "verify": ("Vérifier", "Verify"),
    "rebuild": ("Recompiler", "Rebuild"),
    "open": ("Ouvrir", "Open result"),
    "ready": ("Prêt", "Ready"),
    "report": ("Détails", "Details"),
    "count": ("{files} fichiers   ·   {scripts} scripts   ·   {changed} modifiés",
              "{files} files   ·   {scripts} scripts   ·   {changed} changed"),
    "help": ("Les dossiers existants sont protégés.",
             "Existing folders will never be overwritten."),
    "warnings": ("   ·   Voir détails", "   ·   See details"),
    "working": ("En cours", "Working"),
    "wait": ("Attendez la fin du traitement avant de fermer la fenêtre.", "Please let the task finish before closing."),
    "error": ("Échec", "Failed"),
    "ok": ("Terminé", "Done"),
    "identical": ("Originaux vérifiés (SHA-256)", "Files match the originals (SHA-256)"),
    "different": ("Différences détectées", "Differences detected"),
    "path": ("Chemin manquant", "Missing path"),
    "missing": ("Introuvable", "Not found"),
    "exists": ("Ce chemin existe déjà. Choisissez un nouveau nom", "Path already exists. Choose a new name"),
    "overlap": ("Choisissez un dossier en dehors du module et du projet.",
                "Choose a folder outside the module and project."),
    "stats": ("Profil {profile}   ·   {files} fichiers   ·   {scripts} scripts   ·   {operations} opérations",
              "Profile {profile}   ·   {files} files   ·   {scripts} scripts   ·   {operations} operations"),
    "details": ("{changed} fichiers différents de l’original   ·   {unknown} codes d’opération inconnus",
                "{changed} files different from the original   ·   {unknown} unknown operation codes"),
    "unresolved": ("{count} références non résolues conservées sous forme numérique.",
                   "{count} unresolved references kept as numbers."),
}


def _steam_modules():
    """Find an installed Modules folder, preferring a library with NW."""
    roots = []
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                roots.append(Path(winreg.QueryValueEx(key, "SteamPath")[0]))
        except OSError:
            pass
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.getenv(var):
            roots.append(Path(os.environ[var]) / "Steam")
    libraries = list(dict.fromkeys(roots))
    for root in tuple(libraries):
        try:
            data = (root / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for folder in re.findall(r'"path"\s+"([^"]+)"', data, re.I):
            libraries.append(Path(folder.replace("\\\\", "\\")))
    fallback = None
    for library in dict.fromkeys(libraries):
        mods = library / "steamapps/common/MountBlade Warband/Modules"
        if (mods / "Napoleonic Wars/scripts.txt").is_file():
            return mods
        if fallback is None and mods.is_dir():
            fallback = mods
    return fallback or Path.home()


def _unused(path):
    candidate, n = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.name} ({n})")
        n += 1
    return candidate


def _task(queue, action, args):
    def progress(done, total, label):
        queue.put(("progress", (done, total, label)))

    try:
        result = {"decompile": decompile, "verify": verify, "rebuild": rebuild}[action](
            *args, progress=progress)
    except Exception as exc:
        queue.put(("error", str(exc) or type(exc).__name__))
    else:
        queue.put(("ok", result))


class Window:
    def __init__(self, root):
        self.root = root
        root.title(f"Napoleonic & Warband - Decompiler   {VERSION}")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.jobs = Queue()
        self.busy = False
        self.result = None
        self.labels = {}
        self.captions = {}
        self.entries = {}
        self.controls = []
        self.paths = {key: tk.StringVar() for key in ("source", "project", "output")}
        self.suggested = {"project": "", "output": ""}
        self.modules = _steam_modules()
        documents = Path.home() / "Documents"
        self.base = documents if documents.is_dir() else Path.home()
        self._layout()
        self.translate()
        nw = self.modules / "Napoleonic Wars"
        if (nw / "scripts.txt").is_file():
            self.paths["source"].set(str(nw))
        self.suggest()

    def _layout(self):
        p = self.paper = Parchment(self.root, self.close)
        p.heading(VERSION)
        self.language = tk.IntVar(value=1)
        self.language_button = p.button(850, 38, self.choose_language)
        self.menu = tk.Menu(self.root, tearoff=False, font=p.face(17))
        for index, name in enumerate(("Français", "English")):
            self.menu.add_radiobutton(label=name, variable=self.language, value=index, command=self.translate)
        self.controls.append(self.language_button)

        for y, key, buttons in (
            (182, "source", ("folder", "file")), (300, "project", ("new", "existing")),
            (418, "output", ("new",))
        ):
            self.captions[p.text(55, y, "", 23, INK, "bold")] = key
            field = ttk.Entry(self.root, textvariable=self.paths[key], font=p.face(16, family="Georgia"))
            self.entries[key] = p.place(field, 55, y+25, 431, 37)
            field.bind("<FocusOut>", lambda event: self.suggest())
            self.controls.append(field)
            for column, mode in enumerate(buttons):
                left = 374 - 120 * (len(buttons)-1-column)
                self.button(mode, p.button(left, y-18, lambda k=key, m=mode: self.pick(k, m)))
            self.captions[p.text(56, y+80, "", 16, "#4e321e", "italic")] = key + "_hint"

        p.rule(57, 481, 530)
        self.status = p.text(55, 552, "", 21, style="bold")
        self.info = p.text(56, 592, "", 16, width=p.px(420))
        self.bar = ttk.Progressbar(self.root, mode="determinate")

        self.more = p.button(55, 586, self.details)
        self.open_button = p.button(177, 586, self.open_result)
        self.more.place_forget()
        self.open_button.place_forget()

        for x, key, skin in ((55, "decompile", "crimson"), (404, "verify", "vellum"),
                              (615, "rebuild", "vellum")):
            self.button(key, p.button(x, 652, lambda k=key: self.start(k), skin))

    def text(self, key):
        return _TEXT[key][self.language.get()]

    def button(self, key, widget):
        self.labels[widget] = key
        self.controls.append(widget)

    def choose_language(self):
        btn = self.language_button
        self.menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())

    def translate(self):
        self.language_button.configure(text=("Français  ▾", "English  ▾")[self.language.get()])
        for widget, key in self.labels.items():
            widget.configure(text=self.text(key))
        for item, key in self.captions.items():
            self.paper.canvas.itemconfigure(item, text=self.text(key))
        if not self.busy:
            self.show(*self.result if self.result else ("ready", self.text("help")))

    def details(self):
        p = self.paper
        dialog = tk.Toplevel(self.root)
        dialog.title(self.text("report"))
        dialog.transient(self.root)
        dialog.geometry(f"+{self.root.winfo_rootx()+p.px(75)}+{self.root.winfo_rooty()+p.px(250)}")
        scroll = ttk.Scrollbar(dialog, orient="vertical")
        report = tk.Text(dialog, height=10, width=70, wrap="word", font=p.face(16, family="Georgia"),
                         background="#f7e1b5", foreground=INK, relief="flat", padx=p.px(15),
                         pady=p.px(12), yscrollcommand=scroll.set)
        scroll.configure(command=report.yview)
        scroll.pack(side="right", fill="y")
        report.pack(fill="both", expand=True)
        report.insert("1.0", self.message)
        report.configure(state="disabled")
        dialog.bind("<Escape>", lambda e: dialog.destroy())
        report.focus_set()

    def show(self, state, message):
        p = self.paper
        self.bar.place_forget()
        self.more.place_forget()
        self.open_button.place_forget()
        heading, color = state, INK
        if state == "ok":
            color = "#33401c"
            if not message["changed"]:
                heading = "identical"
            elif self.action == "verify":
                heading, color = "different", RUSSET
            lines = [self.text("stats").format(**message), self.text("details").format(**message)]
            unresolved = message.get("unresolved", 0) + message.get("unresolved_calls", 0)
            if unresolved:
                lines.append(self.text("unresolved").format(count=unresolved))
            if message.get("changes"):
                lines.append(", ".join(message["changes"]))
            lines.append(str(self.target))
            self.message = "\n".join(lines)
            warnings = unresolved or message["unknown"]
            message = self.text("count").format(**message)
            if warnings:
                message += self.text("warnings")
            self.open_button.configure(text=self.text("open"))
            p.place(self.open_button, 177, 596, 112, 34)
        elif state == "error":
            self.message = message
            color = RUSSET
            message = message.splitlines()[0]
        if state in ("ok", "error"):
            self.more.configure(text=self.text("report"))
            p.place(self.more, 55, 596, 112, 34)
        if state == "working":
            p.place(self.bar, 56, 605, 420, 10)
        width = 422
        face = font.Font(font=p.face(16))
        if face.measure(message) > p.px(width):
            while message and face.measure(message + "…") > p.px(width):
                message = message[:-1]
            message += "…"
        p.canvas.itemconfigure(self.status, text=self.text(heading), fill=color)
        p.canvas.coords(self.info, p.px(56), p.px(574 if state != "ready" else 584))
        p.canvas.itemconfigure(self.info, text=message, fill=color)

    def value(self, key):
        return self.paths[key].get().strip().strip('"')

    def suggest(self):
        source = Path(self.value("source"))
        origin = source.parent if source.suffix.lower() == ".txt" else source
        name = origin.name or "Warband"
        base = self.base.parent if origin == self.base else self.base
        for key in ("project", "output"):
            if self.value(key) and self.value(key) != self.suggested[key]:
                continue
            project = Path(self.value("project"))
            path = (base / (name + " - Python") if key == "project"
                    else project.parent / (project.name.removesuffix(" - Python") + " - TXT"))
            # Keep the active project selected after decompilation.
            if key == "project" and self.suggested[key] == str(path):
                continue
            self.suggested[key] = str(_unused(path))
            self.paths[key].set(self.suggested[key])
        # Show module and project names, not just a long common path prefix.
        for field in self.entries.values():
            self.root.after_idle(field.xview_moveto, 1)

    def pick(self, key, mode):
        current = Path(self.value(key))
        initial = current if current.is_dir() and mode in ("existing", "file") else current.parent
        if not self.value(key) or not initial.is_dir():
            initial = self.modules if key == "source" else self.base
        if mode == "file":
            choice = filedialog.askopenfilename(parent=self.root, initialdir=initial, title=self.text("select_file"),
                                                filetypes=[("Warband", "*.txt"), ("scripts.txt", "scripts.txt")])
        else:
            title = {"folder": "select_module", "existing": "open_project", "new": "parent"}[mode]
            choice = filedialog.askdirectory(parent=self.root, initialdir=initial, title=self.text(title), mustexist=True)
        if choice:
            path = Path(choice)
            if mode == "new":
                path = _unused(path / (current.name or "Warband"))
            self.paths[key].set(str(path))
            if key == "source" and Path(self.value("project")).exists():
                self.paths["project"].set("")
            self.suggest()

    def arguments(self, action):
        def path(key):
            if not self.value(key):
                raise ValueError(f"{self.text('path')} — {self.text(key)}")
            return Path(self.value(key)).expanduser().resolve()

        src = path("source" if action == "decompile" else "project")
        if not src.is_dir() and not (action == "decompile" and src.is_file()):
            raise ValueError(f"{self.text('missing')} — {src}")
        if action == "verify":
            return (src,)
        dst = path("project" if action == "decompile" else "output")
        if dst.exists():
            raise ValueError(f"{self.text('exists')} — {dst}")
        protected = [src if src.is_dir() else src.parent]
        if action == "rebuild" and self.value("source"):
            module = path("source")
            protected.append(module.parent if module.is_file() else module)
        if any(folder in dst.parents for folder in protected):
            raise ValueError(self.text("overlap"))
        return src, dst

    def start(self, action):
        if self.busy:
            return
        self.bar.configure(value=0)
        try:
            args = self.arguments(action)
        except (ValueError, OSError, RuntimeError) as exc:
            self.result = ("error", str(exc))
            self.show(*self.result)
            return
        self.busy = True
        self.action = action
        self.target = args[-1]
        for widget in self.controls:
            widget.state(["disabled"])
        self.show("working", self.text(action))
        threading.Thread(target=_task, args=(self.jobs, action, args)).start()
        self.root.after(60, self.poll)

    def poll(self):
        while True:
            try:
                state, data = self.jobs.get_nowait()
            except Empty:
                self.root.after(60, self.poll)
                return
            if state == "progress":
                done, total, label = data
                self.bar.configure(maximum=max(total, 1), value=done)
                self.show("working", f"{done} / {total}     {label}")
                continue
            self.busy = False
            for widget in self.controls:
                widget.state(["!disabled"])
            if state == "ok":
                self.bar.configure(maximum=1, value=1)
                self.suggested["project"] = ""
            self.result = state, data
            self.show(state, data)
            return

    def open_result(self):
        try:
            if not self.target.is_dir():
                raise FileNotFoundError(self.target)
            os.startfile(str(self.target))
        except OSError as exc:
            messagebox.showerror(self.text("error"), str(exc), parent=self.root)

    def close(self):
        if self.busy:
            messagebox.showinfo(self.text("working"), self.text("wait"), parent=self.root)
        else:
            self.root.destroy()


def run():
    if os.name == "nt":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    Window(root)
    root.mainloop()


if __name__ == "__main__":
    run()
