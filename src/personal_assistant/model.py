from __future__ import annotations
import json, urllib.request, urllib.error
from .config import MODEL_URL, MODEL_NAME, MODEL_TIMEOUT, MODEL_MAX_TOKENS


class ModelUnavailable(RuntimeError):
    pass


def _request(messages: list[dict], temperature: float, *, stream: bool):
    body=json.dumps({
        "model":MODEL_NAME,
        "messages":messages,
        "temperature":temperature,
        "max_tokens":MODEL_MAX_TOKENS,
        "stream":stream,
        "chat_template_kwargs":{"enable_thinking":False},
    }).encode("utf-8")
    return urllib.request.Request(
        MODEL_URL,data=body,
        headers={"Content-Type":"application/json","Accept":"text/event-stream" if stream else "application/json"},
        method="POST",
    )


def chat(messages: list[dict], temperature: float = 0.7) -> str:
    req=_request(messages,temperature,stream=False)
    try:
        with urllib.request.urlopen(req,timeout=MODEL_TIMEOUT) as response:
            payload=json.loads(response.read().decode("utf-8"))
        choice=payload["choices"][0]["message"]
        answer=choice.get("content") or ""
        if not answer.strip():
            raise ModelUnavailable("وصل رد النموذج دون نص نهائي؛ تحقق من إعدادات قالب المحادثة.")
        return answer
    except ModelUnavailable:
        raise
    except (OSError, TimeoutError, KeyError, IndexError, ValueError, urllib.error.URLError) as exc:
        raise ModelUnavailable(f"تعذر الاتصال بنموذج Qwen المحلي: {type(exc).__name__}") from exc


def stream_chat(messages: list[dict], temperature: float = 0.7):
    """Yield OpenAI-compatible streaming content deltas from llama-server."""
    req=_request(messages,temperature,stream=True)
    try:
        with urllib.request.urlopen(req,timeout=MODEL_TIMEOUT) as response:
            for raw_line in response:
                line=raw_line.decode("utf-8",errors="replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                payload_text=line[5:].strip()
                if payload_text=="[DONE]":
                    break
                try:
                    payload=json.loads(payload_text)
                except ValueError:
                    continue
                choices=payload.get("choices") or []
                if not choices:
                    continue
                choice=choices[0]
                delta=choice.get("delta") or {}
                content=delta.get("content")
                if isinstance(content,str) and content:
                    yield content
                elif isinstance(content,list):
                    for part in content:
                        if isinstance(part,dict) and isinstance(part.get("text"),str):
                            yield part["text"]
    except ModelUnavailable:
        raise
    except (OSError, TimeoutError, KeyError, IndexError, ValueError, urllib.error.URLError) as exc:
        raise ModelUnavailable(f"تعذر الاتصال المتدفق بنموذج Qwen المحلي: {type(exc).__name__}") from exc


def health() -> dict:
    base=MODEL_URL.rsplit("/v1/chat/completions",1)[0].rstrip("/")
    try:
        with urllib.request.urlopen(urllib.request.Request(base+"/health"),timeout=2) as response:
            return {"state":"available" if response.status==200 else "unavailable","status_code":response.status}
    except Exception as exc:
        return {"state":"unavailable","error":type(exc).__name__}
