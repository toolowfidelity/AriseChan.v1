"""Run with python -m tests.simulate_streaming on a display or under Xvfb.

Exercises the actual Tk event loop and HTTP transport against a loopback server.
No real credential, model, Live2D runtime or Windows transparency is used.
"""

import json
import threading
import time
import tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from arisechan.services import openai_client
from arisechan.storage.settings_store import DEFAULT_PREFERENCES
from arisechan.ui.overlay import AriseOverlay
from arisechan.ui.theme import Action

requests = []


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.path == "/v1/responses"
        assert self.headers.get("Authorization") == "Bearer test-fake"
        assert body["stream"] and not body["store"]
        requests.append((self.client_address, body))
        msg = body["input"][-1]["content"]
        if msg == "Привет":
            time.sleep(1.1)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def event(kind, **kwargs):
            raw = (
                "data: "
                + json.dumps(dict(type=kind, **kwargs), ensure_ascii=False)
                + "\n\n"
            ).encode()
            self.wfile.write(b"%x\r\n" % len(raw) + raw + b"\r\n")
            self.wfile.flush()

        if msg == "Привет":
            event("response.output_text.delta", delta="Здравствуй")
            time.sleep(0.4)
            event("response.output_text.delta", delta="!\n" + "Ещё одна строка.\n" * 65)
        elif msg == "Обрыв":
            event("response.output_text.delta", delta="Начало")
            self.close_connection = True
            return
        else:
            event("response.output_text.delta", delta="OK")
        event("response.completed")
        self.wfile.write(b"0\r\n\r\n")


def widgets(root):
    for w in root.winfo_children():
        yield w
        yield from widgets(w)


def wait_for(app, predicate):
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        app.root.update()
        if predicate():
            return
        time.sleep(0.008)
    raise AssertionError("Timeout: " + str(predicate.__code__.co_firstlineno))


real_attr = tk.Toplevel.attributes


def attr(self, *args):
    if args[0] != "-transparentcolor":
        return real_attr(self, *args)


if __name__ == "__main__":
    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server,
        httpx.Client(trust_env=False) as http,
        patch.object(
            openai_client,
            "API_URL",
            f"http://127.0.0.1:{server.server_port}/v1/responses",
        ),
        patch.object(openai_client, "_http", return_value=http),
        patch.object(AriseOverlay, "_create_character", return_value=None),
        patch(
            "arisechan.ui.overlay.load_preferences",
            return_value=dict(DEFAULT_PREFERENCES, ai_provider="openai"),
        ),
        patch("arisechan.ui.overlay.load_api_key", return_value="test-fake"),
        patch("arisechan.ui.settings_dialog.load_api_key", return_value="test-fake"),
        patch.object(tk.Toplevel, "attributes", attr),
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        app = AriseOverlay()
        errors = []
        app.root.report_callback_exception = lambda *args: errors.append(args)
        app.submit_message("Привет")
        b = app.pending_turn_bubble
        for dots in (".", "..", "..."):
            wait_for(app, lambda dots=dots: b.content.endswith("Ариша: " + dots))
        wait_for(app, lambda: b.content.endswith("Здравствуй"))
        assert app.is_responding
        app.open_composer(b)
        b.entry.insert(0, "Черновик")
        wait_for(app, lambda: not app.is_responding)
        assert b.entry.get() == "Черновик" and b.scroll_offset > 0
        assert b.height + b.y < app.taskbar_top
        offset = b.scroll_offset
        b._scroll(SimpleNamespace(delta=120))
        assert b.scroll_offset < offset
        print("PASS dots, incremental update, long answer, scroll, draft")
        app.submit_message("Обрыв")
        wait_for(app, lambda: not app.is_responding)
        assert "Ответ прерван" in app.message_blocks[-1].content
        assert requests[0][0] == requests[1][0]
        app.submit_message("Повтор")
        wait_for(app, lambda: not app.is_responding)
        assert app.history[-1]["content"] == "OK"
        print("PASS connection reuse, interrupted stream and recovery")
        parent = app.message_blocks[-1].window
        from arisechan.ui.settings_dialog import open_settings_dialog

        open_settings_dialog(parent, app.persona, app.preferences, app._settings_saved)
        app.root.update()
        button = next(
            w
            for w in widgets(app.root)
            if isinstance(w, Action) and w.text == "Проверить OpenAI"
        )
        button.invoke()
        wait_for(
            app,
            lambda: any(
                isinstance(w, tk.Label) and "Подключено" in w.cget("text")
                for w in widgets(app.root)
            ),
        )
        assert requests[-1][1]["input"] == [
            {"role": "user", "content": "Reply only OK."}
        ]
        print("PASS connection check without history")
        from arisechan.ui.settings_widgets import Choice, Slider, Switch

        def click(text):
            item = next(
                w
                for w in widgets(app.root)
                if isinstance(w, Action) and w.winfo_ismapped() and w.text == text
            )
            item.event_generate("<ButtonPress-1>", x=8, y=8)
            item.event_generate("<ButtonRelease-1>", x=8, y=8)
            app.root.update()

        click("Автовыбор  ·  быстрый диалог")
        click("GPT-6.2 Sol")
        providers = [w for w in widgets(app.root) if isinstance(w, Choice)]
        for provider in reversed(providers):
            provider.invoke()
            app.root.update()
            assert provider.selected
        click("Общение")
        slider = next(w for w in widgets(app.root) if isinstance(w, Slider))
        slider.event_generate("<ButtonPress-1>", x=300, y=36)
        click("Поведение")
        toggle = next(w for w in widgets(app.root) if isinstance(w, Switch))
        toggle.invoke()
        with patch("arisechan.ui.settings_dialog.save_preferences") as save:
            click("Сохранить")
            save.assert_called_once()
            saved = save.call_args.kwargs
            assert saved["openai_model"] == "gpt-6.2-sol"
            assert saved["communication_style"]["conciseness"] == 50
            assert saved["follow_cursor"] is False
            assert saved["ai_provider"] == "openai"
        print("PASS provider, model, sliders, switches, settings save")
        app.shutdown()
        server.shutdown()
        assert not errors, errors
