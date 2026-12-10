"""Os planos do JHOW BOT. O que cada um libera vive aqui, num lugar só."""

from __future__ import annotations

from typing import Any

PLANS: dict[str, dict[str, Any]] = {
    "free": {
        "name": "Grátis",
        "price": "R$ 0",
        "note": "Conversa, memória e lembretes. Sem navegador e sem automações.",
        "tools": False,
        "browser": False,
    },
    "creator": {
        "name": "Creator",
        "price": "R$ 49/mês",
        "note": "Ferramentas, rotinas, resumos e arquivos. O dia a dia do criador.",
        "tools": True,
        "browser": False,
    },
    "pro": {
        "name": "Pro",
        "price": "R$ 149/mês",
        "note": "Navegador, voz e prioridade. Para quem usa o JHOW o dia inteiro.",
        "tools": True,
        "browser": True,
    },
}
DEFAULT_PLAN = "free"


def plan(name: str) -> dict[str, Any]:
    return PLANS.get(name) or PLANS[DEFAULT_PLAN]
