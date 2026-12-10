"""Prova de chave: uma resposta mínima do modelo, antes de guardar a chave e o modelo.

A lista de modelos de uma empresa não prova a chave. Na NVIDIA, ``GET /v1/models`` responde 200
até com uma chave inventada, e ``POST /v1/chat/completions`` responde ``403 Authorization failed``
quando a conta não tem a permissão «Public API Endpoints» — a chave está certa, a conta é que não
pode chamar o modelo. Por isso a prova aqui é uma chamada de conversa de um punhado de tokens:
ela é o mesmo caminho que a mensagem do usuário vai percorrer depois.

:func:`probe` devolve sempre um dicionário com ``ok`` e ``blocked``: ``blocked`` só é verdadeiro
quando o erro é definitivo (chave recusada, modelo descontinuado, ID que a empresa não atende) e
não adianta guardar o modelo; falta de rede, tempo esgotado, limite de requisições e erros de
pedido não bloqueiam.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

logger = logging.getLogger(__name__)

TIMEOUT_S = 20.0
_PING = [{"role": "user", "content": "ping"}]
_ANTHROPIC_VERSION = "2023-06-01"
# The key the user pastes is never logged.
_BODY_CHARS = 400

_NVIDIA_HELP = (
    "A chave foi aceita, mas a conta não tem a permissão «Public API Endpoints»: é ela que libera "
    "a conversa, e a lista de modelos funciona mesmo sem ela (por isso parece que a chave está ok). "
    "Peça a ativação no fórum de developers da NVIDIA, em NIM → Access/Accounts, e tente de novo. "
    "Enquanto isso, use outro provedor."
)


def _nvidia(base_url: str) -> bool:
    return "nvidia.com" in (base_url or "").lower()


def _anthropic(base_url: str) -> bool:
    try:
        from jhow.llm.providers import _is_anthropic_endpoint

        return bool(_is_anthropic_endpoint(base_url))
    except Exception:  # pragma: no cover - the runtime always brings jhow.llm
        return "anthropic.com" in (base_url or "").lower()


def _result(code: str, message: str, *, ok: bool = False, blocked: bool = False,
            status: Optional[int] = None, detail: str = "", latency_ms: Optional[int] = None) -> dict[str, Any]:
    return {"ok": ok, "blocked": blocked, "code": code, "message": message, "status": status,
            "detail": detail, "latency_ms": latency_ms}


def _snippet(response: Any) -> str:
    try:
        text = response.text
    except Exception:
        return ""
    return " ".join(str(text).split())[:_BODY_CHARS]


def _detail_field(body: str) -> str:
    """``detail`` of an RFC 7807 body (NVIDIA's own errors), when it is the informative part."""
    import json

    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        return ""
    detail = data.get("detail") if isinstance(data, dict) else None
    return " ".join(str(detail).split())[:200] if isinstance(detail, str) else ""


def _classify(status: int, body: str, base_url: str) -> dict[str, Any]:
    """What a failed test call means, in the words the app shows."""
    lowered = body.lower()
    detail = _detail_field(body)
    nvidia = _nvidia(base_url)
    if status in (401, 403):
        if nvidia and "authorization failed" in lowered:
            return _result("nvidia_entitlement", _NVIDIA_HELP, blocked=True, status=status, detail=detail or body)
        if nvidia:
            return _result("auth", "A NVIDIA recusou a chave. Confira se copiou a chave inteira (nvapi-…) "
                                   "e se ela ainda está ativa em build.nvidia.com.", blocked=True, status=status,
                           detail=detail or body)
        return _result("auth", "A empresa recusou a chave. Confira se copiou a chave inteira e se ela "
                               "ainda está ativa.", blocked=True, status=status, detail=detail or body)
    if status == 410:
        message = "Esse modelo foi descontinuado pela empresa e não pode mais ser chamado."
        if detail and "end of life" in detail.lower():
            message = "Esse modelo chegou ao fim da vida na empresa e não pode mais ser chamado."
        return _result("model_eol", f"{message} Escolha outro modelo.", blocked=True, status=status,
                       detail=detail or body)
    if status == 404:
        if nvidia:
            return _result("model_not_found", "A NVIDIA não atende esse ID de modelo. Copie o ID exatamente "
                                              "como aparece em build.nvidia.com e escolha um dos modelos listados.",
                           blocked=True, status=status, detail=detail or body)
        if "model" in lowered and any(word in lowered for word in ("not found", "inaccessible", "not deployed")):
            # Fireworks and others answer 404 for an ID they do not serve, on a route that exists.
            return _result("model_not_found", "A empresa não atende esse ID de modelo. Confira o ID na lista "
                                              "atual da empresa e escolha um dos modelos oferecidos.",
                           blocked=True, status=status, detail=detail or body)
        return _result("not_found", "O endereço não atende em /chat/completions. Confira o endereço do serviço "
                                    "(normalmente termina em /v1).", blocked=True, status=status, detail=detail or body)
    if status == 429:
        return _result("rate_limit", "A empresa está limitando as requisições ou a cota agora. "
                                     "Espere um pouco e tente de novo.", status=status, detail=detail or body)
    if status == 402:
        return _result("quota", "A conta está sem crédito ou com a cota gratuita esgotada.", status=status,
                       detail=detail or body)
    if status == 400:
        return _result("bad_request", "A empresa recusou o pedido de teste. Pode ser um modelo que não conversa "
                                      "(embedding, imagem) ou um parâmetro que ela não aceita.", status=status,
                       detail=detail or body)
    if status >= 500:
        return _result("provider_error", "O serviço da empresa falhou agora. Tente de novo em instantes.",
                       status=status, detail=detail or body)
    return _result("rejected", "A empresa recusou o teste da chave.", status=status, detail=detail or body)


def _post(base_url: str, model: str, api_key: str, timeout: float) -> tuple[Optional[int], str, int]:
    """One minimal chat call. Returns ``(status, body, latency_ms)``; ``status`` is None on a
    transport error, whose message is the body."""
    import httpx

    base = (base_url or "").rstrip("/")
    started = time.monotonic()
    try:
        with httpx.Client(timeout=timeout) as client:
            if _anthropic(base_url):
                url = f"{base}/messages" if ("/v1" in base) else f"{base}/v1/messages"
                response = client.post(
                    url,
                    headers={"x-api-key": api_key, "anthropic-version": _ANTHROPIC_VERSION},
                    json={"model": model, "messages": _PING, "max_tokens": 1},
                )
            else:
                url = f"{base}/chat/completions"
                headers = {"Authorization": f"Bearer {api_key}"}
                response = client.post(
                    url, headers=headers,
                    json={"model": model, "messages": _PING, "max_tokens": 16},
                )
                if response.status_code == 400 and any(
                    token in response.text.lower() for token in ("max_completion_tokens", "max_tokens")
                ):
                    # OpenAI reasoning models (o1/o3/o4-mini/gpt-5) require max_completion_tokens.
                    response = client.post(
                        url, headers=headers,
                        json={"model": model, "messages": _PING, "max_completion_tokens": 16},
                    )
        return response.status_code, _snippet(response), int((time.monotonic() - started) * 1000)
    except httpx.TimeoutException:
        return None, "__timeout__", int((time.monotonic() - started) * 1000)
    except Exception as exc:
        logger.info("companion: testar chave falhou (%s)", type(exc).__name__)
        return None, f"{type(exc).__name__}: {exc}", int((time.monotonic() - started) * 1000)


def probe(base_url: str, model: str, api_key: str, *, timeout: float = TIMEOUT_S) -> dict[str, Any]:
    """Call ``model`` once at ``base_url`` with ``api_key`` and say whether it answered."""
    base, model_id, key = (base_url or "").strip(), (model or "").strip(), (api_key or "").strip()
    if not base or not model_id or not key:
        return _result("missing", "Escolha o modelo e cole a chave antes de testar.")
    status, body, latency = _post(base, model_id, key, timeout)
    if status is None:
        if body == "__timeout__":
            return _result("timeout", f"O serviço não respondeu em {int(timeout)} segundos.", latency_ms=latency)
        return _result("network", f"Não foi possível falar com {base}: {body[:160]}", latency_ms=latency)
    if 200 <= status < 300:
        return _result("ok", "A chave respondeu. Pode adicionar o modelo.", ok=True, status=status,
                       detail=body, latency_ms=latency)
    return {**_classify(status, body, base), "latency_ms": latency}


def probe_request(values: Any) -> dict[str, Any]:
    """The same probe for the app: a vendor from the catalog (``vendor``) or an address
    (``base_url``), with the key the user just typed."""
    if not isinstance(values, dict):
        return _result("missing", "Pedido de teste inválido.")
    from .model_catalog import vendor

    entry = vendor(str(values.get("vendor") or "")) if str(values.get("vendor") or "") not in ("", "custom") else None
    base_url = str((entry or {}).get("base_url") or values.get("base_url") or "")
    return probe(base_url, str(values.get("model") or ""), str(values.get("api_key") or ""))
