"""RoundScope desktop launcher. All Tk operations run on the main thread."""

from collections.abc import Callable
from math import cos, pi, sin
import re
from time import monotonic
import tkinter as tk
from tkinter import font, ttk


BG, PANEL, LINE = "#0d141e", "#131e2a", "#273748"
TEXT, MUTED, MINT = "#eff5fc", "#a9bbcd", "#55efc4"
BLUE, AMBER, RED = "#79bfff", "#ffc27c", "#ff8992"
STAGES = {
    "starting": ("启动检查", BLUE),
    "missing": ("首次使用", AMBER),
    "preparing": ("数据准备", MINT),
    "loading": ("载入数据", MINT),
    "running": ("服务运行中", MINT),
    "existing": ("服务已启动", MINT),
    "error": ("需要处理", RED),
    "updating": ("程序更新", BLUE),
}
ACTIONS = {
    "missing": ("下载并准备数据", "prepare"),
    "running": ("打开工作台", "open"),
    "existing": ("打开工作台", "open"),
    "error": ("重试", "retry"),
}


class Launcher:
    """The controller supplies display text and receives explicit user actions."""

    def __init__(self, root: tk.Tk, version: str, on_action: Callable[[str], None]):
        self.root, self.on_action = root, on_action
        self.stage = ""
        self._timer = None
        self._progress = None
        self._color = MINT
        root.title("RoundScope")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self._close)
        root.bind("<Escape>", lambda _: self._close())
        aqua = root.tk.call("tk", "windowingsystem") == "aqua"
        if aqua:
            root.createcommand("tk::mac::Quit", self._close)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        dpi = 1 if aqua else float(root.tk.call("tk", "scaling")) * 72 / 96
        self._scale = min(max(dpi, 1), (sw - 32) / 640, (sh - 96) / 540)
        px = self._px
        families = set(font.families(root))
        self._family = next((f for f in ("Microsoft YaHei UI", "PingFang SC", "Noto Sans CJK SC")
                             if f in families), font.nametofont("TkDefaultFont").actual("family"))
        self._styles()
        self._header()

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=px(30), pady=px(22))
        top = tk.Frame(body, bg=BG)
        top.pack(fill="x")
        self.badge = self._label(top, "", 13, bold=True)
        self.badge.pack(side="left")
        self.percent = self._label(top, "", 14, bold=True)
        self.percent.pack(side="right")
        self.title = self._label(body, "", 22, bold=True)
        self.title.pack(fill="x", pady=(px(6), px(5)))
        self._detail_font = font.Font(root=root, font=self._font(14))
        self.detail = self._label(body, "", 14, color=MUTED)
        self.detail.pack(fill="x")

        self.track = tk.Canvas(body, height=px(6), highlightthickness=0, bg=LINE)
        self.track.pack(fill="x", pady=(px(18), px(16)))
        self._fill = self.track.create_rectangle(0, 0, 0, 0, width=0)
        self.track.bind("<Configure>", lambda _: self._paint())
        self.consent = tk.BooleanVar(root, False)
        consent = self._consent = tk.Frame(body, bg=BG)
        self.check = ttk.Checkbutton(consent, text="我已阅读数据许可，并已获授权使用赛事数据",
                                     variable=self.consent, style="RS.TCheckbutton", command=self._authorize)
        self.check.pack(side="left")
        self._button(consent, "查看 GRID 数据许可", "Link", lambda: on_action("license")).pack(side="right")

        controls = self._controls = tk.Frame(body, bg=BG)
        controls.pack(side="bottom", fill="x")
        self._button(controls, "退出", "Base", self._close).pack(side="left")
        self.primary = self._button(controls, "", "Primary", self._primary)

        tk.Frame(root, height=1, bg=LINE).pack(fill="x")
        footer = tk.Frame(root, bg=PANEL, padx=px(30), pady=px(15))
        footer.pack(fill="x")
        self.update = self._button(footer, "", "Base", lambda: on_action("update"))
        self.update.pack(side="right", padx=(px(12), 0))
        current = "v" + version.lstrip("vV")
        self._label(footer, "当前版本  " + current, 13, bold=True).pack(fill="x")
        self.latest = self._label(footer, "", 13, color=MUTED, width=405)
        self.latest.pack(fill="x", pady=(px(2), 0))

        self.update_status("检查更新", "尚未检查新版本", False)
        self.show("starting", "正在启动 RoundScope")
        # Let Tk request extra height for wrapped details and consent on first use.
        width, height = px(640), px(448)
        root.minsize(width, height)
        root.geometry(f"+{max(0, (sw-width)//2)}+{max(0, (sh-height)//2)}")
        root.resizable(False, False)

    def _px(self, n):
        return round(n * self._scale)

    def _font(self, n, bold=False):
        return self._family, -self._px(n), "bold" if bold else "normal"

    def _label(self, parent, text, size, *, bold=False, color=TEXT, width=580):
        return tk.Label(parent, text=text, anchor="w", justify="left", bg=parent["bg"], fg=color,
                        font=self._font(size, bold), wraplength=self._px(width), padx=0, pady=0, bd=0)

    def _styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        px = self._px
        for name, bg, fg, hover in (("Primary", MINT, "#07291f", "#8df8d9"),
                                    ("Base", "#1a2938", TEXT, "#25394a"),
                                    ("Link", BG, BLUE, BG)):
            key = name + ".RS.TButton"
            style.configure(key, background=bg, foreground=fg, bordercolor=bg,
                            lightcolor=bg, darkcolor=bg, focuscolor=fg, relief="flat",
                            padding=(px(14), px(7)) if name != "Link" else px(2),
                            font=self._font(14 if name != "Link" else 13, name == "Primary"))
            style.map(key, foreground=[("disabled", "#8193a6"), ("active", fg)],
                      **{opt: [("disabled", "#1b2937"), ("pressed", bg), ("active", hover)]
                         for opt in ("background", "bordercolor", "lightcolor", "darkcolor")})
        style.configure("RS.TCheckbutton", font=self._font(13), background=BG, foreground=TEXT,
                        focuscolor=MINT, indicatorbackground=PANEL)
        style.map("RS.TCheckbutton", background=[("active", BG)], foreground=[("active", MINT)],
                  indicatorbackground=[("selected", MINT)])

    @staticmethod
    def _button(parent, text, style, command):
        button = ttk.Button(parent, text=text, command=command, style=style + ".RS.TButton")
        def invoke(_):
            button.invoke()
            return "break"

        button.bind("<Return>", invoke)
        return button

    def _header(self):
        """Local vector artwork, including the PRISM mark from web/mark.svg."""
        px = self._px
        canvas = tk.Canvas(self.root, width=px(640), height=px(132), bg="#101f2e", highlightthickness=0)
        canvas.pack(fill="x")
        x, y = 524, 76
        for i in range(340, 650, 24):
            canvas.create_line(i, 0, i, 132, fill="#1a3040")
        for i in range(4, 140, 24):
            canvas.create_line(340, i, 640, i, fill="#1a3040")
        canvas.create_arc(x-121, y-121, x+121, y+121, start=17, extent=44, fill="#174340", outline="")
        for r in (30, 60, 90, 120):
            canvas.create_oval(x-r, y-r, x+r, y+r, outline="#29505a")
        for i in range(60):
            a = i * pi / 30
            r = 81 if i % 5 == 0 else 86
            canvas.create_line(x+r*cos(a), y+r*sin(a), x+90*cos(a), y+90*sin(a), fill="#47717b")
        canvas.create_line(x, y, 640, 41, fill="#50b7a0")
        canvas.create_line(414, 105, 465, 64, 482, 89, 524, 76, 559, 36, 610, 61,
                           fill="#52c4ac", width=px(2))
        for i, j in ((414, 105), (465, 64), (482, 89), (524, 76), (559, 36), (610, 61)):
            canvas.create_oval(i-5, j-5, i+5, j+5, fill=MINT, outline="#0a2728", width=px(2))
        canvas.create_oval(x-11, y-11, x+11, y+11, outline=MINT)
        for color, coords in (
            (MINT, [0,26,33,26,27,33,15,33,11,38,16,57,25,65,33,65,43,51,57,51,67,65,
                    75,65,84,57,89,38,85,33,34,33,40,26,100,26,92,62,78,74,62,74,52,60,48,60,38,74,22,74,8,62]),
            (MINT, [17,40,19,38,57,38,50,46,40,46,30,60,27,60,21,54]),
            ("#269683", [64,38,81,38,83,40,79,54,73,60,70,60,60,46,57,46]),
            (TEXT, [64,38,74,38,62.5,49.5,60,46,57,46]),
        ):
            canvas.create_polygon([v * .57 + (31 if i % 2 == 0 else 22) for i, v in enumerate(coords)], fill=color)
        logo = font.Font(root=self.root, family="Arial", size=-px(29), weight="bold", slant="italic")
        self._logo = logo
        canvas.create_text(98, 51, text="ROUND", font=logo, anchor="w", fill=TEXT)
        canvas.create_text(98+logo.measure("ROUND")/self._scale, 51, text="SCOPE", font=logo, anchor="w", fill=MINT)
        canvas.create_text(32, 92, text="无畏契约  /  战队分析系统", anchor="w", font=self._font(15), fill=MUTED)
        canvas.create_line(0, 131, 640, 131, fill="#234050")
        canvas.scale("all", 0, 0, self._scale, self._scale)

    def _close(self):
        self.on_action("close")

    def _authorize(self):
        self.primary.configure(state="normal" if self.consent.get() else "disabled")

    def _primary(self):
        if self.stage not in ACTIONS:
            return
        action = ACTIONS[self.stage][1]
        if action == "prepare":
            if not self.consent.get():
                return
            self.consent.set(False)
            self._authorize()
        self.on_action(action)

    def _paint(self):
        width = self.track.winfo_width()
        if self._progress is None:
            pos = (1 - cos(monotonic() * 3.2)) / 2
            left, right = .76 * pos, .76 * pos + .24
        else:
            left, right = 0, self._progress
        self.track.coords(self._fill, left*width, 0, right*width, self.track.winfo_height())
        self.track.itemconfigure(self._fill, fill=self._color)

    def _animate(self):
        self._timer = None
        self._paint()
        if self._progress is None:
            self._timer = self.root.after(33, self._animate)

    def _wrap_detail(self, text):
        # Tk normally wraps on spaces, splitting off short Chinese prefixes
        # before a filename. Keep Latin tokens intact and wrap between Han glyphs.
        width = self._px(560)
        lines = []
        for line in text.split("\n"):
            current = ""
            if self._detail_font.measure(line) > width:
                for word in re.findall(r"[!-~]+|.", line):
                    if current and word not in "，。！？、；）" and self._detail_font.measure(current + word) > width:
                        lines.append(current.rstrip())
                        current = ""
                    current += word
                line = current
            lines.append(line)
        return "\n".join(lines)

    def show(self, stage: str, title: str, detail: str = "", progress: float | None = None):
        label, self._color = STAGES[stage]
        if stage != self.stage:
            self.consent.set(False)
            self._consent.pack_forget()
            self.primary.pack_forget()
            self.stage = stage
            if stage == "missing":
                self._consent.pack(side="bottom", fill="x", after=self._controls, pady=(0, self._px(15)))
            if stage in ACTIONS:
                self.primary.configure(text=ACTIONS[stage][0], state="normal")
                self.primary.pack(side="right")
                if stage == "missing":
                    self._authorize()
        self.badge.configure(text="●  " + label, fg=self._color)
        self.title.configure(text=title)
        self.detail.configure(text=self._wrap_detail(detail))
        if progress is None and stage in ("running", "existing"):
            progress = 1
        self._progress = max(0, min(progress, 1)) if progress is not None else None
        self.percent.configure(text=f"{self._progress:.0%}" if self._progress is not None else "", fg=self._color)
        if self._progress is None and stage in ("missing", "error"):
            self._progress = 0
        if self._timer is not None:
            self.root.after_cancel(self._timer)
        self._animate()

    def update_status(self, label: str, detail: str, enabled: bool):
        self.latest.configure(text=detail)
        style = "Primary" if enabled and label in ("更新到最新版", "重试更新") else "Base"
        self.update.configure(text=label, state="normal" if enabled else "disabled", style=style + ".RS.TButton")
