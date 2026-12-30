import tkinter as tk

from ..theme import ACCENT, BG, EDGE, ROSE, SUB, Action, icon, label, picture
from .base import FloatingBlock


class ControlsBlock(FloatingBlock):
    WIDTH = 262
    HEIGHT = 238
    GAP = 12

    def __init__(self, app, x, y, on_close):
        super().__init__(
            app, x, y, self.WIDTH, self.HEIGHT, background=EDGE, on_close=on_close
        )
        self.frame = tk.Frame(self.window, bg=BG)
        self.frame.pack(fill="both", expand=True, padx=1, pady=1)
        self.bind_drag(self.frame)
        mark = picture(self.frame, icon("arise", ACCENT, 35), 16, 17, BG)
        brand = label(self.frame, "Arise", 63, 10, 20, bold=True)
        self.status_label = label(self.frame, app.idle_status(), 64, 39, 12, SUB)
        for widget in (mark, brand, self.status_label):
            self.bind_drag(widget)
        self.close_button = Action(
            self.frame, 219, 12, 30, 30, "", self.close, symbol="close", fg=SUB
        )
        for rule_y in (69, 174):
            tk.Frame(self.frame, bg=EDGE).place(x=16, y=rule_y, width=228, height=1)
        self.settings_button = self._add_button(
            77, "settings", "Настройки", app.open_settings
        )
        self.visibility_button = self._add_button(
            123, "hidden", "Скрыть персонажа", app.toggle_character
        )
        self._add_button(
            183, "power", "Выйти из Arise", app.shutdown, fg=ROSE, hover="#402935"
        )

    def _add_button(self, y, symbol, text, command, **options):
        return Action(
            self.frame,
            10,
            y,
            240,
            44,
            text,
            command,
            symbol=symbol,
            left=True,
            size=15,
            **options,
        )

    def set_character_visible(self, visible):
        if self.exists():
            self.visibility_button.style(
                text="Скрыть персонажа" if visible else "Показать персонажа",
                symbol="hidden" if visible else "eye",
            )

    def set_status(self, text):
        if self.exists():
            self.status_label.config(text=text)
