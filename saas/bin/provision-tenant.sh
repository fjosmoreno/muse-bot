#!/usr/bin/env bash
# Coloca no ar o JHOW de um cliente (o mesmo programa, com volume e endereço próprios).
# Uso: saas/bin/provision-tenant.sh <slug> [plano]
# Requer: Docker no servidor, a imagem do JHOW construída (JHOW_IMAGE, padrão jhow-bot:latest).
set -euo pipefail

slug="${1:-}"
plan="${2:-creator}"
image="${JHOW_IMAGE:-jhow-bot:latest}"
domain="${JHOW_TENANTS_DOMAIN:-jhowbot.com.br}"
port_range_start="${JHOW_TENANT_PORT_START:-18000}"

if [[ -z "$slug" ]]; then
  echo "uso: $0 <slug> [plano]" >&2
  exit 2
fi
if [[ ! "$slug" =~ ^[a-z][a-z0-9-]{1,30}$ ]]; then
  echo "endereço inválido: use letras minúsculas, números e hífen (2 a 31 caracteres)" >&2
  exit 2
fi

name="jhow-$slug"
volume="jhow-tenant-$slug"

if docker volume inspect "$volume" >/dev/null 2>&1 || docker inspect "$name" >/dev/null 2>&1; then
  echo "já existe: $name / $volume (nada foi alterado)" >&2
  exit 1
fi

# Primeira porta livre na faixa reservada aos clientes.
port=""
for candidate in $(seq "$port_range_start" $((port_range_start + 200))); do
  if ! docker ps --format '{{.Ports}}' | grep -q ":$candidate->"; then
    port="$candidate"; break
  fi
done
if [[ -z "$port" ]]; then
  echo "sem porta livre na faixa $port_range_start+200" >&2
  exit 1
fi

docker volume create "$volume" >/dev/null
docker run -d --name "$name" --restart unless-stopped \
  -v "$volume:/data" \
  -e JHOW_HOME=/data \
  -e COMPANION_PUBLIC_URL="https://$slug.$domain" \
  -e JHOW_TENANT="$slug" \
  -e JHOW_TENANT_PLAN="$plan" \
  -l "jhow.tenant=$slug" \
  -l "jhow.plan=$plan" \
  -p "127.0.0.1:$port:8766" \
  "$image" >/dev/null

cat <<EOF
cliente $slug no ar (plano $plan)
  container: $name
  volume:    $volume
  interno:   http://127.0.0.1:$port

Agora libere o endereço no Caddy (exemplo para o Caddyfile):

$slug.$domain {
    reverse_proxy 127.0.0.1:$port
}

Depois marque o cliente como "active" no painel do dono.
EOF
