# Portal beta — o SaaS que já existe

O JHOW já tem a porta de entrada em **jhowbot.com.br**: `deploy/jhow-portal/portal.py` (rodando em
`/opt/jhow/portal`, app em `/opt/jhow/app`). Ele **não** é um protótipo — já faz o caminho inteiro:

| O que já funciona | Como |
|---|---|
| Site | `/` serve a home atual (`web/dist/home.html`) |
| Convite | `/admin` (dono) cria o workspace **e** o link `/convite/<token>`; o convidado define a senha |
| Login | e-mail + senha (`/entrar`), link mágico (`/auth/token/<token>`), sessão de 7 dias |
| Isolamento | cada conta tem usuário Linux, home `/var/lib/jhow-betaN`, serviço `systemd jhow-betaN`, porta 8780+, cota de disco (`JHOW_STORAGE_QUOTA_MB`) e navegador próprio |
| Proxy | todo `https://jhowbot.com.br/*` (HTTP e WebSocket) vai para o JHOW da conta; pareamento automático no primeiro acesso |
| Google | OAuth com Gmail, Agenda, Drive, Sheets e Tasks; token gravado no MCP do tenant; **a conta conectada é fixada** (o modelo não escolhe e-mail) e o status aparece no painel |
| Chaves de IA | `/keys`: o cliente traz a própria chave (BYOK), catálogo de modelos e teste da chave antes de salvar |
| Celular | código de pareamento entregue no login |
| Jhow Desktop Bridge | `/agent` + `deploy/jhow-agent/agent.js`: arquivos, comandos, tela e navegador do computador do cliente via bridge outbound, um por usuário, multi-máquina |
| Extras | `deploy/jhow-groq/proxy.py` (proxy de modelo) e `deploy/jhow-portal/manage.py` (reset de senha, link mágico, listar) |

## O que realmente falta (e é onde eu vou trabalhar)

1. **Planos e limites por conta** — hoje todos são iguais; só existe cota de 256 MB de disco.
2. **Cobrança (Stripe)** — por último, como combinado.
3. **Backup automático** dos lares dos clientes + teste de restauração.
4. **Painel do dono com uso e custo** por conta (hoje lista contas e convites, não uso).
5. **Documentos legais** (termos, privacidade, exclusão de dados).
6. **Verificação do Google para o público** — Gmail/Drive são escopos restritos; hoje funciona com
   usuários de teste; liberar geral exige a análise do Google (semanas).
7. **Monitoramento** (uptime, disco, serviço caído) e alertas.

## Operação rápida (no servidor)

```bash
systemctl status jhow-beta1                 # ver o JHOW de uma conta
journalctl -u jhow-beta1 -f                 # log
python deploy/jhow-portal/manage.py list    # contas
python deploy/jhow-portal/manage.py reset <email>
```

O banco do portal é `portal.db` (fora do git, como deve ser) e as credenciais do Google ficam em
`google-oauth.json` (também fora do git).


## Quando o Google para de funcionar (Gmail/Agenda/Drive)

O portal guarda o `refresh_token` e o MCP do cliente renova sozinho — mas o Google pode invalidar:

1. **App OAuth em modo TESTE** — o Google expira o refresh token **em 7 dias** (mesmo para usuários de
   teste). É a causa mais comum: funciona por uma semana e "cai".
2. **Segredo trocado/revogado** no Google Cloud → erro `invalid_client`.
3. **Acesso removido** pela conta Google (senha alterada, permissões revogadas) → `invalid_grant`.

Diagnóstico (no servidor, só leitura):

```bash
python3 /opt/jhow/portal/google-check.py <email-do-cliente>
```

Ele mostra: se a credencial existe, se tem refresh token, se o Google renova, e se o Gmail responde —
com o erro exato (`invalid_grant`, `invalid_client`, escopo faltando). Não imprime token nem segredo.

**Correção:**

- `invalid_grant` → no painel, `/keys` → **Reconectar Google**. Para não repetir a cada 7 dias,
  publique o app OAuth (**Tela de consentimento → Em produção**). Escopos de Gmail/Drive são
  restritos e exigem a verificação do Google (semanas); enquanto não fizer, reconecte semanalmente.
- `invalid_client` → trocar `/opt/jhow/portal/google-oauth.json` pelo JSON novo do Google Cloud.
- Token válido mas o JHOW não lê e-mail → o problema é o MCP do cliente, não o Google:
  `journalctl -u jhow-betaN -n 80` e conferir `config.yaml → mcp_servers.google-workspace`.

O portal **não valida** o token ao mostrar "conectado" (ele só olha o arquivo); por isso a tela pode
dizer conectado com a credencial já inválida — o `google-check.py` é que dá a resposta real.
