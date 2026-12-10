"""Servidor da porta de entrada do JHOW BOT: site, login com Google, painel do cliente e do dono.

Roda separado das instâncias dos clientes: aqui não há conversa, memória nem chave de IA.
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import google, views
from .config import Settings
from .db import Store
from .plans import DEFAULT_PLAN, PLANS, plan

logger = logging.getLogger("jhow.saas")

COOKIE = "jhow_saas"
SLUG = re.compile(r"^[a-z][a-z0-9-]{1,30}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RESERVED = {"www", "api", "admin", "painel", "app", "mail", "smtp", "static", "status", "docs", "blog"}


def create_app(settings: Settings, store: Store) -> Starlette:
    # ------------------------------------------------------------------ help

    def user_of(request: Request) -> Optional[dict[str, Any]]:
        token = request.cookies.get(COOKIE, "")
        user = store.session_user(token) if token else None
        if user:
            user["is_admin"] = user["email"].lower() in settings.admin_emails
        return user

    def same_origin(request: Request) -> bool:
        origin = (request.headers.get("origin") or "").strip()
        return not origin or origin.rstrip("/") == settings.base_url

    def html(body: str, status: int = 200) -> HTMLResponse:
        return HTMLResponse(body, status_code=status)

    def require_user(request: Request) -> tuple[Optional[dict[str, Any]], Optional[Response]]:
        user = user_of(request)
        if user is None:
            return None, RedirectResponse("/entrar", status_code=303)
        return user, None

    def require_admin(request: Request) -> tuple[Optional[dict[str, Any]], Optional[Response]]:
        user, redirect = require_user(request)
        if redirect:
            return None, redirect
        if not user or not user.get("is_admin"):
            return None, html(views.error_page("Esta área é só do dono do JHOW.", settings), status=403)
        return user, None

    def login_redirect(user: dict[str, Any]) -> RedirectResponse:
        response = RedirectResponse("/painel", status_code=303)
        token = store.create_session(int(user["id"]), settings.session_days)
        response.set_cookie(COOKIE, token, max_age=settings.session_days * 86400, httponly=True,
                            samesite="lax", secure=settings.secure_cookies, path="/")
        store.log("login", user["email"])
        return response

    # ----------------------------------------------------------------- routes

    async def home(request: Request) -> Response:
        landing = settings.web_dist / "home.html"
        if landing.is_file():
            return FileResponse(landing, headers={"Cache-Control": "no-cache"})
        return html(views.page("JHOW BOT", views.fallback_landing(), settings=settings))

    async def enter(request: Request) -> Response:
        if user_of(request):
            return RedirectResponse("/painel", status_code=303)
        return html(views.login_page(settings, request.query_params.get("erro", "")))

    async def auth_start(request: Request) -> Response:
        if not (settings.google_client_id and settings.google_client_secret):
            return RedirectResponse("/entrar?erro=" + quote("Login ainda não configurado no servidor."), status_code=303)
        state = store.new_oauth_state()
        return RedirectResponse(google.authorize_url(settings, state), status_code=303)

    async def auth_callback(request: Request) -> Response:
        error = request.query_params.get("error")
        if error:
            return RedirectResponse("/entrar?erro=" + quote("Login cancelado."), status_code=303)
        state = request.query_params.get("state", "")
        if not store.consume_oauth_state(state, settings.oauth_state_ttl_s):
            return RedirectResponse("/entrar?erro=" + quote("Sessão de login expirada. Tente de novo."), status_code=303)
        code = request.query_params.get("code", "")
        if not code:
            return RedirectResponse("/entrar?erro=" + quote("O Google não devolveu a autorização."), status_code=303)
        try:
            token = await google.exchange_code(settings, code)
            info = await google.fetch_userinfo(token["access_token"])
        except google.GoogleError as exc:
            logger.warning("google login failed: %s", exc)
            return RedirectResponse("/entrar?erro=" + quote("Não foi possível entrar com o Google agora."), status_code=303)
        user = store.upsert_user(
            email=str(info.get("email", "")),
            name=str(info.get("name", "")),
            picture=str(info.get("picture", "")),
            google_sub=str(info.get("sub", "")),
        )
        return login_redirect(user)

    async def signout(request: Request) -> Response:
        token = request.cookies.get(COOKIE, "")
        if token:
            store.delete_session(token)
        response = RedirectResponse("/", status_code=303)
        response.delete_cookie(COOKIE, path="/")
        return response

    async def panel(request: Request) -> Response:
        user, redirect = require_user(request)
        if redirect:
            return redirect
        tenant = store.tenant_for_email(user["email"])
        return html(views.panel(user, tenant, settings, request.query_params.get("ok", "")))

    async def admin(request: Request) -> Response:
        user, denied = require_admin(request)
        if denied:
            return denied
        return html(views.admin_page(settings, store.list_users(), store.tenants(), request.query_params.get("ok", "")))

    async def admin_create_tenant(request: Request) -> Response:
        _user, denied = require_admin(request)
        if denied:
            return denied
        if not same_origin(request):
            return html(views.error_page("Origem inválida.", settings), status=403)
        form = await request.form()
        slug = str(form.get("slug") or "").strip().lower()
        email = str(form.get("email") or "").strip().lower()
        chosen = str(form.get("plan") or "creator")
        notes = str(form.get("notes") or "").strip()[:300]
        if not SLUG.match(slug) or slug in RESERVED:
            return html(views.error_page("Endereço inválido: use letras minúsculas, números e hífen (2 a 31).", settings), 400)
        if store.slug_taken(slug):
            return html(views.error_page(f"O endereço «{slug}» já está em uso.", settings), 400)
        if not EMAIL.match(email):
            return html(views.error_page("E-mail do cliente inválido.", settings), 400)
        if chosen not in PLANS:
            return html(views.error_page("Plano inexistente.", settings), 400)
        url = settings.tenant_url(slug)
        store.create_tenant(slug=slug, owner_email=email, plan=chosen, url=url, notes=notes)
        store.log("tenant_created", f"{slug} {email} {chosen}")
        message = quote(f"Cliente «{slug}» criado. Rode o provisionamento para colocar no ar.")
        return RedirectResponse(f"/admin?ok={message}", status_code=303)

    async def admin_tenant_status(request: Request) -> Response:
        _user, denied = require_admin(request)
        if denied:
            return denied
        if not same_origin(request):
            return html(views.error_page("Origem inválida.", settings), status=403)
        tenant_id = int(request.path_params["tenant_id"])
        form = await request.form()
        status = str(form.get("status") or "")
        if status not in ("pending", "active", "suspended"):
            return html(views.error_page("Estado inválido.", settings), 400)
        store.set_tenant_status(tenant_id, status)
        store.log("tenant_status", f"{tenant_id} {status}")
        return RedirectResponse("/admin?ok=" + quote("Estado atualizado."), status_code=303)

    async def healthz(request: Request) -> Response:
        return JSONResponse({"ok": True})

    routes = [
        Route("/", home),
        Route("/entrar", enter),
        Route("/auth/google", auth_start),
        Route("/auth/google/callback", auth_callback),
        Route("/sair", signout, methods=["POST"]),
        Route("/painel", panel),
        Route("/admin", admin),
        Route("/admin/tenants", admin_create_tenant, methods=["POST"]),
        Route("/admin/tenants/{tenant_id:int}/status", admin_tenant_status, methods=["POST"]),
        Route("/healthz", healthz),
    ]
    if settings.web_dist.is_dir():
        routes.append(Mount("/", StaticFiles(directory=str(settings.web_dist)), name="web"))
    app = Starlette(routes=routes)
    app.state.settings, app.state.store = settings, store
    return app


def build_from_env() -> tuple[Settings, Store, Starlette]:
    settings = Settings.from_env()
    settings.home.mkdir(parents=True, exist_ok=True)
    store = Store(settings.db_path)
    return settings, store, create_app(settings, store)


def main() -> int:
    import uvicorn

    settings, _store, app = build_from_env()
    host = os.environ.get("JHOW_SAAS_HOST", "127.0.0.1")
    port = int(os.environ.get("JHOW_SAAS_PORT", "8780"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logger.info("JHOW BOT SaaS em %s (base %s)", f"http://{host}:{port}", settings.base_url)
    uvicorn.run(app, host=host, port=port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
