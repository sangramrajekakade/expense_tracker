import json
import urllib.error
import urllib.request

from django.conf import settings


class LLMError(Exception):
    pass


def _base_url():
    base = settings.LLM_BASE_URL.rstrip("/")
    if base.endswith("/v1"):
        return base
    return f"{base}/v1"


def chat_completion(messages, temperature=0.2, max_tokens=500):
    if not settings.LLM_ENABLED:
        raise LLMError("LLM is disabled in settings.")
    url = f"{_base_url()}/chat/completions"
    payload = {
        "model": settings.LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    api_key = getattr(settings, "LLM_API_KEY", None)
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=settings.LLM_TIMEOUT) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.URLError as exc:
        raise LLMError(str(exc)) from exc
    try:
        result = json.loads(body)
        return result["choices"][0]["message"]["content"]
    except Exception as exc:
        raise LLMError("Invalid response from LLM.") from exc


def parse_json_response(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1:
            return None
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
