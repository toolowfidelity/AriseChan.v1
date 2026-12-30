import queue
import unittest
from http.client import IncompleteRead
from unittest.mock import MagicMock, Mock, patch

from arisechan.storage.settings_store import DEFAULT_PREFERENCES
from arisechan.ui.overlay import AriseOverlay


class ChatRecoveryTests(unittest.TestCase):
    def setUp(self):
        overlay = self.overlay = AriseOverlay.__new__(AriseOverlay)
        overlay.preferences = DEFAULT_PREFERENCES.copy()
        overlay.persona = overlay.preferences["persona"]
        overlay.ollama_model = overlay.preferences["ollama_model"]
        overlay.is_responding = False
        overlay.history = []
        overlay.responses = queue.Queue()
        overlay.root = Mock()
        overlay._start_turn_bubble = Mock()
        overlay._update_turn_bubble = Mock()
        overlay._set_status = Mock()
        self.enterContext(patch("arisechan.ui.overlay.load_api_key", return_value="test"))
        thread = self.enterContext(patch("arisechan.ui.overlay.threading.Thread"))
        # Finish the worker before polling, as if the UI was busy with settings.
        thread.return_value.start.side_effect = lambda: thread.call_args.kwargs[
            "target"
        ](*thread.call_args.kwargs["args"])

    def test_ollama_disconnect(self):
        self.check_recovery("Ollama", "openai", b'{"message":{"content":"OK"}}')

    def test_openai_disconnect(self):
        self.check_recovery("OpenAI", "ollama", b'{"choices":[{"message":{"content":"OK"}}]}')

    def check_recovery(self, provider, other, success):
        overlay = self.overlay
        overlay.ai_provider = provider.lower()
        response = MagicMock()
        response.__enter__.return_value.read.side_effect = [IncompleteRead(b"{"), success]
        with patch(f"arisechan.services.{provider.lower()}_client.urlopen", return_value=response):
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
            self.assertEqual(overlay.history[-1], {"role": "assistant", "content": "OK"})
