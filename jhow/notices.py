"""Canonical status & error notice keys, allowed format placeholders, and Chinese templates."""

from __future__ import annotations

import json
import logging
import string
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .paths import get_jhow_home

logger = logging.getLogger(__name__)

_SPECS: dict[str, tuple[tuple[str, ...], str]] = {
    "gateway.stop.stopped": ((), "Beleza, parei por aqui. Quando quiser, é só continuar."),
    "gateway.stop.stopped_pending": ((), "Beleza, parei por aqui. Quando quiser, é só continuar."),
    "gateway.goal.set": (("budget", "goal"), "Beleza, vou tocar isso até terminar: {goal}\\nSe eu precisar de você no meio do caminho, aviso — e você pode tocar em «Parar» a qualquer momento."),
    "gateway.goal.paused": (("goal",), "⏸ Pausado: {goal}"),
    "gateway.goal.resumed": (("goal",), "▶ Retomando: {goal}"),
    "gateway.goal.no_goal_set": ((), "Não tem nada em andamento agora."),
    "gateway.busy.ack_detail_wrap": (("detail",), ""),
    "gateway.busy.steered_head": ((), "Entendido, vou seguir o que você disse conforme for fazendo"),
    "gateway.busy.steered_tail": ((), "."),
    "gateway.busy.steered_subagents_head": ((), "Entendido, vou seguir o que você disse junto com os assistentes"),
    "gateway.busy.steered_subagents_tail": ((), "."),
    "gateway.busy.redirected_head": ((), "Certo, ajustando conforme você falou"),
    "gateway.busy.redirected_tail": ((), "."),
    "gateway.busy.queued_head": ((), "Entendido, te respondo assim que terminar esta"),
    "gateway.busy.queued_tail": ((), "."),
    "gateway.busy.interrupting_head": ((), "Certo, deixo o que estou fazendo para te responder"),
    "gateway.busy.interrupting_tail": ((), "."),
    "gateway.busy.subagent_working_head": ((), "Os assistentes ainda estão trabalhando"),
    "gateway.busy.compressing_head": ((), "Estou organizando o que já conversamos"),
    "gateway.busy.demoted_tail": ((), ", anotei a sua mensagem e trato assim que terminar."),
    "gateway.busy.action_restarting": ((), "reiniciando"),
    "gateway.busy.action_shutting_down": ((), "encerrando"),
    "gateway.busy.drain_queued": (("action",), "Estou {action}, anotei a sua mensagem e trato quando voltar."),
    "gateway.busy.drain_rejected": (("action",), "Estou {action}, me manda de novo em instantes."),
    "gateway.busy.drain_rejected_new_work": (("action",), "Estou {action}, me passa isso daqui a pouco."),
    "gateway.busy.another_turn_running": ((), "Ainda estou respondendo a anterior; me manda de novo quando eu terminar."),
    "gateway.busy.draining_maintenance": ((), "Estou fazendo uma manutenção rápida; me manda daqui a pouco."),
    "gateway.shutdown.notice_shutdown": ((), "Vou encerrar por um instante; o que estou fazendo vai parar. Quando eu voltar, me avisa que eu continuo."),
    "gateway.shutdown.notice_restart": ((), "Vou reiniciar; o que estou fazendo vai parar. Depois me avisa que eu continuo."),
    "gateway.reset.header_default": ((), "Certo, começando uma conversa nova. O que eu lembro sobre você continua aqui."),
    "gateway.reset.header_new": ((), "Certo, começando uma conversa nova. O que eu lembro sobre você continua aqui."),
    "gateway.reset.tip": (("tip",), ""),
    "gateway.session.info_model": (("model",), ""),
    "gateway.session.info_provider": (("provider",), ""),
    "gateway.session.info_context": (("source", "tokens"), ""),
    "gateway.session.info_acting_model": (("model", "provider"), ""),
    "gateway.session.info_endpoint": (("url",), ""),
    "gateway.startup.restarted": ((), "Estou de volta."),
    "gateway.startup.online": ((), "Estou de volta."),
    "gateway.restart.restarting": ((), "Vou reiniciar, já volto."),
    "gateway.restart.in_progress": ((), "Reiniciando, já volto."),
    "gateway.errors.connection_interrupted": ((), "A conexão com o modelo caiu por um instante; é só tentar de novo (pode tocar em «Gerar de novo»)."),
    "gateway.errors.interrupted_before_start": ((), "Esta mensagem foi interrompida antes de eu começar; manda de novo."),
    "gateway.errors.rate_limited": ((), "O modelo está com muitas solicitações agora; tente daqui a pouco (pode tocar em «Gerar de novo»)."),
    "gateway.errors.auth_failed": ((), "Não consegui entrar no serviço do modelo. Vá em «Ajustes → Modelos» para entrar de novo ou trocar de modelo."),
    "gateway.errors.bad_request": ((), "O modelo recusou este pedido. Tente reformular ou troque de modelo em «Ajustes → Modelos»."),
    "gateway.errors.unreachable": ((), "Não estou conseguindo conectar ao serviço do modelo; pode ser a rede ou o serviço fora do ar. Tente daqui a pouco; se continuar, troque de modelo em «Ajustes → Modelos»."),
    "gateway.errors.connection_unknown": ((), "Não estou conseguindo conectar ao serviço do modelo. Tente daqui a pouco; se continuar, troque de modelo em «Ajustes → Modelos»."),
    "gateway.errors.context_overflow": ((), "Esta conversa ficou longa demais e não consigo ler tudo de uma vez. Abra uma conversa paralela para continuar."),
    "gateway.errors.usage_limit_resets": (("window",), "O limite de uso do modelo foi atingido; volta em {window}. Se estiver com pressa, troque de modelo em «Ajustes → Modelos»."),
    "gateway.errors.provider_kept_failing": ((), "O serviço do modelo continua falhando. Tente daqui a pouco ou troque de modelo em «Ajustes → Modelos»."),
    "gateway.errors.generic_failed": ((), "Não consegui terminar a resposta; deu um problema. Tente de novo (pode tocar em «Gerar de novo»)."),
    "gateway.errors.generic_failed_with_hint": (("hint",), "Não consegui terminar a resposta. {hint}\\nTente de novo (pode tocar em «Gerar de novo»)."),
    "gateway.errors.stopped_before_finishing": (("reason",), "Parei antes de terminar{reason}. Tente de novo; se a conversa estiver longa, uma conversa paralela nova flui melhor."),
    "gateway.errors.no_response": ((), "Desta vez não gerei resposta; pode ter sido um erro temporário. Tente enviar de novo."),
    "gateway.errors.unexpected_silence": ((), "O modelo não respondeu desta vez. Reformule ou tente de novo."),
    "gateway.errors.no_credentials": ((), "Não consigo conectar ao serviço do modelo, então esta mensagem não foi processada. Entre ou troque de modelo em «Ajustes → Modelos»."),
    "gateway.errors.hint_auth": (("relogin",), " O login do serviço do modelo expirou ou a chave está incorreta."),
    "gateway.errors.hint_quota": ((), " O saldo ou a cota do serviço do modelo acabou: recarregue no site do serviço ou troque de modelo em «Ajustes → Modelos»."),
    "gateway.errors.hint_overloaded": ((), " O serviço do modelo está sobrecarregado agora."),
}

NOTICE_PLACEHOLDERS: dict[str, frozenset[str]] = {k: frozenset(p) for k, (p, _) in _SPECS.items()}
DEFAULT_NOTICES_ZH: dict[str, str] = {k: txt for k, (_, txt) in _SPECS.items()}
NOTICE_KEYS: frozenset[str] = frozenset(NOTICE_PLACEHOLDERS)


def extract_placeholders(template: str) -> set[str]:
    """Extract top-level ``{field}`` placeholder names from a ``str.format`` template."""
    return {
        root
        for _, field_name, _, _ in string.Formatter().parse(template)
        if field_name and (root := field_name.split(".", 1)[0].split("[", 1)[0])
    }


def allowed_placeholders(key: str) -> frozenset[str]:
    return NOTICE_PLACEHOLDERS[key]


def validate_notice_template(key: str, template: str) -> None:
    if key not in NOTICE_PLACEHOLDERS:
        raise KeyError(f"Unknown notice key: {key!r}")
    disallowed = extract_placeholders(template) - NOTICE_PLACEHOLDERS[key]
    if disallowed:
        raise ValueError(f"Notice {key!r} uses unsupported placeholders {sorted(disallowed)}")


def validate_overlay(overlay: Mapping[str, str]) -> list[str]:
    issues: list[str] = []
    for key, template in overlay.items():
        try:
            validate_notice_template(key, template)
        except (KeyError, ValueError) as exc:
            issues.append(str(exc))
    return issues


def _load_home_overlay(home: Path | None = None, lang: str = "zh") -> dict[str, str]:
    path = Path(home if home is not None else get_jhow_home()) / "locales" / f"{lang}.yaml"
    if not path.is_file():
        return {}
    try:
        raw = path.read_text(encoding="utf-8-sig")
        if raw.lstrip().startswith("{"):
            parsed = json.loads(raw)
        else:
            from ruamel.yaml import YAML

            parsed = YAML(typ="safe").load(raw)
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items() if isinstance(v, str)}
    except Exception as exc:
        logger.debug("Could not read locale overlay %s: %s", path, exc)
    return {}


def render_notice(
    key: str,
    overlay: Mapping[str, str] | None = None,
    *,
    home: Path | None = None,
    lang: str = "zh",
    **format_kwargs: Any,
) -> str:
    """Render a canonical notice key with optional format arguments, never raising on missing kwargs."""
    template = (overlay[key] if overlay is not None and key in overlay else None)
    if template is None:
        template = _load_home_overlay(home=home, lang=lang).get(key)
    if template is None:
        template = DEFAULT_NOTICES_ZH.get(key, key)
    if not format_kwargs or not template:
        return template
    try:
        return template.format(**format_kwargs)
    except (KeyError, IndexError, ValueError) as exc:
        logger.warning("Notice format fallback for key=%r fields=%r: %s", key, sorted(format_kwargs), exc)
        return template


__all__ = [
    "DEFAULT_NOTICES_ZH", "NOTICE_KEYS", "NOTICE_PLACEHOLDERS", "allowed_placeholders",
    "extract_placeholders", "render_notice", "validate_notice_template", "validate_overlay",
]
