# JHOW em várias máquinas — Windows + Tailscale

O app no notebook é só o controle. Quem executa é o **cérebro** (hoje o Mac; depois a VPS).
Para o notebook executar de verdade, ele precisa de dois canais:

1. **SSH** — comandos, arquivos e scripts no Windows.
2. **Playwright MCP (HTTP/SSE)** — navegador real no Windows, com cliques, digitação e screenshots.

Tudo passa pelo **Tailscale**: rede privada entre as máquinas, sem abrir porta no roteador.

## 1. Tailscale (Mac e Windows)

- Mac: https://tailscale.com/download/mac
- Windows: https://tailscale.com/download/windows (ou `winget install Tailscale.Tailscale`)

Entre com a **mesma conta** nas duas máquinas. No Windows, o IP será algo como `100.x.y.z`.

## 2. Chave SSH (já gerada no Mac)

Pública:

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFJ1X41RJK1ubkyAaqiZcsAjE5ytUJXcdsuuArpwqZdQ jhow@mac
```

Privada: `~/.ssh/jhow_windows` (no Mac).

## 3. Windows (PowerShell como Administrador)

Copie `windows-jhow-node.ps1` para o notebook e rode:

```powershell
powershell -ExecutionPolicy Bypass -File .\windows-jhow-node.ps1 -SshPublicKey "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFJ1X41RJK1ubkyAaqiZcsAjE5ytUJXcdsuuArpwqZdQ jhow@mac"
```

O script:

- instala/abre o Tailscale (faça login);
- liga o OpenSSH Server e libera só a rede do Tailscale;
- instala o Node.js e o `@playwright/mcp`;
- cria a tarefa `JhowBrowser` no logon, rodando o navegador MCP na interface do Tailscale;
- libera a porta do MCP apenas para `100.64.0.0/10`;
- imprime no fim: **IP Tailscale**, comando SSH e URL MCP.

## 4. Me mande de volta

- IP do Tailscale do Windows
- usuário do Windows (o que aparece em `whoami`)

Com isso eu:

- crio o alias SSH `jhow-win` no Mac;
- adiciono o MCP `win_browser` (`http://IP:8931/sse`) na config do JHOW;
- reinicio e testo `ssh` + `browser_navigate`/`browser_take_screenshot`.

## Depois disso

- **Shell/arquivos no Windows:** o JHOW usa `ssh jhow-win "comando"` via ferramenta de terminal.
- **Navegador visual:** ferramentas `mcp__win_browser__*` (abrir, clicar, digitar, screenshot).
- **Apps nativos (clique/teclado fora do navegador):** precisa de um agente rodando na sessão do usuário (fase 2). SSH sozinho não controla a área de trabalho.
- **VPS:** o cérebro vai para a VPS e Mac/Windows continuam como nós; como o Tailscale é outbound, não é preciso abrir porta pública.

## Segurança

- SSH só com chave; firewall restrito ao tailnet.
- O MCP do Playwright não tem token próprio: a proteção é o Tailscale (ACL para seus dispositivos). Não exponha essa porta fora do tailnet.
- Comandos continuam passando pelas aprovações do app.
