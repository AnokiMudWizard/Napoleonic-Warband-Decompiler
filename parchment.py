"""Parchment launcher controls. Coordinates are in 1140 x 760 design units."""

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import tkinter as tk
from tkinter import font, ttk

from PIL import Image, ImageTk


ASSETS = Path(__file__).with_name("assets")
INK = "#331b10"
RUSSET = "#6b2617"
SERIF = "Palatino Linotype"


def work_area(root):
    bounds = wintypes.RECT()
    if os.name == "nt" and ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(bounds), 0):
        return bounds.left, bounds.top, bounds.right - bounds.left, bounds.bottom - bounds.top
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight() - 64


class Parchment:
    def __init__(self, root, close):
        self.root = root
        x, y, width, height = work_area(root)
        self.scale = min(root.winfo_fpixels("1i") / 96, (width - 16) / 1140, (height - 16) / 760, 1.65)
        w, h = self.px(1140), self.px(760)
        root.geometry(f"{w}x{h}+{x + (width-w)//2}+{y + (height-h)//2}")
        root.resizable(False, False)
        root.configure(background="#241409")
        self.canvas = tk.Canvas(root, bg="#241409", borderwidth=0, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.photos = {}
        self.canvas.create_image(0, 0, image=self.photo("charge", 1140, 760), anchor="nw")
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        self._styles()
        if os.name == "nt":
            root.iconbitmap(str(ASSETS / "launcher.ico"))
            self._frame(close)
        else:
            root.iconphoto(True, self.photo("seal", 64, 64))

    def px(self, n):
        return round(n * self.scale)

    def face(self, size, style="normal", family=SERIF):
        return family, -self.px(size), style

    def photo(self, name, width, height):
        key = name, width, height
        if key not in self.photos:
            size = self.px(width), self.px(height)
            with Image.open(ASSETS / (name + ".png")) as art:
                self.photos[key] = ImageTk.PhotoImage(art.resize(size, Image.Resampling.LANCZOS))
        return self.photos[key]

    def _frame(self, close):
        # Keep a normal Windows taskbar entry for the borderless Tk window.
        root = self.root
        root.overrideredirect(True)
        root.update_idletasks()
        user = ctypes.windll.user32
        user.GetParent.restype = wintypes.HWND
        hwnd = wintypes.HWND(user.GetParent(wintypes.HWND(root.winfo_id())))
        exstyle = user.GetWindowLongW(hwnd, -20)
        user.SetWindowLongW(hwnd, -20, (exstyle | 0x40000) & ~0x80)
        root.withdraw()
        root.deiconify()
        root.bind("<Alt-F4>", lambda e: close())

        def grab(event):
            self.offset = event.x, event.y

        def drag(event):
            if getattr(self, "offset", None):
                left = event.x_root - self.offset[0]
                top = event.y_root - self.offset[1]
                root.geometry(f"+{left}+{top}")

        self.canvas.bind("<Button-1>", grab)
        self.canvas.bind("<B1-Motion>", drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "offset", None))
        for x, symbol, command in ((1008, "−", lambda: user.ShowWindow(hwnd, 6)), (1055, "×", close)):
            tag = "window" + str(x)
            for radius, color in ((20, "#321908"), (18, "#ce9453"), (16, "#654021"), (14, "#341d10")):
                self.canvas.create_oval(self.px(x-radius), self.px(55-radius),
                                        self.px(x+radius), self.px(55+radius),
                                        fill=color, outline="", tags=tag)
            mark = self.text(x, 54, symbol, 25, "#ffdf9a", "bold", anchor="center", family="Georgia")
            self.canvas.addtag_withtag(tag, mark)
            self.canvas.tag_bind(tag, "<Enter>", lambda e, m=mark: self._hover(m, "#ffffff", "hand2"))
            self.canvas.tag_bind(tag, "<Leave>", lambda e, m=mark: self._hover(m, "#ffdf9a", ""))
            self.canvas.tag_bind(tag, "<Button-1>", lambda e: "break")
            self.canvas.tag_bind(tag, "<ButtonRelease-1>", lambda e, f=command: f())

    def _hover(self, mark, color, cursor):
        self.canvas.itemconfigure(mark, fill=color)
        self.canvas.configure(cursor=cursor)

    def _styles(self):
        st = self.style
        for skin, width, height, size in (("brass", 112, 34, 16), ("crimson", 334, 63, 23),
                                          ("vellum", 196, 63, 23)):
            base = skin + ".TButton"
            fg = "#fff1bd" if skin == "crimson" else INK
            st.element_create(skin, "image", self.photo(skin, width, height), sticky="nswe")
            st.layout(base, [(skin, {"sticky": "nswe", "children": [
                ("Button.focus", {"sticky": "nswe", "children": [
                    ("Button.label", {"sticky": "nswe"})]})]})])
            st.configure(base, font=self.face(size, "bold"), anchor="center", foreground=fg,
                         focuscolor=fg, focusthickness=1, shiftrelief=self.px(1))
            st.map(base, foreground=[("disabled", "#ac8458" if skin == "crimson" else "#785639"),
                                    ("pressed", "#f0b857" if skin == "crimson" else "#431505"),
                                    ("active", "white" if skin == "crimson" else "#942712")])
        st.configure("TEntry", padding=(self.px(8), 0), fieldbackground="#f9e1b4", foreground=INK,
                     bordercolor="#6c4223", lightcolor="#b88b57", darkcolor="#ffedbf",
                     insertcolor=INK, selectbackground=RUSSET, selectforeground="white")
        st.map("TEntry", bordercolor=[("focus", "#9d321b")], fieldbackground=[
            ("disabled", "#e4c691"), ("focus", "#fff0ce")])
        st.configure("Horizontal.TProgressbar", background=RUSSET, troughcolor="#dcb477",
                     bordercolor="#865730", darkcolor="#492210", lightcolor="#af5526", borderwidth=1)

    def place(self, widget, x, y, w, h):
        widget.place(x=self.px(x), y=self.px(y), width=self.px(w), height=self.px(h))
        return widget

    def text(self, x, y, value, size, color=INK, style="normal", anchor="w", family=SERIF, **kw):
        return self.canvas.create_text(self.px(x), self.px(y), text=value, anchor=anchor, fill=color,
                                       font=self.face(size, style, family), **kw)

    def rule(self, left, right, y):
        for dy, color in ((1, "#ffe6ab"), (0, "#855128")):
            self.canvas.create_line(self.px(left), self.px(y+dy), self.px(right), self.px(y+dy), fill=color)
        for x in (left, right):
            self.canvas.create_polygon(self.px(x-5), self.px(y), self.px(x), self.px(y-3),
                                       self.px(x+5), self.px(y), self.px(x), self.px(y+3), fill="#773813")

    def heading(self, version):
        title = "Napoleonic & Warband"
        size = 56
        while font.Font(font=self.face(size, "bold")).measure(title) > self.px(537):
            size -= 1
        for dx, dy, color in ((2, 3, "#a57542"), (1, 2, "#321604"), (-1, -1, "#fff0be"), (0, 0, "#402513")):
            self.text(315+dx, 69+dy, title, size, color, "bold", "center")
        self.rule(62, 176, 120)
        self.rule(398, 469, 120)
        self.text(287, 120, "D E C O M P I L E R", 21, RUSSET, "bold", "center")
        self.text(601, 83, "v" + version, 16, "#603a20", "italic")
        self.canvas.create_image(self.px(1038), self.px(682), image=self.photo("seal", 94, 94))
        self.text(905, 652, "Built by", 15, INK, "italic", "center")
        self.text(905, 682, "Anoki", 35, "#491b0d", "bold", "center", family="Segoe Script", angle=5)
        self.text(905, 715, "(Mud Wizard)", 17, INK, "italic", "center")

    def button(self, x, y, command, skin="brass"):
        w, h = {"brass": (112, 34), "crimson": (334, 63), "vellum": (196, 63)}[skin]
        btn = ttk.Button(self.root, style=skin + ".TButton", command=command, cursor="hand2")
        btn.bind("<Return>", lambda e: btn.invoke())
        return self.place(btn, x, y, w, h)
