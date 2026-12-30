import ctypes
import queue
import sys
import threading
import tkinter as tk
from ctypes import wintypes
from functools import lru_cache
from time import monotonic
from tkinter import font as tkfont
from tkinter import messagebox

from PIL import ImageTk

from arisechan.services.communication_style import build_system_prompt
from arisechan.services.motion_commands import (
    MOTION_COUNT,
    MotionCommand,
    format_motion_list,
    parse_motion_command,
)
from arisechan.services.offline_responder import (
    reply_to,
    reply_to_motion,
    reply_to_sequence,
)
from arisechan.services.ollama_client import DEFAULT_MODEL as OLLAMA_MODEL
from arisechan.services.ollama_client import (
    OllamaClient,
    OllamaError,
    num_predict_for_conciseness,
)
from arisechan.services.openai_client import MODEL, OpenAIClient, OpenAIError
from arisechan.storage.credential_store import (
    CredentialStoreError,
    load_api_key,
)
from arisechan.storage.settings_store import SettingsError, load_preferences
from arisechan.ui.blocks import (
    BUBBLE_INPUT_HEIGHT,
    CHARACTER_HEIGHT,
    CHARACTER_RIGHT_MARGIN,
    CHARACTER_TASKBAR_OVERLAP,
    CHARACTER_WIDTH,
    CharacterBlock,
    ControlsBlock,
    MessageBubbleBlock,
)
from arisechan.ui.bubble_layout import (
    BUBBLE_GAP,
    BUBBLE_TAIL_EXTENSION,
    BUBBLE_WIDTH,
    bubble_height,
    chat_lines,
    find_bubble_position,
)
from arisechan.ui.settings_dialog import open_settings_dialog
from arisechan.ui.theme import ACCENT, font, icon, load_fonts

SPI_GETWORKAREA = 0x0030
MAX_CHAT_HISTORY = 40
MAX_API_CONTEXT_MESSAGES = 20
MAX_OLLAMA_CONTEXT_MESSAGES = 8


def _taskbar_top(screen_height):
    if sys.platform != "win32":
        return screen_height

    work_area = wintypes.RECT()
    succeeded = ctypes.windll.user32.SystemParametersInfoW(
        SPI_GETWORKAREA,
        0,
        ctypes.byref(work_area),
        0,
    )
    return work_area.bottom if succeeded else screen_height


class AriseOverlay:
    def __init__(self):
        if sys.platform == "win32":
            # Keep Windows from stretching the overlay and rasterising type twice.
            ctypes.windll.user32.SetProcessDPIAware()
        load_fonts()
        self.root = tk.Tk()
        self.root.title("AriseChan")
        self.logo = ImageTk.PhotoImage(icon("arise", ACCENT, 64), master=self.root)
        self.root.iconphoto(True, self.logo)
        try:
            self.preferences = load_preferences()
            self.persona = self.preferences["persona"]
        except SettingsError as error:
            messagebox.showerror("Настройки Arise", str(error), parent=self.root)
            self.root.destroy()
            raise
        try:
            self.api_key_configured = load_api_key() is not None
        except CredentialStoreError:
            # Keep settings accessible so the user can replace a damaged key.
            self.api_key_configured = False
        self.root.withdraw()

        self.follow_cursor = self.preferences["follow_cursor"]
        self.animate_on_click = self.preferences["animate_on_click"]
        self.greet_on_start = self.preferences["greet_on_start"]
        self.ai_provider = self.preferences["ai_provider"]
        self.ollama_model = self.preferences.get("ollama_model", OLLAMA_MODEL)
        self.screen_width = self.root.winfo_screenwidth()
        self.screen_height = self.root.winfo_screenheight()
        self.taskbar_top = _taskbar_top(self.screen_height)
        self.message_font = tkfont.Font(
            root=self.root,
            family=font()[0],
            size=-15,
        )
        # Streamed turns repeatedly measure the same words and line prefixes.
        self.message_font.measure = lru_cache(maxsize=4096)(self.message_font.measure)
        self.history = []
        self.pending_turn_bubble = None
        self.active_model = None
        self.is_responding = False
        self.message_blocks = []
        self.composer_anchor = None
        self.welcome_shown = False

        self.character_block = self._create_character()
        self.controls_block = None

        self.root.bind_all("<Escape>", lambda _event: self.shutdown())
        self.root.bind_all("<Control-Shift-a>", self._restore_controls)

    def shutdown(self):
        if self.character_block and self.character_block.exists():
            self.character_block.close(notify=False)
        self.root.destroy()

    def idle_status(self):
        if self.ai_provider == "ollama":
            return f"Ollama · {self.ollama_model}"
        if not self.api_key_configured:
            return "Локальный режим"
        model = self.active_model or self.preferences.get("openai_model", "auto")
        return f"OpenAI · {MODEL if model == 'auto' else model}"

    def _default_character_position(self):
        return (
            max(12, self.screen_width - CHARACTER_WIDTH - CHARACTER_RIGHT_MARGIN),
            max(
                8,
                self.taskbar_top - CHARACTER_HEIGHT + CHARACTER_TASKBAR_OVERLAP,
            ),
        )

    def _create_character(self):
        x, y = self._default_character_position()
        return CharacterBlock(self, x, y, self._character_closed)

    def _create_controls(self):
        char_x, char_y = (
            self.character_block.position()
            if self.character_block and self.character_block.exists()
            else self._default_character_position()
        )
        x, y = self._controls_position(char_x, char_y)
        return ControlsBlock(self, x, y, self._controls_closed)

    def _controls_position(self, char_x, char_y):
        if char_x + CHARACTER_WIDTH // 2 >= self.screen_width // 2:
            x = char_x - ControlsBlock.WIDTH - ControlsBlock.GAP
        else:
            x = char_x + CHARACTER_WIDTH + ControlsBlock.GAP
        max_x = max(8, self.screen_width - ControlsBlock.WIDTH - 8)
        x = max(8, min(max_x, x))
        y = char_y + (CHARACTER_HEIGHT - ControlsBlock.HEIGHT) // 2
        max_y = max(
            8,
            getattr(self, "taskbar_top", self.screen_height) - ControlsBlock.HEIGHT,
        )
        y = max(8, min(max_y, y))
        # Prefer a clear column beside the conversation when both are visible.
        blocks = getattr(self, "message_blocks", [])
        if blocks:
            left = min(b.x for b in blocks)
            right = max(b.x + b.width for b in blocks)
            if x < right and x + ControlsBlock.WIDTH > left:
                beside = left - ControlsBlock.WIDTH - ControlsBlock.GAP
                if beside >= 8:
                    x = beside
                elif right + ControlsBlock.GAP <= max_x:
                    x = right + ControlsBlock.GAP
        return x, y

    def _controls_closed(self, block):
        if self.controls_block is block:
            self.controls_block = None
        self._maybe_shutdown()

    def _character_closed(self, block):
        if self.character_block is block:
            self.character_block = None
        if self.controls_block and self.controls_block.exists():
            self.controls_block.set_character_visible(False)
        self._maybe_shutdown()

    def _bubble_closed(self, block):
        if block in self.message_blocks:
            self.message_blocks.remove(block)
        if self.composer_anchor is block:
            self.composer_anchor = None
        self._layout_message_stack()
        self._maybe_shutdown()

    def _maybe_shutdown(self):
        if (
            self.character_block is None
            and self.controls_block is None
            and not self.message_blocks
        ):
            self.shutdown()

    def _restore_controls(self, _event=None):
        if self.character_block is None:
            self.character_block = self._create_character()
        if self.controls_block is None:
            self.controls_block = self._create_controls()
        return "break"

    def toggle_controls_menu(self):
        if self.controls_block and self.controls_block.exists():
            self.controls_block.close()
        else:
            self.controls_block = self._create_controls()

    def toggle_character(self):
        if self.character_block and self.character_block.exists():
            self.character_block.close()
        else:
            self.character_block = self._create_character()
        if self.controls_block and self.controls_block.exists():
            self.controls_block.set_character_visible(
                bool(self.character_block and self.character_block.exists())
            )

    def _character_moved(self):
        if not self.character_block or not self.character_block.exists():
            return

        self._layout_message_stack()
        char_x, char_y = self.character_block.position()
        if self.controls_block and self.controls_block.exists():
            self.controls_block.move_to(*self._controls_position(char_x, char_y))

    def _character_entered(self):
        self._character_moved()
        if self.character_block and self.greet_on_start:
            self.character_block.play_sequence("greeting")
        if self.welcome_shown:
            return
        self.welcome_shown = True
        self._spawn_message_block(
            "welcome",
            "Привет! Я Arise. Нажми на облачко, чтобы написать мне.",
            animate=False,
        )

    def close_composer(self):
        if self.composer_anchor:
            bubble = self.composer_anchor
            self.composer_anchor = None
            bubble.hide_composer()

    def open_composer(self, bubble):
        if self.composer_anchor and self.composer_anchor is not bubble:
            self.composer_anchor.hide_composer()
        self.composer_anchor = bubble
        bubble.show_composer()
        if (
            hasattr(self, "taskbar_top")
            and bubble.y + bubble.height > self.taskbar_top - 8
        ):
            bubble.move_to(bubble.x, max(8, self.taskbar_top - bubble.height - 8))

    def _layout_message_stack(self):
        if not self.message_blocks:
            return

        newest = self.message_blocks[-1]
        _, current_y = find_bubble_position(
            newest.width,
            newest.message_height,
            self.character_block,
            self.screen_width,
            self.screen_height,
            getattr(self, "taskbar_top", self.screen_height),
        )
        visible_blocks = []
        for bubble in reversed(self.message_blocks):
            x, _ = find_bubble_position(
                bubble.width,
                bubble.message_height,
                self.character_block,
                self.screen_width,
                self.screen_height,
                getattr(self, "taskbar_top", self.screen_height),
            )
            has_input = bubble is getattr(self, "composer_anchor", None)
            height = bubble.message_height + (BUBBLE_INPUT_HEIGHT if has_input else 0)
            if bubble is not newest:
                current_y -= height + BUBBLE_GAP
            elif has_input:
                bottom = getattr(self, "taskbar_top", self.screen_height)
                current_y = min(current_y, bottom - height - 8)
            if current_y < 8:
                if bubble is self.composer_anchor:
                    self.close_composer()
                bubble.close(notify=False)
                continue
            bubble.move_to(x, current_y)
            visible_blocks.append(bubble)

        self.message_blocks = list(reversed(visible_blocks))

    def _spawn_message_block(self, role, content, animate=True):
        if self.composer_anchor:
            self.close_composer()

        lines = chat_lines(content, self.message_font)
        height = bubble_height(lines, self.message_font)
        tail_extension = (
            BUBBLE_TAIL_EXTENSION
            if self.character_block and self.character_block.exists()
            else 0
        )
        bubble_width = BUBBLE_WIDTH + tail_extension
        x, y = find_bubble_position(
            bubble_width,
            height,
            self.character_block,
            self.screen_width,
            self.screen_height,
            getattr(self, "taskbar_top", self.screen_height),
        )
        block = MessageBubbleBlock(
            self,
            role,
            content,
            lines,
            x,
            y,
            BUBBLE_WIDTH,
            height,
            self._bubble_closed,
            tail_extension=tail_extension,
        )
        self.message_blocks.append(block)
        self._layout_message_stack()
        if getattr(self, "controls_block", None) and self.character_block:
            self.controls_block.move_to(
                *self._controls_position(*self.character_block.position())
            )
        if animate and role in {"assistant", "welcome"} and self.character_block:
            self.character_block.play_reaction()
        return block

    def _record_message(self, role, content):
        self.history.append({"role": role, "content": content})
        if len(self.history) > MAX_CHAT_HISTORY:
            del self.history[:-MAX_CHAT_HISTORY]

    def _start_turn_bubble(self, message):
        if self.composer_anchor:
            self.close_composer()
        return self._spawn_message_block(
            "assistant",
            f"Ты: {message}",
            animate=False,
        )

    def _update_turn_bubble(self, bubble, message, response, animate=True):
        content = f"Ты: {message}\n\nАриша: {response}"
        if bubble and bubble.exists():
            lines = chat_lines(content, self.message_font)
            previous_height = bubble.message_height
            bubble.update_content(
                content,
                lines,
                bubble_height(lines, self.message_font),
            )
            if previous_height != bubble.message_height:
                self._layout_message_stack()
        else:
            bubble = self._spawn_message_block("assistant", content, animate=False)

        if animate and self.character_block:
            self.character_block.play_reaction()
        return bubble

    def _live2d_error(self, error):
        self._set_status("Live2D error · PNG fallback")
        messagebox.showerror(
            "Live2D не запущен",
            (
                "Не удалось загрузить модель Haru. Сейчас показана запасная "
                f"картинка персонажа.\n\n{error}"
            ),
            parent=self._dialog_parent(),
        )

    def submit_message(self, content):
        message = content.strip()
        if not message or self.is_responding:
            return

        motion_command = parse_motion_command(message)
        if motion_command:
            self._handle_motion_command(message, motion_command)
            return

        if self.ai_provider == "ollama":
            self._start_ollama_response(message)
            return

        try:
            api_key = load_api_key()
        except CredentialStoreError as error:
            self.api_key_configured = False
            self._start_local_response(
                message, f"Не удалось прочитать ключ OpenAI: {error}"
            )
            return

        if not api_key:
            self.api_key_configured = False
            self._start_local_response(
                message, "Добавь ключ OpenAI в настройках ИИ. Пока отвечаю локально."
            )
            return

        self.api_key_configured = True
        model = getattr(self, "active_model", None) or self.preferences.get(
            "openai_model", "auto"
        )
        try:
            client = OpenAIClient(api_key, model)
        except ValueError as error:
            self._start_local_response(message, str(error))
            return
        self._start_request(message, "OpenAI", client, MAX_API_CONTEXT_MESSAGES)

    def _start_ollama_response(self, message):
        conciseness = self.preferences["communication_style"]["conciseness"]
        client = OllamaClient(
            self.ollama_model, num_predict=num_predict_for_conciseness(conciseness)
        )
        self._start_request(message, "Ollama", client, MAX_OLLAMA_CONTEXT_MESSAGES)

    def _start_request(self, message, provider, client, context_size):
        self.pending_turn_bubble = self._start_turn_bubble(message)
        self._record_message("user", message)
        self.is_responding = True
        self._set_status(f"{provider} · отвечает...")
        self.pending_history = self.history
        self.pending_message = message
        self.pending_provider = provider
        self.preferences_changed = False
        self.partial_answer = ""
        self.wait_started = monotonic()
        self.last_dot_frame = 0
        # Each worker owns its queue. Late events after a timeout cannot affect a new turn.
        self.responses = queue.SimpleQueue()
        worker = threading.Thread(
            target=self._request_response,
            args=(
                client,
                self._request_messages(context_size),
                self.responses,
                provider,
            ),
            daemon=True,
        )
        try:
            worker.start()
        except RuntimeError:
            self._finish_response(
                None, "Не удалось запустить запрос. Попробуй ещё раз."
            )
            return
        self.root.after(30, self._poll_responses)

    def _handle_motion_command(self, message, command: MotionCommand):
        turn_bubble = self._start_turn_bubble(message)
        self._record_message("user", message)

        if command.action == "sequence":
            if (
                command.sequence is None
                or not self.character_block
                or not self.character_block.play_sequence(command.sequence)
            ):
                response = (
                    "Не получилось запустить анимацию: персонаж скрыт или "
                    "Live2D ещё загружается."
                )
                status = "Live2D недоступен"
            else:
                response = reply_to_sequence(command.sequence)
                status = f"Live2D · {command.sequence}"
        elif command.action == "list":
            response = format_motion_list()
            status = self.idle_status()
        elif command.action == "idle":
            if self.character_block and self.character_block.return_to_idle():
                response = "Остановила движение и вернулась в режим ожидания."
                status = "Live2D · ожидание"
            else:
                response = "Сейчас персонаж скрыт или Live2D-модель не загружена."
                status = "Live2D недоступен"
        elif command.action == "random":
            motion_index = (
                self.character_block.play_reaction() if self.character_block else None
            )
            if motion_index is None:
                response = (
                    "Не получилось запустить движение: персонаж скрыт или "
                    "Live2D ещё загружается."
                )
                status = "Live2D недоступен"
            else:
                response = reply_to_motion(motion_index, randomly_selected=True)
                status = f"Live2D · движение {motion_index:02d}"
        else:
            motion_index = command.number
            if motion_index is None or not 1 <= motion_index <= MOTION_COUNT:
                response = (
                    f"Номер должен быть от 1 до {MOTION_COUNT}. "
                    "Напиши «список движений», чтобы увидеть варианты."
                )
                status = "Live2D · неверный номер"
            elif not self.character_block or not self.character_block.play_motion(
                motion_index
            ):
                response = (
                    "Не получилось запустить движение: персонаж скрыт или "
                    "Live2D ещё загружается."
                )
                status = "Live2D недоступен"
            else:
                response = reply_to_motion(motion_index)
                status = f"Live2D · движение {motion_index:02d}"

        self._record_message("assistant", response)
        self._update_turn_bubble(
            turn_bubble,
            message,
            response,
            animate=False,
        )
        self._set_status(status)

    def _start_local_response(self, message, notice=None):
        turn_bubble = self._start_turn_bubble(message)
        self._record_message("user", message)
        self.is_responding = True
        self._set_status("Локальный режим")
        response = reply_to(message)
        if notice:
            response = f"{notice}\n\n{response}"
        self.root.after(
            320,
            self._finish_local_response,
            message,
            response,
            turn_bubble,
        )

    def _finish_local_response(self, message, response, turn_bubble):
        self._record_message("assistant", response)
        self._update_turn_bubble(turn_bubble, message, response)
        self.is_responding = False
        self._set_status("Локальный режим")

    def open_settings(self, prompted_by_send=False):
        open_settings_dialog(
            self._dialog_parent(),
            self.persona,
            self.preferences,
            self._settings_saved,
            prompted_by_send=prompted_by_send,
        )

    def _settings_saved(self, persona, api_key_configured, preferences):
        if (
            self.ai_provider != preferences["ai_provider"]
            or self.api_key_configured != api_key_configured
        ):
            # A local conversation must not be uploaded when switching to OpenAI.
            self.history = []
        self.active_model = None
        self.preferences_changed = True
        self.persona = persona
        self.api_key_configured = api_key_configured
        self.preferences.update(preferences)
        self.preferences["persona"] = persona
        self.ai_provider = preferences["ai_provider"]
        self.ollama_model = preferences["ollama_model"]
        self.follow_cursor = preferences["follow_cursor"]
        self.animate_on_click = preferences["animate_on_click"]
        self.greet_on_start = preferences["greet_on_start"]
        if self.character_block:
            self.character_block.set_follow_cursor(self.follow_cursor)
        self._set_status(self.idle_status())

    def _dialog_parent(self):
        if self.controls_block and self.controls_block.exists():
            return self.controls_block.window
        if self.character_block and self.character_block.exists():
            return self.character_block.window
        return self.root

    def _set_status(self, text):
        if self.controls_block and self.controls_block.exists():
            self.controls_block.set_status(text)

    def _request_messages(self, max_messages=MAX_API_CONTEXT_MESSAGES):
        return [
            {
                "role": "system",
                "content": build_system_prompt(
                    self.persona,
                    self.preferences["communication_style"],
                ),
            },
            *self.history[-max_messages:],
        ]

    @staticmethod
    def _request_response(client, messages, events, provider):
        try:
            if provider == "OpenAI":
                answer = client.reply(
                    messages, on_delta=lambda text: events.put(("delta", text))
                )
            else:
                answer = client.reply(messages)
        except (OpenAIError, OllamaError) as error:
            events.put(("error", str(error)))
        except Exception:  # noqa: BLE001
            # Always release the composer, even if a transport fails unexpectedly.
            events.put(("error", "Ошибка обработки ответа. Попробуй ещё раз."))
        else:
            events.put(("done", (answer, client.model)))

    def _poll_responses(self):
        chunks = []
        while True:
            try:
                kind, value = self.responses.get_nowait()
            except queue.Empty:
                break
            if kind == "delta":
                chunks.append(value)
                continue
            self.partial_answer += "".join(chunks)
            if kind == "error":
                self._finish_response(None, value)
            else:
                answer, model = value
                if self.pending_provider == "OpenAI" and not self.preferences_changed:
                    self.active_model = model
                self._finish_response(answer, None)
            return

        elapsed = monotonic() - self.wait_started
        if elapsed > (125 if self.pending_provider == "OpenAI" else 185):
            self._finish_response(None, "Время ожидания ответа истекло.")
            return
        preview = None
        if chunks:
            self.partial_answer += "".join(chunks)
            preview = self.partial_answer
        elif not self.partial_answer:
            frame = int(elapsed / 0.32)
            if frame != self.last_dot_frame:
                self.last_dot_frame = frame
                preview = "." * (1 + (frame - 1) % 3)
        bubble = self.pending_turn_bubble
        if preview and bubble and bubble.exists():
            self._update_turn_bubble(
                bubble, self.pending_message, preview, animate=False
            )
        self.root.after(40, self._poll_responses)

    def _finish_response(self, answer, error):
        self.is_responding = False
        bubble = self.pending_turn_bubble
        self.pending_turn_bubble = None
        message = self.pending_message
        provider = self.pending_provider
        if error:
            notice = f"Запрос к {provider} не выполнен: {error}"
            if self.partial_answer:
                answer = self.partial_answer
                response = f"{answer}\n\n[Ответ прерван] {notice}"
                self._set_status(f"{provider} · ответ прерван")
            else:
                answer = reply_to(message)
                response = f"{notice}\n\nПока отвечаю локально:\n\n{answer}"
                self._set_status(f"Локальный режим · ошибка {provider}")
        else:
            response = answer
            self._set_status(self.idle_status())
        if self.history is self.pending_history:
            self._record_message("assistant", answer)
        if bubble and bubble.exists():
            self._update_turn_bubble(bubble, message, response)

    def run(self):
        self.root.mainloop()
