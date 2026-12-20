# JHOW BOT 2.0.0 — fechamento da versão e plano de rollback

- **Data:** 2026-12-20 (America/Sao_Paulo)
- **Branch:** `feature/team-spaces`
- **Tag:** `v2.0.0` (anotada) → `a8ad061fbe8e8fbe25190998d93c92f3e7a926c4`
- **Commit anterior:** `755ae145a67f551e27e7ef821455a2faa7bfb4c4`
- **Release:** https://github.com/fjosmoreno/muse-bot/releases/tag/v2.0.0
- **Estado:** publicada no fork `fjosmoreno/muse-bot` e implantada na VPS em
  2026-12-20T13:06:23-03:00.

## Publicação e deploy

- Branch `feature/team-spaces` enviada ao fork `fjosmoreno/muse-bot`; o remoto
  original `0216zerotwo/muse-bot` ficou preservado como `upstream`.
- Workflow **Release** (run `50645968795`) concluído com sucesso: todos os gates,
  pack, check-bundle, tamanho e publicação no GitHub Releases.
- Asset oficial: `jhow-server.tar.gz` (6.081.348 bytes), SHA-256
  `54b6f75da37282e1a69c83f8c0d909ade559eef50f2edbc925b2a46840c893f4`; os 617
  arquivos internos são idênticos ao bundle construído localmente.
- Deploy na VPS a partir do asset oficial e do archive-fonte da tag, sem tocar em
  `muse-home`, portal, STT ou dados. Registro:
  `/opt/jhow/releases/v2.0.0/DEPLOYED.json`. Os seis serviços ficaram ativos, as
  páginas públicas responderam 200 e o `google-check.py` do owner renovou o token.
- O primeiro envio da tag aponteu para `28665ee`, cujo bundle tinha 12.996.836
  bytes e foi barrado pelo gate de 6 MB. O commit `a8ad061` reencodou os vídeos e
  converteu três ícones PWA para WebP; o bundle local passou a 6.031.713 bytes e o
  asset oficial ficou em 6.081.348 bytes (< 6.291.456). A tag `v2.0.0` foi então
  atualizada explicitamente com `--force-with-lease` antes de qualquer release
  bem-sucedido.

## O que entra

O fechamento consolida todo o trabalho acumulado desde `755ae14` na branch
`feature/team-spaces`: espaços compartilhados e tarefas em equipe, chat principal
único com ramificações, ações proativas, Desktop Bridge, servidor STT local, nova
home/experiência companion, portal beta e as páginas legais. Também sobe a versão
do pacote de `2.0.0.dev0` para `2.0.0`.

Durante os gates foram corrigidos:

- portabilidade de testes para Windows (caminho do Node/PowerShell, `MEDIA:` e
  caminhos de arquivo com `/`);
- um teste que ainda esperava a versão de desenvolvimento;
- uma regressão de exclusão: ao apagar o chat principal enquanto uma edição
  acabava de ser reenviada, o `turn_end` do cancelamento recriava o chat no
  índice. `_cleanup_deleted_chats` agora reaplica a exclusão ao final.

## Validação executada

| Gate | Resultado |
| --- | --- |
| `python tools/check_secrets.py` | OK — 0 segredos/arquivos proibidos |
| `jhow/` — unittest, Python 3.14, `-W error` | 184 testes, OK |
| `companion/` — unittest, Python 3.14, `-W error` | 276 testes, OK (1 skip) |
| `web/` — `npm run lint` | OK, sem warnings |
| `web/` — `npm test` | 42 arquivos, 385 testes, OK |
| `web/` — `npm run build` | OK |
| `android/scripts/validate.py` | OK |
| `ios/scripts/validate.py` | OK (gramática Swift opcional não executada no Windows) |
| `node --test deploy/tests/deploy.test.js` | 10 testes, OK |
| `node --test deploy/tests/jhow-agent.test.js` | 4 testes, OK |

Os testes Python rodaram em um ambiente isolado com Python 3.14, a mesma versão
do CI, porque o Python do Windows é 3.12. O lockfile foi conferido com
`uv lock --check`.

## Backups

### VPS

Caminho: `/opt/jhow/backups/release-v2.0.0-20261220-115859` (root:root, 0700).

| Arquivo | Conteúdo |
| --- | --- |
| `app-code.tgz` | `/opt/jhow/app` (código + `web/dist`), sem `muse-home` |
| `portal-code.tgz` | `portal.py`, `google-check.py`, `manage.py` |
| `sqlite/*.db` | cópias quentes consistentes via SQLite `.backup` |
| `data-owner.tgz` | `/opt/jhow/app/muse-home` |
| `data-beta1.tgz`, `data-beta2.tgz`, `data-beta3.tgz` | `/var/lib/jhow-betaN` |
| `data-home.tgz` | `/var/lib/jhow` |
| `systemd.tgz`, `caddy.tgz` | units `jhow*` e Caddyfile |
| `manifest.json`, `SHA256SUMS`, `COMPLETE` | inventário, integridade e conclusão |

Os arquivos de dados e os SQLite contêm dados de clientes e segredos. O diretório
é somente-root e não pode ser copiado para o repositório nem para local público.
Conferir com `cd /opt/jhow/backups/release-v2.0.0-20261220-115859 && sha256sum -c SHA256SUMS`.

### Local (estação de trabalho)

Em `D:\BOTS\backups\jhow-v2.0.0\`:

- `jhow-bot-v2.0.0.bundle` — bundle Git com o histórico, o commit e a tag;
- `jhow-bot-v2.0.0.zip` — `git archive` da tag `v2.0.0`;
- `SHA256SUMS` — hashes dos dois arquivos.

O bundle e o ZIP contêm só o que está versionado; nenhum `.env`, banco ou dado de
runtime entra neles.

## Quando fazer rollback

Fazer rollback se, depois de um deploy, houver falha crítica em login, portal,
chat principal, espaços em equipe, serviço de transcrição, perda de dados ou erro
de migração que o hotfix não resolva em minutos. Mudança visual cosmética não
justifica rollback.

Escolher o menor procedimento que resolve:

1. **R1 — rollback de código (padrão):** restaura o código pré-release, mantém os
   dados e as conversas atuais. É o procedimento indicado para erro de aplicação
   sem migração destrutiva.
2. **R2 — restauração completa do snapshot:** volta código e dados ao instante do
   snapshot. Só usar se o banco novo estiver corrompido/incompatível e houver
   aceite explícito de perder mensagens e configurações posteriores ao snapshot.

## R1 — rollback de código preservando os dados atuais

Executar como root na VPS. As variáveis abaixo são as do snapshot atual.

```bash
set -euo pipefail
B=/opt/jhow/backups/release-v2.0.0-20261220-115859
S=$(mktemp -d /opt/jhow/rollback.XXXXXX)
chmod 700 "$S"
tar -xzf "$B/app-code.tgz" -C "$S"
tar -xzf "$B/portal-code.tgz" -C "$S"

systemctl stop jhow-stt.service jhow-portal.service jhow.service \
  jhow-beta1.service jhow-beta2.service jhow-beta3.service

# Código apenas; muse-home (dados do owner) fica intacto e é excluído do --delete.
rsync -a --delete --exclude='/muse-home/' "$S/app/" /opt/jhow/app/
cp -a "$S/portal/portal.py" "$S/portal/google-check.py" "$S/portal/manage.py" /opt/jhow/portal/

systemctl start jhow-stt.service jhow-portal.service jhow.service \
  jhow-beta1.service jhow-beta2.service jhow-beta3.service
systemctl is-active jhow-beta1.service jhow-beta2.service jhow-beta3.service \
  jhow-portal.service jhow-stt.service jhow.service
```

Não restaurar `portal.db` nem `google-oauth.json` neste caminho: são dados/credenciais
atuais e continuam válidos. Se o novo deploy tiver alterado units, restaurar também
`systemd.tgz` e rodar `systemctl daemon-reload`; caso contrário, deixar as units.
Não usar `rm -rf` em dados.

## R2 — restauração completa (último recurso, perde dados posteriores ao snapshot)

Primeiro avisar os usuários, parar os serviços e preservar as árvores atuais com
`mv` (nunca `rm`) para permitir investigar depois. Depois:

- extrair `app-code.tgz` para `/opt/jhow` (recria `/opt/jhow/app`);
- extrair `data-owner.tgz` para `/opt/jhow/app`;
- extrair `data-home.tgz`, `data-beta1.tgz`, `data-beta2.tgz` e `data-beta3.tgz`
  para `/var/lib` (cada um contém o respectivo diretório `jhow*`);
- extrair `portal-code.tgz` para `/opt/jhow`, copiar `google-oauth.json` do portal
  anterior e instalar `sqlite/portal.db` em `/opt/jhow/portal/portal.db`;
- substituir cada banco pelo arquivo correspondente em `sqlite/`: owner `jhow.db`,
  `knowledge.db`, `bookmarks.db`; `beta1-jhow.db`, `beta2-jhow.db`,
  `beta3-jhow.db`; `portal.db`. Antes de instalar, remover os `-wal`/`-shm` antigos
  daquele banco;
- se necessário, restaurar `systemd.tgz` (em `/etc/systemd/system`) e
  `caddy.tgz` (em `/etc`) e rodar `systemctl daemon-reload`.

Os arquivos em `sqlite/` passaram por `PRAGMA integrity_check`; os arquivos `data-*.tgz`
são cópias dos diretórios vivos e podem conter avisos de arquivo alterado durante a
leitura (registrados em `data-tar-warnings.txt`), o que é esperado num snapshot quente.

## Verificação pós-rollback

```bash
systemctl is-active jhow-beta1 jhow-beta2 jhow-beta3 jhow-portal jhow-stt jhow
curl -sS -o /dev/null -w '%{http_code}\n' https://jhowbot.com.br/
journalctl -u jhow.service -n 50 --no-pager
```

Conferir também: login no portal, chat principal, um espaço em equipe, uma resposta
normal e o `google-check.py` do owner. Registrar o motivo, os logs, o horário e o
snapshot usado. No Git local, a tag e o commit continuam intactos independentemente
do rollback em produção.
