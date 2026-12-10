# jhow-server

Instalador de uma linha para colocar o servidor do **JHOW BOT** em um Ubuntu/Debian seu: runtime
nativo `jhow/`, serviço `companion/`, navegador sem interface (Chromium + `@playwright/mcp`),
transcodificação de áudio (`ffmpeg`), Web Push e certificado HTTPS automático (Caddy). Instalado, ele
fica no ar e volta sozinho quando o servidor reinicia.

Este pacote npm é **só o instalador** (poucos KB). O programa vem do **GitHub Releases** e é
conferido pelo `.sha256`, então atualizar o servidor não exige republicar o npm.

> O instalador baixa de `0216zerotwo/muse-bot` (o projeto de origem) por padrão. Se este é o seu
> rebrand, aponte para o seu repositório com `JHOWBOT_REPO=seu-usuario/seu-repo` — ou edite a
> constante `REPO` em `bin/jhow.js`. `MUSEBOT_REPO` continua aceito como reserva.

## Instalação

Servidor: Ubuntu 22.04/24.04 ou Debian 12+, 2 núcleos, 4 GB de RAM, 20 GB de disco, acesso a
github.com, e as portas TCP 80/443 liberadas no provedor (de preferência também UDP 443). Com domínio,
aponte-o para o IP antes; sem domínio ele usa `<ip-com-hifens>.sslip.io`.

```bash
sudo apt-get install -y nodejs npm        # pule se já tiver Node
sudo npx -y jhow-server install seu-dominio
```

O script lista o que vai mudar e só age depois da confirmação; a primeira vez leva alguns minutos
(monta a imagem, baixa navegador e Python). No fim ele imprime o **código de pareamento** e o link de
conexão para o app do iPhone, o app Android ou o navegador do celular.

> **Transcrição local opcional**: a imagem já traz `ffmpeg`; para ligar o SenseVoice-Small
> (`sherpa-onnx`) no próprio servidor, siga os dois passos em
> [deploy/vps/README.md](../vps/README.md).

## Como fica no ar

- O parceiro e o Caddy são dois contêineres com `restart: unless-stopped`: se o processo cair, ele
  volta.
- O Docker é um serviço systemd habilitado na instalação: no boot, o Docker sobe e leva os contêineres.
- Para conferir: `sudo npx jhow-server status` — a linha de início automático deve dizer «sim».

## Dia a dia

| O que fazer | Comando |
|---|---|
| Ver versão e estado | `sudo npx jhow-server status` (ou `npx jhow-server version`) |
| Ver logs do parceiro / do Caddy | `sudo npx jhow-server logs -f` (`--caddy` para o proxy HTTPS) |
| Reiniciar / parar / iniciar | `sudo npx jhow-server restart` (`stop` / `start`) |
| Parear outro celular | `sudo npx jhow-server pair` |
| **Atualizar (inclui v1.x → v2.0)** | `sudo npx -y jhow-server update` (monta antes, troca de forma atômica, mantém dispositivos e dados, reverte se a checagem falhar) |
| Instalar versão específica | `sudo npx -y jhow-server update --version v2.0.0` |
| Desinstalar | `sudo npx jhow-server uninstall` (mantém dados e certificado); com `--purge` apaga tudo |

## Levando os dados da sua máquina

O pacote público do Releases traz **só o programa, sem dados nem chaves**. Para levar memória,
conversas e chaves, gere um pacote privado na sua máquina e instale com `--bundle` (Windows
PowerShell, macOS e Linux, sem Git Bash):

```powershell
uv run jhow pack --with-data
sudo npx -y jhow-server install --bundle jhow-with-data.tar.gz seu-dominio
```
