"""Login com Google (OAuth 2.0 / OpenID Connect), só o necessário para identificar a conta."""

from __future__ import annotations

from urllib.parse import urlencode

import httpx

from .config import Settings

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
USERINFO = "https://openidconnect.googleapis.com/v1/userinfo"
SCOPES = ("openid", "email", "profile")


class GoogleError(RuntimeError):
    pass


def redirect_uri(settings: Settings) -> str:
    return f"{settings.base_url}/auth/google/callback"


def authorize_url(settings: Settings, state: str) -> str:
    query = {
        "client_id": settings.google_client_id,
        "redirect_uri": redirect_uri(settings),
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return f"{AUTHORIZE}?{urlencode(query)}"


async def exchange_code(settings: Settings, code: str) -> dict:
    data = {
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri(settings),
    }
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(TOKEN, data=data)
    if response.status_code != 200:
        raise GoogleError(f"token: HTTP {response.status_code} {response.text[:200]}")
    payload = response.json()
    if not payload.get("access_token"):
        raise GoogleError("token: resposta sem access_token")
    return payload


async def fetch_userinfo(access_token: str) -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(USERINFO, headers={"Authorization": f"Bearer {access_token}"})
    if response.status_code != 200:
        raise GoogleError(f"userinfo: HTTP {response.status_code} {response.text[:200]}")
    data = response.json()
    if not data.get("email"):
        raise GoogleError("userinfo: conta sem e-mail")
    return data
