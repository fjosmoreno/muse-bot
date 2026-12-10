# Fase 1 — a porta de entrada do JHOW BOT (SaaS)

Esta camada é o site + cadastro + painel. **Não** guarda conversa, memória nem chave de IA: cada
cliente continua com o **próprio JHOW**, num espaço separado.

## O que já está pronto

| Peça | Onde | O que faz |
|---|---|---|
| Site | `/` | Serve a home atual (`web/dist/home.html`) no domínio |
| Login | `/entrar`, `/auth/google` | Entra com Google (só nome, e-mail e foto) |
| Painel do cliente | `/painel` | Plano, estado do servidor, primeiros passos e botão “Abrir meu JHOW” |
| Painel do dono | `/admin` | Lista contas, cria cliente, muda estado (preparando / no ar / suspenso) |
| Criação de cliente | `/admin/tenants` | Reserva o endereço (`https://<slug>.jhowbot.com.br`) |
| Provisionamento | `saas/bin/provision-tenant.sh` | Sobe o JHOW do cliente em Docker, com volume próprio |

Ainda **não** tem (na ordem combinada): cobrança Stripe, provisionamento automático, conectar
Gmail/Agenda/Drive, limites automáticos, backup agendado.

## Ligar o login do Google (10 minutos)

1. <https://console.cloud.google.com> → criar projeto **JHOW BOT**.
2. **Tela de consentimento OAuth** → Externo → nome “JHOW BOT”, e-mail de suporte, domínio
   `jhowbot.com.br`. Escopos: `.../auth/userinfo.email` e `.../auth/userinfo.profile` (só esses agora).
3. **Credenciais → ID do cliente OAuth → Aplicativo da Web**.
4. **URIs de redirecionamento autorizados**:
   - `https://jhowbot.com.br/auth/google/callback`
   - `http://127.0.0.1:8780/auth/google/callback` (para testar na sua máquina)
5. Preencha o ambiente do servidor (nunca no código):

```bash
JHOW_SAAS_BASE_URL=https://jhowbot.com.br
JHOW_GOOGLE_CLIENT_ID=...
JHOW_GOOGLE_CLIENT_SECRET=...
JHOW_ADMIN_EMAILS=seu-email@gmail.com          # quem abre /admin (separe por vírgula)
JHOW_TENANTS_DOMAIN=jhowbot.com.br
JHOW_SAAS_HOME=/var/lib/jhow-saas               # onde fica o saas.db
```

6. Rode: `jhow-saas` (porta 8780) atrás do Caddy no domínio.

### DNS e proxy

- `jhowbot.com.br` → esta camada.
- `*.jhowbot.com.br` → JHOW dos clientes (o Caddy emite o certificado do curinga).

## Colocar um cliente no ar (feito na mão nos 10 primeiros)

1. No painel do dono: **Criar cliente** (endereço, e-mail, plano).
2. No servidor: `saas/bin/provision-tenant.sh <slug> <plano>` — cria o volume e o container do cliente.
3. Acrescente o bloco que o script imprime no Caddy e recarregue.
4. Volte ao painel e marque o cliente como **no ar**.
5. O cliente entra com Google, vê o botão **Abrir meu JHOW** e conecta o celular por QR.

## Próximos passos (na ordem)

1. **Stripe** — checkout, período de teste, webhook, suspensão por inadimplência.
2. **Provisionamento automático** (o passo 2 acima vira um botão).
3. **Google (Gmail, Agenda, Drive)** — atenção: ler Gmail/Drive são escopos *restritos*; o Google
   exige verificação e avaliação de segurança (CASA), com prazo de semanas e possível custo. Fazer
   depois do login, com o app já publicado no domínio.
4. **Limites por plano** (uso e custo) com aviso antes de estourar.
5. **Backup diário** + teste de restauração.
6. **Termos, privacidade e exclusão de dados**.

## Segurança (o que já vale hoje)

- A camada SaaS não tem acesso a conversa, memória ou chave de IA de ninguém.
- Sessão em cookie `httpOnly`/`SameSite=Lax`; estado do login de uso único (10 min).
- Cada cliente em volume e container próprios — um não enxerga o outro.
- Login fechado enquanto as credenciais do Google não estiverem configuradas.

## Desenvolvimento

```bash
uv run python -B -W error -m unittest saas.tests.test_saas   # 13 testes
JHOW_SAAS_PORT=8780 uv run jhow-saas                         # abrir http://127.0.0.1:8780
```
