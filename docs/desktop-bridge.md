# Jhow Desktop Bridge

O Desktop Bridge é o serviço instalado no computador do usuário que permite ao Jhow acessar
arquivos, executar comandos, capturar a tela e operar o navegador gerenciado. Ele é **outbound**:
a máquina abre uma conexão para o portal; não é necessário abrir porta no roteador nem manter
Tailscale/SSH do servidor para o computador.

## Arquitetura

```
computador do usuário                 portal (VPS)                         tenant do usuário
   jhow-agent.js  ── WSS ─────────▶  /agent/ws  ◀── HTTP (bridge key) ──  ferramenta `desktop`
        │                                 │                                      │
        │ ações locais                    │ pareia, lista e escolhe a máquina    │ approval do Jhow
        ▼                                 ▼                                      ▼
  arquivos, shell, tela, Chrome     agents + agent_pairs                 LLM / permissões
```

- Cada usuário do portal recebe uma `JHOW_AGENT_BRIDGE_KEY` aleatória, distinta por conta. A
  chave fica no `.env` do tenant e também em `companion/agent_bridge.key`; o tenant precisa
  dela para chamar `/agent/command`.
- O `desktop` do Jhow só fala com o portal em `127.0.0.1:8081`. O portal resolve a chave para
  o e-mail do usuário e só pode escolher máquinas daquele usuário.
- O bridge pareia com um código de 15 minutos gerado em `/agent` e recebe um token longo. O
  token fica em `~/.jhow-bridge/agent.json` (ou `%APPDATA%\JhowBridge\agent.json`), com
  permissão restrita. Cada linha em `agents` é uma máquina; um usuário pode parear várias.
- A mesma conta pode ter mais de uma máquina online. O modelo recebe os ids/nomes por
  `desktop(action="machines")` e informa `machine` quando há mais de uma.

## Instalação

O usuário logado abre `https://jhowbot.com.br/agent`, copia o código e executa o comando do
seu sistema:

- macOS/Linux: `curl -fsSL https://jhowbot.com.br/agent/install.sh | bash -s -- --code CODIGO`
- Windows (PowerShell): o comando exibido na página `/agent`.

Os instaladores:

1. baixam `agent.js` do portal;
2. instalam Node.js 22+ em `~/.jhow-bridge/runtime` (macOS/Linux) ou no perfil do usuário
   (Windows), quando necessário;
3. pareiam a máquina usando o código;
4. deixam o serviço iniciando com o computador (LaunchAgent no macOS, systemd --user no
   Linux, pasta Startup no Windows).

Opções úteis: `--allowed-roots "~/Downloads,~/Documents"` restringe as pastas de arquivos e
`--no-shell` desativa `run_command` no registro. O shell padrão é permitido; isso pode ser
alterado no `agent.json`. No instalador do Windows as opções são `-AllowedRoots` e
`-NoShell`.

## Ações

`desktop` (toolset `desktop`, disponível no chat principal e bloqueado no modo equipe):

| Ação | O que faz |
| --- | --- |
| `machines` | Lista as máquinas pareadas, online/offline, plataforma e recursos |
| `info` | Dados da máquina e pastas permitidas |
| `list_dir`, `search_files` | Lista/arquivos e busca por padrão (`*.pdf`, etc.) |
| `read_file`, `write_file` | Lê/grava texto dentro das pastas permitidas |
| `run_command` | Executa um comando local com timeout (usa PowerShell no Windows) |
| `screenshot` | Captura a tela do computador |
| `browser_open/text/click/type/key/scroll/screenshot` | Controla o Chrome gerenciado via CDP |

Arquivos: por padrão, apenas dentro de `~` (ou das `allowed_roots`). Caminhos são resolvidos
com `realpath` para evitar saída por symlink. Shell e `allowed_roots` são defesas adicionais;
quando o shell está liberado, ele naturalmente alcança fora das pastas. A autorização
principal é feita no Jhow: a permissão `desktop` (arquivos e tela) nasce como **perguntar**;
`run_command` passa pelo mesmo gate de comandos e pelo classificador de comandos arriscados;
ações de navegador usam a permissão `browse`.

O modo equipe continua sem ferramentas pessoais: `desktop` não aparece em espaços
compartilhados.

## Protocolo

- `POST /agent/pair` — `{code, name, platform, capabilities, version}` → `{token, id, name}`.
- `WSS /agent/ws?token=...` — o bridge envia `hello` e `ping`; o portal envia `pong`, `ready`
  e requisições `{id, action, args}`; o bridge responde `{id, ok, result|error}`.
- `POST /agent/command` — header `x-jhow-agent-key`; corpo `{action, args, machine?}`.
  `action=machines` é respondida pelo próprio portal. Para os demais, o portal escolhe a
  máquina do usuário (ou exige `machine` se houver várias online) e aguarda a resposta.
- `POST /agent/revoke` — sessão do portal; remove uma máquina do próprio usuário.
- `GET /agent/bridge.js`, `/agent/install.sh`, `/agent/install.ps1` — artefatos de instalação.
- `GET /agent` — página autenticada com código, comandos de instalação, lista de máquinas e
  revogação.

A página `/agent` é a única fonte de código; o código é de uso único e expira em 15 minutos.
O token do bridge não é exibido depois do pareamento.

## Migração do legado

As ferramentas antigas `remote_browser` e `remote_shell` (SSH/CDP fixos para o Mac/PC do
dono) deixam de ser registradas por padrão. Para um deploy que ainda precise delas, defina
`JHOW_ENABLE_LEGACY_REMOTE_TOOLS=1` antes de iniciar o tenant. O serviço
`jhow-mac-cdp` e as variáveis `JHOW_MAC_*` são legado e devem ser desativados após a
instalação do Desktop Bridge no Mac.

## Testes

- `node --test deploy/tests/jhow-agent.test.js`
- `cd jhow/tests && python -B -W error -m unittest test_desktop_bridge -v`
- `cd companion/tests && python -B -W error -m unittest test_permissions test_portal_agents -v`

## Limites de privacidade

O Desktop Bridge resolve o **acesso** ao computador, não muda a custódia dos dados: o
conteúdo lido/enviado continua trafegando pelo portal, pelo tenant e pelo provedor do modelo.
O histórico e os arquivos continuam armazenados conforme a arquitetura da conta descrita em
`docs/portal-beta.md` e na política de privacidade.
