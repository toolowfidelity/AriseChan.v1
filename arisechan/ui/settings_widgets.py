"""Controls for the settings window."""

import random
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

from .theme import (
    ACCENT,
    BG,
    EDGE,
    FIELD,
    HOVER,
    INK,
    MUTED,
    PANEL,
    RAIL,
    SUB,
    TEXT,
    TINT,
    Action,
    font,
    icon,
    picture,
    plate,
)


def skyline(width, height):
    """A quiet mountain night for the navigation rail."""
    k = 3
    sky = Image.new("RGB", (width * k, height * k), RAIL)
    d = ImageDraw.Draw(sky)
    rng = random.Random(27)

    def pt(*values):
        return tuple(round(v * k) for v in values)

    for y in range(height * k):
        a = (y / (height * k)) ** 1.65
        d.line(
            (0, y, width * k, y),
            fill=tuple(int(c + a * t) for c, t in zip((21, 22, 31), (70, 67, 110))),
        )
    for _ in range(75):
        x, y = rng.randrange(width), rng.randrange(25, height - 45)
        r = rng.choice((0.35, 0.55, 0.75, 0.95))
        d.ellipse(
            pt(x - r, y - r, x + r, y + r),
            fill=rng.choice(["#76799c", "#646187", "#b8b8d6"]),
        )
    for x, y, s in ((37, 106, 4), (117, 60, 3), (187, 142, 3), (85, 149, 2)):
        d.polygon(
            pt(
                x - s,
                y,
                x - 1,
                y - 1,
                x,
                y - s * 1.3,
                x + 1,
                y - 1,
                x + s,
                y,
                x + 1,
                y + 1,
                x,
                y + s * 1.3,
                x - 1,
                y + 1,
            ),
            fill="#d6d3ff",
        )
    moon = Image.new("RGBA", sky.size)
    m = ImageDraw.Draw(moon)
    m.ellipse(pt(135, 86, 173, 124), fill="#dfdbff")
    m.ellipse(pt(145, 79, 180, 115), fill=(0, 0, 0, 0))
    sky.paste(moon, mask=moon)
    for i in range(42):
        d.line(
            pt(44 + i, 76 - i * 0.49, 45 + i, 75.51 - i * 0.49),
            fill=(170 - i * 3, 170 - i * 3, 220 - i * 4),
            width=3,
        )
    for color, points in [
        ("#474765", [160, 175, 163, 183, 169, 153, 159, 141, 156, 165, 160]),
        ("#373954", [149, 166, 181, 185, 197, 176, 181, 174, 163, 157, 140]),
        ("#292c46", [169, 167, 188, 191, 205, 198, 191, 201, 193, 182, 174]),
        ("#1e2134", [184, 192, 197, 211, 214, 221, 215, 210, 205, 195, 193]),
        ("#151724", [209, 217, 216, 227, 234, 236, 237, 230, 219, 216, 206]),
    ]:
        peaks = []
        for i in range(len(points) - 1):
            for f in range(8):
                y = points[i] + (points[i + 1] - points[i]) * f / 8 + rng.uniform(-2, 2)
                peaks.extend((width * (i + f / 8) / 10, y))
        d.polygon(pt(0, height, *peaks, width, points[-1], width, height), fill=color)
    for i in range(105):
        x = rng.randrange(width)
        y = 241 - abs(x - width / 2) * 0.23 + rng.randrange(-4, 5)
        h = rng.uniform(7, 12) + abs(x - width / 2) ** 2 / 460
        for f in (0, 0.19, 0.36, 0.58):
            r = h * (0.065 + 0.12 * f)
            d.polygon(
                pt(
                    x - r,
                    y - h * (0.55 - f),
                    x,
                    y - h * (1 - f),
                    x + r,
                    y - h * (0.55 - f),
                ),
                fill="#151724",
            )
    return sky.resize((width, height), Image.Resampling.LANCZOS)


def input_field(parent, x, y, width, height=46):
    box = tk.Frame(parent, bg=BG)
    box.place(x=x, y=y, width=width, height=height)
    picture(box, plate(width, height, FIELD, 10, EDGE), 0, 0, BG)
    return box


def entry(parent, x, y, width, value, *, masked=False):
    box = input_field(parent, x, y, width)
    picture(box, icon("key" if masked else "cube", MUTED, 20), 15, 13, FIELD)
    edit = tk.Entry(
        box,
        bg=FIELD,
        fg=TEXT,
        insertbackground=ACCENT,
        selectbackground=TINT,
        relief="flat",
        bd=0,
        highlightthickness=0,
        font=font(15),
        show="•" if masked else "",
    )
    edit.insert(0, value)
    edit.place(x=47, y=8, width=width - 104, height=30)
    if masked:

        def toggle():
            hidden = bool(edit.cget("show"))
            edit.configure(show="" if hidden else "•")
            eye.style(symbol="hidden" if hidden else "eye")

        eye = Action(box, width - 43, 6, 34, 34, "", toggle, symbol="eye", fg=SUB)
        eye.configure(bg=FIELD)
    return edit


class Choice(Action):
    def __init__(self, parent, x, title, sub, symbol, command):
        self.title, self.sub = title, sub
        self.selected = False
        super().__init__(
            parent, x, 124, 294, 76, "", command, symbol=symbol, fill=PANEL, edge=EDGE
        )

    def render(self):
        self.delete("all")
        color = ACCENT if self.selected else SUB
        bg = TINT if self.selected else HOVER if self.over else PANEL
        self.back = ImageTk.PhotoImage(
            plate(
                self.w,
                self.h,
                bg,
                12,
                ACCENT if self.selected or self.focused else EDGE,
            ),
            master=self,
        )
        self.create_image(0, 0, image=self.back, anchor="nw")
        self.glyph = ImageTk.PhotoImage(icon(self.symbol, color, 27), master=self)
        self.create_image(32, 38, image=self.glyph)
        self.create_text(
            60, 26, text=self.title, anchor="w", fill=TEXT, font=font(16, True)
        )
        self.create_text(60, 50, text=self.sub, anchor="w", fill=SUB, font=font(13))
        self.radio = ImageTk.PhotoImage(
            icon("selected" if self.selected else "empty", color, 22), master=self
        )
        self.create_image(263, 38, image=self.radio)


class Switch(Action):
    def __init__(self, parent, x, y, var):
        self.var = var
        super().__init__(parent, x, y, 46, 26, "", self.toggle)

    def toggle(self):
        self.var.set(not self.var.get())
        self.render()

    def render(self):
        self.delete("all")
        on = self.var.get()
        self.track = ImageTk.PhotoImage(
            plate(
                46, 26, ACCENT if on else "#494e64", 13, TEXT if self.focused else None
            ),
            master=self,
        )
        self.thumb = ImageTk.PhotoImage(
            plate(18, 18, INK if on else TEXT, 9), master=self
        )
        self.create_image(0, 0, anchor="nw", image=self.track)
        self.create_image(33 if on else 13, 13, image=self.thumb)


class Slider(tk.Canvas):
    def __init__(self, parent, y, var, title, symbol, start, end):
        super().__init__(
            parent,
            width=600,
            height=74,
            highlightthickness=0,
            bg=BG,
            bd=0,
            takefocus=True,
            cursor="hand2",
        )
        self.place(x=0, y=y)
        self.var = var
        self.glyph = ImageTk.PhotoImage(icon(symbol, ACCENT, 18), master=self)
        self.create_image(10, 12, image=self.glyph)
        self.create_text(29, 12, anchor="w", text=title, fill=TEXT, font=font(15, True))
        self.create_text(0, 61, anchor="w", text=start, fill=MUTED, font=font(12))
        self.create_text(599, 61, anchor="e", text=end, fill=MUTED, font=font(12))
        self.bind("<Button-1>", self.pick)
        self.bind("<B1-Motion>", self.pick)
        self.bind("<Left>", lambda e: self.set(var.get() - 5))
        self.bind("<Right>", lambda e: self.set(var.get() + 5))
        self.bind("<FocusIn>", lambda e: self.draw())
        self.bind("<FocusOut>", lambda e: self.draw())
        self.draw()

    def pick(self, e):
        self.focus_set()
        self.set(round((e.x - 10) / 29) * 5)

    def set(self, n):
        self.var.set(max(0, min(100, n)))
        self.draw()

    def draw(self):
        self.delete("value")
        x = 10 + round(self.var.get() * 5.8)
        self.create_text(
            599,
            12,
            anchor="e",
            text=str(self.var.get()),
            fill=ACCENT,
            font=font(15, True),
            tags="value",
        )
        self.create_line(
            10, 36, 590, 36, fill=EDGE, width=5, capstyle="round", tags="value"
        )
        self.create_line(
            10, 36, x, 36, fill=ACCENT, width=5, capstyle="round", tags="value"
        )
        self.knob = ImageTk.PhotoImage(
            plate(18, 18, TEXT if self.focus_get() == self else ACCENT, 9), master=self
        )
        self.create_image(x, 36, image=self.knob, tags="value")
