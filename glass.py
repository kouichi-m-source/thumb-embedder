"""ガラス調の画面部品。透けて見える効果は、背景の画像を部品ごとに切り抜いて描いて再現する。"""
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk

MIDNIGHT, DEEP, MIST, MILK = "#0B2C31", "#165057", "#D1D1CE", "#FBFAF6"
FIELD, HEADING, CORAL = "#0F3B41", "#1C585F", "#FFB4A6"
FONT = ("Yu Gothic UI", -12)
FONT_SMALL = ("Yu Gothic UI", -11)
FONT_TINY = ("Yu Gothic UI", -10)
FONT_TINY_BOLD = ("Yu Gothic UI", -10, "bold")
SCALE = 3  # 角を滑らかにするため、大きく描いてから縮める


def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _vertical(size: tuple[int, int], stops: list) -> Image.Image:
    """上から下への色の変化。stops は (位置 0〜1, RGBA) の並び。"""
    column = Image.new("RGBA", (1, 256))
    for y in range(256):
        t = y / 255
        for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
            if t <= p1 or p1 == stops[-1][0]:
                k = min(1.0, max(0.0, (t - p0) / (p1 - p0)))
                column.putpixel((0, y), tuple(int(a + (b - a) * k) for a, b in zip(c0, c1)))
                break
    return column.resize(size, Image.Resampling.BILINEAR)


def pill(width: int, height: int, radius: int, stops: list, border: tuple, highlight: int = 150) -> Image.Image:
    """角の丸い、艶のある板。"""
    size = (width * SCALE, height * SCALE)
    r = radius * SCALE
    box = (0, 0, size[0] - 1, size[1] - 1)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, r, fill=255)
    face = _vertical(size, stops)
    face.putalpha(ImageChops.multiply(face.getchannel("A"), mask))
    # 上の縁の光: 形を少し下にずらした差分
    shifted = ImageChops.offset(mask, 0, max(2, SCALE * 3 // 2))
    edge = ImageChops.subtract(mask, shifted).point(lambda v: v * highlight // 255)
    face.alpha_composite(Image.merge("RGBA", [Image.new("L", size, 255)] * 3 + [edge]))
    ImageDraw.Draw(face).rounded_rectangle(box, r, outline=border, width=SCALE)
    return face.resize((width, height), Image.Resampling.LANCZOS)


def background(width: int, height: int, panels: list, fields: list) -> Image.Image:
    """斜めの色の変化の上に、ガラス板と入力欄のくぼみを描いた1枚の画像。"""
    # 155度方向の色の変化を小さく作って引き伸ばす
    small = Image.new("RGB", (72, 45))
    stops = [(0.0, _rgb(MIDNIGHT)), (0.55, _rgb(DEEP)), (1.25, _rgb("#869A9A"))]
    for y in range(45):
        for x in range(72):
            t = x / 71 * 0.4 + y / 44 * 0.6
            (p0, c0), (p1, c1) = (stops[0], stops[1]) if t <= stops[1][0] else (stops[1], stops[2])
            k = (t - p0) / (p1 - p0)
            small.putpixel((x, y), tuple(int(a + (b - a) * k) for a, b in zip(c0, c1)))
    image = small.resize((width, height), Image.Resampling.BICUBIC).convert("RGBA")
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(shadow)
    for x, y, w, h in panels:
        draw.rounded_rectangle((x, y + 6, x + w, y + h + 6), 16, fill=(0, 0, 0, 80))
    image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(7)))
    for x, y, w, h in panels:
        glass = pill(w, h, 16, [(0, (255, 255, 255, 46)), (1, (255, 255, 255, 14))], (255, 255, 255, 72))
        image.alpha_composite(glass, (x, y))
    for x, y, w, h in fields:
        field = pill(w, h, h // 2, [(0, (6, 34, 38, 255)), (0.45, (*_rgb(FIELD), 255)), (1, (*_rgb(FIELD), 255))],
                     (255, 255, 255, 56), highlight=0)
        image.alpha_composite(field, (x, y))
    return image


def icon(name: str, color: str, size: int = 22) -> Image.Image:
    """丸ボタンの図柄(24×24 の座標で描く)。"""
    k = size * SCALE / 24
    image = Image.new("RGBA", (size * SCALE, size * SCALE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    width = round(2 * k)

    def line(*points):
        scaled = [(x * k, y * k) for x, y in points]
        draw.line(scaled, fill=color, width=width, joint="curve")
        for x, y in (scaled[0], scaled[-1]):
            draw.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=color)

    if name == "scan":
        draw.ellipse((4 * k, 4 * k, 18 * k, 18 * k), outline=color, width=width)
        line((16, 16), (20, 20))
    elif name == "picture":
        draw.rounded_rectangle((3 * k, 4 * k, 21 * k, 20 * k), 2 * k, outline=color, width=width)
        draw.ellipse((7 * k, 8 * k, 11 * k, 12 * k), outline=color, width=width)
        line((5, 18), (10, 13), (14, 17), (16, 15), (19, 18))
    elif name == "play":
        line((8, 5), (19, 12), (8, 19), (8, 5))
    elif name == "pause":
        for x in (7, 14):
            draw.rounded_rectangle((x * k, 5 * k, (x + 3) * k, 19 * k), k, fill=color)
    elif name == "reset":
        draw.arc((4 * k, 4 * k, 20 * k, 20 * k), 228, 180, fill=color, width=width)
        line((4, 4), (4, 9), (9, 9))
    elif name == "check":
        line((5, 12), (10, 17), (19, 7))
    return image.resize((size, size), Image.Resampling.LANCZOS)


class Piece(tk.Canvas):
    """背景を切り抜いて土台にする部品。place_on で位置と大きさを決めて描く。"""

    def __init__(self, parent, **options) -> None:
        super().__init__(parent, highlightthickness=0, bd=0, bg=DEEP, **options)
        self.photo = None
        self.base = None
        self.box = (1, 1)

    def place_on(self, back: Image.Image, x: int, y: int, w: int, h: int) -> None:
        self.base = back.crop((x, y, x + w, y + h))
        self.box = (w, h)
        self.place(x=x, y=y, width=w, height=h)
        self.draw()

    def _show(self, image: Image.Image) -> None:
        self.delete("all")
        self.photo = ImageTk.PhotoImage(image)
        self.create_image(0, 0, image=self.photo, anchor="nw")

    def draw(self) -> None:
        if self.base is not None:
            self._show(self.base)


class Label(Piece):
    """背景が透ける文字。ttk.Label と同じく config(text=...) で書き換えられる。"""

    def __init__(self, parent, text: str, font=FONT, color: str = MILK) -> None:
        super().__init__(parent)
        self.text, self.font, self.color = text, font, color

    def config(self, cnf=None, **options):
        if "text" in options:
            self.text = options.pop("text")
            self.draw()
        if cnf or options:
            return super().config(cnf, **options)

    configure = config

    def draw(self) -> None:
        super().draw()
        if self.base is not None:
            self.create_text(0, self.box[1] // 2, text=self.text, font=self.font, fill=self.color, anchor="w")


class Progress(Piece):
    """進捗バー。ttk.Progressbar と同じく config(maximum=..., value=...) で進める。"""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.maximum, self.value = 100, 0

    def config(self, cnf=None, **options):
        changed = False
        for name in ("maximum", "value"):
            if name in options:
                setattr(self, name, options.pop(name))
                changed = True
        if changed:
            self.draw()
        if cnf or options:
            return super().config(cnf, **options)

    configure = config

    def draw(self) -> None:
        if self.base is None:
            return
        w, h = self.box
        image = self.base.copy()
        dark = (*_rgb(MIDNIGHT), 255)
        image.alpha_composite(pill(w, h, h // 2, [(0, dark), (1, dark)], (255, 255, 255, 64), highlight=0))
        ratio = min(1.0, self.value / self.maximum) if self.maximum else 0.0
        if ratio > 0:
            fill = pill(max(h, round(w * ratio)), h, h // 2,
                        [(0, (255, 255, 255, 255)), (1, (159, 207, 203, 255))], (255, 255, 255, 90))
            image.alpha_composite(fill)
        self._show(image)


class Button(Piece):
    """艶のある丸いボタン。クリックのほか、Tab で選んで Space / Enter でも押せる。

    icon_name を渡すと丸いアイコンボタンになり、文字は下に出る。
    """

    def __init__(self, parent, text: str, command, icon_name: str | None = None, diameter: int = 52,
                 light: bool = False, font=FONT_SMALL) -> None:
        super().__init__(parent, takefocus=1, cursor="hand2")
        self.text, self.command, self.icon_name = text, command, icon_name
        self.diameter, self.light, self.font = diameter, light, font
        self.enabled, self.hover, self.pressed, self.focused = True, False, False, False
        for sequence, handler in (
            ("<Enter>", lambda _e: self._change(hover=True)),
            ("<Leave>", lambda _e: self._change(hover=False, pressed=False)),
            ("<ButtonPress-1>", lambda _e: self._change(pressed=True)),
            ("<ButtonRelease-1>", self._release),
            ("<FocusIn>", lambda _e: self._change(focused=True)),
            ("<FocusOut>", lambda _e: self._change(focused=False)),
            ("<space>", self._key),
            ("<Return>", self._key),
        ):
            self.bind(sequence, handler)

    def _key(self, _event) -> str:
        self.invoke()
        return "break"  # 窓側のスペースや Enter の操作を重ねて動かさない

    def config(self, cnf=None, **options):
        if "icon_name" in options:
            self.icon_name = options.pop("icon_name")
            self.draw()
        if "state" in options:
            self.enabled = str(options.pop("state")) != "disabled"
            self.draw()
        if cnf or options:
            return super().config(cnf, **options)

    configure = config

    def invoke(self) -> None:
        if self.enabled:
            self.command()

    def _change(self, **states) -> None:
        for name, value in states.items():
            setattr(self, name, value)
        self.draw()

    def _release(self, event) -> None:
        inside = 0 <= event.x < self.box[0] and 0 <= event.y < self.box[1]
        fire = self.pressed and inside
        self._change(pressed=False)
        if fire:
            self.invoke()

    def draw(self) -> None:
        if self.base is None:
            return
        w, h = self.box
        if self.icon_name:
            bw = bh = self.diameter
        else:
            bw, bh = w - 2, h - 3
        if self.light:
            stops = [(0, (255, 255, 255, 255)), (0.55, (217, 228, 226, 255)), (1, (244, 243, 240, 255))]
            ink = MIDNIGHT
        else:
            boost = 30 if self.hover and self.enabled else 0
            stops = [(0, (255, 255, 255, 82 + boost)), (0.5, (255, 255, 255, 16 + boost)),
                     (1, (255, 255, 255, 36 + boost))]
            ink = MILK
        if self.pressed and self.enabled:
            stops = [(0, (0, 0, 0, 70)), (1, (255, 255, 255, 40))] if not self.light else [
                (0, (185, 200, 198, 255)), (1, (240, 240, 238, 255))]
        border = (255, 180, 166, 255) if self.focused else (255, 255, 255, 115)
        face = pill(bw, bh, bh // 2, stops, border, highlight=170)
        bx = (w - bw) // 2
        image = self.base.copy()
        shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle((bx, 3, bx + bw, 3 + bh), bh // 2, fill=(0, 0, 0, 85))
        image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(2)))
        image.alpha_composite(face, (bx, 1))
        if self.icon_name:
            picture = icon(self.icon_name, ink)
            image.alpha_composite(picture, (bx + (bw - picture.width) // 2, 1 + (bh - picture.height) // 2))
        if not self.enabled:
            image = Image.blend(self.base.convert("RGBA"), image, 0.45)
        self._show(image)
        if self.icon_name:
            self.create_text(w // 2, self.diameter + 11, text=self.text, fill=MILK,
                             font=FONT_TINY_BOLD if self.light else FONT_TINY)
        else:
            self.create_text(w // 2, 1 + bh // 2, text=self.text, font=self.font,
                             fill=ink if self.enabled else MIST)


class Slider(Piece):
    """つまみ付きのバー。再生位置は1コマごとに動くので、つまみと塗りだけを描き直す。"""

    KNOB = 16

    def __init__(self, parent, from_: float = 0.0, to: float = 1.0, value: float = 0.0, command=None) -> None:
        super().__init__(parent, cursor="hand2")
        self.from_, self.to, self.value, self.command = from_, to, value, command
        self.fill = self.fill_photo = None
        if command:
            for sequence in ("<Button-1>", "<B1-Motion>"):
                self.bind(sequence, self._drag)

    def value_at(self, x: int) -> float:
        ratio = min(1.0, max(0.0, (x - self.KNOB / 2) / max(1, self.box[0] - self.KNOB)))
        return self.from_ + ratio * (self.to - self.from_)

    def get(self) -> float:
        return self.value

    def set(self, value: float) -> None:
        self.value = min(self.to, max(self.from_, float(value)))
        self._move()

    def _drag(self, event) -> None:
        self.set(self.value_at(event.x))
        self.command(self.value)

    def draw(self) -> None:
        if self.base is None:
            return
        w, h = self.box
        image = self.base.copy()
        dark = (*_rgb(MIDNIGHT), 255)
        image.alpha_composite(pill(w, 8, 4, [(0, dark), (1, dark)], (255, 255, 255, 64), highlight=0), (0, h // 2 - 4))
        self.fill = pill(w, 8, 4, [(0, (255, 255, 255, 255)), (1, (159, 207, 203, 255))], (255, 255, 255, 90))
        self._show(image)
        self.create_image(0, h // 2 - 4, anchor="nw", tags="fill")
        size = self.KNOB
        self.knob_photo = ImageTk.PhotoImage(pill(size, size, size // 2,
            [(0, (255, 255, 255, 255)), (1, (217, 228, 226, 255))], (255, 255, 255, 255)))
        self.create_image(0, h // 2 - size // 2, image=self.knob_photo, anchor="nw", tags="knob")
        self._move()

    def _move(self) -> None:
        if self.fill is None:
            return
        w, h = self.box
        span = self.to - self.from_
        ratio = (self.value - self.from_) / span if span else 0.0
        left = round(ratio * (w - self.KNOB))
        self.fill_photo = ImageTk.PhotoImage(self.fill.crop((0, 0, left + self.KNOB // 2, 8)))
        self.itemconfig("fill", image=self.fill_photo)
        self.coords("knob", left, h // 2 - self.KNOB // 2)


class Check(Piece):
    """チェックボックス。"""

    def __init__(self, parent, text: str, variable: tk.BooleanVar) -> None:
        super().__init__(parent, takefocus=1, cursor="hand2")
        self.text, self.variable, self.focused = text, variable, False
        self.bind("<Button-1>", lambda _e: self.invoke())
        self.bind("<space>", lambda _e: self.invoke())
        self.bind("<FocusIn>", lambda _e: self._focus(True))
        self.bind("<FocusOut>", lambda _e: self._focus(False))
        variable.trace_add("write", lambda *_: self.draw())

    def _focus(self, value: bool) -> None:
        self.focused = value
        self.draw()

    def invoke(self) -> None:
        self.variable.set(not self.variable.get())

    def draw(self) -> None:
        if self.base is None:
            return
        on = self.variable.get()
        color = (*_rgb(MIST), 255) if on else (*_rgb(FIELD), 255)
        border = (255, 180, 166, 255) if self.focused else (255, 255, 255, 140)
        image = self.base.copy()
        y = (self.box[1] - 15) // 2
        image.alpha_composite(pill(15, 15, 4, [(0, color), (1, color)], border, highlight=0), (1, y))
        if on:
            image.alpha_composite(icon("check", MIDNIGHT, 13), (2, y + 1))
        self._show(image)
        self.create_text(22, self.box[1] // 2, text=self.text, font=FONT, fill=MILK, anchor="w")


def style_widgets(root: tk.Misc) -> None:
    """一覧・スクロールバーの色。ほかの画面に影響しないよう、専用の名前で作る。"""
    style = ttk.Style(root)
    elements = ("Glass.Treeheading.cell", "Glass.Treeheading.border", "Glass.Treeview.field",
                "Glass.Scrollbar.trough", "Glass.Scrollbar.thumb")
    sources = ("Treeheading.cell", "Treeheading.border", "Treeview.field", "Vertical.Scrollbar.trough",
               "Vertical.Scrollbar.thumb")
    for name, source in zip(elements, sources):
        if name not in style.element_names():
            style.element_create(name, "from", "clam", source)
    style.layout("Glass.Treeview", [("Glass.Treeview.field", {"sticky": "nswe", "border": "0", "children": [
        ("Treeview.padding", {"sticky": "nswe", "children": [("Treeview.treearea", {"sticky": "nswe"})]})]})])
    style.configure("Glass.Treeview", background=FIELD, fieldbackground=FIELD, foreground=MILK, font=FONT,
                    rowheight=26, borderwidth=0, bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD)
    style.map("Glass.Treeview", background=[("selected", MIST)], foreground=[("selected", MIDNIGHT)])
    style.layout("Glass.Treeview.Heading", [
        ("Glass.Treeheading.cell", {"sticky": "nswe"}),
        ("Glass.Treeheading.border", {"sticky": "nswe", "children": [
            ("Treeheading.padding", {"sticky": "nswe", "children": [("Treeheading.text", {"sticky": "we"})]})]})])
    style.configure("Glass.Treeview.Heading", background=HEADING, foreground=MIST, font=FONT_SMALL, padding=(6, 3),
                    bordercolor=HEADING, lightcolor=HEADING, darkcolor=HEADING, relief="flat")
    style.map("Glass.Treeview.Heading", background=[("active", "#2A737A")])
    for orient, sticky in (("Vertical", "ns"), ("Horizontal", "we")):
        name = f"Glass.{orient}.TScrollbar"
        style.layout(name, [("Glass.Scrollbar.trough", {"sticky": sticky, "children": [
            ("Glass.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        style.configure(name, troughcolor=MIDNIGHT, background="#4A787C", bordercolor=MIDNIGHT,
                        lightcolor="#4A787C", darkcolor="#4A787C", width=10, arrowsize=10, gripcount=0)
