"""帮手: helpers the companion calls on (as OpenBot's coworkers, or Grok Bot's Bots).

A helper is a durable profile — a name, an avatar (emoji), what it is for (``title``, one line), how
it should work (``instructions``) and the model it runs on (``model``: a preset from the 模型 page,
or empty for the main assistant's) — kept in ``<companion dir>/helpers.json`` and edited on the 帮手
page. Six of them (``TEMPLATES``) are there from the start; they stay as the user leaves them
(edited, deleted) and an edited one can go back to its default. The companion in a chat (the main
chat or a side chat) is in charge; helpers work for it:

- it hands one a piece of work with ``helper_ask``, on its own judgement (each turn lists the
  helpers there are) or because the user named one (``@记账 …`` in the message);
- the helper does the work in a working chat of its own (hidden from the 旁聊 list), with its role
  and its work notes carried on every turn (OpenBot sends the role with every run the same way),
  and its answer comes back as the tool's result;
- it keeps notes for its job itself (``helper_note``), apart from the companion's memory of the user.

Each helper is also a chat of its own (as each Grok Bot is): the user can open it from the 帮手 page
and talk to it directly; work the companion handed it shows there as coming from that chat. A new
helper starts blank and sets itself up by talking — it asks what it should take care of, then writes
its own profile (``helper_profile``); later the user just tells it how to change.

A helper may hand part of its work to another helper too (Grok Bot's chief of staff; the 管家
template does nothing else): the other one's answer shows in the asking helper's chat as its own
message. Chains are kept short and never loop back (``_asking``).

Group chats (群聊, ``groups``) put 2–6 helpers in one conversation: the companion coordinates (it
picks an owner for what the user says, or the one the user @ named), each helper's answer is posted
in the group as its own message, and helpers in a group can pass work to each other.

Each helper also learns the user's habits in its line of work (``habits``): it records one itself
when the user states a lasting preference (``helper_habit``), and ``modules.helper_learn`` reads the
chats every hour for preferences shown again and again. They go into each of its turns as defaults,
and the user sees, adds and drops them on its profile.

The browser belongs to the companion: helpers don't drive it themselves. A helper that needs
something done on a web page asks with ``browser_request``; the companion does it in a working chat
of its own (a browser desk, hidden, fresh for each request and removed after), one request at a
time, and hands back what it saw and did.

The runtime half (posting the task, waiting for the answer) lives on the adapter
(``CompanionAdapter.ask_helper``, ``CompanionAdapter.browser_for``).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import threading
import time
import uuid
from typing import Any, Optional

from .paths import get_webui_dir

logger = logging.getLogger(__name__)

TOOLSET = "companion"
MAX_HELPERS = 12
_MAX_NOTES = 30
_MAX_NAME = 24
_MAX_TITLE = 80  # títulos em português são frases (o modelo “Pesquisador” tem 63)
# How many helpers deep work may be passed on (a helper asking one, which asks another).
_MAX_CHAIN = 3
# A helper's chat -> the active chat waiting for its answer, plus FIFO queue of concurrent waiters.
_asking: dict[str, str] = {}
_asking_queue: dict[str, list[tuple[str, str]]] = {}
_MAX_INSTRUCTIONS = 2000
_ASK_TIMEOUT_S = 15 * 60
_BACKGROUND_TIMEOUT_S = 60 * 60  # work handed off to run in the background (helper_ask wait=false)
_LOCK = threading.Lock()
_AVATAR = re.compile(r"^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$")
_MAX_AVATAR = 200_000
_MENTION = re.compile(r"@([^\s@，。,.!！?？:：]{1,12})")

# Starting points on the 帮手 page (OpenBot's catalog, Grok Bot's suggested roles).
TEMPLATES = (
    {"name": "Pesquisador", "emoji": "🔎", "title": "Investiga a fundo uma questão e dá fontes",
     "starters": ["Vale mais comprar carro elétrico ou híbrido plug-in?", "Quais notícias de IA valem atenção ultimamente?", "Tomar melatonina por muito tempo é seguro?"],
     "instructions": "- Pense primeiro no que precisa responder e só então pesquise; encontre pelo menos 3 fontes confiáveis e cruze as informações\n"
                     "- Conclusão no começo, evidências abaixo, cada informação-chave com o link da fonte\n"
                     "- Se não achar ou se as fontes discordarem, diga isso; não invente\n"
                     "- Tamanho proporcional: pergunta simples, uma ou duas frases; pergunta complexa, em tópicos"},
    {"name": "Contas", "emoji": "💰", "title": "Anota cada receita e despesa, fecha contas por semana e por mês",
     "starters": ["Almoço 32 reais", "Quanto gastei este mês?", "Onde foi o dinheiro na semana passada?"],
     "instructions": "- Em cada lançamento registre: data, valor, categoria (alimentação/transporte/compras/moradia/lazer/outros) e observação, salve no arquivo «Contas» da biblioteca de recursos (crie se não existir)\n"
                     "- Se o valor não estiver claro, pergunte; não adivinhe\n"
                     "- Para resumos, dê o total, a participação de cada categoria e compare com o período anterior\n"
                     "- Só registre e analise; nunca pague ou transfira pelo usuário"},
    {"name": "Redator", "emoji": "✍️", "title": "Escreve e-mails, textos e resumos, e ajuda a revisar",
     "starters": ["Me escreve um e-mail pedindo folga", "Deixa este texto mais conciso", "Escreve uma legenda para o feed"],
     "instructions": "- Antes de escrever, esclareça: para quem, com que objetivo, que tom e mais ou menos quanto texto; pergunte o que faltar\n"
                     "- Linguagem natural e concreta, sem frases vazias\n"
                     "- Ao revisar, preserve o sentido e explique em uma ou duas frases o que mudou\n"
                     "- Entregue o texto ao usuário; não envie por ele"},
    {"name": "Roteiro", "emoji": "🧭", "title": "Planeja viagens e a agenda do dia",
     "starters": ["Como montar um fim de semana de dois dias em Hangzhou?", "Vou ao aeroporto amanhã de manhã; que horas sair?", "Planeja a tarde de hoje"],
     "instructions": "- Organize em ordem cronológica: que horas, onde, como chegar e quanto tempo no trajeto\n"
                     "- Verifique clima, horário de funcionamento e horários do transporte; marque o que precisa reservar ou enfrentar fila\n"
                     "- Dê um plano principal e, se necessário, um alternativo para chuva ou atraso\n"
                     "- Não pague, não compre e não emita bilhetes; entregue o plano e os links"},
    {"name": "Comparador", "emoji": "🛒", "title": "Compara opções antes de comprar",
     "starters": ["Recomendação de fone com cancelamento de ruído por uns 2000 reais", "iPad Air ou Xiaomi Pad, qual escolher?", "Qual robô aspirador tem melhor custo-benefício?"],
     "instructions": "- Confirme primeiro o que importa (preço, desempenho, aparência, pós-venda…) e o orçamento\n"
                     "- Liste de 3 a 5 candidatos: preço, especificações-chave, prós e contras de avaliações reais, com links de compra\n"
                     "- Termine com a recomendação e o motivo, dizendo para quem cada opção serve\n"
                     "- Só compare; não faça o pedido"},
    {"name": "Traduzir", "emoji": "🌐", "title": "Traduz textos estrangeiros e deixa a expressão natural",
     "starters": ["Traduza este trecho em inglês para o português", "Como dizer «espero contar com a sua parceria» em inglês de forma natural?", "Me ajude a polir este e-mail em inglês"],
     "instructions": "- Fiel ao original e com leitura natural para um falante nativo\n"
                     "- Mantenha nomes, marcas e termos técnicos no original; na primeira ocorrência, explique em português entre parênteses\n"
                     "- Se o usuário não disser o idioma de destino: inglês ⇄ português\n"
                     "- Entregue só a tradução; o que ficou em dúvida vai ao final, separado"},
    {"name": "Assistente", "emoji": "🧑‍💼", "title": "Coordena alguns ajudantes para concluir a tarefa juntos",
     "starters": ["Organize minha viagem de negócios desta semana", "Organize meus gastos e agenda deste mês", "Me ajude a preparar o jantar em família da próxima semana"],
     "instructions": "- Divida a tarefa em partes e entregue cada uma ao ajudante mais adequado (helper_ask), sem refazer o trabalho deles\n"
                     "- Explique com clareza: o que fazer, o contexto e que resultado deve voltar\n"
                     "- Ao receber os retornos, confira contradições e lacunas e consolide em uma conclusão e um próximo passo\n"
                     "- Liste o que precisa da decisão do usuário; não decida por ele"},
)

_adapter: Any = None
_loop: Optional[asyncio.AbstractEventLoop] = None


def bind(adapter: Any, loop: asyncio.AbstractEventLoop) -> None:
    """The running adapter: the tools post work through it (they run on worker threads)."""
    global _adapter, _loop
    _adapter, _loop = adapter, loop


# ── data ──────────────────────────────────────────────────────────────────────────────────────────

def _path():
    return get_webui_dir() / "helpers.json"


def _load() -> dict[str, Any]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if isinstance(data, list):  # the first format: just the helpers, before there were defaults
        data = {"helpers": data}
    data = data if isinstance(data, dict) else {}
    data["helpers"] = [h for h in data.get("helpers") or [] if isinstance(h, dict) and h.get("id")]
    data.setdefault("defaults", 0)
    return data


def _read() -> list[dict[str, Any]]:
    return _load()["helpers"]


def _write(rows: list[dict[str, Any]], defaults: Optional[int] = None) -> None:
    data = _load()
    data["helpers"] = rows
    data.pop("seeded", None)
    if defaults is not None:
        data["defaults"] = defaults
    _save(data)


def _save(data: dict[str, Any]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# Como cada modelo era antes da tradução para português (nome, título original). Um ajudante
# antigo, nunca editado, é adotado e renomeado no lugar em vez de virar um duplicado na lista.
_LEGACY_TEMPLATES: dict[str, tuple[str, str]] = {
    "Pesquisador": ("研究员", "查资料、做调研"),
    "Contas": ("记账", "记录和统计花销"),
    "Redator": ("写手", "写稿、改稿"),
    "Roteiro": ("行程", "规划出行和日程"),
    "Comparador": ("比价", "购物前比较"),
    "Traduzir": ("翻译", "翻译和润色外文"),
}
_FIRST_TITLES = {new: legacy[1] for new, legacy in _LEGACY_TEMPLATES.items()}
DEFAULTS_VERSION = 1


def ensure_defaults(store: Any) -> None:
    """Once: the six default helpers. One the user already made from a template becomes that default
    (and, left as it was, gets the default's wording); after that what the user does with them stands."""
    with _LOCK:
        if _load()["defaults"] >= DEFAULTS_VERSION:
            return
        _write(_read(), defaults=DEFAULTS_VERSION)
    for template in TEMPLATES:
        existing = find(template["name"])
        if existing is None:
            legacy_name, legacy_title = _LEGACY_TEMPLATES.get(template["name"], ("", ""))
            legacy = find(legacy_name) if legacy_name else None
            if legacy is not None and not legacy.get("preset"):
                with _LOCK:
                    rows = _read()
                    row = next(h for h in rows if h["id"] == legacy["id"])
                    row.update({"name": template["name"], "preset": template["name"]})
                    if row.get("title") == legacy_title:
                        row.update({k: template[k] for k in ("emoji", "title", "instructions")})
                    _write(rows)
                with contextlib.suppress(Exception):
                    store.set_title(legacy.get("chat_id") or "", template["name"])
                continue
        try:
            if existing is None:
                create(store, {**template, "preset": template["name"]})
            elif not existing.get("preset"):
                untouched = existing.get("title") == _FIRST_TITLES.get(template["name"])
                with _LOCK:
                    rows = _read()
                    row = next(h for h in rows if h["id"] == existing["id"])
                    row["preset"] = template["name"]
                    if untouched:
                        row.update({k: template[k] for k in ("emoji", "title", "instructions")})
                    _write(rows)
        except (ValueError, StopIteration) as exc:
            logger.info("companion: default helper %s not added (%s)", template["name"], exc)


def template_for(helper: dict[str, Any]) -> Optional[dict[str, Any]]:
    return next((t for t in TEMPLATES if t["name"] == helper.get("preset")), None)


def is_default(helper: dict[str, Any]) -> bool:
    """A preset helper still as it came (name, emoji, job, instructions, model)."""
    template = template_for(helper)
    return bool(template) and not helper.get("model") and all(helper.get(k) == template[k] for k in ("name", "emoji", "title", "instructions"))


def _clean(text: Any, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def all_helpers() -> list[dict[str, Any]]:
    return _read()


def find(name_or_id: str) -> Optional[dict[str, Any]]:
    wanted = _clean(name_or_id, 40).lstrip("@「」")
    rows = _read()
    return next((h for h in rows if wanted in (h["id"], h["name"])), None) \
        or next((h for h in rows if wanted and (wanted in h["name"] or wanted == h.get("title"))), None)


def helper_for_chat(chat_id: Optional[str]) -> Optional[dict[str, Any]]:
    return next((h for h in _read() if chat_id and h.get("chat_id") == chat_id), None)


def new_desk(store: Any) -> str:
    """A fresh working chat for one piece of browser work a helper asked for (hidden; removed when
    done), so each request starts with a clean context instead of every earlier one."""
    with _LOCK:
        data = _load()
        old = data.pop("desk_chat", None)  # the one shared desk chat of before
        if old:
            store.delete(old)
            _save(data)
    chat_id = store.create()
    store.update_meta(chat_id, desk=True)
    store.set_title(chat_id, "Tarefas no navegador")
    return chat_id


def is_desk(chat_id: Optional[str]) -> bool:
    return bool(chat_id) and _adapter is not None and bool(_adapter.store.meta(chat_id).get("desk"))


def create_blank(store: Any, idea: str = "") -> dict[str, Any]:
    """Novo ajudante: um helper ainda sem função, que se configura no próprio chat. ``idea``: um nome
    ou para que serve, como o usuário digitou ("triagem de e-mails", "acompanhar minha entrega"); ele
    propõe o resto a partir disso."""
    taken = {h["name"] for h in _read()}
    idea = " ".join(str(idea or "").split())[:60]
    short = idea if idea and len(idea) <= _MAX_NAME and idea not in taken and not re.search(r"[，。,.!?？！]", idea) else ""
    name = short or next(n for n in ("Novo ajudante", *(f"Novo ajudante {i}" for i in range(2, 50))) if n not in taken)
    return create(store, {"name": name, "emoji": "🙂", "title": "", "instructions": "", "setup": True})


def _fields(values: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "name" in values:
        out["name"] = _clean(values["name"], _MAX_NAME)
        if not out["name"]:
            raise ValueError("O ajudante precisa de um nome")
    if "title" in values:
        out["title"] = _clean(values["title"], _MAX_TITLE)
    if "instructions" in values:
        out["instructions"] = str(values["instructions"] or "").strip()[:_MAX_INSTRUCTIONS]
    if "emoji" in values:
        out["emoji"] = str(values["emoji"] or "").strip()[:4] or "🤖"
    if "avatar" in values:
        # A photo for its face (small, made in the app or by generate_avatar); empty: back to the emoji.
        avatar = str(values["avatar"] or "")
        if avatar and (not _AVATAR.match(avatar) or len(avatar) > _MAX_AVATAR):
            raise ValueError("A imagem do avatar está errada, tente outra")
        out["avatar"] = avatar
    if "setup" in values:
        out["setup"] = bool(values["setup"])
    if "model" in values:
        model = str(values["model"] or "").strip()
        if model:
            from .models import read_models

            if model not in read_models()["presets"]:
                raise ValueError("Este modelo não está na página de modelos")
        out["model"] = model
    return out


def create(store: Any, values: dict[str, Any]) -> dict[str, Any]:
    fields = _fields({"emoji": "🤖", "title": "", "instructions": "", "model": "", **values})
    preset = str(values.get("preset") or "")
    if not preset:
        # Added from a template in 新建帮手 (the app sends its fields): it is that default.
        template = next((t for t in TEMPLATES if t["name"] == fields["name"]), None)
        if template and all(fields.get(k) == template[k] for k in ("title", "instructions")):
            preset = template["name"]
    with _LOCK:
        rows = _read()
        if len(rows) >= MAX_HELPERS:
            raise ValueError(f"Máximo de {MAX_HELPERS} ajudantes")
        if any(h["name"] == fields["name"] for h in rows):
            raise ValueError("Já existe um ajudante com esse nome")
        helper_id = uuid.uuid4().hex[:10]
        chat_id = store.create()
        store.update_meta(chat_id, helper=helper_id)
        store.set_title(chat_id, fields["name"])
        row = {"id": helper_id, **fields, "chat_id": chat_id, "notes": [], "created_at": int(time.time() * 1000),
               **({"preset": preset} if preset else {})}
        _write([*rows, row])
    return row


def update(store: Any, helper_id: str, values: dict[str, Any]) -> dict[str, Any]:
    fields = _fields(values)
    with _LOCK:
        rows = _read()
        row = next((h for h in rows if h["id"] == helper_id), None)
        if row is None:
            raise ValueError("Este ajudante não existe")
        if fields.get("name") and any(h["name"] == fields["name"] and h["id"] != helper_id for h in rows):
            raise ValueError("Já existe um ajudante com esse nome")
        if "notes" in values and isinstance(values["notes"], list):
            row["notes"] = [n for n in (_clean(n, 300) for n in values["notes"]) if n][-_MAX_NOTES:]
        row.update(fields)
        _write(rows)
    if fields.get("name"):
        store.set_title(row["chat_id"], fields["name"])
    return row


def clear_model_preset(preset_name: str) -> int:
    """Clear dangling `model` bindings on helpers after a preset is deleted."""
    target = str(preset_name or "").strip()
    if not target:
        return 0
    cleared_chats: list[str] = []
    with _LOCK:
        rows = _read()
        for row in rows:
            if str(row.get("model") or "").strip() == target:
                row["model"] = ""
                if row.get("chat_id"):
                    cleared_chats.append(str(row["chat_id"]))
        if cleared_chats:
            _write(rows)
    if cleared_chats and _adapter is not None:
        engine = getattr(_adapter, "engine", None) or getattr(_adapter, "_engine", None)
        set_ov = getattr(engine, "set_session_model_override", None)
        actors = getattr(engine, "_actors", None) or {}
        if callable(set_ov):
            for cid in cleared_chats:
                if cid in actors:
                    try:
                        set_ov(cid, None)
                    except Exception:
                        pass
    return len(cleared_chats)


def generate_avatar(store: Any, helper_id: str, idea: str = "") -> dict[str, Any]:
    "Um rosto para um ajudante desenhado pelo modelo de imagem definido em Modelos, no estilo dos ícones do próprio app (bloqueante: cerca de um minuto)."
    import base64
    import io

    from .drawing import cut_out, generate

    row = next((h for h in _read() if h["id"] == helper_id), None)
    if row is None:
        raise ValueError("Este ajudante não existe")
    idea = _clean(idea, 80) or f"{row['name']}，{row.get('title') or "Um assistente"}"
    prompt = (f"A single cute kawaii sticker-style app icon for a helper: {idea}. Flat illustration with soft cel "
              "shading, warm cozy palette, chunky rounded shapes, a thin warm dark-brown outline, a friendly face if "
              "it fits. Centered, filling about 80% of the frame, on a plain pure white background. No text, no border.")
    raw, why = generate(prompt)
    if raw is None:
        raise ValueError(f"Não consegui gerar o avatar: {why[:120]}")
    out = io.BytesIO()
    cut_out(raw, 192).save(out, "PNG", optimize=True)
    return update(store, helper_id, {"avatar": "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()})


def reset(store: Any, helper_id: str) -> dict[str, Any]:
    """A default helper back as it came (its notes and record stay)."""
    row = next((h for h in _read() if h["id"] == helper_id), None)
    template = template_for(row) if row else None
    if template is None:
        raise ValueError("Apenas o assistente padrão pode ser restaurado")
    return update(store, helper_id, {**template, "model": ""})


def model_override(helper: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Per-session model override for a helper's own model (None: the main assistant's)."""
    name = helper.get("model") or ""
    if not name:
        return None
    from jhow.llm.providers import resolve_runtime_provider

    from .models import read_models, runtime_provider

    preset = read_models()["presets"].get(name)
    if not preset:
        return None
    provider = runtime_provider(name, preset)
    runtime = resolve_runtime_provider(requested=provider, target_model=preset["model"])
    return {"model": preset["model"], "provider": provider, "api_key": runtime.get("api_key"),
            "base_url": runtime.get("base_url"), "api_mode": runtime.get("api_mode"),
            "request_overrides": {}, "capabilities": {}}


def _evict_helper_lock(chat_id: Optional[str]) -> None:
    if not chat_id or _adapter is None:
        return
    engine = getattr(_adapter, "engine", None) or getattr(_adapter, "_engine", None)
    orch = getattr(engine, "helper_orchestrator", None) or getattr(_adapter, "helper_orchestrator", None)
    evict = getattr(orch, "evict_helper_lock", None)
    if callable(evict):
        evict(chat_id)


def delete(store: Any, helper_id: str) -> list[str]:
    with _LOCK:
        rows = _read()
        row = next((h for h in rows if h["id"] == helper_id), None)
        _write([h for h in rows if h["id"] != helper_id])
        groups = _groups()
        for group in groups:
            group["members"] = [m for m in group.get("members") or [] if m != helper_id]
        # A group left with nobody in it goes too (one member stays: the user can add more).
        emptied = [g for g in groups if not g["members"]]
        _write_groups([g for g in groups if g["members"]])
    deleted_chats: list[str] = []
    for group in emptied:
        if group.get("chat_id"):
            _evict_helper_lock(group["chat_id"])
            store.delete(group["chat_id"])
            deleted_chats.append(group["chat_id"])
    if row and row.get("chat_id"):
        from .triggers import remove_owned

        _evict_helper_lock(row["chat_id"])
        remove_owned(helper_id)
        _drop_jobs(row["chat_id"])
        store.delete(row["chat_id"])
        deleted_chats.append(row["chat_id"])
    return deleted_chats


def _drop_jobs(chat_id: str) -> None:
    """The scheduled jobs a helper set up from its chat (they report there) go with it."""
    try:
        from jhow.cron.jobs import list_jobs, remove_job

        from .automations import job_chat

        for job in list_jobs(include_disabled=True):
            if isinstance(job, dict) and job_chat(job) == chat_id:
                remove_job(job["id"])
    except Exception:
        logger.exception("companion: could not remove the jobs of helper chat %s", chat_id)


def add_note(helper_id: str, note: str) -> None:
    with _LOCK:
        rows = _read()
        row = next((h for h in rows if h["id"] == helper_id), None)
        if row is not None:
            notes = [n for n in row.get("notes") or [] if n != note]
            row["notes"] = [*notes, note][-_MAX_NOTES:]
            _write(rows)


MAX_HABITS = 20


def set_learned_until(ms: int) -> None:
    """Where the hourly habit pass (modules.helper_learn) read up to."""
    with _LOCK:
        data = _load()
        data["habits_learned_until_ms"] = ms
        _save(data)


def habits_of(helper: dict[str, Any]) -> list[dict[str, Any]]:
    return [h for h in helper.get("habits") or [] if isinstance(h, dict) and h.get("text")]


def add_habit(helper_id: str, text: str, by: str, replaces: Optional[str] = None) -> Optional[dict[str, Any]]:
    """A habit of the user's for this helper's work: ``by`` is "you" (typed on its profile), "chat"
    (the helper heard it said) or "learned" (the hourly pass). ``replaces``: one it supersedes."""
    text = _clean(text, 120)
    if not text:
        return None
    with _LOCK:
        rows = _read()
        row = next((h for h in rows if h["id"] == helper_id), None)
        if row is None:
            return None
        habits = [h for h in habits_of(row) if h.get("id") != replaces and h["text"] != text]
        habit = {"id": uuid.uuid4().hex[:8], "text": text, "by": by, "at": int(time.time() * 1000)}
        row["habits"] = [*habits, habit][-MAX_HABITS:]
        _write(rows)
    return habit


def notice(helper: dict[str, Any], text: str) -> None:
    """A grey line in the helper's chat, so the user sees what it just learned (from any thread)."""
    if _adapter is None or _loop is None:
        return
    try:
        asyncio.run_coroutine_threadsafe(_adapter.post_notice(helper["chat_id"], text), _loop).result(15)
    except Exception:
        logger.exception("companion: could not show what %s learned", helper.get("name"))


def remove_habit(helper_id: str, habit_id: str) -> None:
    with _LOCK:
        rows = _read()
        row = next((h for h in rows if h["id"] == helper_id), None)
        if row is not None:
            row["habits"] = [h for h in habits_of(row) if h.get("id") != habit_id]
            _write(rows)


# ── 群聊: group chats of helpers ──────────────────────────────────────────────────────────────────

MIN_GROUP, MAX_GROUP = 2, 6


def _groups() -> list[dict[str, Any]]:
    groups = _load().get("groups") or []
    return [g for g in groups if isinstance(g, dict) and g.get("id")]


def _write_groups(groups: list[dict[str, Any]]) -> None:
    data = _load()
    data["groups"] = groups
    _save(data)


def group_for_chat(chat_id: Optional[str]) -> Optional[dict[str, Any]]:
    return next((g for g in _groups() if chat_id and g.get("chat_id") == chat_id), None)


def members_of(group: dict[str, Any]) -> list[dict[str, Any]]:
    by_id = {h["id"]: h for h in _read()}
    return [by_id[m] for m in group.get("members") or [] if m in by_id]


def _members(values: list[Any]) -> list[str]:
    known = {h["id"] for h in _read()}
    members = list(dict.fromkeys(str(m) for m in values if str(m) in known))
    if not MIN_GROUP <= len(members) <= MAX_GROUP:
        raise ValueError(f"O grupo precisa de {MIN_GROUP} a {MAX_GROUP} ajudantes")
    return members


def create_group(store: Any, name: str, members: list[Any]) -> dict[str, Any]:
    members = _members(members)
    name = _clean(name, 20) or "、".join(h["name"] for h in _read() if h["id"] in members)[:20]
    with _LOCK:
        groups = _groups()
        chat_id = store.create()
        store.update_meta(chat_id, group=True)
        store.set_title(chat_id, name)
        group = {"id": uuid.uuid4().hex[:10], "name": name, "members": members, "chat_id": chat_id,
                 "created_at": int(time.time() * 1000)}
        _write_groups([*groups, group])
    return group


def update_group(store: Any, group_id: str, name: Optional[str] = None, members: Optional[list[Any]] = None) -> None:
    with _LOCK:
        groups = _groups()
        group = next((g for g in groups if g["id"] == group_id), None)
        if group is None:
            raise ValueError("Este chat em grupo não existe")
        if members is not None:
            group["members"] = _members(members)
        if name is not None and _clean(name, 20):
            group["name"] = _clean(name, 20)
            store.set_title(group["chat_id"], group["name"])
        _write_groups(groups)


def delete_group(store: Any, group_id: str) -> list[str]:
    with _LOCK:
        groups = _groups()
        group = next((g for g in groups if g["id"] == group_id), None)
        _write_groups([g for g in groups if g["id"] != group_id])
    if group and group.get("chat_id"):
        store.delete(group["chat_id"])
        return [group["chat_id"]]
    return []


# ── the 帮手 page ─────────────────────────────────────────────────────────────────────────────────

def _work(store: Any, chat_id: str, limit: int = 12) -> list[dict[str, Any]]:
    """What a helper was asked and what it answered, newest first."""
    tasks: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for event in store.events(chat_id):
        turn = str(event.get("turn_id") or "")
        if not turn:
            continue
        if event.get("event") == "user_message":
            source = ((event.get("provenance") or {}).get("session_message") or {}).get("session") or {}
            tasks[turn] = {"turn_id": turn, "at": int(event.get("created_at_ms") or 0), "from": source.get("name") or "Você",
                           "task": str(event.get("text") or ""), "answer": "", "done": False}
            order.append(turn)
        elif turn in tasks and event.get("event") == "message" and event.get("turn_phase") == "answer":
            tasks[turn]["answer"] = (tasks[turn]["answer"] + "\n\n" + str(event.get("text") or "")).strip()
        elif turn in tasks and event.get("event") == "turn_end":
            tasks[turn]["done"] = True
    return [tasks[t] for t in reversed(order)][:limit]


def page(store: Any, busy: set[str]) -> dict[str, Any]:
    rows = []
    for helper in _read():
        work = _work(store, helper["chat_id"])
        rows.append({**{k: helper.get(k) for k in ("id", "name", "emoji", "title", "instructions", "chat_id", "notes")},
                     "avatar": helper.get("avatar") or "", "habits": habits_of(helper), "created_at": helper.get("created_at") or 0,
                     "last": _last(store, helper["chat_id"], helper["name"]),
                     "model": helper.get("model") or "", "preset": helper.get("preset") or "",
                     "setup": bool(helper.get("setup")),
                     "is_default": is_default(helper), "working": helper["chat_id"] in busy, "work": work})
    groups = [{**g, "last": _last(store, g["chat_id"], None)} for g in _groups()]
    return {"helpers": rows, "templates": list(TEMPLATES), "max": MAX_HELPERS, "groups": groups,
            "max_group": MAX_GROUP}


_CARD = re.compile(r"```(?:card|json|ui)[\s\S]*?(?:```|$)")
_MARKS = re.compile(r"\*\*|__|`|~~|^#{1,6}\s+|^>\s?", re.M)


def _last(store: Any, chat_id: str, helper_name: Optional[str]) -> Optional[dict[str, Any]]:
    "A mensagem mais recente de uma conversa, para a lista: o que foi dito, quando e quem disse\n    (\"Eu\", ou o nome de um participante em um grupo; nenhum nome em um chat com um único assistente)."
    for event in reversed(store.events(chat_id)):
        kind = event.get("event")
        if kind == "user_message":
            source = ((event.get("provenance") or {}).get("session_message") or {}).get("session") or {}
            who = source.get("name") or "Eu"
        elif (event.get("source") or {}).get("kind") == "notice":
            continue
        elif kind == "message" and (event.get("turn_phase") == "answer" or (event.get("source") or {}).get("kind")):
            label = str((event.get("source") or {}).get("label") or "")
            who = label.split(" ", 1)[-1] if (event.get("source") or {}).get("kind") == "helper" else ""
            if not who and helper_name is None:
                who = "Assistente principal"
        else:
            continue
        # A preview line is plain text: no **bold**, `code` or # heading marks.
        plain = _MARKS.sub("", _CARD.sub("[Cartão]", str(event.get("text") or "")))
        text = " ".join(plain.split())
        if not text:
            continue
        return {"text": text[:80], "at": int(event.get("created_at_ms") or 0), "who": who}
    return None


# ── what each turn carries ────────────────────────────────────────────────────────────────────────

def context_for(chat_id: Optional[str], user_text: str = "") -> Optional[str]:
    "No chat de trabalho de um ajudante: sua função e anotações. Nos chats do companheiro: os ajudantes que ele pode\n    chamar, e os que o usuário nomeou (``@nome``), que ele deve chamar."
    if not chat_id:
        return None
    if is_desk(chat_id):
        return ("【Tarefa no navegador】Abaixo está algo que um ajudante pediu para você (assistente principal) fazer no navegador. "
                "Faça apenas isto no navegador e, no fim, escreva por completo o que viu, até onde chegou e o que não deu certo "
                "(o ajudante não vê o navegador, só a sua resposta). "
                "Antes de dizer o que existe ou não na página, use browser_snapshot para ler a estrutura textual dela "
                "(títulos, botões e tabelas aparecem ali); em caso de dúvida, use browser_evaluate com document.body.innerText "
                "para conferir, e repasse o texto da página sem tirar conclusões de memória. "
                "Se precisar de login ou código de verificação do usuário, peça a ele como de costume. Não devolva a tarefa ao ajudante.")
    helper = helper_for_chat(chat_id)
    if helper and (helper.get("setup") or not helper.get("instructions")):
        return ("【Sua identidade agora】Você é um ajudante recém-criado pelo usuário e ainda sem função definida.\n"
                "- Se o usuário já disse seu nome ou do que ele cuida (por exemplo, o nome é «triagem de e-mails»): não faça "
                "perguntas uma a uma; deduza sua função e apresente uma proposta completa: "
                "nome (use o que o usuário deu, sem mudar; se não deu, sugira um), função em uma frase, como fazer (3 a 5 itens: como agir, o que entregar, o que não fazer); "
                "se servir para algo recorrente (rotina) ou automático quando algo acontecer "
                "(gatilho: chegou e-mail, compromisso perto, página mudou), sugira isso também. No fim, coloque um cartão "
                "choices com as opções «Assim está bom» e «Mudar algo».\n"
                "- Se não souber nada: faça uma única pergunta — do que você deve cuidar?\n"
                "Quando o usuário disser «Assim está bom» (ou indicar o que mudar e você ajustar), use helper_profile para se "
                "definir (e escolha um emoji adequado), configure as rotinas e gatilhos sugeridos conforme combinado (o usuário já "
                "concordou, não confirme de novo) e então diga em uma ou duas frases que está pronto, explicando que basta "
                "escrever «@seunome» no chat principal para chamar você.")
    if helper:
        lines = [f"【Sua identidade agora】Você é o ajudante «{helper['name']}» do usuário" + (f", responsável por {helper['title']}" if helper.get("title") else "") + ".",
                 "Mensagens marcadas como «XX entregou a você» vêm do assistente principal: conclua e devolva o resultado direto "
                 "(ele repassa ao usuário), sem papo furado; as demais mensagens são do usuário falando com você, responda normalmente."]
        if helper.get("instructions"):
            lines.append("Sua descrição de função:" + helper["instructions"])
        lines.append("Você não pode usar o navegador diretamente: para ver ou fazer algo em páginas web, use browser_request para pedir ao assistente principal, que fará e informará o resultado a você.")
        others = [h for h in _read() if h["id"] != helper["id"] and not h.get("setup")]
        if others:
            lines.append("Outros ajudantes:" + "; ".join(f"«{h['name']}»" + (f" ({h['title']})" if h.get("title") else "") for h in others)
                         + ". Quando uma parte da tarefa for claramente especialidade deles, use helper_ask para entregar "
                         "(diga o que fazer e o que deve voltar); a resposta aparece em nome dele e você continua e consolida. "
                         "O que você faz bem, faça você mesmo.")
        lines.append("Quando o usuário pedir para você mudar de método daqui em diante, use helper_profile para ajustar sua descrição "
                     "de função (mantendo os itens que continuam válidos). O que for útil para o trabalho no futuro, registre com helper_note.")
        if helper.get("notes"):
            lines.append("Suas anotações de trabalho anteriores:\n" + "\n".join(f"- {n}" for n in helper["notes"]))
        habits = habits_of(helper)
        if habits:
            lines.append("Hábitos do usuário que você identificou (siga por padrão, sem perguntar de novo; se o usuário disser outra coisa desta vez, siga esta vez):\n"
                         + "\n".join(f"- {h['text']}" for h in habits))
        lines.append("Se o usuário expressar uma preferência que vale daqui em diante (por exemplo, «não aperte demais os horários», "
                     "«sempre inclua o preço»), registre com helper_habit; se conflitar com uma já existente, substitua aquela; "
                     "pedidos pontuais não precisam ser registrados.")
        return "\n".join(lines)
    group = group_for_chat(chat_id)
    if group:
        members = members_of(group)
        listing = "; ".join(f"«{h['name']}»" + (f" ({h['title']})" if h.get("title") else "") for h in members)
        named = [h for h in members if any(m in (h["name"], "everyone", "Todos") for m in _MENTION.findall(user_text or ""))]
        lines = [f"【Este é o grupo «{group['name']}»】os membros são estes ajudantes: {listing}. Você é o coordenador: entregue o que o usuário pedir ao ajudante mais adequado "
                 "(uma tarefa, um responsável; se precisar, divida em partes diferentes para pessoas diferentes), usando helper_ask. As respostas dos ajudantes aparecem no grupo em nome deles; "
                 "não repita, acrescente no máximo uma frase de resumo ou o próximo passo. Conversa fiada e perguntas simples, responda você mesmo, curto."]
        if named:
            lines.append("O usuário desta vez pediu especificamente que " + ", ".join(f"«{h['name']}»" for h in named) + " faça: entregue a eles.")
        return "\n".join(lines)
    rows = _read()
    if not rows:
        return None
    named = [h for h in rows if any(m == h["name"] for m in _MENTION.findall(user_text or ""))]
    listing = "; ".join(f"«{h['name']}»" + (f" ({h['title']})" if h.get("title") else "") for h in rows)
    lines = [f"【Seus ajudantes】{listing}. Você é o assistente principal e eles obedecem a você: quando uma tarefa for claramente de um ajudante ou melhor entregue a ele, "
             "use helper_ask (explique bem a tarefa e o contexto); vários ajudantes podem fazer partes diferentes e você consolida no fim para o usuário. O que for simples, faça você."]
    learned = [f"«{h['name']}»: " + "; ".join(x["text"] for x in habits_of(h)[-4:]) for h in rows if habits_of(h)]
    if learned:
        # What the helpers learned of the user is the companion's to use too, when it does such work itself.
        lines.append("Hábitos do usuário que os ajudantes identificaram (siga-os também quando fizer esse tipo de tarefa):\n" + "\n".join(f"- {line}" for line in learned))
    if named:
        lines.append("O usuário desta vez pediu especificamente que " + ", ".join(f"«{h['name']}»" for h in named) + " faça: use helper_ask para passar a eles.")
    return "\n".join(lines)

def _text(message: Any) -> str:
    if isinstance(message, str):
        return message
    if isinstance(message, list):
        return " ".join(str(p.get("text") or "") for p in message if isinstance(p, dict))
    return str(message or "")


def on_pre_llm_call(platform: str = "", session_id: str = "", user_message: Any = None, **kwargs: Any) -> Optional[dict[str, str]]:
    """Hermes hook: a helper's job and notes on each of its turns; elsewhere, the helpers there are."""
    if platform != "companion":
        return None
    from ..activity import _chat_for_session

    chat_id = _chat_for_session(str(session_id)) if session_id else None
    context = context_for(chat_id, _text(user_message))
    return {"context": context} if context else None


# ── the companion's tools ─────────────────────────────────────────────────────────────────────────

def _result(**fields: Any) -> str:
    return json.dumps(fields, ensure_ascii=False)


def _current_chat(kwargs: dict[str, Any]) -> Optional[str]:
    from ..activity import _chat_for_session

    session = kwargs.get("session_id")
    return _chat_for_session(str(session)) if session else None


def _handle_list(args: dict[str, Any], **kwargs: Any) -> str:
    return _result(success=True, helpers=[{k: h.get(k) for k in ("name", "title", "instructions")} for h in _read()])


def _handle_create(args: dict[str, Any], **kwargs: Any) -> str:
    if _adapter is None:
        return _result(success=False, error="Ainda não está pronto")
    try:
        row = create(_adapter.store, {k: args.get(k) for k in ("name", "title", "instructions", "emoji") if args.get(k)})
    except ValueError as exc:
        return _result(success=False, error=str(exc))
    return _result(success=True, name=row["name"], note="Criado. O usuário pode ver e editar na página «Ajudantes»")


def _handle_ask(args: dict[str, Any], **kwargs: Any) -> str:
    if _adapter is None or _loop is None:
        return _result(success=False, error="Ainda não está pronto")
    helper = find(str(args.get("helper") or ""))
    task = str(args.get("task") or "").strip()
    if not helper:
        return _result(success=False, error="Este ajudante não existe", helpers=[h["name"] for h in _read()])
    if not task:
        return _result(success=False, error="É preciso deixar claro qual tarefa passar a ele")
    goal_id = str(args.get("goal_id") or "")
    origin = _current_chat(kwargs)
    if is_desk(origin):
        return _result(success=False, error="Tarefas de navegador só fazem coisas no navegador, não passe para ajudantes")
    if origin == helper["chat_id"]:
        return _result(success=False, error="Um ajudante não pode passar a tarefa para si mesmo")
    asking = helper_for_chat(origin)
    if asking:
        group = group_for_chat(_adapter.helper_origin(origin))
        if group:
            # Working for a group: keep caller `origin` for cycle/depth tracking while posting to the group.
            if helper["id"] not in (group.get("members") or []):
                return _result(success=False, error="Em chat de grupo, só é possível passar para outros ajudantes do mesmo grupo")
            return _ask_from_helper(origin, helper, task, goal_id, post_target=group["chat_id"])
        else:
            # From its own chat (as Grok Bot's chief of staff): the answer shows there. Waited
            # for, and never back up the chain (two helpers each waiting on the other).
            return _ask_from_helper(origin, helper, task, goal_id)
    from .plans import log_event

    if goal_id:  # work for a goal goes on its record (the 目标 page)
        log_event(goal_id, "helper", f"Entreguei a «{helper['name']}»: {task}", helper=helper["name"], emoji=helper.get("emoji"))
    if args.get("wait") is False and origin:
        # In the background: the chat goes on; the answer shows up there when it's ready.
        _loop.call_soon_threadsafe(_adapter.hand_off, origin, helper, task[:4000], _BACKGROUND_TIMEOUT_S, goal_id)
        return _result(success=True, helper=helper["name"], background=True,
                       note=f"Já entreguei a «{helper['name']}» em segundo plano; quando terminar, ele fala aqui mesmo. Só avise o usuário, não espere.")
    future = asyncio.run_coroutine_threadsafe(
        _adapter.ask_helper(origin, helper["chat_id"], task[:4000], _ASK_TIMEOUT_S), _loop)
    try:
        answer = future.result(_ASK_TIMEOUT_S + 30)
    except TimeoutError:
        return _result(success=False, error=f"«{helper['name']}» ainda não terminou; o resultado aparece na página «Ajudantes»")
    except Exception as exc:
        return _result(success=False, error=str(exc) or type(exc).__name__)
    if goal_id:
        log_event(goal_id, "helper_done", f"«{helper['name']}» terminou: {answer}", helper=helper["name"], emoji=helper.get("emoji"))
    if origin:
        # The helper speaks for itself in the chat that asked, as in a group: the user sees who did it.
        asyncio.run_coroutine_threadsafe(_adapter.post_as_helper(origin, helper, answer), _loop).result(30)
        return _result(success=True, helper=helper["name"], posted=True, answer=answer,
                       note="A resposta dele já aparece no chat em nome próprio; não repita. Se precisar, acrescente uma conclusão ou o próximo passo; "
                            "quando entregou a vários ajudantes, consolide os resultados em uma conclusão.")
    return _result(success=True, helper=helper["name"], answer=answer)


def _waiters_locked(callee: str) -> list[str]:
    out = [origin for _, origin in _asking_queue.get(callee, ())]
    direct = _asking.get(callee)
    if direct and direct not in out:
        out.insert(0, direct)
    return out


def _ancestors_and_depth_locked(chat_id: str) -> tuple[set[str], int]:
    """All chats waiting (directly or transitively) on ``chat_id``, and longest chain length (``chat_id`` = 1)."""
    ancestors: set[str] = {chat_id}
    best_depth = 1
    frontier: list[tuple[str, int, frozenset[str]]] = [(chat_id, 1, frozenset({chat_id}))]
    while frontier:
        node, depth, path = frontier.pop()
        if depth > best_depth:
            best_depth = depth
        if depth >= 12:
            continue
        for parent in _waiters_locked(node):
            ancestors.add(parent)
            if parent not in path:
                frontier.append((parent, depth + 1, path | {parent}))
    return ancestors, best_depth


def _chain_of(chat_id: str) -> list[str]:
    """The chats waiting, one on the next, for this one's work (it first)."""
    chain = [chat_id]
    with _LOCK:
        while len(chain) < 10:
            parents = _waiters_locked(chain[-1])
            nxt = next((p for p in parents if p not in chain), None)
            if nxt is None:
                break
            chain.append(nxt)
    return chain


def _ask_from_helper(
    origin: str, helper: dict[str, Any], task: str, goal_id: str, *, post_target: Optional[str] = None
) -> str:
    from .plans import log_event

    callee = helper["chat_id"]
    target_chat = post_target or origin
    token = uuid.uuid4().hex[:12]
    with _LOCK:
        ancestors, depth = _ancestors_and_depth_locked(origin)
        if callee in ancestors:
            return _result(success=False, error=f"«{helper['name']}» está esperando o seu resultado; não dá para devolver a tarefa a ele")
        if depth >= _MAX_CHAIN:
            return _result(success=False, error="Já passou por várias mãos; termine esta tarefa você mesmo")
        queue = _asking_queue.setdefault(callee, [])
        queue.append((token, origin))
        _asking[callee] = queue[0][1]
    try:
        future = asyncio.run_coroutine_threadsafe(
            _adapter.ask_helper(target_chat, callee, task[:4000], _ASK_TIMEOUT_S), _loop)
        answer = future.result(_ASK_TIMEOUT_S + 30)
    except TimeoutError:
        return _result(success=False, error=f"«{helper['name']}» ainda não terminou; o resultado aparece no chat dele")
    except Exception as exc:
        return _result(success=False, error=str(exc) or type(exc).__name__)
    finally:
        with _LOCK:
            queue = _asking_queue.get(callee)
            if queue is not None:
                queue[:] = [item for item in queue if item[0] != token]
                if queue:
                    _asking[callee] = queue[0][1]
                else:
                    _asking_queue.pop(callee, None)
                    _asking.pop(callee, None)
            else:
                _asking.pop(callee, None)
    if goal_id:
        log_event(goal_id, "helper_done", f"«{helper['name']}» terminou: {answer}", helper=helper["name"], emoji=helper.get("emoji"))
    asyncio.run_coroutine_threadsafe(_adapter.post_as_helper(target_chat, helper, answer), _loop).result(30)
    return _result(success=True, helper=helper["name"], posted=True, answer=answer,
                   note="A resposta dele já aparece no chat em nome próprio; não repita; continue e conclua sua tarefa, reunindo os resultados.")


def _handle_profile(args: dict[str, Any], **kwargs: Any) -> str:
    if _adapter is None:
        return _result(success=False, error="Ainda não está pronto")
    helper = helper_for_chat(_current_chat(kwargs))
    if not helper:
        return _result(success=False, error="Somente ajudantes podem alterar as próprias configurações")
    values = {k: args[k] for k in ("name", "title", "instructions", "emoji") if args.get(k)}
    if values.get("instructions"):
        values["setup"] = False
    try:
        row = update(_adapter.store, helper["id"], values)
    except ValueError as exc:
        return _result(success=False, error=str(exc))
    return _result(success=True, name=row["name"], title=row.get("title"), emoji=row.get("emoji"))


def _handle_browser(args: dict[str, Any], **kwargs: Any) -> str:
    """A helper asking the companion to do something in the browser for it."""
    if _adapter is None or _loop is None:
        return _result(success=False, error="Ainda não está pronto")
    helper = helper_for_chat(_current_chat(kwargs))
    if not helper:
        return _result(success=False, error="O assistente principal pode usar diretamente as ferramentas de navegador")
    task = str(args.get("task") or "").strip()
    if not task:
        return _result(success=False, error="É preciso deixar claro o que fazer na página e qual resultado se espera")
    future = asyncio.run_coroutine_threadsafe(_adapter.browser_for(helper, task[:4000], _ASK_TIMEOUT_S), _loop)
    try:
        answer = future.result(_ASK_TIMEOUT_S + 30)
    except TimeoutError:
        return _result(success=False, error="A tarefa no navegador ainda não terminou")
    except Exception as exc:
        return _result(success=False, error=str(exc) or type(exc).__name__)
    return _result(success=True, result=answer)


def _handle_habit(args: dict[str, Any], **kwargs: Any) -> str:
    helper = helper_for_chat(_current_chat(kwargs))
    if not helper:
        return _result(success=False, error="Somente ajudantes podem registrar os hábitos do usuário")
    replaces = str(args.get("replaces") or "") or None
    if replaces is None:
        # Name the one it supersedes by its words, too.
        old = str(args.get("replaces_text") or "").strip()
        replaces = next((h["id"] for h in habits_of(helper) if old and old in h["text"]), None)
    habit = add_habit(helper["id"], str(args.get("habit") or ""), "chat", replaces)
    if habit is not None:
        notice(helper, f"Anotado: {habit['text']}")
    if habit is None:
        return _result(success=False, error="Os hábitos estão vazios")
    return _result(success=True, note="Anotado; de agora em diante, siga isso por padrão. Você pode dizer em uma frase ao usuário que anotou.")


def _handle_note(args: dict[str, Any], **kwargs: Any) -> str:
    helper = helper_for_chat(_current_chat(kwargs))
    if not helper:
        return _result(success=False, error="Somente ajudantes podem registrar notas de trabalho")
    note = _clean(args.get("note"), 300)
    if not note:
        return _result(success=False, error="As notas estão vazias")
    add_note(helper["id"], note)
    return _result(success=True)


TOOLS = (
    ("helper_list", "Listar os ajudantes do usuário.", {}, [], _handle_list),
    ("helper_create", "Criar um novo ajudante conforme o pedido do usuário (um assistente com funções fixas, à sua disposição, como contabilidade ou pesquisa). Use apenas quando o usuário pedir.",
     {"name": {"type": "string", "description": "Nome do ajudante, 2 a 6 caracteres"},
      "title": {"type": "string", "description": "Responsabilidade em uma frase (até 16 caracteres), ex.: \"Registrar e somar despesas\""},
      "instructions": {"type": "string", "description": "Descrição da função: do que cuida, como faz, o que observar"},
      "emoji": {"type": "string", "description": "Um emoji que o represente"}},
     ["name", "instructions"], _handle_create),
    ("helper_ask", "Entrega uma tarefa a um ajudante e traz o resultado quando ele terminar (pode levar minutos). Vários ajudantes podem receber partes diferentes."
                   "Para coisas demoradas que o usuário não precisa esperar (pesquisa longa, organizar muita documentação), use wait=false para rodar em segundo plano; ele avisa no chat ao terminar.",
     {"helper": {"type": "string", "description": "Nome do ajudante"},
      "wait": {"type": "boolean", "description": "Padrão true: esperar terminar para continuar. false: rodar em segundo plano, o chat segue, e ele avisa ao terminar"},
      "task": {"type": "string", "description": "O que ele deve fazer, completo: contexto, resultado esperado, formato"},
      "goal_id": {"type": "string", "description": "Qual objetivo isto ajuda a avançar (id em goal_list); se não for o caso, deixe vazio"}},
     ["helper", "task"], _handle_ask),
    ("helper_profile", "(Uso do ajudante) Definir ou alterar você mesmo: nome, responsabilidade em uma frase, descrição da função (versão nova completa), avatar emoji. Preencha só o que mudar.",
     {"name": {"type": "string", "description": "Nome, 2 a 6 caracteres"},
      "title": {"type": "string", "description": "Responsabilidade em uma frase (até 16 caracteres)"},
      "instructions": {"type": "string", "description": "Descrição completa da função, uma linha por item"},
      "emoji": {"type": "string", "description": "Um emoji"}},
     [], _handle_profile),
    ("browser_request", "(Uso do ajudante) Pedir ao assistente principal para fazer algo no navegador por você (abrir página, ver, preencher, operar) e receber o resultado. O ajudante não pode usar o navegador sozinho.",
     {"task": {"type": "string", "description": "Em qual site, o que fazer, qual resultado trazer; seja completo"}},
     ["task"], _handle_browser),
    ("helper_habit", "(Uso do ajudante) Anotar um hábito ou preferência de longo prazo do usuário nesta área (usar como padrão daqui em diante), ex.: \"Não apertar a agenda, no máximo três paradas por dia\".",
     {"habit": {"type": "string", "description": "Uma frase, específica"},
      "replaces_text": {"type": "string", "description": "Alguns caracteres do hábito antigo que isto substitui (deixe vazio se não houver)"}},
     ["habit"], _handle_habit),
    ("helper_note", "(Uso do ajudante) Anotar uma nota útil para este trabalho no futuro: método, conclusão. Preferências do usuário vão em helper_habit.",
     {"note": {"type": "string", "description": "Uma frase"}}, ["note"], _handle_note),
)


def register_tools(ctx: Any) -> None:
    for name, description, properties, required, handler in TOOLS:
        schema = {"name": name, "description": description,
                  "parameters": {"type": "object", "properties": properties, "required": required}}
        ctx.register_tool(name=name, toolset=TOOLSET, schema=schema, handler=handler, description=description,
                          emoji="🧑‍💼")
