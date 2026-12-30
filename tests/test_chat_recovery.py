import unittest
from http.client import IncompleteRead
from unittest.mock import MagicMock, Mock, patch

import httpx

from arisechan.storage.settings_store import DEFAULT_PREFERENCES
from arisechan.ui.overlay import AriseOverlay
from tests.test_openai_client import stream


class ChatRecoveryTests(unittest.TestCase):
    def setUp(self):
        overlay = self.overlay = AriseOverlay.__new__(AriseOverlay)
        overlay.preferences = DEFAULT_PREFERENCES.copy()
        overlay.persona = overlay.preferences["persona"]
        overlay.ollama_model = overlay.preferences["ollama_model"]
        overlay.is_responding = False
        overlay.history = []
        overlay.character_block = None
        overlay.ai_provider = "openai"
        overlay.root = Mock()
        overlay._start_turn_bubble = Mock()
        overlay._update_turn_bubble = Mock()
        overlay._set_status = Mock()
        self.enterContext(
            patch("arisechan.ui.overlay.load_api_key", return_value="test")
        )
        thread = self.enterContext(patch("arisechan.ui.overlay.threading.Thread"))
        # Finish the worker before polling, as if the UI was busy with settings.
        thread.return_value.start.side_effect = lambda: thread.call_args.kwargs[
            "target"
        ](*thread.call_args.kwargs["args"])

    def test_ollama_disconnect(self):
        self.check_recovery("Ollama", "openai", b'{"message":{"content":"OK"}}')

    def test_openai_disconnect(self):
        self.check_recovery("OpenAI", "ollama")

    def check_recovery(self, provider, other, success=None):
        overlay = self.overlay
        overlay.ai_provider = provider.lower()
        response = MagicMock()
        response.__enter__.return_value.read.side_effect = [
            IncompleteRead(b"{"),
            success,
        ]
        if provider == "OpenAI":
            responses = iter([stream(done=False), stream("OK")])
            transport = httpx.MockTransport(lambda request: next(responses))
            client = self.enterContext(httpx.Client(transport=transport))
            connection = patch(
                "arisechan.services.openai_client._http", return_value=client
            )
        else:
            connection = patch(
                "arisechan.services.ollama_client.urlopen", return_value=response
            )
        with connection:
            overlay.submit_message("Привет")
            overlay.ai_provider = other
            overlay._poll_responses()
            self.assertFalse(overlay.is_responding)
            self.assertIsNone(overlay.pending_turn_bubble)
            bubble, message, text = overlay._update_turn_bubble.call_args.args
            self.assertIs(bubble, overlay._start_turn_bubble.return_value)
            self.assertEqual(message, "Привет")
            self.assertIn(f"Запрос к {provider} не выполнен", text)
            self.assertNotIn("Запрос к", overlay.history[-1]["content"])
            self.assertTrue(text.endswith(overlay.history[-1]["content"]))

            overlay.ai_provider = provider.lower()
            overlay.submit_message("Как дела?")
            overlay._poll_responses()
            self.assertFalse(overlay.is_responding)
            self.assertEqual(
                overlay.history[-1], {"role": "assistant", "content": "OK"}
            )

    def defer_worker(self):
        with patch("arisechan.ui.overlay.threading.Thread") as worker:
            worker.return_value.start.side_effect = None
            self.overlay.submit_message("Привет")
        self.overlay.wait_started = 0
        return self.overlay

    def test_dots_then_batched_text_and_partial_failure(self):
        overlay = self.defer_worker()
        with patch("arisechan.ui.overlay.monotonic", side_effect=[0.4, 0.7, 1, 1.1]):
            for expected in [".", "..", "..."]:
                overlay._poll_responses()
                self.assertEqual(
                    overlay._update_turn_bubble.call_args.args[2], expected
                )
            overlay.responses.put(("delta", "Раз"))
            overlay.responses.put(("delta", " два"))
            overlay._poll_responses()
            self.assertEqual(overlay._update_turn_bubble.call_args.args[2], "Раз два")
            self.assertEqual(len(overlay.history), 1)
            overlay.responses.put(("error", "обрыв"))
            overlay._poll_responses()
            self.assertIn(
                "Ответ прерван", overlay._update_turn_bubble.call_args.args[2]
            )
            self.assertEqual(overlay.history[-1]["content"], "Раз два")
            self.assertFalse(overlay.is_responding)

    def test_switch_isolates_history_and_late_answer(self):
        overlay = self.defer_worker()
        overlay._settings_saved(overlay.persona, True, DEFAULT_PREFERENCES.copy())
        overlay.responses.put(("done", ("private", "old-model")))
        overlay._poll_responses()
        self.assertEqual(overlay.history, [])
        self.assertIsNone(overlay.active_model)

    def test_timeout_unlocks_and_closed_bubble_stays_closed(self):
        overlay = self.defer_worker()
        overlay.pending_turn_bubble.exists.return_value = False
        with patch("arisechan.ui.overlay.monotonic", return_value=126):
            overlay._poll_responses()
        self.assertFalse(overlay.is_responding)
        overlay._update_turn_bubble.assert_not_called()
