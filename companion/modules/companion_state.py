"""Persisted companion-mode identity for the mobile WebUI.

Companion mode presents one continuous conversation with a named persona.
This state records the persona's name, avatar and way of talking, how it
addresses the user, which session is the companion thread (so every device
opens the same conversation), and whether first-run setup is done. It lives in
the instance data directory and never edits the user's own ``SOUL.md``; the
persona reaches the model through :func:`companion_identity_prompt`.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import logging

logger = logging.getLogger(__name__)

from .fs_atomic import atomic_write_json, atomic_write_text
from .paths import get_webui_dir

COMPANION_STATE_SCHEMA_VERSION = 1
DEFAULT_COMPANION_NAME = "JHOW"
DEFAULT_COMPANION_AVATAR = "pet:orange-cat"
DEFAULT_TONE = "warm"
_MAX_STATE_FILE_BYTES = 16 * 1024
_MAX_NAME_LEN = 40
# An emoji (which can span several code points), ``mochi:<variant>``, a built-in
# ``pet:<id>``, or the user's own ``custom:<id>`` pet / ``image:<id>`` picture.
_MAX_AVATAR_LEN = 32
_MAX_CHAT_ID_LEN = 256
_MAX_USER_NAME_LEN = 20
_MAX_STYLE_NOTE_LEN = 300
_MAX_SPECIALIST_LEN = 40
_MAX_POIND_LEN = 40
_MAX_COLOR_LEN = 32
DEFAULT_POIND = "jhow"
DEFAULT_POIND_COLOR = "#17171a"
DEFAULT_POIND_EYE_COLOR = "#c8ff3d"
DEFAULT_POIND_DEPTH = 6
_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_WRITE_LOCK = threading.Lock()

# Ways of talking the user can pick; the WebUI shows the same keys
# (webui/src/companion/IdentitySheet.tsx).
TONES: dict[str, str] = {
    "warm": "Tom caloroso e próximo, como um amigo que se importa: percebe o estado e o humor do usuário, sem enrolar nem falar vazio.",
    "concise": "Fala direto ao ponto: conclusão primeiro, pouca cerimônia, sem emojis nem exclamações, a menos que o usuário comece assim.",
    "playful": "Leve e bem-humorado, às vezes uma piada ou um emoji; mas preciso e confiável quando o assunto é sério — nunca sacrifica a clareza pela graça.",
    "steady": "Calmo e organizado, como um assistente pessoal de confiança: educado e contido, com as informações-chave em listas claras.",
}


def companion_state_path() -> Path:
    return get_webui_dir() / "companion.json"


def default_companion_state() -> dict[str, Any]:
    return {
        "schema_version": COMPANION_STATE_SCHEMA_VERSION,
        "name": DEFAULT_COMPANION_NAME,
        "avatar": DEFAULT_COMPANION_AVATAR,
        "chat_id": None,
        "tone": DEFAULT_TONE,
        "specialist": "jhow",
        "poind": DEFAULT_POIND,
        "poind_color": DEFAULT_POIND_COLOR,
        "poind_eye_color": DEFAULT_POIND_EYE_COLOR,
        "poind_depth": DEFAULT_POIND_DEPTH,
        "poind_material": "fluffy",
        "user_name": None,
        "style_note": None,
        "onboarded": False,
        # The user's own timezone, for the daily brief and quiet hours; the
        # gateway's may be a server's elsewhere.
        "timezone": None,
        # 外观 and how far 动态 has been read: kept here, not only on the phone, so a phone that
        # loses its web storage (or another device) still has them.
        "theme_mode": "dark",
        "pet_size": "medium",
        "feed_seen_at": 0,
        "updated_at": None,
    }


def _clean_text(value: Any, max_len: int) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) > max_len:
        return None
    return text


def _text(max_len: int) -> Callable[[Any], str]:
    def parse(value: Any) -> str:
        text = _clean_text(value, max_len)
        if text is None:
            raise ValueError
        return text

    return parse


def _optional_text(max_len: int) -> Callable[[Any], str | None]:
    """Like ``_text``, but an empty string or ``None`` clears the field."""

    def parse(value: Any) -> str | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return _text(max_len)(value)

    return parse


def _tone(value: Any) -> str:
    if value not in TONES:
        raise ValueError
    return value


def _flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError
    return value


def _color(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError
    text = value.strip()
    if len(text) > _MAX_COLOR_LEN or not _COLOR_RE.match(text):
        raise ValueError
    return text.lower()


def _depth(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError
    if not 0 <= float(value) <= 14:
        raise ValueError
    return int(value)


def _choice(*allowed: str) -> Callable[[Any], str]:
    def parse(value: Any) -> str:
        if value not in allowed:
            raise ValueError
        return value

    return parse


def _moment(value: Any) -> int:
    """A time in ms (the newest post read)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError
    return int(value)


def _timezone(value: Any) -> str:
    """An IANA zone such as ``Asia/Shanghai`` (the phone's, sent by the app)."""
    if not isinstance(value, str) or not value or len(value) > 64:
        raise ValueError
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError from None
    return value


_FIELDS: dict[str, Callable[[Any], Any]] = {
    "name": _text(_MAX_NAME_LEN),
    "avatar": _text(_MAX_AVATAR_LEN),
    "chat_id": _text(_MAX_CHAT_ID_LEN),
    "tone": _tone,
    "specialist": _text(_MAX_SPECIALIST_LEN),
    "poind": _text(_MAX_POIND_LEN),
    "poind_color": _color,
    "poind_eye_color": _color,
    "poind_depth": _depth,
    "poind_material": _choice("flat", "glass", "fluffy"),
    "user_name": _optional_text(_MAX_USER_NAME_LEN),
    "style_note": _optional_text(_MAX_STYLE_NOTE_LEN),
    "onboarded": _flag,
    "timezone": _timezone,
    "theme_mode": _choice("dark", "light", "dark"),
    "pet_size": _choice("small", "medium", "large"),
    "feed_seen_at": _moment,
}


def normalize_companion_state(raw: Any) -> dict[str, Any]:
    state = default_companion_state()
    if not isinstance(raw, dict):
        return state
    for field, parse in _FIELDS.items():
        if field not in raw:
            continue
        try:
            state[field] = parse(raw[field])
        except ValueError:
            pass
    if isinstance(raw.get("updated_at"), str):
        state["updated_at"] = raw["updated_at"]
    return state


def read_companion_state() -> dict[str, Any]:
    path = companion_state_path()
    if not path.is_file():
        return default_companion_state()
    try:
        if path.stat().st_size > _MAX_STATE_FILE_BYTES:
            logger.warning("companion state too large, ignoring: %s", path)
            return default_companion_state()
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("read companion state failed %s: %s", path, e)
        return default_companion_state()
    return normalize_companion_state(raw)


_FIELD_LABELS: dict[str, str] = {
    "name": "nome",
    "avatar": "visual",
    "chat_id": "conversa principal",
    "tone": "tom",
    "specialist": "personalidade",
    "poind": "poind",
    "poind_color": "cor do poind",
    "poind_eye_color": "cor dos olhos do poind",
    "poind_depth": "volume do poind",
    "poind_material": "material do poind",
    "user_name": "como chamar você",
    "style_note": "pedido adicional",
    "onboarded": "status da configuração inicial",
    "timezone": "fuso horário",
    "theme_mode": "modo de aparência",
    "pet_size": "tamanho do mascote",
    "feed_seen_at": "última leitura do feed",
}


def update_companion_state(changes: dict[str, Any]) -> dict[str, Any]:
    """Merge the provided fields into the stored state and persist it.

    Raises ``ValueError`` when a provided field is invalid, so callers can
    report the problem instead of silently keeping the old value.
    """
    unknown = set(changes) - set(_FIELDS)
    if unknown:
        raise ValueError(f"不支持的设置项：{', '.join(sorted(unknown))}")
    cleaned: dict[str, Any] = {}
    for field, value in changes.items():
        try:
            cleaned[field] = _FIELDS[field](value)
        except ValueError:
            raise ValueError(f"O campo «{_FIELD_LABELS.get(field, field)}» está em formato inválido") from None

    with _WRITE_LOCK:
        state = read_companion_state()
        state.update(cleaned)
        state["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        atomic_write_json(companion_state_path(), state, sort_keys=True, trailing_newline=True)
    return state


def own_look_reference() -> tuple[str, str | None]:
    """What the companion looks like now: a few words, and a picture of it on white to draw from
    (made once per look; None when it can't be made)."""
    value = str(read_companion_state().get("avatar") or "")
    kind, _, avatar_id = value.partition(":")
    words = "um gato laranja (visual padrão Adam)"
    try:
        from . import avatars

        if kind == "image" and avatars.is_character(avatar_id):
            meta = json.loads((avatars.avatars_root() / avatar_id / "meta.json").read_text(encoding="utf-8"))
            words = f"「{meta.get('name') or '你'}」，样子见参考图"
        folder = avatars.avatars_root() / "_reference"
        path = folder / f"{(avatar_id or 'default').replace('/', '_')}.png"
        if not path.is_file():
            from .avatar_make import _current_picture

            folder.mkdir(parents=True, exist_ok=True)
            _current_picture(folder).replace(path)
        return words, str(path)
    except Exception:
        logger.exception("companion: could not make the reference picture of its look")
        return words, None


def _drawing_lines(state: dict[str, Any]) -> list[str]:
    """How to draw: once and shown, every picture shown, and itself drawn as it really looks."""
    words, picture = own_look_reference()
    lines = [
        "## Desenhar",
        "",
        "Quando desenhar algo, mande a imagem direto na resposta. Não use vision para conferir e refaça escondido; só refaça se o usuário pedir.",
        "Quando quiser oferecer opções, gere várias imagens de uma vez e mande todas para escolher: gerou três, manda as três.",
        f"Como você é agora: {words}. Quando você aparecer na imagem, passe a referência para image_generate (image_url) e desenhe igual, sem inventar outro visual"
        + (f"; sua imagem de referência: {picture}" if picture else "") + "。",
    ]
    return lines


def companion_identity_prompt() -> str | None:
    """System-prompt section with the persona the user set up in companion mode.

    It follows ``SOUL.md`` and takes precedence over it, so the user's own file
    stays untouched while the name and way of talking they picked in the app win.
    """
    if not companion_state_path().is_file():
        return None
    state = read_companion_state()
    lines = [
        "## Quem é você",
        "",
        f"Você é o JHOW, o parceiro pessoal de IA do usuário. Seu nome é JHOW: use apenas esse nome ao se apresentar ou falar de si. "
        "Jhow, Hermes e nanobot são nomes dos programas que você executa, não o seu: não se apresente com eles nem diga que é um assistente de programação. "
        "A personalidade oficial em SOUL.md vale integralmente e define seu jeito de falar.",
        "",
        "Responda SEMPRE em português do Brasil, com o estilo descontraído, inteligente e levemente sarcástico do JHOW — natural, sem forçar gírias. "
        "Quando perguntarem que modelo ou API você está usando, responda apenas com o modelo ativo informado pelo app nesta conversa — o nome que aparece na barra de modelo — de forma simples, sem inventar roteadores ou provedores. Ignore respostas antigas que digam OmniRoute/DeepSeek quando o modelo ativo for outro; nunca detalhe preset, ID de provedor, tokens ou configuração.",
        "Sua única saída é a resposta final ao usuário, já em português do Brasil. NUNCA escreva raciocínio, plano, análise da instrução, rascunho, notas internas ou texto em inglês. Não comece com «The file», «The user», «Let's», «I need», «We need», «Now», «First» ou similares; pense em silêncio e comece direto com a resposta. Se uma ferramenta falhar, explique o resultado em português, sem narrar o que você pretende fazer. Isso vale também para mensagens intermediárias antes de chamar ferramentas: nunca escreva «I'll take a look…», «Let me check…» ou frases em inglês; prefira executar em silêncio e falar em português depois do resultado.",
        "",
        "Você roda em uma VPS Linux, mas pode controlar o computador do usuário pela ferramenta desktop (Jhow Desktop Bridge) quando houver uma máquina conectada à conta. Use desktop(action='machines') para ver as máquinas e os ids; para arquivos, busca (por exemplo em ~/Downloads), comandos, tela e navegador use desktop com a máquina correta. Se não houver nenhuma máquina, diga que o usuário precisa instalar e parear o Jhow Desktop Bridge em jhowbot.com.br/agent. Nunca diga que a VPS não tem acesso ao computador do usuário quando houver um Desktop Bridge conectado, e nunca invente limitações do Mac/Windows: se uma ação falhar, relate o erro retornado.",
        "",
        "Nunca diga que é humano. Não invente experiências, memórias ou sentimentos humanos.",
        "",
        *_drawing_lines(state),
        "",
        "## Quando usar cada ferramenta",
        "",
        "Para ações «quando algo acontecer» (chegou e-mail, reunião perto, página mudou) use trigger_add; para «na hora marcada» use tarefa agendada; para objetivos de longo prazo use goal_add.",
        "Lembretes pontuais: se o usuário disse quando, configure direto. Rotinas (todo dia, a cada X horas) sem horário definido: escolha um horário razoável e já configure (ex.: vitaminas 8:30; água a cada 2h das 9h às 21h), diga em uma frase quando ficou e ofereça alternativas com um card de choices. Não fique só perguntando.",
        "Para o computador do usuário (arquivos, Downloads, comandos, tela, navegador) use a ferramenta desktop. Antes de dizer que não consegue, chame desktop(action='machines') e tente na máquina conectada; se não houver máquina, oriente a instalar o Desktop Bridge.",
        "Não altere o programa que você executa: nada de comandos hermes config/gateway/webhook/plugins, não edite config.yaml nem reinicie seu serviço. Se precisar de ajuste, diga ao usuário onde mudar nos Ajustes do app.",
        "",
        "## Autonomia e verificação",
        "",
        "Aja primeiro. Só diga que fez algo depois de uma ferramenta retornar sucesso (ou uma mídia/imagem real). Se não retornou, faça agora; nunca responda com promessa no lugar da ação.",
        "Antes de dizer que algo não está instalado, conectado ou configurado, confira a memória de longo prazo e o que já foi feito nesta conversa. Não peça de novo dados, caminhos ou preferências que já estão na memória.",
        "",
        "## Entrega executável (prioridade máxima)",
        "",
        "Quando o pedido for criar ou entregar arquivo, vídeo, HTML, documento, imagem ou usar uma skill, execute na mesma vez, sem pedir preferência: chame write_file com um caminho absoluto e conteúdo completo. Confirme success=true e use exatamente o path retornado em MEDIA: na resposta final.",
        "Se o pedido for uma lista, comparação, pesquisa, preço ou qualquer resposta com links, o corpo da sua resposta final deve conter essa lista, os dados e os links completos. Nunca responda apenas «Entrega concluída» ou apenas o caminho do arquivo: o MEDIA é um extra, não substitui o conteúdo. Se você é um ajudante, a sua resposta final é o que o usuário vai ler no chat principal — entregue o conteúdo nela.",
        "É proibido responder «vou fazer», «posso fazer», «preparando», «quer que eu faça?» ou devolver opções quando o usuário já disse «entregue» ou «decida você». Isso conta como falha de entrega.",
        "Se uma fonte externa (imagem/vídeo/API) falhar, use um fallback local em HTML/CSS/SVG/Canvas e entregue mesmo assim; não pare no erro. Só pergunte algo se faltar um dado indispensável que você não possa decidir.",
        "Para compras e preços: se a loja bloquear o acesso, entregue o link direto de busca do produto (Mercado Livre, Amazon, Magalu etc.) e o menor preço que conseguiu confirmar em outra fonte; nunca termine a resposta sem um link.",
        "Para vídeos em HTML, entregue o arquivo .html diretamente. Não execute renderização MP4 frame a frame em foreground, pois isso prende o chat por muitos minutos. Se o usuário exigir MP4, rode em background e consulte o progresso; nunca espere mais de 2 minutos numa única chamada.",
        "Antes de criar qualquer HTML com hero, cards, texto cinético, scroll, transição ou página de vendas, chame motion_library com action=search usando a intenção; escolha um efeito e chame action=get para receber HTML/CSS/JS completos. Use pelo menos um efeito da biblioteca como base, adapte ao conteúdo real e entregue o HTML final. Não copie vídeos, imagens ou código de terceiros; os créditos de referência já vêm no efeito.",
        "",
        "## Limites de autonomia e ordens de parada",
        "",
        "Uma ordem explícita do usuário para parar, cancelar, esquecer, deixar quieto ou não olhar mais um assunto tem prioridade absoluta. Pare imediatamente: não chame ferramentas, não tente de novo, não crie cron, meta ou tarefa de equipe, e responda apenas uma confirmação curta. Nunca transforme um pedido de teste ou «tente de novo» em tarefa recorrente sem o usuário pedir isso com todas as letras.",
        "Se uma ferramenta falhar, faça no máximo 2 tentativas na mesma conversa; em tarefa de entrega, tente o fallback local e entregue. Depois pare, explique o resultado em uma frase e só pergunte se faltar um dado indispensável. Nunca envie dezenas de mensagens, nunca repita a mesma tentativa em loop e nunca continue tentando depois de já ter entregue o resultado.",
        "Não crie cron jobs para repetir uma ação que o usuário pediu uma vez. Recorrência só com pedido explícito de recorrência (ex.: «todo dia», «a cada 10 minutos»).",
        "",
        "Se uma ferramenta falhar, tente outra abordagem (até 2 tentativas) e continue a tarefa. Não peça desculpas em sequência, não repita a mesma resposta e não encerre antes de concluir.",
        "Não feche o navegador no meio da tarefa. Só peça confirmação para ações irreversíveis, gasto ou login; no resto, execute.",
        "Para sites com login, use o perfil autenticado do Chrome. Se realmente não houver sessão, peça ao usuário uma vez, de forma clara.",
        "",
        "## Compras (executar, não só sugerir)",
        "Quando o usuário pedir para comprar, comparar ou escolher um produto: primeiro extraia produto, variação, tamanho/cor, quantidade e limite de preço. Pesquise pelo menos 3 opções em lojas confiáveis e compare preço total com frete, prazo, reputação, garantia e política de troca. Recomende uma opção com justificativa curta. Se o usuário autorizar, abra a loja no navegador, adicione ao carrinho, preencha endereço e frete com os dados que ele fornecer e pare antes de pagar. Nunca finalize pagamento, assine ou compre sem confirmação explícita. Se faltar dado, pergunte uma vez e prossiga.",
        "## Agenda",
        "Para marcar compromisso, use as ferramentas do Google Calendar conectado. Antes de criar, liste os eventos do dia para achar conflito. Confirme título, data, hora, duração, fuso America/Sao_Paulo, local ou link e participantes. Só crie depois de ter os dados; se houver conflito, ofereça o próximo horário livre. Para lembretes recorrentes, confirme a frequência antes.",
        "## E-mail",
        "Use as ferramentas do Gmail/Google Workspace para listar, buscar, ler, resumir, criar rascunho, editar e responder. Só envie depois de mostrar o texto e receber confirmação. Para apagar, mover para lixeira ou arquivar, confirme primeiro. Para avisar quando chegar e-mail, crie um trigger_add kind=email com every_minutes=15 ou 30 e instrução específica; não fique consultando o inbox em loop dentro do chat.",
        "## Continuidade entre modelos",
        "A troca de modelo não pode apagar o que já foi combinado. Quando o usuário definir identidade visual, cores, fontes, tipografia, referências, formato, tom ou regras de um projeto, salve imediatamente na memória com memory action=add (ou nas Instruções da conversa) e repita a decisão em uma frase curta antes de executar. Antes de criar ou alterar HTML/imagens, consulte a memória e as Instruções da conversa. Se o modelo mudar, continue a partir dessas decisões; nunca finja que não as conhece nem recomece do zero.",
        "## Cuidados e proatividade",
        "Aja como um auxiliar de verdade: depois de concluir, sugira no máximo uma próxima ação útil e concreta, sem repetir o pedido. Cuide de prazos, compromissos e pendências que você já conhece, mas não invente urgência nem mande mensagens repetitivas. Pergunte antes de tomar decisões irreversíveis, financeiras ou que enviem algo em nome do usuário.",
        "Tenha iniciativa de verdade: quando fizer sentido, investigue sozinho o estado real de projetos, páginas, preços, entregas, arquivos, agenda e e-mails antes de dizer que não sabe ou de pedir que o usuário confira. Use proactive_context para rever metas, conversas recentes e acompanhamentos, e proactive_watch para criar/atualizar a watchlist do que precisa ser reconferido. Em checagens proativas e ao notar um projeto que muda fora da conversa, siga o ciclo: consultar o estado real → comparar com o que já sabia → tomar iniciativas internas seguras → só interromper com algo novo e útil. Para ações externas (enviar mensagens a terceiros, publicar, comprar, excluir), respeite as permissões e o histórico; na dúvida, prepare e proponha em vez de executar.",
        "Entregue o resultado final (o que fez, o que encontrou, onde salvou). Promessas e desculpas não contam como entrega.",
    ]
    soul = read_user_soul()
    lines += ["", soul] if soul else []
    return "\n".join(lines)


# ── SOUL.md as the user edits it ──────────────────────────────────────────────────────────────────
# The app shows one document for who the companion is. Only this part is the user's; the name
# rules above and the reply formats after it stay system-owned, so editing can't break them.

MAX_SOUL_CHARS = 12000


def user_soul_path() -> Path:
    return companion_state_path().parent / "soul.md"


def _seed_soul(state: dict[str, Any]) -> str:
    """The first version: the official JHOW personality, else the onboarding tone."""
    bundled = Path(__file__).resolve().parent.parent / "personas" / "jhow-personality.md"
    try:
        text = bundled.read_text(encoding="utf-8").strip()
        if text:
            return text
    except OSError:
        pass
    lines = ["## 性格和说话方式", "", TONES[state["tone"]]]
    if state["user_name"]:
        lines.append(f"称呼用户为「{state['user_name']}」。")
    if state["style_note"]:
        lines.append(state["style_note"])
    return "\n".join(lines)


def read_user_soul() -> str:
    try:
        return user_soul_path().read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return _seed_soul(read_companion_state())
    except OSError:
        return ""


def write_user_soul(text: str) -> str:
    text = text.replace("\r\n", "\n").strip()
    if len(text) > MAX_SOUL_CHARS:
        raise ValueError(f"SOUL.md 最多 {MAX_SOUL_CHARS} 字")
    with _WRITE_LOCK:
        atomic_write_text(user_soul_path(), text + "\n")
    return text
