import tkinter as tk

from PIL import ImageTk

from ..theme import ACCENT, INK, MUTED, SUB, Action, font, icon, plate
from .base import FloatingBlock
from .constants import (
    BUBBLE_COLORS,
    BUBBLE_INPUT_HEIGHT,
    BUBBLE_OUTLINE,
    COMPOSER_ACCENT,
    COMPOSER_BACKGROUND,
    COMPOSER_FOREGROUND,
    TRANSPARENT,
)


class MessageBubbleBlock(FloatingBlock):
    def __init__(
        self,
        app,
        role,
        content,
        lines,
        x,
        y,
        width,
        height,
        on_close,
        tail_extension=0,
    ):
        self.background, self.foreground = BUBBLE_COLORS.get(
            role,
            BUBBLE_COLORS["assistant"],
        )
        self.bubble_width = width
        line_height = app.message_font.metrics("linespace")
        available = min(520, app.taskbar_top - BUBBLE_INPUT_HEIGHT - 16)
        self.page_size = max(1, (available - 48) // line_height)
        self.max_height = self.page_size * line_height + 48
        self.scroll_offset = max(0, len(lines) - self.page_size)
        height = min(height, self.max_height)
        self.message_height = height
        self.tail_extension = tail_extension
        self.body_left = 2
        self.body_right = width - 25
        self.input_visible = False
        self.input_frame = None
        window_width = width + tail_extension
        super().__init__(
            app,
            x,
            y,
            window_width,
            height,
            background=TRANSPARENT,
            transparent=True,
            on_close=on_close,
        )
        self.role = role
        self.content = content
        self.lines = lines
        self.canvas = tk.Canvas(
            self.window,
            width=window_width,
            height=height,
            bg=TRANSPARENT,
            highlightthickness=0,
            borderwidth=0,
            cursor="hand2",
        )
        self.canvas.pack(fill="both", expand=True)
        self._draw_bubble()
        self.canvas.bind(
            "<Button-1>",
            lambda _event: app.open_composer(self),
        )
        self.canvas.bind("<MouseWheel>", self._scroll)
        self.bind_drag(self.canvas)
        self.close_button = Action(
            self.window,
            self.body_right - 40,
            11,
            30,
            30,
            "",
            self.close,
            symbol="close",
            fg=MUTED,
        )
        self.copy_button = Action(
            self.window,
            self.body_right - 74,
            11,
            30,
            30,
            "",
            self._copy,
            symbol="copy",
            fg=MUTED,
        )
        for button in (self.close_button, self.copy_button):
            button.configure(bg=self.background)

    def _copy(self):
        text = self.content.partition("\n\nАриша: ")[2] or self.content.removeprefix(
            "Ты: "
        )
        self.window.clipboard_clear()
        self.window.clipboard_append(text)
        self.copy_button.style(symbol="check", fg=ACCENT)
        self.window.after(1200, lambda: self.copy_button.style(symbol="copy", fg=MUTED))

    def show_composer(self):
        if self.input_visible:
            self.entry.focus_set()
            return

        self.input_visible = True
        self.height = self.message_height + BUBBLE_INPUT_HEIGHT
        self.window.geometry(f"{self.width}x{self.height}+{self.x}+{self.y}")
        self.canvas.configure(height=self.height)
        self._draw_bubble()
        self.entry.focus_set()

    def hide_composer(self):
        if not self.input_visible:
            return

        self.input_visible = False
        self.input_frame.destroy()
        self.input_frame = None
        self.height = self.message_height
        self.window.geometry(f"{self.width}x{self.height}+{self.x}+{self.y}")
        self.canvas.configure(height=self.height)
        self._draw_bubble()

    def _scroll(self, event):
        end = max(0, len(self.lines) - self.page_size)
        if end:
            step = -3 if event.delta > 0 else 3
            self.scroll_offset = max(0, min(end, self.scroll_offset + step))
            self._draw_text()

    def update_content(self, content, lines, height):
        end = max(0, len(lines) - self.page_size)
        if self.scroll_offset + self.page_size >= len(self.lines):
            self.scroll_offset = end
        else:
            self.scroll_offset = min(end, self.scroll_offset)
        height = min(height, self.max_height)
        self.content = content
        self.lines = lines
        if self.message_height == height:
            self._draw_text()
            return
        self.message_height = height
        self.height = height + (BUBBLE_INPUT_HEIGHT if self.input_visible else 0)
        self.window.geometry(f"{self.width}x{self.height}+{self.x}+{self.y}")
        self.canvas.configure(height=self.height)
        self._draw_bubble()

    def _draw_bubble(self):
        self.canvas.delete("all")
        self.canvas.configure(width=self.width, height=self.height)
        w = self.body_right - self.body_left
        panel = plate(w, self.height - 4, self.background, 18, BUBBLE_OUTLINE)
        if self.window.tk.call("tk", "windowingsystem") == "win32":
            # Win32 colour-key transparency cannot display translucent edge pixels.
            panel = panel.copy()
            panel.putalpha(
                panel.getchannel("A").point(lambda v: 255 if v >= 128 else 0)
            )
        self.back = ImageTk.PhotoImage(panel, master=self.canvas)
        self.canvas.create_image(self.body_left, 2, image=self.back, anchor="nw")
        center = self.message_height // 2
        edge = self.body_right - 1
        self.canvas.create_polygon(
            edge,
            center - 11,
            self.width - 2,
            center,
            edge,
            center + 11,
            fill=self.background,
        )
        self.canvas.create_line(
            edge,
            center - 11,
            self.width - 2,
            center,
            edge,
            center + 11,
            fill=BUBBLE_OUTLINE,
        )
        self._draw_text()
        if self.input_visible:
            self._draw_input()

    def _draw_text(self):
        canvas = self.canvas
        canvas.delete("bubble_text")
        if not hasattr(self, "avatars"):
            self.avatars = {
                key: ImageTk.PhotoImage(icon(key, color, 18), master=canvas)
                for key, color in (("user", SUB), ("arise", ACCENT))
            }
        line_height = self.app.message_font.metrics("linespace")
        is_reply = ("arise", "Arise") in self.lines[: self.scroll_offset]
        for index, row in enumerate(
            self.lines[self.scroll_offset : self.scroll_offset + self.page_size]
        ):
            y = (44 if len(self.lines) > self.page_size else 27) + index * line_height
            if isinstance(row, tuple):
                key, title = row
                is_reply = key == "arise"
                canvas.create_image(31, y, image=self.avatars[key], tags="bubble_text")
                canvas.create_text(
                    49,
                    y,
                    text=title,
                    anchor="w",
                    fill=ACCENT if is_reply else SUB,
                    font=font(14, True),
                    tags="bubble_text",
                )
            else:
                canvas.create_text(
                    22,
                    y + 4,
                    text=row,
                    anchor="w",
                    fill=self.foreground if is_reply else SUB,
                    font=self.app.message_font,
                    tags="bubble_text",
                )
        if len(self.lines) > self.page_size:
            first = self.scroll_offset + 1
            last = self.scroll_offset + self.page_size
            canvas.create_text(
                22,
                24,
                text=f"Строки {first}–{last} из {len(self.lines)}",
                anchor="w",
                fill=MUTED,
                font=font(12),
                tags="bubble_text",
            )

    def _draw_input(self):
        if self.input_frame is not None:
            self.input_frame.place_configure(y=self.message_height + 1)
            return
        self.input_frame = tk.Frame(self.canvas, bg=self.background)
        width = self.body_right - self.body_left - 24
        self.input_back = ImageTk.PhotoImage(
            plate(width, 44, COMPOSER_BACKGROUND, 11, BUBBLE_OUTLINE),
            master=self.canvas,
        )
        tk.Label(
            self.input_frame, image=self.input_back, bd=0, bg=self.background
        ).place(x=0, y=0)
        self.input_frame.place(
            x=self.body_left + 12,
            y=self.message_height + 1,
            width=self.body_right - self.body_left - 24,
            height=44,
        )
        self.entry = tk.Entry(
            self.input_frame,
            bg=COMPOSER_BACKGROUND,
            fg=COMPOSER_FOREGROUND,
            insertbackground=COMPOSER_FOREGROUND,
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            selectbackground="#413e61",
            font=font(15),
        )
        self.entry.place(x=12, y=7, width=width - 66, height=30)
        self.entry.bind(
            "<Return>",
            lambda _event: self.app.submit_message(self.entry.get()),
        )
        self.send_button = Action(
            self.input_frame,
            width - 40,
            5,
            34,
            34,
            "",
            lambda: self.app.submit_message(self.entry.get()),
            symbol="send",
            fill=COMPOSER_ACCENT,
            fg=INK,
            hover="#d2ccff",
        )
        self.send_button.configure(bg=COMPOSER_BACKGROUND)
