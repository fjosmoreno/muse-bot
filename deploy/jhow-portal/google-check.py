#!/usr/bin/env python3
"""Diagnóstico da conexão Google de um cliente do portal JHOW (só leitura).

Roda no servidor, como root:

    python3 /opt/jhow/portal/google-check.py <email-do-cliente>

Ele não altera nada: lê o cliente OAuth do portal, acha o arquivo de credencial do cliente,
tenta renovar o token no Google e, se conseguir, faz uma chamada mínima ao Gmail. No fim, diz o que
aconteceu e o que fazer — sem imprimir token nem segredo.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_PORTAL = Path("/opt/jhow/portal")
TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_PROFILE = "https://gmail.googleapis.com/gmail/v1/users/me/profile"


def _fail(msg: str) -> int:
    print(f"FALHA: {msg}")
    return 1


def _client(portal_dir: Path) -> tuple[str, str, str]:
    path = portal_dir / "google-oauth.json"
    if not path.is_file():
        raise SystemExit(f"não achei {path} (o cliente OAuth do portal)")
    data = json.loads(path.read_text(encoding="utf-8"))
    client_id = str(data.get("client_id") or "").strip()
    secret = str(data.get("secret") or data.get("client_secret") or "").strip()
    if not client_id or not secret:
        raise SystemExit("google-oauth.json está sem client_id/secret")
    return client_id, secret, str(data.get("redirect_uri") or "https://jhowbot.com.br/auth/google/callback")


def _tenant_home(portal_dir: Path, email: str) -> Path:
    db = portal_dir / "portal.db"
    if not db.is_file():
        raise SystemExit(f"não achei {db} (o banco do portal)")
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT email, home FROM users WHERE lower(email)=?", (email.strip().lower(),)).fetchone()
    conn.close()
    if row is None:
        raise SystemExit(f"não achei a conta {email} no portal")
    return Path(row["home"])


def _credential_file(home: Path, email: str) -> Path:
    folder = home / ".google_workspace_mcp" / "credentials"
    if not folder.is_dir():
        raise SystemExit(f"o cliente ainda não conectou o Google (pasta {folder} não existe)")
    files = [p for p in folder.glob("*.json") if p.name != "oauth_states.json"]
    if not files:
        raise SystemExit(f"nenhuma credencial em {folder}")
    preferred = folder / f"{email.strip().lower()}.json"
    if preferred.is_file():
        return preferred
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0]


def _post_form(url: str, fields: dict[str, str], timeout: int = 20) -> tuple[int, dict]:
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8", "replace"))
        except ValueError:
            return exc.code, {"error": exc.reason}
    except Exception as exc:  # rede/DNS/TLS
        return 0, {"error": type(exc).__name__, "detail": str(exc)[:200]}


def _get(url: str, token: str, timeout: int = 20) -> tuple[int, dict]:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8", "replace"))
        except ValueError:
            return exc.code, {"error": exc.reason}
    except Exception as exc:
        return 0, {"error": type(exc).__name__, "detail": str(exc)[:200]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnóstico da conexão Google de um cliente JHOW")
    parser.add_argument("email", help="e-mail da conta no portal")
    parser.add_argument("--portal-dir", default=str(DEFAULT_PORTAL))
    parser.add_argument("--credential", help="caminho do arquivo de credencial (opcional)")
    args = parser.parse_args()

    portal_dir = Path(args.portal_dir)
    client_id, client_secret, redirect_uri = _client(portal_dir)
    home = _tenant_home(portal_dir, args.email)
    cred_path = Path(args.credential) if args.credential else _credential_file(home, args.email)

    try:
        cred = json.loads(cred_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return _fail(f"não consegui ler {cred_path}: {exc}")

    refresh = str(cred.get("refresh_token") or "").strip()
    scopes = cred.get("scopes") or cred.get("scope") or []
    expiry = str(cred.get("expiry") or "")
    print(f"portal:      {portal_dir}")
    print(f"redirect:    {redirect_uri}")
    print(f"cliente:     {args.email}")
    print(f"credencial:  {cred_path}")
    print(f"escopos:     {len(scopes) if isinstance(scopes, list) else 0}")
    print(f"expira em:   {expiry or '(sem data)'}")
    print(f"refresh:     {'presente' if refresh else 'AUSENTE'}")
    if not refresh:
        print("\nDIAGNÓSTICO: a credencial não tem refresh_token — o Google vai parar em 1 hora.")
        print("AÇÃO: no painel, /keys → 'Reconectar Google' (o portal pede consentimento de novo).")
        return 1

    status, payload = _post_form(TOKEN_URL, {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh,
        "grant_type": "refresh_token",
    })
    if status == 200 and payload.get("access_token"):
        print(f"\nrenovação:   OK (HTTP {status})")
        token = str(payload["access_token"])
        gstatus, gpayload = _get(GMAIL_PROFILE, token)
        if gstatus == 200:
            print(f"gmail:       OK — {gpayload.get('emailAddress', '?')} ({gpayload.get('messagesTotal', '?')} mensagens)")
            print("\nDIAGNÓSTICO: a conexão está VÁLIDA. Se o JHOW ainda não lê e-mail, o problema é no MCP do")
            print("tenant (config.yaml → google-workspace) ou no serviço do cliente, não no token.")
            return 0
        print(f"gmail:       HTTP {gstatus} — {str(gpayload)[:200]}")
        print("\nDIAGNÓSTICO: o token renova, mas o Gmail recusa a chamada (escopo removido ou API desligada).")
        print("AÇÃO: reconecte o Google em /keys para regerar os escopos.")
        return 1

    error = str(payload.get("error") or "?")
    detail = str(payload.get("error_description") or "")[:200]
    print(f"\nrenovação:   FALHOU (HTTP {status}) — {error}: {detail}")
    if error == "invalid_grant":
        print("\nDIAGNÓSTICO: o refresh_token foi invalidado (expirado, revogado ou senha alterada).")
        print("Causa mais comum: app OAuth em modo TESTE — o Google expira o refresh em 7 dias.")
        print("AÇÃO: /keys → 'Reconectar Google'. Para não repetir a cada 7 dias, publique o app OAuth")
        print("(Tela de consentimento → Em produção); escopos de Gmail/Drive exigem verificação do Google.")
    elif error == "invalid_client":
        print("\nDIAGNÓSTICO: o client_id/secret do portal não conferem (credencial trocada ou revogada).")
        print("AÇÃO: atualize /opt/jhow/portal/google-oauth.json com o JSON baixado no Google Cloud.")
    elif status == 0:
        print(f"\nDIAGNÓSTICO: não foi possível falar com o Google ({detail}). Verifique rede/DNS do servidor.")
    else:
        print("\nDIAGNÓSTICO: erro inesperado ao renovar. Guarde esta saída e verifique o app no Google Cloud.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
