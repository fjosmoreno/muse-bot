"""HTML da camada SaaS: entrada, painel do cliente e painel do dono (sem dependência de template)."""

from __future__ import annotations

from html import escape
from typing import Any

from .config import Settings
from .plans import PLANS, plan

STYLE = """
:root{--bg:#0b0d0c;--card:#131714;--line:#243027;--fg:#eef3ee;--muted:#9aa89c;--green:#8bff3c}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(90rem 50rem at 70% -10%,#16251a 0%,var(--bg) 55%);
color:var(--fg);font:16px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--green)}.wrap{max-width:940px;margin:0 auto;padding:28px 20px 64px}
header.top{display:flex;align-items:center;gap:14px;padding:18px 0}
.logo{width:34px;height:34px;border-radius:10px;background:var(--green);display:grid;place-items:center;color:#08110a;font-weight:800}
.brand{font-weight:800;letter-spacing:.4px}.spacer{flex:1}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:20px;margin:14px 0}
h1{font-size:30px;line-height:1.15;margin:10px 0}h2{font-size:19px;margin:0 0 10px}
.muted{color:var(--muted)}.row{display:flex;gap:14px;flex-wrap:wrap}.grow{flex:1;min-width:220px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:46px;padding:0 20px;
border-radius:999px;border:1px solid var(--line);background:var(--green);color:#08110a;font-weight:700;
text-decoration:none;cursor:pointer;font-size:15px}.btn.ghost{background:transparent;color:var(--fg)}
.btn[disabled]{opacity:.45;pointer-events:none}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.6px}
input,select{background:#0d110e;border:1px solid var(--line);color:var(--fg);border-radius:12px;padding:11px 13px;font-size:15px;width:100%}
label{display:block;font-size:13px;color:var(--muted);margin:10px 0 4px}
.pill{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:3px 10px;font-size:12px;background:#1b241d;border:1px solid var(--line)}
.ok{color:var(--green)}.warn{color:#ffd166}.bad{color:#ff6b6b}
.steps{counter-reset:s;list-style:none;padding:0;margin:0}.steps li{display:flex;gap:12px;padding:12px 0;border-bottom:1px solid var(--line)}
.steps li:last-child{border-bottom:0}.dot{width:26px;height:26px;border-radius:50%;display:grid;place-items:center;background:#1b241d;border:1px solid var(--line);font-size:13px;flex:0 0 auto}
.dot.done{background:var(--green);color:#08110a;border-color:var(--green)}
code{background:#0d110e;border:1px solid var(--line);border-radius:8px;padding:2px 6px;font-size:13px}
pre{background:#0d110e;border:1px solid var(--line);border-radius:12px;padding:12px;overflow:auto;font-size:13px}
.flash{border:1px solid var(--green);background:#152013;border-radius:12px;padding:10px 14px;margin:12px 0}
footer{margin-top:26px;color:var(--muted);font-size:13px}
"""


def page(title: str, body: str, *, user: dict[str, Any] | None = None, settings: Settings | None = None) -> str:
    who = ""
    if user:
        who = (
            f"<span class='muted'>{escape(user['email'])}</span> "
            "<form method='post' action='/sair' style='display:inline'>"
            "<button class='btn ghost' style='min-height:34px;padding:0 14px;font-size:13px'>Sair</button></form>"
        )
    admin_link = ""
    if settings and user and user.get("email", "").lower() in settings.admin_emails:
        admin_link = "<a class='muted' href='/admin' style='font-size:13px'>Painel do dono</a>"
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · JHOW BOT</title><style>{STYLE}</style></head>
<body><div class="wrap">
<header class="top"><span class="logo">J</span><span class="brand">JHOW BOT</span>
<span class="spacer"></span>{admin_link} {who}</header>
{body}
<footer>JHOW BOT · jhowbot.com.br · seus dados ficam no seu espaço, separado de todos os outros.</footer>
</div></body></html>"""


def fallback_landing() -> str:
    plans_html = "".join(
        f"<div class='card grow'><div class='pill'>{escape(p['name'])}</div>"
        f"<h2 style='margin-top:12px'>{escape(p['price'])}</h2>"
        f"<p class='muted' style='margin:0'>{escape(p['note'])}</p></div>"
        for p in PLANS.values()
    )
    return f"""
<h1>Um parceiro de IA que trabalha com você,<br>não só conversa.</h1>
<p class="muted" style="max-width:600px">O JHOW BOT organiza, pesquisa, executa e lembra — no seu espaço,
com as suas chaves de IA. Cadastre-se com o Google e comece em minutos.</p>
<p><a class="btn" href="/entrar">Entrar com Google</a>
<a class="btn ghost" href="/#planos" style="margin-left:8px">Ver planos</a></p>
<div class="row" id="planos">{plans_html}</div>
"""


def login_page(settings: Settings, error: str = "") -> str:
    configured = bool(settings.google_client_id and settings.google_client_secret)
    flash = f"<div class='flash bad'>{escape(error)}</div>" if error else ""
    if not configured:
        body = f"""
<h1>Login com Google</h1>
{flash}
<div class="card"><p>O login ainda não está configurado neste servidor.</p>
<p class="muted">Falta criar a credencial no Google Cloud e preencher
<code>JHOW_GOOGLE_CLIENT_ID</code> e <code>JHOW_GOOGLE_CLIENT_SECRET</code>.</p></div>"""
        return page("Entrar", body, settings=settings)
    body = f"""
<h1>Entrar no JHOW BOT</h1>
{flash}
<div class="card">
<p>Use sua conta Google. É com ela que você entra, escolhe o plano e recebe o endereço do seu JHOW.</p>
<p><a class="btn" href="/auth/google">Continuar com Google</a></p>
<p class="muted" style="font-size:13px">Pedimos apenas seu nome, e-mail e foto. Nada de e-mail, agenda ou arquivos
sem você autorizar depois, dentro do painel.</p>
</div>"""
    return page("Entrar", body, settings=settings)


def panel(user: dict[str, Any], tenant: dict[str, Any] | None, settings: Settings, message: str = "") -> str:
    p = plan(user.get("plan") or "free")
    status = (tenant or {}).get("status", "")
    status_label = {"pending": "<span class='warn'>preparando</span>", "active": "<span class='ok'>no ar</span>",
                    "suspended": "<span class='bad'>suspenso</span>"}.get(status, "<span class='muted'>não criado</span>")
    url = (tenant or {}).get("url") or ""
    open_btn = (f"<a class='btn' href='{escape(url)}' target='_blank' rel='noreferrer'>Abrir meu JHOW</a>"
                if status == "active" and url else "<button class='btn' disabled>Abrir meu JHOW</button>")
    flash = f"<div class='flash'>{escape(message)}</div>" if message else ""
    steps = [
        ("Conta criada", True, ""),
        ("Entrar com Google", True, ""),
        ("Escolher o plano", bool(user.get("plan") and user["plan"] != "free"),
         "O plano Grátis já está ativo; a troca automática chega com a cobrança."),
        ("Seu JHOW ficar pronto", status == "active",
         "Enquanto preparamos, você recebe o endereço aqui." if status != "active" else ""),
        ("Conectar o celular", False, "Depois de aberto, o app mostra o QR code de conexão."),
        ("Conectar e-mail, agenda e Drive", False, "Chega junto com a autorização do Google (próxima etapa)."),
    ]
    steps_html = "".join(
        f"<li><span class='dot {'done' if done else ''}'>{'✓' if done else i + 1}</span>"
        f"<div><strong>{escape(title)}</strong>"
        + (f"<div class='muted' style='font-size:13px'>{escape(note)}</div>" if note else "")
        + "</div></li>"
        for i, (title, done, note) in enumerate(steps)
    )
    body = f"""
<h1>Olá, {escape((user.get('name') or user['email']).split()[0])}.</h1>
{flash}
<div class="row">
  <div class="card grow"><div class="muted" style="font-size:13px">Seu plano</div>
    <h2 style="margin:6px 0">{escape(p['name'])} <span class="muted" style="font-size:14px">{escape(p['price'])}</span></h2>
    <p class="muted" style="margin:0 0 12px">{escape(p['note'])}</p>
    <div class="muted" style="font-size:13px">Chaves de IA: <strong>suas</strong> (você conecta no primeiro acesso).</div>
  </div>
  <div class="card grow"><div class="muted" style="font-size:13px">Seu servidor</div>
    <h2 style="margin:6px 0">{status_label}</h2>
    <div class="muted" style="font-size:13px">{escape(url) if url else "Ainda não criado"}</div>
    <p style="margin-top:14px">{open_btn}</p>
  </div>
</div>
<div class="card"><h2>Primeiros passos</h2><ul class="steps">{steps_html}</ul></div>
{_plans_block(user, settings)}
"""
    return page("Painel", body, user=user, settings=settings)


def _plans_block(user: dict[str, Any], settings: Settings) -> str:
    cards = []
    for key, item in PLANS.items():
        current = (user.get("plan") or "free") == key
        button = ("<span class='pill ok'>seu plano</span>" if current
                  else "<button class='btn ghost' disabled>Trocar (em breve)</button>")
        cards.append(
            f"<div class='card grow'><div class='pill'>{escape(item['name'])}</div>"
            f"<h2 style='margin-top:12px'>{escape(item['price'])}</h2>"
            f"<p class='muted' style='margin:0 0 14px'>{escape(item['note'])}</p>{button}</div>"
        )
    return "<h2 style='margin-top:26px'>Planos</h2><div class='row'>" + "".join(cards) + "</div>"


def admin_page(settings: Settings, users: list[dict[str, Any]], tenants: list[dict[str, Any]],
               message: str = "") -> str:
    flash = f"<div class='flash'>{escape(message)}</div>" if message else ""
    plans = "".join(f"<option value='{k}'>{escape(v['name'])}</option>" for k, v in PLANS.items())
    tenant_rows = "".join(
        f"<tr><td><strong>{escape(t['slug'])}</strong></td><td>{escape(t['owner_email'])}</td>"
        f"<td>{escape(t['plan'])}</td><td>{escape(t['status'])}</td>"
        f"<td>{escape(t['url'])}</td>"
        f"<td><form method='post' action='/admin/tenants/{t['id']}/status' style='display:flex;gap:6px'>"
        f"<select name='status' style='width:auto'>"
        + "".join(f"<option value='{s}'{' selected' if s == t['status'] else ''}>{s}</option>"
                  for s in ("pending", "active", "suspended"))
        + "</select><button class='btn ghost' style='min-height:34px;padding:0 12px;font-size:13px'>Salvar</button>"
        "</form></td></tr>"
        for t in tenants
    ) or "<tr><td colspan='6' class='muted'>Nenhum cliente ainda.</td></tr>"
    user_rows = "".join(
        f"<tr><td>{escape(u['email'])}</td><td>{escape(u['name'])}</td><td>{escape(u['plan'])}</td>"
        f"<td>{escape(str(u.get('last_login_at') or ''))[:10]}</td></tr>"
        for u in users
    ) or "<tr><td colspan='4' class='muted'>Ninguém entrou ainda.</td></tr>"
    body = f"""
<h1>Painel do dono</h1>
{flash}
<div class="card"><h2>Criar o JHOW de um cliente</h2>
<form method="post" action="/admin/tenants">
<div class="row">
  <div class="grow"><label>Endereço (sem o domínio)</label><input name="slug" placeholder="maria" required></div>
  <div class="grow"><label>E-mail do cliente</label><input name="email" type="email" placeholder="maria@gmail.com" required></div>
  <div class="grow"><label>Plano</label><select name="plan">{plans}</select></div>
</div>
<label>Observação (opcional)</label><input name="notes" placeholder="indicação, data, etc.">
<p style="margin-top:14px"><button class="btn">Criar cliente</button></p>
</form>
<p class="muted" style="font-size:13px">Criar aqui só registra o cliente e reserva o endereço. O servidor dele é
colocado no ar com o comando abaixo, no servidor de vocês.</p>
</div>
<div class="card"><h2>Clientes</h2>
<table><thead><tr><th>Endereço</th><th>E-mail</th><th>Plano</th><th>Estado</th><th>URL</th><th></th></tr></thead>
<tbody>{tenant_rows}</tbody></table>
<pre>saas/bin/provision-tenant.sh &lt;slug&gt; &lt;plano&gt;</pre>
</div>
<div class="card"><h2>Contas</h2>
<table><thead><tr><th>E-mail</th><th>Nome</th><th>Plano</th><th>Último acesso</th></tr></thead>
<tbody>{user_rows}</tbody></table>
</div>
"""
    return page("Painel do dono", body, settings=settings)


def error_page(message: str, settings: Settings | None = None, status: int = 400) -> str:
    return page("Ops", f"<h1>Não deu certo</h1><div class='card'><p>{escape(message)}</p>"
                       "<p><a class='btn ghost' href='/painel'>Voltar ao painel</a></p></div>", settings=settings)
