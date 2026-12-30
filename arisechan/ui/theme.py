"""Shared palette, lettering and scalable line icons for Arise."""

import ctypes
import sys
import tkinter as tk
from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageTk

RAIL = "#15161f"
BG = "#1d1f2a"
FIELD = "#161822"
PANEL = "#272a38"
HOVER = "#303445"
EDGE = "#383b4c"
ACCENT = "#b6afff"
TINT = "#34324e"
INK = "#1b1836"
TEXT = "#f2f2fb"
SUB = "#afb3c9"
MUTED = "#9297af"
MINT = "#7fddbc"
ROSE = "#ffa1b0"


@lru_cache
def load_fonts():
    if sys.platform == "win32":
        folder = Path(__file__).resolve().parents[2] / "assets" / "fonts"
        for path in folder.glob("Manrope-*.ttf"):
            # Private to the current process, never installs into Windows.
            ctypes.windll.gdi32.AddFontResourceExW(str(path), 0x10, None)


def font(size=15, bold=False):
    load_fonts()
    # Negative sizes are pixels, matching the icon grid even at custom Tk scaling.
    family = "Manrope Medium" if sys.platform == "win32" and not bold else "Manrope"
    return (family, -size, "bold" if bold else "normal")


@lru_cache(maxsize=160)
def plate(width, height, color, radius=10, edge=None):
    k = 3
    pic = Image.new("RGBA", (width * k, height * k))
    d = ImageDraw.Draw(pic)
    d.rounded_rectangle(
        (0, 0, width * k - 1, height * k - 1),
        radius * k,
        fill=color,
        outline=edge,
        width=k,
    )
    return pic.resize((width, height), Image.Resampling.LANCZOS)


@lru_cache(maxsize=160)
def icon(name, tint=SUB, size=20):
    k = 6
    pic = Image.new("RGBA", (size * k, size * k))
    d = ImageDraw.Draw(pic)
    u = size * k / 24

    def coords(values):
        return tuple(round(x * u) for x in values)

    def line(*xy, width=1.85):
        r = width * u / 2
        d.line(coords(xy), tint, round(2 * r), joint="curve")
        for x, y in (xy[:2], xy[-2:]):
            d.ellipse((x * u - r, y * u - r, x * u + r, y * u + r), fill=tint)

    def circle(x, y, r, fill=None):
        d.ellipse(
            coords((x - r, y - r, x + r, y + r)),
            fill=fill,
            outline=tint,
            width=round(1.8 * u),
        )

    def box(x, y, w, h, r):
        d.rounded_rectangle(
            coords((x, y, x + w, y + h)), r * u, outline=tint, width=round(1.8 * u)
        )

    def star(x, y, r):
        pts = []
        for i in range(64):
            t = i * pi / 32
            pts.extend((x + r * cos(t) ** 3, y + r * sin(t) ** 3))
        d.polygon(coords(pts), fill=tint)

    if name == "arise":
        star(10, 13.5, 10.6)
        star(18.5, 5.5, 5.1)
        star(20, 18, 3.1)
    elif name in ("selected", "empty"):
        circle(12, 12, 11)
        if name == "selected":
            circle(12, 12, 5.4, tint)
    elif name == "user":
        circle(12, 7, 4)
        line(
            4,
            21,
            4,
            19,
            5,
            16.5,
            7,
            15,
            10,
            14.5,
            14,
            14.5,
            17,
            15,
            19,
            16.5,
            20,
            19,
            20,
            21,
        )
    elif name == "copy":
        box(8, 8, 13.5, 13.5, 3)
        line(5, 16, 4, 16, 3, 15, 3, 5, 4, 3, 15, 3, 16, 4, 16, 5)
    elif name == "close":
        line(6, 6, 18, 18)
        line(6, 18, 18, 6)
    elif name == "check":
        line(4, 12, 9.5, 17.5, 20, 6.5, width=2.4)
    elif name == "down":
        line(6, 9, 12, 15, 18, 9)
    elif name == "settings":
        for x, y in ((8, 6), (16, 12), (10, 18)):
            line(3, y, x - 2, y)
            line(x + 2, y, 21, y)
            circle(x, y, 2.5)
    elif name in ("eye", "hidden"):
        for sign in (-1, 1):
            line(
                *(
                    v
                    for i in range(25)
                    for v in (
                        2 + i * 20 / 24,
                        12 + sign * 6.7 * sin(pi * i / 24) ** 0.85,
                    )
                )
            )
        circle(12, 12, 3.4)
        if name == "hidden":
            line(3, 3, 21, 21)
    elif name == "power":
        line(12, 2, 12, 11)
        line(
            *(
                v
                for i in range(43)
                for a in [i * pi / 28 - pi / 4]
                for v in (12 + 8.7 * cos(a), 12.5 + 8.7 * sin(a))
            )
        )
    elif name == "chat":
        line(
            6,
            19,
            3,
            22,
            3,
            8,
            3.5,
            6,
            5,
            4.5,
            7,
            4,
            17,
            4,
            19,
            4.5,
            20.5,
            6,
            21,
            8,
            21,
            15,
            20.5,
            17,
            19,
            18.5,
            17,
            19,
            6,
            19,
        )
        for x in (8, 12, 16):
            circle(x, 11.6, 1.1, tint)
    elif name == "cursor":
        line(4, 3, 21, 10, 14, 13, 11, 21, 4, 3)
    elif name == "link":
        line(9, 14, 15, 8)
        line(11, 6, 13, 4, 15, 3, 17, 3, 19, 4, 20.5, 6, 21, 8, 20, 10.5, 17, 13)
        line(7, 11, 4, 14, 3, 16, 3.5, 18, 5, 20, 7, 21, 9, 21, 11, 20, 13, 18)
    elif name == "cloud":
        line(
            6,
            19,
            4,
            18.5,
            2.5,
            17,
            2,
            15,
            2.5,
            13,
            4,
            11.5,
            5.5,
            11,
            6,
            8.5,
            7,
            7,
            9,
            5.5,
            12,
            5,
            15,
            6,
            17,
            8,
            17.5,
            10,
            20,
            11,
            21.5,
            13,
            22,
            15,
            21,
            17.5,
            19,
            19,
            6,
            19,
        )
    elif name == "screen":
        box(2, 4, 20, 13.5, 3)
        line(12, 17, 12, 21)
        line(8, 21, 16, 21)
    elif name == "key":
        circle(16, 8, 5.8)
        line(12, 12, 3, 21, 3, 17, 5, 17, 5, 15, 9, 15)
    elif name == "cube":
        line(12, 2, 21, 7, 21, 17, 12, 22, 3, 17, 3, 7, 12, 2)
        line(3, 7, 12, 12, 21, 7)
        line(12, 12, 12, 22)
    elif name == "shield":
        line(
            12,
            2,
            20,
            5,
            20,
            12,
            19,
            15,
            16,
            19,
            12,
            22,
            8,
            19,
            5,
            15,
            4,
            12,
            4,
            5,
            12,
            2,
        )
        line(8.5, 11.5, 11, 14, 15.5, 9)
    elif name == "send":
        line(3, 3, 22, 12, 3, 21, 6, 12, 3, 3)
        line(6, 12, 13, 12)
    elif name == "heart":
        line(
            12,
            21,
            4,
            13,
            2.5,
            10,
            2.5,
            7,
            4,
            5,
            6,
            4,
            9,
            4,
            12,
            6.5,
            15,
            4,
            18,
            4,
            20,
            5,
            21.5,
            7,
            21.5,
            10,
            20,
            13,
            12,
            21,
        )
    elif name == "smile":
        circle(12, 12, 10)
        line(8, 14, 10, 16, 14, 16, 16, 14)
        for x in (9, 15):
            circle(x, 9, 1, tint)
    elif name == "bolt":
        line(14, 2, 4, 14, 11, 14, 10, 22, 20, 10, 13, 10, 14, 2)
    elif name == "text":
        line(4, 6, 20, 6)
        line(4, 12, 16, 12)
        line(4, 18, 12, 18)
    elif name == "mouse":
        box(5, 2, 14, 20, 7)
        line(12, 6, 12, 10)
    elif name == "pulse":
        line(2, 12, 7, 12, 10, 4, 14, 20, 17, 12, 22, 12)
    else:
        raise ValueError(name)
    return pic.resize((size, size), Image.Resampling.LANCZOS)


def picture(parent, pic, x, y, bg):
    image = ImageTk.PhotoImage(pic, master=parent)
    label = tk.Label(parent, image=image, bg=bg, bd=0, highlightthickness=0)
    label.image = image
    label.place(x=x, y=y)
    return label


def label(parent, text, x, y, size=15, color=TEXT, bold=False, **options):
    widget = tk.Label(
        parent,
        text=text,
        bg=parent["bg"],
        fg=color,
        font=font(size, bold),
        anchor="w",
        justify="left",
        bd=0,
        padx=0,
        pady=0,
        **options,
    )
    widget.place(x=x, y=y)
    return widget


class Action(tk.Canvas):
    """Keyboard and mouse button, drawn with the same metrics across platforms."""

    def __init__(
        self,
        parent,
        x,
        y,
        w,
        h,
        text,
        command,
        *,
        symbol=None,
        fill=None,
        fg=TEXT,
        hover=HOVER,
        left=False,
        size=14,
        strong=True,
        edge=None,
    ):
        super().__init__(
            parent,
            width=w,
            height=h,
            bg=parent["bg"],
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            takefocus=True,
        )
        self.place(x=x, y=y)
        self.w, self.h = w, h
        self.text, self.command, self.symbol = text, command, symbol
        self.fill, self.fg, self.hover, self.edge = fill, fg, hover, edge
        self.left, self.size, self.strong = left, size, strong
        self.over = self.focused = self.disabled = False
        self.bind("<Enter>", lambda e: self.style(over=True))
        self.bind("<Leave>", lambda e: self.style(over=False))
        self.bind("<FocusIn>", lambda e: self.style(focused=True))
        self.bind("<FocusOut>", lambda e: self.style(focused=False))
        self.bind("<ButtonRelease-1>", self._click)
        for key in ("<space>", "<Return>"):
            self.bind(key, lambda e: self.invoke())
        self.render()

    def _click(self, e):
        if 0 <= e.x < self.w and 0 <= e.y < self.h:
            self.invoke()

    def invoke(self):
        if not self.disabled:
            self.command()

    def style(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)
        self.render()

    def render(self):
        self.delete("all")
        color = MUTED if self.disabled else self.fg
        bg = self.hover if self.over and not self.disabled else self.fill
        border = ACCENT if self.focused else self.edge
        if bg or border:
            self.back = ImageTk.PhotoImage(
                plate(self.w, self.h, bg or self["bg"], min(10, self.h // 2), border),
                master=self,
            )
            self.create_image(0, 0, image=self.back, anchor="nw")
        middle = self.h // 2
        if self.symbol:
            side = 20 if self.text else min(20, self.h - 6)
            self.glyph = ImageTk.PhotoImage(icon(self.symbol, color, side), master=self)
            self.create_image(
                24 if self.text else self.w // 2, middle, image=self.glyph
            )
        if self.text:
            self.create_text(
                (46 if self.symbol else 15) if self.left else self.w // 2,
                middle,
                text=self.text,
                anchor="w" if self.left else "center",
                font=font(self.size, self.strong),
                fill=color,
            )
