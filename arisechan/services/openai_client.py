"""Streaming Responses API client for Arise's text chat."""

import json
from functools import lru_cache
from time import monotonic

import httpx

API_URL = "https://api.openai.com/v1/responses"
AUTO_MODELS = ("gpt-6.1-terra", "gpt-5.4-mini", "gpt-4.1-mini")
MODEL_OPTIONS = ("auto", "gpt-6.3-astra", "gpt-6.2-sol", *AUTO_MODELS)
MODEL = AUTO_MODELS[0]
MAX_SECONDS = 120


class OpenAIError(RuntimeError):
    pass


class _ModelUnavailable(OpenAIError):
    pass


@lru_cache(maxsize=1)
def _http():
    # Reuse TLS connections between turns. Credentials belong to each request.
    return httpx.Client(
        timeout=httpx.Timeout(45, connect=8),
        limits=httpx.Limits(max_keepalive_connections=2, keepalive_expiry=60),
    )


def _http_error(response):
    try:
        detail = json.loads(response.read()).get("error", {})
        code = detail.get("code")
    except (ValueError, AttributeError):
        code = None
    status = response.status_code
    if status == 404 and code == "model_not_found":
        return _ModelUnavailable(
            "Модель недоступна этому проекту. Выбери другую модель."
        )
    if code in ("insufficient_quota", "billing_hard_limit_reached"):
        return OpenAIError(
            "Проверь баланс и лимит расходов API. ChatGPT Plus оплачивается отдельно."
        )
    # Server diagnostics can include fragments of credentials or user input.
    messages = {
        400: "Проверь модель и длину сообщения.",
        401: "Проверь API-ключ в настройках Arise.",
        403: "Проверь права ключа и доступ проекта к модели.",
        429: "Лимит запросов. Повтори чуть позже.",
    }
    return OpenAIError(
        f"HTTP {status}. " + messages.get(status, "Повтори запрос позже.")
    )


def _read_stream(response, on_delta, deadline):
    parts = []
    completed = False
    for line in response.iter_lines():
        if monotonic() > deadline:
            raise OpenAIError("Время ожидания ответа истекло.")
        if completed or not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            continue
        event = json.loads(data)
        kind = event["type"]
        if kind in ("response.output_text.delta", "response.refusal.delta"):
            delta = event["delta"]
            if not isinstance(delta, str):
                raise ValueError("Invalid delta")
            if delta:
                parts.append(delta)
                if on_delta:
                    on_delta(delta)
        elif kind == "response.completed":
            # Drain the HTTP body so httpx returns this connection to its pool.
            completed = True
        elif kind == "response.incomplete":
            raise OpenAIError("Ответ неполный. Попробуй разбить задачу на части.")
        elif kind in ("error", "response.failed"):
            raise OpenAIError("Сервис прервал генерацию. Попробуй ещё раз.")
    if not completed:
        raise OpenAIError("Соединение прервалось до конца ответа.")
    answer = "".join(parts).strip()
    if not answer:
        raise OpenAIError("Модель вернула пустой ответ.")
    return answer


class OpenAIClient:
    def __init__(self, api_key, model="auto"):
        key = api_key.strip()
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError("Проверь формат API-ключа.")
        if model not in MODEL_OPTIONS:
            raise ValueError("Выбери модель OpenAI.")
        self.api_key = key
        self.model = model

    def reply(self, messages, on_delta=None, *, max_output_tokens=2048):
        models = AUTO_MODELS if self.model == "auto" else (self.model,)
        deadline = monotonic() + MAX_SECONDS
        for model in models:
            body = {
                "model": model,
                "input": messages,
                "stream": True,
                "store": False,
                "max_output_tokens": max_output_tokens,
            }
            if not model.startswith("gpt-4"):
                effort = "low" if model in ("gpt-6.3-astra", "gpt-6.2-sol") else "none"
                body["reasoning"] = {"effort": effort}
            try:
                with _http().stream(
                    "POST",
                    API_URL,
                    json=body,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Accept": "text/event-stream",
                    },
                ) as response:
                    if not response.is_success:
                        raise _http_error(response)
                    answer = _read_stream(response, on_delta, deadline)
                    self.model = model
                    return answer
            except _ModelUnavailable:
                # Only an explicit pre-generation rejection is safe to retry.
                if model == models[-1]:
                    raise
            except httpx.TimeoutException as error:
                raise OpenAIError("Время ожидания OpenAI истекло.") from error
            except httpx.HTTPError as error:
                raise OpenAIError(
                    "Соединение с OpenAI прервано. Проверь интернет."
                ) from error
            except (ValueError, KeyError, TypeError) as error:
                raise OpenAIError("Неверный формат ответа OpenAI.") from error
