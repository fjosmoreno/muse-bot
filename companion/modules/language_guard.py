"""Detecção determinística de vazamento de inglês nas respostas do JHOW.

O prompt já pede português do Brasil, mas alguns modelos emitem frases em inglês antes
de chamar ferramentas (por exemplo, “I'll take a look at your Gmail…”). Este módulo é
puro e sem dependências externas: o ator usa a detecção para segurar o texto antes de
mostrá-lo ao usuário e decidir entre seguir, pedir uma nova resposta ou descartar o
preâmbulo.
"""

from __future__ import annotations

import re
import unicodedata

LANGUAGE_FALLBACK_MESSAGE = (
    "Desculpe, não consegui formular a resposta em português agora. Pode repetir o pedido, por favor?"
)
LANGUAGE_GUARD_MESSAGE = (
    "IDIOMA: a resposta anterior não estava em português do Brasil. "
    "Responda de novo, agora em português do Brasil, sem repetir trechos em outro idioma."
)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
CJK_REQUEST_RE = re.compile(
    r"(chin[eê]s|mandarim|cantonês|japon[eê]s|coreano|[中汉语語日本韩国]|tradu[zç]|tradução)", re.I
)

_FOREIGN_LANGUAGE_REQUEST_RE = re.compile(
    r"(?:\b(?:ingl[eê]s|english|espanhol|spanish|franc[eê]s|french|alem[aã]o|german|italiano|italian|"
    r"japon[eê]s|japanese|chin[eê]s|chinese|coreano|korean|translate|translation|significa|significado)\b|"
    r"\btradu[a-zç]*\b|\bcomo se diz\b|\bo que significa\b)",
    re.I,
)

_ENGLISH_MARKERS = frozenset("""
    a an and are at be been but by can can't could couldn't did didn't do does doesn't for from get
    going got had has have haven't here how i i'd i'll i'm i've if in into is isn't it it's its let
    let's like look looking me my need no not now of on or our please see should shouldn't so some
    sorry summarise summarize summary sure take than that that's the their them then there these
    they this those to want was wasn't we were what what's when where which who why will with won't
    would wouldn't you you'd you'll you're you've your about after before found check help just
    done thanks thank email emails project currently issue everything anything something else
""".split())
_PORTUGUESE_MARKERS = frozenset("""
    a o os as um uma uns umas de da do das dos em na nas nos por pelo pela pelos pelas para com sem se
    que qual quais quando onde como quem e é são está estão estou sou foi foram ser ter tem tenho
    vou vai vamos ver verificar olhar olhada caixa entrada seu sua seus suas meu minha minhas nossos
    nossas ele ela eles elas você voces não sim agora depois também só mais mas muito pode posso
    consegui conseguiu sobre isso isto este esta esse essa aqui já ainda então porque encontrei
    importante importantes resumo hoje obrigado obrigada claro certo beleza primeiro mostrar mostrar-lhe
    diga dizer achou achei encontrado tudo avise chegou mensagem mensagens recebi recebeu conteúdo
    resposta responder posso precisar precisa favor agora expressão expressao correta frase palavra
    significa significado explicar explicação explicacao
""".split())
_LANGUAGE_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’][A-Za-z]+)?")


def _fold_word(word: str) -> str:
    value = unicodedata.normalize("NFKD", word.casefold())
    return "".join(ch for ch in value if not unicodedata.combining(ch)).replace("’", "'")


_ENGLISH_MARKERS = frozenset(_fold_word(word) for word in _ENGLISH_MARKERS)
_PORTUGUESE_MARKERS = frozenset(_fold_word(word) for word in _PORTUGUESE_MARKERS)
_SHARED_MARKERS = _ENGLISH_MARKERS & _PORTUGUESE_MARKERS
_ENGLISH_MARKERS = _ENGLISH_MARKERS - _SHARED_MARKERS
_PORTUGUESE_MARKERS = _PORTUGUESE_MARKERS - _SHARED_MARKERS


def _prose(text: str) -> str:
    """Remove código, URLs e linhas MEDIA para nomes de arquivo não dispararem a guarda."""
    cleaned = re.sub(r"```.*?```", " ", text or "", flags=re.S)
    cleaned = re.sub(r"`[^`\n]*`", " ", cleaned)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    return re.sub(r"^\s*MEDIA:.*$", " ", cleaned, flags=re.M)


def english_dominant(text: str) -> bool:
    """True quando uma frase em inglês domina a prosa (ignora termos citados e código)."""
    cleaned = _prose(text)
    for sentence in re.split(r"(?<=[.!?…])\s+|\n+", cleaned):
        words = [_fold_word(word) for word in _LANGUAGE_WORD_RE.findall(sentence)]
        if len(words) < 2:
            continue
        english = sum(word in _ENGLISH_MARKERS for word in words)
        portuguese = sum(word in _PORTUGUESE_MARKERS for word in words)
        if english >= 2 and english > portuguese and (
            english - portuguese >= 3 or english / max(1, english + portuguese) >= 0.60
        ):
            return True
    return False


def foreign_language_requested(user_text: str) -> bool:
    """Um pedido explícito de tradução/outro idioma pode produzir resposta estrangeira."""
    raw = user_text or ""
    return bool(CJK_REQUEST_RE.search(raw) or _FOREIGN_LANGUAGE_REQUEST_RE.search(raw))


def cjk_dominant(text: str) -> bool:
    """True when the answer is mostly Chinese: a stray quoted term does not count."""
    text = text or ""
    cjk = len(CJK_RE.findall(text))
    if cjk < 6:
        return False
    letters = sum(1 for ch in text if ch.isalpha())
    return bool(letters) and cjk / letters >= 0.25


def strip_cjk_from_prose(text: str) -> str:
    """Remove leaked Chinese prose without corrupting MEDIA paths or inline paths."""
    lines: list[str] = []
    for line in (text or "").splitlines():
        if line.lstrip().startswith("MEDIA:") or "/" in line or "`" in line:
            lines.append(line)
        else:
            lines.append(CJK_RE.sub("", line))
    cleaned = "\n".join(lines)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()
