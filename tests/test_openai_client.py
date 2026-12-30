import json
import unittest
from unittest.mock import patch

import httpx

from arisechan.services.openai_client import (
    API_URL,
    AUTO_MODELS,
    OpenAIClient,
    OpenAIError,
)


def stream(*chunks, done=True):
    events = [{"type": "response.output_text.delta", "delta": text} for text in chunks]
    if done:
        events.append({"type": "response.completed"})
    data = "".join(
        f"data: {json.dumps(event, ensure_ascii=False)}\n\n" for event in events
    )
    return httpx.Response(200, content=data.encode())


class OpenAIClientTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.responses = []

        def handle(request):
            self.requests.append(request)
            response = self.responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return response

        client = self.enterContext(httpx.Client(transport=httpx.MockTransport(handle)))
        self.enterContext(
            patch("arisechan.services.openai_client._http", return_value=client)
        )

    def test_streams_text_without_persisting_response(self):
        self.responses.append(stream("Прив", "ет!"))
        chunks = []
        messages = [{"role": "user", "content": "Привет"}]
        answer = OpenAIClient("test-key").reply(messages, on_delta=chunks.append)
        self.assertEqual(answer, "Привет!")
        self.assertEqual(chunks, ["Прив", "ет!"])
        (request,) = self.requests
        self.assertEqual(str(request.url), API_URL)
        self.assertEqual(request.headers["Authorization"], "Bearer test-key")
        body = json.loads(request.content)
        self.assertEqual(body["input"], messages)
        self.assertTrue(body["stream"])
        self.assertFalse(body["store"])
        self.assertEqual(body["reasoning"]["effort"], "none")

    def test_auto_selects_available_model_and_remembers_it(self):
        self.responses.extend(
            [
                httpx.Response(404, json={"error": {"code": "model_not_found"}}),
                stream("OK"),
                stream("OK"),
            ]
        )
        client = OpenAIClient("test")
        client.reply([])
        client.reply([])
        self.assertEqual(
            [json.loads(r.content)["model"] for r in self.requests],
            [AUTO_MODELS[0], AUTO_MODELS[1], AUTO_MODELS[1]],
        )

    def test_explicit_model_is_not_substituted(self):
        self.responses.append(
            httpx.Response(404, json={"error": {"code": "model_not_found"}})
        )
        with self.assertRaisesRegex(OpenAIError, "недоступна"):
            OpenAIClient("test", "gpt-6.3-astra").reply([])
        body = json.loads(self.requests[0].content)
        self.assertEqual(body["model"], "gpt-6.3-astra")
        self.assertEqual(body["reasoning"]["effort"], "low")

    def test_no_retry_or_secret_echo(self):
        for status, code in [
            (401, "invalid_api_key"),
            (429, "insufficient_quota"),
            (503, None),
        ]:
            self.responses.append(
                httpx.Response(
                    status, json={"error": {"code": code, "message": "sk-test"}}
                )
            )
            with self.assertRaises(OpenAIError) as caught:
                OpenAIClient("sk-test").reply([])
            self.assertNotIn("sk-test", str(caught.exception))
        self.assertEqual(len(self.requests), 3)

    def test_timeout_malformed_empty_and_unfinished_results(self):
        for response in [
            httpx.ReadTimeout("timeout"),
            httpx.Response(200, text="data: {"),
            stream(),
            stream("half", done=False),
            httpx.Response(200, text='data: {"type":"response.failed"}\n'),
        ]:
            self.responses.append(response)
            with self.assertRaises(OpenAIError):
                OpenAIClient("test").reply([])

    def test_rejects_invalid_keys(self):
        for key in [" ", "a\nb", "ключ"]:
            with self.assertRaises(ValueError):
                OpenAIClient(key)
