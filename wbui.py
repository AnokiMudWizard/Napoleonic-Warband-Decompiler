"""Windows front end. All Tk calls stay on the main thread."""

import os
from pathlib import Path
from queue import Empty, Queue
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from warband import VERSION, decompile, rebuild, verify


_TEXT = {
    "source": ("Module ou patch", "Module or patch"),
    "folder": ("Dossier…", "Folder…"),
    "file": ("Fichier…", "File…"),
    "select_file": ("Choisir un fichier TXT Warband", "Select a Warband TXT file"),
    "select_module": ("Choisir le dossier du module Warband", "Select a Warband module folder"),
    "source_hint": ("Dossier du module ou table isolée, par exemple le scripts.txt d’un patch.",
                    "Choose the module folder or one table, such as a patch’s scripts.txt."),
    "project": ("Projet Python", "Python project"),
    "new": ("Créer dans…", "Create in…"),
    "existing": ("Existant…", "Existing…"),
    "open_project": ("Ouvrir un projet décompilé", "Open a decompiled project"),
    "project_hint": ("Décompilez vers un nouveau dossier ou ouvrez un projet pour le vérifier ou le recompiler.",
                     "Decompile to a new folder or open an existing project to verify or rebuild it."),
    "output": ("Sortie TXT", "TXT output"),
    "output_hint": ("La recompilation crée un dossier séparé. Le module du jeu reste intact.",
                    "Rebuilding creates a separate folder. Your game module stays unchanged."),
    "parent": ("Choisir le dossier parent du nouveau dossier", "Choose the parent of the new folder"),
    "decompile": ("Décompiler et vérifier", "Decompile and verify"),
    "verify": ("Vérifier", "Verify"),
    "rebuild": ("Recompiler", "Rebuild"),
    "open": ("Ouvrir le résultat", "Open result"),
    "ready": ("Prêt", "Ready"),
    "help": ("Les chemins proposés sont modifiables. Aucun dossier existant ne sera écrasé.",
             "You can edit the suggested paths. Existing folders will never be overwritten."),
    "working": ("En cours", "Working"),
    "wait": ("Attendez la fin du traitement avant de fermer la fenêtre.", "Please let the task finish before closing."),
    "error": ("Échec", "Failed"),
    "ok": ("Terminé", "Done"),
    "identical": ("Fichiers identiques aux originaux (SHA-256)", "Files match the originals (SHA-256)"),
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
        root.title(f"Warband Decompiler   {VERSION}")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.jobs = Queue()
        self.busy = False
        self.result = None
        self.labels = {}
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
        root.update_idletasks()
        root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())

    def _layout(self):
        scale = self.root.winfo_fpixels("1i") / 96
        pad, gap = round(20 * scale), round(6 * scale)
        ink, muted, accent = "#172b40", "#53667a", "#006b65"
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        font = ("Segoe UI", 10)
        style.configure(".", font=font, background="white", foreground=ink)
        style.configure("Head.TLabel", background=ink, foreground="white", font=("Segoe UI", 16, "bold"))
        style.configure("Sub.TLabel", background=ink, foreground="#b7dfdd")
        style.configure("Hint.TLabel", foreground=muted, font=("Segoe UI", 9))
        style.configure("Bold.TLabel", font=("Segoe UI", 10, "bold"))
        style.configure("TEntry", padding=gap, fieldbackground="white")
        style.configure("TButton", padding=(gap * 2, gap), background="#eef3f6",
                        borderwidth=0, focuscolor="#7799aa")
        style.map("TButton", background=[("pressed", "#c5d5df"), ("active", "#dce8f0")],
                  foreground=[("disabled", "#7d8c99")])
        style.configure("Main.TButton", background=accent, foreground="white", font=("Segoe UI", 10, "bold"))
        style.map("Main.TButton", background=[("disabled", "#819e9f"), ("pressed", "#004944"), ("active", "#008079")],
                  foreground=[("disabled", "white")])
        style.configure("Horizontal.TProgressbar", background=accent, troughcolor="#e8eef2",
                        borderwidth=0, thickness=gap)

        top = tk.Frame(self.root, background=ink, padx=pad, pady=gap * 2)
        top.pack(fill="x")
        ttk.Label(top, text="Warband Decompiler", style="Head.TLabel").pack(side="left")
        ttk.Label(top, text=f"{VERSION}    ·    Napoleonic Wars  /  Mods  /  Native", style="Sub.TLabel").pack(
            side="left", padx=pad)
        self.language = ttk.Combobox(top, state="readonly", values=("Français", "English"), width=10, font=font)
        self.language.current(0)
        self.language.pack(side="right")
        self.language.bind("<<ComboboxSelected>>", self.translate)
        body = ttk.Frame(self.root, padding=pad)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(10, weight=1)
        for row, key, buttons in (
            (0, "source", ("folder", "file")), (2, "project", ("new", "existing")), (4, "output", ("new",))
        ):
            self.label(body, key, "Bold.TLabel").grid(row=row, column=0, sticky="w", padx=(0, pad))
            entry = ttk.Entry(body, textvariable=self.paths[key], width=50, font=font)
            self.entries[key] = entry
            entry.grid(row=row, column=1, sticky="ew")
            entry.bind("<FocusOut>", lambda event: self.suggest())
            self.controls.append(entry)
            for col, button in enumerate(buttons, 2):
                self.button(body, button, lambda k=key, b=button: self.pick(k, b)).grid(
                    row=row, column=col, columnspan=2 if len(buttons) == 1 else 1, sticky="ew", padx=(gap, 0))
            self.label(body, key + "_hint", "Hint.TLabel").grid(
                row=row+1, column=1, columnspan=3, sticky="w", pady=(gap // 2, pad))
        actions = ttk.Frame(body)
        actions.grid(row=6, column=0, columnspan=4, sticky="ew")
        for key in ("decompile", "verify", "rebuild"):
            self.button(actions, key, lambda k=key: self.start(k)).pack(side="left", padx=(0, gap))
        self.open_button = self.button(actions, "open", self.open_result)
        self.open_button.pack(side="right")
        self.open_button.state(["disabled"])
        self.status = ttk.Label(body, style="Bold.TLabel")
        self.status.grid(row=8, column=0, columnspan=4, sticky="ew", pady=(pad, gap))
        self.bar = ttk.Progressbar(body, mode="determinate")
        self.bar.grid(row=9, column=0, columnspan=4, sticky="ew")
        panel = ttk.Frame(body)
        panel.grid(row=10, column=0, columnspan=4, sticky="nsew", pady=(gap, 0))
        scroll = ttk.Scrollbar(panel, orient="vertical")
        self.report = tk.Text(panel, height=4, width=1, wrap="word", state="disabled", font=font,
                              background="#f2f6f9", foreground=ink, relief="flat", padx=gap, pady=gap,
                              yscrollcommand=scroll.set)
        scroll.configure(command=self.report.yview)
        scroll.pack(side="right", fill="y")
        self.report.pack(side="left", fill="both", expand=True)

    def text(self, key):
        return _TEXT[key][self.language.current()]

    def label(self, parent, key, style):
        label = ttk.Label(parent, style=style)
        self.labels[label] = key
        return label

    def button(self, parent, key, callback):
        widget = ttk.Button(parent, command=callback, style="Main.TButton" if key == "decompile" else "TButton")
        self.labels[widget] = key
        self.controls.append(widget)
        return widget

    def translate(self, event=None):
        for widget, key in self.labels.items():
            widget.configure(text=self.text(key))
        if not self.busy:
            self.show(*self.result if self.result else ("ready", self.text("help")))

    def show(self, state, message):
        heading = state
        color = {"ok": "#006b65", "error": "#a32727"}.get(state, "#172b40")
        if state == "ok":
            if not message["changed"]:
                heading = "identical"
            elif self.action == "verify":
                heading, color = "different", "#905000"
            lines = [self.text("stats").format(**message), self.text("details").format(**message)]
            unresolved = message.get('unresolved', 0) + message.get('unresolved_calls', 0)
            if unresolved:
                lines.append(self.text('unresolved').format(count=unresolved))
            if message.get("changes"):
                lines.append(", ".join(message["changes"]))
            lines.append(str(self.target))
            message = "\n".join(lines)
        self.status.configure(text=self.text(heading), foreground=color)
        self.report.configure(state="normal")
        self.report.delete("1.0", "end")
        self.report.insert("1.0", message)
        self.report.configure(state="disabled")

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
        self.open_button.state(["disabled"])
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
            else:
                self.open_button.state(["disabled"])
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
