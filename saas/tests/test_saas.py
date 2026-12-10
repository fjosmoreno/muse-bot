"""Porta de entrada do JHOW BOT: login com Google, painel do cliente e painel do dono."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

from starlette.testclient import TestClient

from saas import google, views
from saas.app import COOKIE, create_app
from saas.config import Settings
from saas.db import Store


def make(tmp: Path, *, google_ready: bool = True, admins: tuple[str, ...] = ("dono@example.invalid",)):
    settings = Settings(
        base_url="http://127.0.0.1:8780",
        home=tmp,
        google_client_id="test-client" if google_ready else "",
        google_client_secret="test-secret" if google_ready else "",
        admin_emails=admins,
        tenants_domain="jhowbot.com.br",
        web_dist=tmp / "no-dist",
    )
    store = Store(settings.db_path)
    return settings, store, create_app(settings, store)


class SaasAuthTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="jhow-saas-")
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def login(self, client: TestClient, email: str = "ana@example.invalid", name: str = "Ana"):
        start = client.get("/auth/google", follow_redirects=False)
        self.assertEqual(start.status_code, 303)
        state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
        with mock.patch.object(google, "exchange_code", mock.AsyncMock(return_value={"access_token": "tok"})), \
             mock.patch.object(google, "fetch_userinfo", mock.AsyncMock(return_value={
                 "email": email, "name": name, "picture": "", "sub": f"sub-{email}"})):
            done = client.get(f"/auth/google/callback?state={state}&code=abc", follow_redirects=False)
        self.assertEqual(done.status_code, 303)
        self.assertEqual(done.headers["location"], "/painel")
        self.assertIn(COOKIE, client.cookies)
        return done

    def test_home_falls_back_to_landing_when_the_built_site_is_missing(self):
        _s, _store, app = make(self.tmp)
        with TestClient(app) as client:
            response = client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("JHOW BOT", response.text)
        self.assertIn("/entrar", response.text)

    def test_login_is_closed_until_the_google_credential_exists(self):
        _s, _store, app = make(self.tmp, google_ready=False)
        with TestClient(app) as client:
            page = client.get("/entrar")
            self.assertEqual(page.status_code, 200)
            self.assertIn("ainda não está configurado", page.text)
            start = client.get("/auth/google", follow_redirects=False)
        self.assertIn("/entrar?erro=", start.headers["location"])

    def test_google_login_creates_the_account_and_a_session(self):
        _s, store, app = make(self.tmp)
        with TestClient(app) as client:
            self.login(client, "ana@example.invalid", "Ana Souza")
            panel = client.get("/painel")
        self.assertEqual(panel.status_code, 200)
        self.assertIn("ana@example.invalid", panel.text)
        self.assertIn("Grátis", panel.text)
        self.assertEqual(store.user_by_email("ana@example.invalid")["name"], "Ana Souza")

    def test_panel_requires_login_and_signout_closes_it(self):
        _s, _store, app = make(self.tmp)
        with TestClient(app) as client:
            anonymous = client.get("/painel", follow_redirects=False)
            self.assertEqual(anonymous.status_code, 303)
            self.assertEqual(anonymous.headers["location"], "/entrar")
            self.login(client)
            self.assertEqual(client.get("/painel").status_code, 200)
            out = client.post("/sair", follow_redirects=False)
            self.assertEqual(out.status_code, 303)
            self.assertEqual(client.get("/painel", follow_redirects=False).status_code, 303)

    def test_the_login_state_can_only_be_used_once(self):
        _s, _store, app = make(self.tmp)
        with TestClient(app) as client:
            start = client.get("/auth/google", follow_redirects=False)
            state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
            with mock.patch.object(google, "exchange_code", mock.AsyncMock(return_value={"access_token": "t"})), \
                 mock.patch.object(google, "fetch_userinfo", mock.AsyncMock(return_value={
                     "email": "ana@example.invalid", "name": "Ana", "picture": "", "sub": "s"})):
                first = client.get(f"/auth/google/callback?state={state}&code=abc", follow_redirects=False)
                second = client.get(f"/auth/google/callback?state={state}&code=abc", follow_redirects=False)
        self.assertEqual(first.status_code, 303)
        self.assertIn("erro=", second.headers["location"])

    def test_a_cancelled_login_returns_to_the_form(self):
        _s, _store, app = make(self.tmp)
        with TestClient(app) as client:
            response = client.get("/auth/google/callback?error=access_denied", follow_redirects=False)
        self.assertIn("/entrar?erro=", response.headers["location"])


class SaasAdminTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="jhow-saas-admin-")
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.settings, self.store, self.app = make(self.tmp)

    def login(self, client: TestClient, email: str):
        with mock.patch.object(google, "exchange_code", mock.AsyncMock(return_value={"access_token": "tok"})), \
             mock.patch.object(google, "fetch_userinfo", mock.AsyncMock(return_value={
                 "email": email, "name": email.split("@")[0], "picture": "", "sub": email})):
            start = client.get("/auth/google", follow_redirects=False)
            state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
            client.get(f"/auth/google/callback?state={state}&code=abc", follow_redirects=False)

    def test_only_the_owner_email_opens_the_admin_panel(self):
        with TestClient(self.app) as client:
            self.login(client, "ana@example.invalid")
            self.assertEqual(client.get("/admin").status_code, 403)
            self.login(client, "dono@example.invalid")
            panel = client.get("/admin")
        self.assertEqual(panel.status_code, 200)
        self.assertIn("Painel do dono", panel.text)

    def test_the_owner_creates_a_client_and_the_panel_points_to_its_server(self):
        with TestClient(self.app) as client:
            self.login(client, "dono@example.invalid")
            created = client.post("/admin/tenants", data={
                "slug": "maria", "email": "maria@example.invalid", "plan": "creator", "notes": "indicação"}, 
                follow_redirects=False)
            self.assertEqual(created.status_code, 303)
            tenant = self.store.tenant_for_email("maria@example.invalid")
            self.assertEqual(tenant["slug"], "maria")
            self.assertEqual(tenant["url"], "https://maria.jhowbot.com.br")
            self.assertEqual(tenant["status"], "pending")

            self.login(client, "maria@example.invalid")
            panel = client.get("/painel")
            self.assertIn("https://maria.jhowbot.com.br", panel.text)
            self.assertIn("preparando", panel.text)

            self.store.set_tenant_status(tenant["id"], "active")
            panel = client.get("/painel")
            self.assertIn("no ar", panel.text)
            self.assertIn("Abrir meu JHOW", panel.text)

    def test_slug_email_and_plan_are_validated(self):
        with TestClient(self.app) as client:
            self.login(client, "dono@example.invalid")
            for data, needle in (
                ({"slug": "www", "email": "a@b.co", "plan": "creator"}, "inválido"),
                ({"slug": "9maria", "email": "a@b.co", "plan": "creator"}, "inválido"),
                ({"slug": "ma_ria", "email": "a@b.co", "plan": "creator"}, "inválido"),
                ({"slug": "maria", "email": "sem-arroba", "plan": "creator"}, "inválido"),
                ({"slug": "maria", "email": "a@b.co", "plan": "ouro"}, "inexistente"),
            ):
                response = client.post("/admin/tenants", data=data)
                self.assertEqual(response.status_code, 400, data)
                self.assertIn(needle, response.text)
            self.store.create_tenant(slug="maria", owner_email="m@example.invalid", plan="creator",
                                     url="https://maria.jhowbot.com.br")
            repeated = client.post("/admin/tenants", data={"slug": "maria", "email": "a@b.co", "plan": "creator"})
            self.assertEqual(repeated.status_code, 400)
            self.assertIn("já está em uso", repeated.text)

    def test_status_change_requires_the_owner(self):
        tenant = self.store.create_tenant(slug="joao", owner_email="joao@example.invalid", plan="free",
                                          url="https://joao.jhowbot.com.br")
        with TestClient(self.app) as client:
            self.login(client, "ana@example.invalid")
            blocked = client.post(f"/admin/tenants/{tenant['id']}/status", data={"status": "active"})
            self.assertEqual(blocked.status_code, 403)
            self.login(client, "dono@example.invalid")
            done = client.post(f"/admin/tenants/{tenant['id']}/status", data={"status": "active"},
                               follow_redirects=False)
        self.assertEqual(done.status_code, 303)
        self.assertEqual(self.store.tenant_for_email("joao@example.invalid")["status"], "active")

    def test_foreign_origin_is_refused_on_posts(self):
        with TestClient(self.app) as client:
            self.login(client, "dono@example.invalid")
            response = client.post("/admin/tenants", data={"slug": "x1", "email": "a@b.co", "plan": "free"},
                                   headers={"origin": "https://evil.example"})
        self.assertEqual(response.status_code, 403)


class SaasPagesTest(unittest.TestCase):
    def test_healthz(self):
        with tempfile.TemporaryDirectory() as tmp:
            _s, _store, app = make(Path(tmp))
            with TestClient(app) as client:
                self.assertEqual(client.get("/healthz").json(), {"ok": True})

    def test_plan_copy_is_in_brazilian_portuguese(self):
        from saas.plans import PLANS
        self.assertEqual(set(PLANS), {"free", "creator", "pro"})
        self.assertIn("R$ 49", PLANS["creator"]["price"])


if __name__ == "__main__":
    unittest.main()
