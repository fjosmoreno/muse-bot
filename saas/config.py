"""Configuração da camada SaaS, lida do ambiente (nada de segredo no código)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _split(value: str) -> tuple[str, ...]:
    return tuple(item.strip().lower() for item in value.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    base_url: str = "http://127.0.0.1:8780"
    home: Path = field(default_factory=lambda: Path("saas-home"))
    google_client_id: str = ""
    google_client_secret: str = ""
    admin_emails: tuple[str, ...] = ()
    tenants_domain: str = "jhowbot.com.br"
    tenant_url_template: str = "https://{slug}.{domain}"
    web_dist: Path = field(default_factory=lambda: Path("web/dist"))
    session_days: int = 30
    oauth_state_ttl_s: int = 600

    @property
    def secure_cookies(self) -> bool:
        return self.base_url.startswith("https://")

    @property
    def db_path(self) -> Path:
        return self.home / "saas.db"

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        env = dict(os.environ if env is None else env)
        repo = Path(__file__).resolve().parent.parent
        home = Path(env.get("JHOW_SAAS_HOME", repo / "saas-home")).expanduser()
        dist = Path(env.get("JHOW_SAAS_WEB_DIST", repo / "web" / "dist")).expanduser()
        return cls(
            base_url=env.get("JHOW_SAAS_BASE_URL", "http://127.0.0.1:8780").rstrip("/"),
            home=home,
            google_client_id=env.get("JHOW_GOOGLE_CLIENT_ID", "").strip(),
            google_client_secret=env.get("JHOW_GOOGLE_CLIENT_SECRET", "").strip(),
            admin_emails=_split(env.get("JHOW_ADMIN_EMAILS", "")),
            tenants_domain=env.get("JHOW_TENANTS_DOMAIN", "jhowbot.com.br").strip().strip("."),
            tenant_url_template=env.get("JHOW_TENANT_URL_TEMPLATE", "https://{slug}.{domain}"),
            web_dist=dist,
            session_days=int(env.get("JHOW_SESSION_DAYS", "30") or 30),
            oauth_state_ttl_s=int(env.get("JHOW_OAUTH_STATE_TTL", "600") or 600),
        )

    def tenant_url(self, slug: str) -> str:
        return self.tenant_url_template.format(slug=slug, domain=self.tenants_domain)
