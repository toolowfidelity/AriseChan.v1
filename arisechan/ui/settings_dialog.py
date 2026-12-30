import queue
import threading
import tkinter as tk
from time import monotonic
from tkinter import messagebox

from arisechan.services.openai_client import MODEL_OPTIONS, OpenAIClient, OpenAIError
from arisechan.storage.credential_store import (
    CredentialStoreError,
    delete_api_key,
    load_api_key,
    save_api_key,
)
from arisechan.storage.settings_store import SettingsError, save_preferences

from .settings_widgets import Choice, Slider, Switch, entry, input_field, skyline
from .theme import (
    ACCENT,
    BG,
    EDGE,
    FIELD,
    INK,
    MINT,
    MUTED,
    PANEL,
    RAIL,
    ROSE,
    SUB,
    TEXT,
    TINT,
    Action,
    font,
    icon,
    label,
    picture,
)


def open_settings_dialog(
    parent,
    persona,
    preferences,
    on_saved,
    prompted_by_send=False,
):
    try:
        has_api_key = load_api_key() is not None
    except CredentialStoreError as error:
        messagebox.showwarning(
            "Ключ OpenAI", f"{error}\nЗамени или удали сохранённый ключ.", parent=parent
        )
        has_api_key = True

    width, height = 900, 666
    dialog = tk.Toplevel(parent)
    dialog.title("Настройки Arise")
    dialog.configure(bg=EDGE)
    dialog.transient(parent)
    dialog.overrideredirect(True)
    dialog.attributes("-topmost", True)
    x = max(0, (dialog.winfo_screenwidth() - width) // 2)
    y = max(0, (dialog.winfo_screenheight() - height) // 2)
    dialog.geometry(f"{width}x{height}+{x}+{y}")
    dialog.grab_set()

    def close(event=None):
        if event and popup.winfo_ismapped():
            popup.place_forget()
            model.focus_set()
            return "break"
        dialog.destroy()
        return "break"

    dialog.bind("<Escape>", close)

    def start_drag(e):
        dialog.origin = (e.x_root - dialog.winfo_x(), e.y_root - dialog.winfo_y())

    def drag(e):
        left = max(
            0, min(e.x_root - dialog.origin[0], dialog.winfo_screenwidth() - width)
        )
        top = max(
            0, min(e.y_root - dialog.origin[1], dialog.winfo_screenheight() - height)
        )
        dialog.geometry(f"+{left}+{top}")

    def draggable(widget):
        widget.bind("<ButtonPress-1>", start_drag)
        widget.bind("<B1-Motion>", drag)

    side = tk.Frame(dialog, bg=RAIL)
    side.place(x=1, y=1, width=225, height=664)
    draggable(side)
    draggable(picture(side, icon("arise", ACCENT, 38), 24, 26, RAIL))
    draggable(label(side, "Arise", 74, 23, 28, bold=True))
    label(side, "НАСТРОЙКИ", 26, 103, 12, MUTED, True)
    picture(side, skyline(225, 250), 0, 414, RAIL)
    body = tk.Frame(dialog, bg=BG)
    body.place(x=226, y=1, width=673, height=664)
    draggable(body)
    Action(body, 615, 22, 34, 34, "", close, symbol="close", fg=SUB)
    pages = [tk.Frame(body, bg=BG) for i in range(3)]
    ai, chat, behavior = pages
    nav = []

    def show(index):
        popup.place_forget()
        for i, (button, page) in enumerate(zip(nav, pages)):
            active = i == index
            button.style(fill=TINT if active else None, fg=ACCENT if active else SUB)
            if active:
                page.place(x=36, y=24, width=600, height=550)
                page.lower()
            else:
                page.place_forget()
        dialog.focus_set()

    for i, (name, symbol, subtitle) in enumerate(
        (
            (
                "Подключение",
                "link",
                "Выберите, где Arise будет обрабатывать сообщения.",
            ),
            ("Общение", "chat", "Настройте характер Arise и стиль ответов."),
            ("Поведение", "cursor", "Выберите, как Arise реагирует на ваши действия."),
        )
    ):
        nav.append(
            Action(
                side,
                13,
                134 + i * 55,
                199,
                48,
                name,
                lambda n=i: show(n),
                symbol=symbol,
                left=True,
                fg=SUB,
                size=15,
            )
        )
        draggable(pages[i])
        draggable(label(pages[i], name, 0, 0, 27, bold=True))
        draggable(label(pages[i], subtitle, 0, 47, 15, SUB))

    provider_var = tk.StringVar(dialog, preferences["ai_provider"])
    clear_key_var = tk.BooleanVar(dialog, False)
    openai_model = tk.StringVar(dialog, preferences.get("openai_model", "auto"))
    label(ai, "Сервис", 0, 91, 16, bold=True)
    remote = tk.Frame(ai, bg=BG)
    local = tk.Frame(ai, bg=BG)

    def select(value):
        popup.place_forget()
        provider_var.set(value)
        cloud.style(selected=value == "openai")
        device.style(selected=value == "ollama")
        for page in (local, remote):
            page.place_forget()
        (remote if value == "openai" else local).place(
            x=0, y=224, width=600, height=326
        )
        dialog.focus_set()

    cloud = Choice(ai, 0, "OpenAI", "В облаке", "cloud", lambda: select("openai"))
    device = Choice(
        ai, 306, "Ollama", "На компьютере", "screen", lambda: select("ollama")
    )
    label(local, "Модель Ollama", 0, 0, 15, bold=True)
    model_entry = entry(local, 0, 32, 600, preferences["ollama_model"])
    label(
        local,
        "Укажите имя установленной модели. Запустите Ollama перед началом чата.",
        0,
        93,
        14,
        SUB,
        wraplength=570,
    )
    picture(local, icon("shield", MINT, 20), 0, 159, BG)
    label(local, "Сообщения обрабатываются на этом компьютере.", 30, 157, 14, SUB)

    label(remote, "Модель", 0, 0, 15, bold=True)
    names = {
        "auto": "Автовыбор  ·  быстрый диалог",
        "gpt-6.3-astra": "GPT-6.3 Astra",
        "gpt-6.2-sol": "GPT-6.2 Sol",
        "gpt-6.1-terra": "GPT-6.1 Terra",
        "gpt-5.4-mini": "GPT-5.4 mini",
        "gpt-4.1-mini": "GPT-4.1 mini",
    }
    # Keep the model list inside the dialog so it shares the palette on Windows.
    popup = tk.Frame(remote, bg=PANEL, highlightbackground=EDGE, highlightthickness=1)
    items = []

    def choose(value):
        openai_model.set(value)
        model.style(text=names[value])
        result_label.configure(text="")
        popup.place_forget()
        model.focus_set()

    def dropdown():
        if popup.winfo_ismapped():
            popup.place_forget()
            return
        for name, button in zip(MODEL_OPTIONS, items):
            active = name == openai_model.get()
            button.style(fg=ACCENT if active else TEXT, fill=TINT if active else PANEL)
        popup.place(x=0, y=80, width=600, height=244)
        popup.lift()
        items[MODEL_OPTIONS.index(openai_model.get())].focus_set()

    for i, value in enumerate(MODEL_OPTIONS):
        button = Action(
            popup,
            2,
            2 + i * 40,
            596,
            40,
            names[value],
            lambda v=value: choose(v),
            left=True,
            size=15,
            strong=False,
            fill=PANEL,
        )
        button.configure(bg=PANEL)
        button.bind("<Down>", lambda e, i=i: items[(i + 1) % len(items)].focus_set())
        button.bind("<Up>", lambda e, i=i: items[i - 1].focus_set())
        items.append(button)

    def dismiss(e):
        if popup.winfo_ismapped() and e.widget not in (model, arrow, *items):
            popup.place_forget()

    dialog.bind("<ButtonPress-1>", dismiss, add="+")
    model = Action(
        remote,
        0,
        31,
        600,
        46,
        names[openai_model.get()],
        dropdown,
        symbol="cube",
        fill=FIELD,
        edge=EDGE,
        left=True,
        strong=False,
        size=15,
    )
    arrow = picture(remote, icon("down", SUB, 18), 565, 45, FIELD)
    arrow.bind("<Button-1>", lambda e: dropdown())
    arrow["cursor"] = "hand2"
    label(remote, "Ключ API", 0, 99, 15, bold=True)
    key_entry = entry(remote, 0, 131, 600, "", masked=True)
    hint = label(
        remote,
        "Ключ сохранён в Windows" if has_api_key else "Вставьте ключ OpenAI",
        47,
        143,
        15,
        MUTED,
    )
    hint.bind("<Button-1>", lambda e: key_entry.focus_set())

    def refresh_hint(e):
        if key_entry.get() or e.type == tk.EventType.FocusIn:
            hint.place_forget()
        else:
            hint.place(x=47, y=143)

    hint.configure(bg=FIELD, cursor="xterm")
    key_entry.bind("<FocusIn>", refresh_hint)
    key_entry.bind("<FocusOut>", refresh_hint)
    if has_api_key:

        def remove_key():
            key_entry.delete(0, "end")
            clear_key_var.set(not clear_key_var.get())
            key_entry.configure(
                state="disabled" if clear_key_var.get() else "normal",
                disabledbackground=FIELD,
            )
            hint.place(x=47, y=143)
            hint.config(
                text="Ключ будет удалён"
                if clear_key_var.get()
                else "Ключ сохранён в Windows"
            )
            remove.style(text="Отменить" if clear_key_var.get() else "Удалить ключ")

        remove = Action(remote, 474, 92, 126, 33, "Удалить ключ", remove_key, fg=ROSE)
    picture(remote, icon("shield", MUTED, 17), 0, 189, BG)
    label(
        remote,
        "Ключ шифруется в Windows. Подписка Plus не включает оплату API.",
        24,
        187,
        13,
        SUB,
    )
    result_label = label(remote, "", 0, 282, 13, MINT, wraplength=596)

    def check_connection():
        try:
            key = key_entry.get().strip()
            if not key and not clear_key_var.get():
                key = load_api_key()
            client = OpenAIClient(key or "", openai_model.get())
        except (CredentialStoreError, ValueError) as error:
            result_label.configure(text=str(error), fg=ROSE)
            return

        result = queue.SimpleQueue()
        start = monotonic()

        def probe():
            first = None

            def received(_text):
                nonlocal first
                if first is None:
                    first = monotonic() - start

            try:
                client.reply(
                    [{"role": "user", "content": "Reply only OK."}],
                    on_delta=received,
                    max_output_tokens=256,
                )
                result.put(
                    f"Подключено · {client.model} · до первого текста {first:.2f} с"
                )
            except OpenAIError as error:
                result.put(str(error))
            except Exception:  # noqa: BLE001 - do not expose raw transport errors
                result.put("Не удалось проверить соединение.")

        def show_result():
            try:
                message = result.get_nowait()
            except queue.Empty:
                if monotonic() - start < 125:
                    dialog.after(60, show_result)
                    return
                message = "Время проверки истекло."
            result_label.configure(
                text=message, fg=MINT if message.startswith("Подключено") else ROSE
            )
            check_button.style(disabled=False)

        result_label.configure(text="Проверяю соединение…", fg=SUB)
        check_button.style(disabled=True)
        threading.Thread(target=probe, daemon=True).start()
        dialog.after(60, show_result)

    check_button = Action(
        remote,
        0,
        227,
        210,
        42,
        "Проверить OpenAI",
        check_connection,
        symbol="pulse",
        left=True,
        fill=PANEL,
        fg=ACCENT,
        edge=EDGE,
    )
    label(remote, "Короткий платный запрос без истории чата", 226, 239, 13, MUTED)
    label(chat, "Характер Arise", 0, 91, 16, bold=True)
    persona_box = input_field(chat, 0, 124, 600, 113)
    persona_input = tk.Text(
        persona_box,
        bg=FIELD,
        fg=TEXT,
        insertbackground=ACCENT,
        selectbackground=TINT,
        relief="flat",
        bd=0,
        highlightthickness=0,
        wrap="word",
        font=font(14),
        spacing2=2,
    )
    persona_input.place(x=15, y=11, width=570, height=91)
    persona_input.insert("1.0", persona)
    communication_vars = {
        key: tk.IntVar(dialog, value)
        for key, value in preferences["communication_style"].items()
    }
    for i, (key, title, symbol, start, end) in enumerate(
        (
            ("conciseness", "Краткость", "text", "Подробно", "Коротко"),
            ("warmth", "Теплота", "heart", "Сдержанно", "Заботливо"),
            ("humor", "Юмор", "smile", "Редко", "Часто"),
            ("energy", "Энергичность", "bolt", "Спокойно", "Оживлённо"),
        )
    ):
        Slider(chat, 249 + i * 75, communication_vars[key], title, symbol, start, end)
    preference_vars = {}
    for i, (key, title, symbol, desc) in enumerate(
        (
            (
                "follow_cursor",
                "Взгляд за курсором",
                "eye",
                "Arise поворачивает голову и следит за движением мыши.",
            ),
            (
                "animate_on_click",
                "Реакция на нажатие",
                "mouse",
                "При одиночном клике Arise выполняет случайное движение.",
            ),
            (
                "greet_on_start",
                "Приветствие",
                "arise",
                "При появлении Arise проигрывает анимацию приветствия.",
            ),
        )
    ):
        y = 109 + i * 106
        preference_vars[key] = tk.BooleanVar(dialog, preferences[key])
        picture(behavior, icon(symbol, ACCENT, 24), 1, y + 3, BG)
        label(behavior, title, 41, y, 17, bold=True)
        label(behavior, desc, 41, y + 31, 14, SUB)
        Switch(behavior, 552, y + 9, preference_vars[key])
        tk.Frame(behavior, bg=EDGE).place(x=0, y=y + 79, width=600, height=1)
    label(behavior, "Управление", 0, 429, 16, bold=True)
    for i, (title, shortcut) in enumerate(
        (
            ("Открыть меню", "Двойной клик по Arise"),
            ("Вернуть меню", "Ctrl + Shift + A"),
        )
    ):
        label(behavior, title, 0, 468 + i * 35, 14, SUB)
        label(behavior, shortcut, 0, 468 + i * 35, 14, bold=True).place_configure(
            x=600, anchor="ne"
        )

    def save_settings():
        updated_persona = persona_input.get("1.0", "end-1c").strip()
        api_key = key_entry.get().strip()
        if not updated_persona:
            messagebox.showerror(
                "Настройки Arise",
                "Описание личности не может быть пустым.",
                parent=dialog,
            )
            return

        try:
            updated_preferences = {
                name: variable.get() for name, variable in preference_vars.items()
            }
            updated_preferences["ai_provider"] = provider_var.get()
            updated_preferences["ollama_model"] = (
                model_entry.get().strip() or preferences["ollama_model"]
            )
            updated_preferences["communication_style"] = {
                name: variable.get() for name, variable in communication_vars.items()
            }
            if (
                updated_preferences["ai_provider"] == "ollama"
                and not model_entry.get().strip()
            ):
                messagebox.showerror(
                    "Настройки Arise",
                    "Укажи название установленной модели Ollama.",
                    parent=dialog,
                )
                return
            updated_preferences["openai_model"] = openai_model.get()
            if api_key:
                try:
                    OpenAIClient(api_key, openai_model.get())
                except ValueError as error:
                    raise SettingsError(str(error)) from error
                save_api_key(api_key)
            elif clear_key_var.get():
                delete_api_key()
            save_preferences(updated_persona, **updated_preferences)
            try:
                saved_api_key = load_api_key()
            except CredentialStoreError:
                if api_key or provider_var.get() == "openai":
                    raise
                saved_api_key = None
            if api_key and saved_api_key != api_key:
                raise CredentialStoreError("Проверка сохранённого API-ключа не прошла.")
        except (CredentialStoreError, SettingsError) as error:
            messagebox.showerror("Настройки Arise", str(error), parent=dialog)
            return

        on_saved(
            updated_persona,
            saved_api_key is not None,
            updated_preferences,
        )
        dialog.destroy()

    tk.Frame(body, bg=EDGE).place(x=0, y=578, width=673, height=1)
    Action(body, 340, 600, 127, 43, "Отмена", close, fg=SUB, size=15)
    Action(
        body,
        477,
        600,
        160,
        43,
        "Сохранить",
        save_settings,
        fill=ACCENT,
        fg=INK,
        hover="#cac6ff",
        size=15,
    )
    show(0)
    select(provider_var.get())
    dialog.focus_force()
    return dialog
