"""Native tool: the JHOW motion library, always available before writing HTML."""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any

TOOLSET = "web"
_DATA = Path(__file__).resolve().parents[2] / "companion" / "motion_library" / "effects.json"


def _load() -> dict[str, Any]:
    try:
        return json.loads(_DATA.read_text(encoding="utf-8"))
    except Exception:
        return {"effects": [], "references": []}


def _norm(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(text).lower()) if unicodedata.category(c) != "Mn")


def _format(effect: dict[str, Any]) -> str:
    parts = [
        f"# {effect.get('name')}  (`{effect.get('id')}`)" + (" · AAA" if effect.get("tier") == "AAA" else ""),
        f"Categoria: {effect.get('category')} · Tags: {', '.join(effect.get('tags') or [])}",
        ("Também conhecido como: " + ", ".join(effect.get("aliases") or [])) if effect.get("aliases") else "",
        f"Quando usar: {effect.get('best_for') or effect.get('description')}",
        "",
        "## HTML",
        "```html",
        str(effect.get("html") or "").strip(),
        "```",
        "",
        "## CSS",
        "```css",
        str(effect.get("css") or "").strip(),
        "```",
    ]
    if str(effect.get("js") or "").strip():
        parts += ["", "## JS", "```js", str(effect.get("js") or "").strip(), "```"]
    parts += ["", "Use como base e adapte ao conteúdo real. Não copie ativos de terceiros.", ""]
    refs = effect.get("source") or []
    if refs:
        parts.append("Referências (inspiração, não código copiado):")
        parts += [f"- [{r.get('title')}]({r.get('url')})" for r in refs if r.get("url")]
    parts += ["", str(effect.get("license") or "")]
    return "\n".join(parts)


def motion_library_handler(args: dict[str, Any], **_: Any) -> str:
    action = str(args.get("action") or "search").strip().lower()
    data = _load()
    effects = data.get("effects") or []
    if action == "list":
        return "\n".join(
            f"- `{e.get('id')}` — {e.get('name')} ({e.get('category')})" + (" · AAA" if e.get("tier") == "AAA" else "")
            for e in effects
        )
    if action == "get":
        wanted = str(args.get("id") or "").strip().lower()
        effect = next((e for e in effects if str(e.get("id") or "").lower() == wanted), None)
        if effect is None:
            return f"Efeito '{wanted}' não encontrado. Use action=list."
        return _format(effect)
    query = _norm(str(args.get("query") or ""))
    tags = _norm(str(args.get("category") or ""))
    words = [w for w in query.replace(",", " ").split() if w]
    scored: list[tuple[int, dict[str, Any]]] = []
    for effect in effects:
        hay = " ".join([
            str(effect.get("id") or ""), str(effect.get("name") or ""),
            str(effect.get("category") or ""), " ".join(effect.get("tags") or []),
            str(effect.get("description") or ""), str(effect.get("best_for") or ""),
            " ".join(effect.get("aliases") or []),
        ])
        hay = _norm(hay)
        if tags and _norm(str(effect.get("category") or "")) != tags:
            continue
        alias_hay = _norm(" ".join(effect.get("aliases") or []))
        score = sum(3 if w in str(effect.get("id") or "").lower() else 1 for w in words if w in hay)
        score += sum(2 for w in words if w in alias_hay)
        if effect.get("tier") == "AAA":
            score += 8
        if not words or score:
            scored.append((score, effect))
    scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("id"))))
    chosen = [e for score, e in scored if score > 0][:5] or [e for _, e in scored[:5]]
    if not chosen:
        return "Nenhum efeito encontrado. Use action=list para ver os disponíveis."
    lines = ["Efeitos mais adequados:"]
    for effect in chosen:
        tier = " · AAA" if effect.get("tier") == "AAA" else ""
        lines.append(f"- `{effect.get('id')}` — {effect.get('name')}{tier}: {effect.get('description')} (category={effect.get('category')})")
    lines.append("")
    lines.append("Escolha um e chame motion_library com action=get e id=<id> para receber HTML/CSS/JS completos.")
    return "\n".join(lines)


def register_motion_library(registry: Any) -> None:
    registry.register(
        "motion_library",
        toolset=TOOLSET,
        schema={
            "name": "motion_library",
            "description": (
                "Biblioteca nativa de efeitos do JHOW para heroes, cards, texto cinético, scroll, "
                "transições e páginas de vendas. SEMPRE consulte antes de criar HTML animado; "
                "busque por intenção, escolha um efeito e use action=get."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["search", "get", "list"], "description": "search, get ou list."},
                    "query": {"type": "string", "description": "Intenção: hero, transição, cards, vendas, texto..."},
                    "category": {"type": "string", "description": "Categoria exata, ex.: hero, text, scroll, sales."},
                    "id": {"type": "string", "description": "ID do efeito para action=get."},
                },
                "required": ["action"],
            },
        },
        handler=motion_library_handler,
        always_loaded=True,
    )


__all__ = ["register_motion_library", "motion_library_handler"]
