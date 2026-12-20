"""The small public page used by an invited person.

It is intentionally self-contained: no build step, no access to the main app,
no sidebar and no settings.  The page talks only to the ``/equipe/api`` routes,
which are scoped to one shared chat.
"""

from __future__ import annotations

TEAM_PAGE_HTML = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex,nofollow">
<meta name="theme-color" content="#f4eee3">
<title>Jhow — espaço compartilhado</title>
<style>
:root{--paper:#f4eee3;--ink:#0b0b0b;--muted:#5b554b;--lime:#c8ff3d;--orange:#ff6a1a;--line:#0b0b0b;--soft:#fff;--danger:#a52c19}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.45 "Space Grotesk",system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.wrap{width:min(820px,100%);margin:0 auto;padding:22px 16px calc(24px + env(safe-area-inset-bottom))}
header{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:2px 0 18px}
.brand{font:900 26px/1 system-ui,sans-serif;letter-spacing:-.07em}
.brand span{color:var(--orange)}
.tag{font:700 10px/1.2 ui-monospace,monospace;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);text-align:right}
.card{background:var(--soft);border:3px solid var(--line);border-radius:20px;box-shadow:8px 8px 0 var(--line);padding:22px}
h1{font:800 clamp(26px,5vw,40px)/1.05 system-ui,sans-serif;letter-spacing:-.045em;margin:0 0 10px}
p{margin:8px 0}
.muted{color:var(--muted);font-size:14px}
label{display:block;font-size:13px;font-weight:700;margin:16px 0 6px}
input,textarea{width:100%;border:2px solid var(--line);border-radius:12px;background:var(--paper);color:var(--ink);padding:12px;font:inherit}
textarea{resize:vertical;min-height:64px;max-height:30vh}
button{border:3px solid var(--line);border-radius:12px;background:var(--lime);color:var(--ink);font-family:inherit;font-size:15px;font-weight:700;line-height:1.1;padding:12px 16px;cursor:pointer;box-shadow:3px 3px 0 var(--line)}
button:active{transform:translate(2px,2px);box-shadow:1px 1px 0 var(--line)}
button:disabled{opacity:.45;cursor:wait}
button.ghost{background:transparent;box-shadow:none;border-width:2px;font-size:13px;padding:9px 12px}
.error{color:var(--danger);font-weight:700;min-height:1.2em}
.chat{padding:16px}
.chatHead{display:flex;align-items:flex-start;justify-content:space-between;gap:10px}
.chatHead h1{margin:0}
.messages{display:flex;flex-direction:column;gap:10px;min-height:150px;max-height:56vh;overflow:auto;padding:14px 4px 8px}
.msg{max-width:88%;border-radius:16px;padding:10px 12px;white-space:pre-wrap;overflow-wrap:anywhere;border:2px solid transparent}
.msg .who{display:block;font:700 10px/1.2 ui-monospace,monospace;letter-spacing:.08em;text-transform:uppercase;opacity:.65;margin-bottom:5px}
.msg.guest{align-self:flex-end;background:var(--ink);color:var(--paper);border-color:var(--ink)}
.msg.owner{align-self:flex-start;background:var(--paper);border-color:var(--line)}
.msg.assistant{align-self:flex-start;background:#fff;border-color:var(--line)}
.msg.assistant .who{color:var(--orange);opacity:1}
.thinking{font:600 13px/1.3 ui-monospace,monospace;color:var(--muted);padding:6px 4px 10px}
form{display:flex;gap:8px;align-items:flex-end;border-top:2px solid var(--line);padding-top:12px;margin-top:6px}
form textarea{flex:1}
form button{flex:0 0 auto;min-height:50px}
.notice h1{font-size:30px}
a.link{color:var(--ink);font-weight:700}
.small{font-size:12px;color:var(--muted)}
@media(max-width:520px){.card{padding:18px;box-shadow:5px 5px 0 var(--line)}.msg{max-width:94%}.wrap{padding-top:16px}}
@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important}}
</style>
</head>
<body>
<main class="wrap">
  <header>
    <div class="brand">JHOW<span>.</span></div>
    <div class="tag">Espaço<br>compartilhado</div>
  </header>

  <section id="loading" class="card muted">Carregando…</section>

  <section id="invite" class="card" hidden>
    <h1 id="inviteTitle"></h1>
    <p id="inviteMeta" class="muted"></p>
    <label for="inviteEmail">E-mail convidado</label>
    <input id="inviteEmail" type="email" autocomplete="email" required>
    <p id="inviteError" class="error" role="alert"></p>
    <button id="acceptBtn" type="button">Aceitar convite</button>
    <p class="small">Ao aceitar, você entra apenas neste espaço compartilhado. As outras conversas do Jhow continuam privadas.</p>
  </section>

  <section id="chat" class="card chat" hidden>
    <div class="chatHead">
      <h1 id="chatTitle"></h1>
      <button id="leaveBtn" class="ghost" type="button">Sair do espaço</button>
    </div>
    <p id="chatMeta" class="muted"></p>
    <div id="messages" class="messages" role="log" aria-live="polite" aria-label="Conversa do espaço compartilhado"></div>
    <div id="thinking" class="thinking" hidden>Jhow está pensando…</div>
    <form id="sendForm">
      <textarea id="messageInput" aria-label="Mensagem para o Jhow" placeholder="Escreva para o Jhow…" maxlength="4000" rows="2"></textarea>
      <button id="sendBtn" type="submit">Enviar</button>
    </form>
    <p id="chatError" class="error" role="alert"></p>
  </section>

  <section id="notice" class="card notice" hidden>
    <h1 id="noticeTitle"></h1>
    <p id="noticeText" class="muted"></p>
  </section>
</main>
<script>
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var T = new URLSearchParams(location.search).get("t") || "";
  function withT(url) {
    if (!T) return url;
    return url + (url.indexOf("?") >= 0 ? "&" : "?") + "t=" + encodeURIComponent(T);
  }
  function show(el) {
    ["loading", "invite", "chat", "notice"].forEach(function (id) {
      var node = $(id);
      if (node) node.hidden = id !== el;
    });
  }
  function notice(title, text) {
    $("noticeTitle").textContent = title;
    $("noticeText").textContent = text;
    show("notice");
  }
  function api(path, options) {
    options = options || {};
    var headers = Object.assign({}, options.headers || {});
    if (options.body) headers["Content-Type"] = "application/json";
    return fetch(withT(path), Object.assign({}, options, { headers: headers, credentials: "same-origin" }))
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          if (!res.ok) {
            var err = new Error(data.error || "Não foi possível concluir a solicitação.");
            err.status = res.status;
            err.code = data.code || "";
            throw err;
          }
          return data;
        });
      });
  }
  function storageKey(spaceId) { return "jhow.team." + spaceId; }
  function fmtWhen(ms) {
    if (!ms) return "";
    try { return new Date(ms).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }); }
    catch (e) { return ""; }
  }

  var parts = location.pathname.split("/").filter(Boolean);
  var inviteToken = parts[0] === "equipe" && parts[1] === "convite" && parts[2] ? decodeURIComponent(parts[2]) : "";
  var spaceId = parts[0] === "equipe" && parts[1] === "espaco" && parts[2] ? decodeURIComponent(parts[2]) : "";

  // These assignments must run before the initial dispatch: startChat() sets
  // token, so declaring/resetting it after the call would erase the credential
  // before the second poll.
  var pollTimer = null;
  var lastCount = -1;
  var lastRevision = "";
  var token = "";
  var sending = false;

  if (inviteToken) startInvite();
  else if (spaceId) startChat();
  else {
    $("loading").hidden = true;
    notice("Abra o convite", "Use o link que você recebeu por e-mail para aceitar o convite e entrar no espaço compartilhado.");
  }

  function startInvite() {
    $("loading").hidden = false;
    show("loading");
    api("/equipe/api/invite/" + encodeURIComponent(inviteToken)).then(function (info) {
      if (info.accepted) {
        var saved = localStorage.getItem(storageKey(info.space_id));
        if (saved) {
          var target = "/equipe/espaco/" + encodeURIComponent(info.space_id);
          if (T) target += "?t=" + encodeURIComponent(T);
          location.replace(target);
          return;
        }
      }
      $("inviteTitle").textContent = info.title || "Espaço compartilhado";
      $("inviteMeta").textContent = info.accepted
        ? "Este convite já foi aceito. Entre novamente neste navegador para recuperar o acesso."
        : (info.inviter ? info.inviter + " compartilhou este espaço com você." : "Você foi convidado para este espaço.");
      $("inviteEmail").value = info.email || "";
      $("acceptBtn").textContent = info.accepted ? "Entrar novamente no espaço" : "Aceitar convite";
      show("invite");
      $("acceptBtn").onclick = function () {
        var email = $("inviteEmail").value.trim();
        $("inviteError").textContent = "";
        $("acceptBtn").disabled = true;
        api("/equipe/api/accept", {
          method: "POST",
          body: JSON.stringify({ token: inviteToken, email: email })
        }).then(function (res) {
          localStorage.setItem(storageKey(res.space_id), res.guest_token);
          var next = "/equipe/espaco/" + encodeURIComponent(res.space_id);
          if (T) next += "?t=" + encodeURIComponent(T);
          location.replace(next);
        }).catch(function (err) {
          $("inviteError").textContent = err.message;
          $("acceptBtn").disabled = false;
        });
      };
    }).catch(function (err) {
      show("loading");
      $("loading").hidden = true;
      notice("Convite indisponível", err.message);
    });
  }

  function startChat() {
    token = localStorage.getItem(storageKey(spaceId)) || "";
    // A logged-in portal guest is authenticated by the portal session cookie;
    // a local guest token is optional.  The API returns 401 if neither matches.
    show("loading");
    poll();
  }

  function clearTimer() {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
  }

  function fail(err) {
    clearTimer();
    if (err && (err.status === 401 || err.status === 403 || err.status === 404)) {
      localStorage.removeItem(storageKey(spaceId));
      notice("Acesso indisponível", "Este acesso não está mais válido. Abra novamente o link do convite que você recebeu ou peça um novo convite a quem compartilhou o espaço.");
    } else {
      var message = (err && err.message) || "Falha de conexão. Tentando novamente…";
      if ($("chat").hidden) {
        notice("Não foi possível conectar", message);
      } else {
        $("chatError").textContent = message;
      }
      schedule(3000);
    }
  }

  function schedule(ms) {
    clearTimer();
    pollTimer = setTimeout(poll, ms);
  }

  function poll() {
    if (document.hidden) { schedule(5000); return; }
    api("/equipe/api/space/" + encodeURIComponent(spaceId) + "/thread", {
      headers: { Authorization: "Bearer " + token }
    }).then(function (data) {
      $("chatError").textContent = "";
      $("chatTitle").textContent = data.title || "Espaço compartilhado";
      $("chatMeta").textContent = "Conversa compartilhada" + (data.owner_label ? " com " + data.owner_label : "") + ". O Jhow responde aqui em modo equipe.";
      if (data.revision !== lastRevision) {
        renderMessages(data);
        lastRevision = data.revision || "";
      } else {
        $("thinking").hidden = !data.active;
        $("sendBtn").disabled = sending;
      }
      show("chat");
      schedule(1500);
    }).catch(function (err) { fail(err); });
  }

  function renderMessages(data) {
    var list = data.messages || [];
    var box = $("messages");
    var nearBottom = (box.scrollHeight - box.scrollTop - box.clientHeight) < 80;
    var changed = list.length !== lastCount;
    box.replaceChildren();
    list.forEach(function (item) {
      var row = document.createElement("div");
      var author = item.author === "assistant" ? "assistant" : (item.author === "guest" ? "guest" : "owner");
      row.className = "msg " + author;
      var who = document.createElement("span");
      who.className = "who";
      who.textContent = author === "assistant" ? "Jhow" : (author === "guest" ? "Você" : (data.owner_label || "Anfitrião"));
      var body = document.createElement("span");
      body.textContent = item.text || "";
      row.appendChild(who);
      row.appendChild(body);
      if (item.at) row.title = fmtWhen(item.at);
      box.appendChild(row);
    });
    if (changed || nearBottom) box.scrollTop = box.scrollHeight;
    lastCount = list.length;
    $("thinking").hidden = !data.active;
    $("sendBtn").disabled = sending;
  }

  $("sendForm").addEventListener("submit", function (event) {
    event.preventDefault();
    if (sending) return;
    var input = $("messageInput");
    var text = input.value.trim();
    if (!text) return;
    if (text.charAt(0) === "/") {
      $("chatError").textContent = "Neste espaço compartilhado, mensagens que começam com / não são executadas.";
      return;
    }
    sending = true;
    $("sendBtn").disabled = true;
    $("chatError").textContent = "";
    api("/equipe/api/space/" + encodeURIComponent(spaceId) + "/message", {
      method: "POST",
      headers: { Authorization: "Bearer " + token },
      body: JSON.stringify({ text: text })
    }).then(function () {
      input.value = "";
      sending = false;
      schedule(300);
    }).catch(function (err) {
      sending = false;
      $("sendBtn").disabled = false;
      fail(err);
    });
  });

  $("leaveBtn").addEventListener("click", function () {
    localStorage.removeItem(storageKey(spaceId));
    clearTimer();
    notice("Você saiu deste dispositivo", "Para entrar de novo, abra o link do convite ou peça um novo convite a quem compartilhou o espaço.");
  });

  if (spaceId) {
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && token) { clearTimer(); poll(); }
    });
  }
})();
</script>
</body>
</html>
"""
