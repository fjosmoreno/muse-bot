#!/usr/bin/env bash
# Jhow Desktop Bridge — instalação e pareamento (macOS/Linux).
# Uso: curl -fsSL https://jhowbot.com.br/agent/install.sh | bash -s -- --code CODIGO
set -euo pipefail

SERVER="https://jhowbot.com.br"
CODE=""
NAME="$(hostname 2>/dev/null || echo Computador)"
ALLOWED_ROOTS=""
NO_SHELL=0
NODE_VERSION="${JHOW_NODE_VERSION:-v22.14.0}"

while [ $# -gt 0 ]; do
  case "$1" in
    --server) SERVER="${2:-}"; shift 2 ;;
    --code) CODE="${2:-}"; shift 2 ;;
    --name) NAME="${2:-}"; shift 2 ;;
    --allowed-roots) ALLOWED_ROOTS="${2:-}"; shift 2 ;;
    --no-shell) NO_SHELL=1; shift ;;
    --no-node-install) NODE_VERSION=""; shift ;;
    -h|--help)
      echo "Uso: install.sh --code CODIGO [--server URL] [--name NOME] [--allowed-roots PASTA] [--no-shell]"
      exit 0 ;;
    *) echo "Opção desconhecida: $1" >&2; exit 2 ;;
  esac
done
[ -n "$CODE" ] || { echo "ERRO: informe o código de pareamento com --code (veja a página /agent do Jhow)." >&2; exit 2; }
SERVER="${SERVER%/}"
DIR="$HOME/.jhow-bridge"
mkdir -p "$DIR"

command -v curl >/dev/null 2>&1 || { echo "ERRO: curl não encontrado." >&2; exit 1; }
command -v tar >/dev/null 2>&1 || { echo "ERRO: tar não encontrado." >&2; exit 1; }

node_major() { "$1" -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0; }

NODE=""
if command -v node >/dev/null 2>&1; then
  CANDIDATE="$(command -v node)"
  if [ "$(node_major "$CANDIDATE")" -ge 22 ]; then NODE="$CANDIDATE"; fi
fi
if [ -z "$NODE" ]; then
  if [ -z "$NODE_VERSION" ]; then
    echo "ERRO: Node.js 22+ é necessário. Instale-o e rode de novo." >&2
    exit 1
  fi
  case "$(uname -s)" in
    Darwin) OS="darwin" ;;
    Linux) OS="linux" ;;
    *) echo "ERRO: sistema não suportado por este instalador: $(uname -s)" >&2; exit 1 ;;
  esac
  case "$(uname -m)" in
    x86_64|amd64) ARCH="x64" ;;
    arm64|aarch64) ARCH="arm64" ;;
    *) echo "ERRO: arquitetura não suportada: $(uname -m)" >&2; exit 1 ;;
  esac
  TARBALL="node-${NODE_VERSION}-${OS}-${ARCH}.tar.gz"
  echo "Baixando Node.js ${NODE_VERSION} para $DIR/runtime…"
  mkdir -p "$DIR/runtime"
  curl -fsSL "https://nodejs.org/dist/${NODE_VERSION}/${TARBALL}" -o "$DIR/runtime/$TARBALL"
  tar -xzf "$DIR/runtime/$TARBALL" -C "$DIR/runtime"
  NODE="$DIR/runtime/node-${NODE_VERSION}-${OS}-${ARCH}/bin/node"
  [ -x "$NODE" ] || { echo "ERRO: não consegui preparar o Node.js." >&2; exit 1; }
fi

echo "Baixando o Jhow Desktop Bridge…"
curl -fsSL "$SERVER/agent/bridge.js" -o "$DIR/agent.js"
chmod 600 "$DIR/agent.js" 2>/dev/null || true

PAIR_ARGS=(--server "$SERVER" --pair "$CODE" --pair-only --name "$NAME")
[ -n "$ALLOWED_ROOTS" ] && PAIR_ARGS+=(--allowed-roots "$ALLOWED_ROOTS")
[ "$NO_SHELL" = "1" ] && PAIR_ARGS+=(--no-shell)
echo "Pareando com o Jhow…"
"$NODE" "$DIR/agent.js" "${PAIR_ARGS[@]}"

if [ "$(uname -s)" = "Darwin" ]; then
  PLIST_DIR="$HOME/Library/LaunchAgents"
  PLIST="$PLIST_DIR/com.jhow.bridge.plist"
  mkdir -p "$PLIST_DIR"
  cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.jhow.bridge</string>
  <key>ProgramArguments</key><array><string>$NODE</string><string>$DIR/agent.js</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$DIR/bridge.log</string>
  <key>StandardErrorPath</key><string>$DIR/bridge.log</string>
</dict></plist>
PLIST_EOF
  launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
  if launchctl bootstrap "gui/$(id -u)" "$PLIST" >/dev/null 2>&1; then
    echo "Serviço instalado e iniciado (LaunchAgent com.jhow.bridge)."
  else
    launchctl load -w "$PLIST" >/dev/null 2>&1 || true
    echo "Serviço instalado em $PLIST; ele será iniciado no próximo login (ou rode: launchctl load -w "$PLIST")."
  fi
else
  if command -v systemctl >/dev/null 2>&1; then
    UNIT_DIR="$HOME/.config/systemd/user"
    UNIT="$UNIT_DIR/jhow-bridge.service"
    mkdir -p "$UNIT_DIR"
    cat > "$UNIT" <<UNIT_EOF
[Unit]
Description=Jhow Desktop Bridge
After=network-online.target
[Service]
ExecStart=$NODE $DIR/agent.js
Restart=always
RestartSec=5
[Install]
WantedBy=default.target
UNIT_EOF
    systemctl --user daemon-reload
    systemctl --user enable --now jhow-bridge.service
    echo "Serviço instalado e iniciado (systemd --user: jhow-bridge.service)."
  else
    nohup "$NODE" "$DIR/agent.js" >> "$DIR/bridge.log" 2>&1 &
    echo "Bridge iniciado em segundo plano; para persistir, instale-o no início da sessão."
  fi
fi
echo
echo "Pronto. O Jhow agora pode acessar esta máquina pela ferramenta desktop."
echo "Log: $DIR/bridge.log"
