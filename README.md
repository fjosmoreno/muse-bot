# JHOW BOT

Um parceiro de IA pessoal que roda no **seu** servidor: você manda mensagem como para alguém, e ele
pesquisa, compara, lembra, avisa e faz — pedindo sua confirmação antes do que sai do controle.

Tem app nativo no iPhone, app no Android e versão web; o servidor fica no seu computador ou VPS e os
modelos usam **a sua** chave de API ou assinatura.

> JHOW BOT não é afiliado, endossado ou patrocinado pela Meta Platforms nem pela xAI. Os nomes e
> marcas citadas pertencem aos seus donos.

## O que ele faz

- **Conversa e cartões**: respostas curtas; clima, viagem, preço, tabela, gráfico e mapa viram cartões
  ou mini-páginas interativas.
- **Faz por você**: navegador (Chromium sem interface, que você pode assumir), busca, leitura e
  escrita de arquivos, comandos, geração de imagem e vídeo, lembretes e tarefas agendadas. Enviar
  e-mail, pagar e enviar formulário sempre pedem um cartão de confirmação.
- **Lembra de você**: memória de longo prazo (visível e apagável), mensagens proativas (resumo da
  manhã, lembretes), metas e planos com `/goal`, e ajudantes com papéis diferentes.
- **Trabalho em equipe**: compartilhe um espaço por e-mail; a pessoa recebe o convite pelo seu
  e-mail conectado, aceita e passa a usar só aquele espaço. Dentro dele o Jhow responde em modo
  equipe, sem usar sua memória pessoal nem ferramentas.
- **Seus modelos, seus dados**: qualquer serviço compatível com OpenAI, Responses ou Anthropic
  (DeepSeek, NVIDIA, Gemini, OpenAI, Claude, Groq, OpenRouter…), além de login por assinatura
  ChatGPT Plus/Pro (Codex) e SuperGrok. Tudo fica no seu servidor.
- **No celular**: app SwiftUI no iPhone; app Android (web + câmera, galeria, notificações,
  compartilhar, leitura em voz alta); qualquer navegador também serve (dá para adicionar à tela de
  início).

## Estrutura

```
Celular (app iPhone / app Android / navegador)
        │  HTTPS + WebSocket, token de dispositivo pareado
        ▼
Servidor JHOW BOT = jhow/ (runtime de agente assíncrono) + companion/ (interface, segurança, memória)
        │  API do modelo (sua chave / login) · navegador · busca · serviços conectados
```

| Pasta | Conteúdo |
|---|---|
| `jhow/` | runtime nativo do agente (Python): streaming multi-provedor, ferramentas e MCP, aprovação em duas trilhas, banco `jhow.db` e CLI `jhow` |
| `companion/` | camada de negócio e interface (Python): rotas do app, pareamento de dispositivos, permissões e privacidade, memória, rotinas, ajudantes, criativos e colaboração do navegador |
| `web/` | versão web (React + Vite), servida pelo próprio servidor; é o que o app Android exibe |
| `ios/` | app nativo do iPhone (SwiftUI), compilado no GitHub Actions |
| `android/` | app Android (WebView + capacidades nativas), sem Gradle |
| `deploy/` | instalação em VPS: `npx jhow-server install` (npm) ou pacote Docker (`deploy/vps`) |
| `tools/` | inicialização multiplataforma (`tools/setup.py`), pareamento (`tools/companion-pair.py`) e ícones |

## Rodando na sua máquina

Windows PowerShell, macOS e Linux nativos (sem Git Bash). Precisa de **git**, **[uv](https://docs.astral.sh/uv/getting-started/installation/)** (cuida do Python 3.14 e do ambiente virtual) e **Node.js 18+**.

```powershell
git clone https://github.com/<seu-usuario>/jhow-bot.git
cd jhow-bot
python tools/setup.py          # cria .venv, gera config.yaml padrão (MCP do navegador) e monta a web
uv run jhow serve              # sobe o servidor (Ctrl+C para)
```

Abra <http://127.0.0.1:8766> no navegador desta máquina (acesso local não precisa parear):

1. A primeira abertura guia você pelo nome, aparência e personalidade do parceiro, e pelos modelos.
2. **Ajustes → Modelo → Adicionar modelo**: escolha a empresa, cole a chave e teste antes de salvar.
   Por exemplo, DeepSeek `https://api.deepseek.com` + `deepseek-chat`. As chaves ficam em
   `jhow-home/.env` (permissão `0600`) e nunca são enviadas ao celular.
3. Para navegador, e-mail, calendário e mapas: **Ajustes → Serviços conectados** (o navegador já vem
   configurado).

Seus dados ficam em `jhow-home/` (chaves, conversas, `jhow.db`, memória, dispositivos pareados) e o
Git não os versiona. Para guardar em outro lugar, use `JHOW_HOME` ou `--home <pasta>`.

> Veio de uma instalação antiga (Muse Bot)? Na primeira execução o `muse-home/` é renomeado para
> `jhow-home/` e o `muse.db` para `jhow.db`, sem copiar e sem perder nada; `MUSE_HOME` e `HERMES_HOME`
> continuam aceitos.

Comandos do dia a dia:

```powershell
uv run jhow serve [--host 0.0.0.0] [--port 8766]   # sobe o servidor
uv run jhow setup                                  # cria/atualiza o ambiente e a build da web
uv run jhow pair 192.168.1.20:8766                 # gera um código de pareamento
uv run jhow pack [--with-data]                     # pacote de instalação em Python puro
uv run jhow doctor [--json] [--clean-legacy]       # diagnóstico do ambiente
```

## Conectando o celular

| | Como instalar | Detalhe |
|---|---|---|
| **iPhone** | Fork do repositório → **Actions → Build iOS** gera um `.ipa` sem assinatura; instale com Sideloadly e um Apple ID gratuito | veja [ios/README.md](ios/README.md) |
| **Android** | **Actions → Build Android** baixa o APK; ou `bash android/build.sh` | veja [android/README.md](android/README.md) |
| **Navegador** | abra o endereço do servidor; no iPhone, Safari → adicionar à tela de início | push exige HTTPS |

O servidor só aceita acesso local por padrão. Para o celular na mesma Wi-Fi, suba com `--host 0.0.0.0`
(quem entrar ainda precisa parear) e libere a porta 8766 no firewall:

```powershell
uv run jhow serve --host 0.0.0.0
uv run jhow pair 192.168.1.20:8766      # ou: python tools/companion-pair.py 192.168.1.20:8766
```

No app, informe o endereço e o código de pareamento (ou cole o link de conexão que ele gera). Uma
mesma rede: use o IP local do computador; com o celular no cabo, o Android pode usar `adb reverse`
e falar com `127.0.0.1`. Dispositivos já conectados podem gerar novos códigos em **Ajustes → Dispositivos**.

## Instalando em um servidor (24h, HTTPS)

Ubuntu 22.04+ / Debian 12+, 2 núcleos e 4 GB, portas 80 e 443 liberadas:

```bash
sudo apt-get install -y nodejs npm
sudo npx -y jhow-server install seu-dominio     # sem domínio: usa <ip-com-hifens>.sslip.io
```

Isso instala o Docker, monta a imagem a partir de `uv.lock` (runtime `jhow/`, serviço `companion/`,
Chromium + Playwright MCP, `ffmpeg`, Web Push), configura HTTPS automático com Caddy, deixa tudo
ligado no boot e imprime o código de pareamento.

- **Atualização** (`v1.x → v2.0` inclusive): `sudo npx -y jhow-server update` (monta a imagem nova,
  troca de forma atômica, mantém dispositivos e histórico; reverte se a checagem falhar).
- **Comandos**: `sudo npx jhow-server status | logs [-f] [--caddy] | restart | pair | version | uninstall`.
- **Levando os dados**: rode `uv run jhow pack --with-data` na máquina e instale com `--bundle`. Veja
  [deploy/npm/README.md](deploy/npm/README.md) e [deploy/vps/README.md](deploy/vps/README.md).

> O instalador baixa o pacote do GitHub Releases. Se este repositório é o seu rebrand, defina
> `JHOWBOT_REPO=<seu-usuario>/<seu-repo>` (ou edite a constante `REPO` em `deploy/npm/bin/jhow.js`)
> para baixar o **seu** pacote em vez do pacote de origem.

## Privacidade e segurança

- Conversas, memória, arquivos e chaves ficam só no seu servidor; o celular guarda apenas uma cópia
  das conversas, nunca as chaves.
- O celular precisa parear com um código de uso único; tentativas erradas são limitadas por IP e o
  token do dispositivo é guardado como hash, removível em **Ajustes → Dispositivos**.
- Ações externas (enviar e-mail, pagar, publicar, enviar arquivo) pedem confirmação por padrão;
  comandos de terminal perigosos ficam suspensos esperando sua decisão; cada categoria tem um nível
  em **Ajustes → Permissões**.
- O servidor aplica quatro filtros de log: registra só tamanho de mensagens e argumentos, e apaga
  query strings de URL e variáveis de ambiente de subprocessos.

## Desenvolvimento

```powershell
# testes do runtime e da camada do parceiro (rode antes python tools/setup.py)
uv run python -B -W error -m unittest discover -s jhow/tests -t . -p "test_*.py"
cd companion/tests
uv run python -B -W error -m unittest discover -s . -p "test_*.py"
cd ../..

# deploy e scripts
node --test deploy/tests/*.test.js

# web
cd web && npm run lint && npm test && npm run build

# contratos estáticos do iPhone e do Android
uv run python ios/scripts/validate.py
uv run python android/scripts/validate.py
```

Publicando uma versão: `git tag v2.0.0 && git push origin v2.0.0` — o GitHub Actions roda os gates,
monta o pacote nativo do servidor (`< 6 MB`) com `.sha256` e publica no Releases; no servidor,
`sudo npx -y jhow-server update` valida e atualiza.

Ícones: coloque o PNG 1024×1024 em `tools/icon-runs/chosen/jhow-bot-icon.png` e rode
`uv run python tools/make_app_icons.py` para atualizar iOS, Android e web de uma vez.

## Créditos e licença

Distribuído sob a [licença MIT](LICENSE). Este produto é um **rebrand do Muse Bot**
(https://github.com/0216zerotwo/muse-bot, MIT), e o aviso de copyright original é mantido no
`LICENSE`. Outros projetos dos quais ele deriva ou se inspira estão em [NOTICE](NOTICE) — entre eles
nanobot (HKUDS), Hermes Agent (Nous Research), MarkdownUI, Chart.js, Leaflet, lobe-icons e, para
transcrição local opcional, SenseVoice e sherpa-onnx.
