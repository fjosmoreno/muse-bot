# Ativar uma API de modelo no Jhow (com a NVIDIA como exemplo)

Este guia responde a duas perguntas: **como um usuário ativa uma API no app** e **por que as chaves
gratuitas da NVIDIA parecem não funcionar**.

Resumo: no app não se instala nada. A chave e o endereço compatível com OpenAI bastam — o que falta,
na NVIDIA, é uma permissão **da conta** («Public API Endpoints»), e é isso que o app agora verifica e
explica antes de salvar o modelo.

---

## 1. O que o app precisa para falar com qualquer empresa

Três coisas, e só:

| O que | Exemplo (NVIDIA) |
|---|---|
| Endereço compatível com OpenAI (base URL) | `https://integrate.api.nvidia.com/v1` |
| Chave da API | `nvapi-…` (gerada em build.nvidia.com → API Keys) |
| ID do modelo, como a empresa escreve | `nvidia/nemotron-3.5-bolt-e4b`, `minimaxai/minimax-m3.1-flash` |

A chave fica em `jhow-home/.env` (permissão `0600`) e nunca sai do servidor do usuário; o app não
guarda chave no celular.

## 2. O caminho no app (5 passos)

1. **Ajustes → Modelo → Adicionar modelo** (tipo *Conversa*).
2. Escolha a empresa (ex.: **NVIDIA**, em *Internacional*). O rodapé do cartão mostra a nota da
   empresa e, quando existe, o link para destravar o que só a empresa destrava.
3. Toque em **Obter** para abrir a página de chaves da empresa, gere a chave e cole no campo
   **API key**.
4. Escolha o modelo na lista (os recomendados vêm primeiro) — ou digite o ID exato.
5. Toque em **Testar chave** e depois em **Adicionar**.

O botão **Testar chave** faz uma chamada mínima de conversa (alguns tokens) pelo mesmo caminho que a
mensagem vai usar. É a única prova que vale: a lista de modelos de uma empresa pode responder mesmo
com a chave errada. Se o teste der um "não" definitivo (chave recusada, modelo descontinuado, ID que
a empresa não atende), o app explica o motivo e **não salva** o modelo.

O **Adicionar** também testa de novo antes de gravar; um modelo só entra na lista depois de
responder. Quando a empresa aceita a chave, o app já troca o modelo padrão para o que foi adicionado,
para a próxima mensagem usar a chave nova.

## 3. Por que as chaves gratuitas da NVIDIA "não funcionam"

Sintoma, com uma chave `nvapi-…` recém-criada:

```console
$ curl -s -o /dev/null -w '%{http_code}\n' https://integrate.api.nvidia.com/v1/models \
    -H "Authorization: Bearer $NVIDIA_API_KEY"
200                     # a lista de modelos responde

$ curl -s https://integrate.api.nvidia.com/v1/chat/completions \
    -H "Authorization: Bearer $NVIDIA_API_KEY" -H 'Content-Type: application/json' \
    -d '{"model":"minimaxai/minimax-m3.1-flash","messages":[{"role":"user","content":"oi"}]}'
{"status":403,"title":"Forbidden","detail":"Authorization failed"}
```

Duas armadilhas:

- **`GET /v1/models` não valida a chave.** Ele responde `200` até com uma chave inventada. Quem testa
  a chave por ali conclui, errado, que está tudo certo.
- **`POST /v1/chat/completions` responde `403 Authorization failed`** quando a conta não tem a
  permissão **«Public API Endpoints»**. A chave está certa; a conta é que não pode chamar modelo.

Isso é uma decisão do lado da NVIDIA (o menu da conta não tem esse botão). O pedido de liberação é
feito no fórum de desenvolvedores, na categoria **NIM → Access/Accounts**:
<https://forums.developer.nvidia.com/c/ai-data-science/nvidia-nim/access-accounts/699>.

O app agora reconhece exatamente esse caso: mostra a explicação, diz onde pedir e não deixa o modelo
ser salvo como se estivesse funcionando.

### Teste definitivo (o usuário pode rodar)

```console
$ curl -s https://integrate.api.nvidia.com/v1/chat/completions \
    -H "Authorization: Bearer $NVIDIA_API_KEY" -H 'Content-Type: application/json' \
    -d '{"model":"nvidia/nemotron-3.5-bolt-e4b","messages":[{"role":"user","content":"ping"}],"max_tokens":5}'
```

- `200` e uma resposta → a conta está liberada; adicione o modelo no app.
- `403 Authorization failed` → falta a permissão «Public API Endpoints» na conta.
- `410 Gone` → o modelo foi descontinuado; escolha outro ID.

## 4. "Parece que precisa instalar alguma coisa" — não precisa

As páginas de modelo do build.nvidia.com mostram exemplos que assustam, mas são para outros
caminhos:

| O que a página mostra | O que é | Precisa no app? |
|---|---|---|
| `from langchain_nvidia_ai_endpoints import ChatNVIDIA` | biblioteca Python da NVIDIA para LangChain | **Não** — o app fala direto com a API |
| `docker run … nvcr.io/nim/…` | NIM auto-hospedado (o modelo roda na máquina do usuário) | Só se quiser rodar localmente (ver §5) |
| `https://ai.api.nvidia.com/v1/cosmos/nvidia/cosmos3-nano` | endpoint hospedado fora do padrão OpenAI (Cosmos) | **Não serve** no campo de endereço |

O app usa o endereço compatível com OpenAI `https://integrate.api.nvidia.com/v1`. Endereços
`ai.api.nvidia.com/v1/<família>/…` respondem `404` para conversa e não são aceitos — inclusive o
`cosmos3-nano` do exemplo, que já saiu da lista de modelos atendidos (o ID não aparece em
`GET /v1/models`).

Também vale saber: o ID do modelo tem que ser copiado **igual** ao da lista. Um ID que a NVIDIA não
atende responde `404 page not found`, e um modelo retirado responde `410`.

## 5. Quando a conta não é liberada: alternativas que funcionam

1. **NIM local** (a NVIDIA distribui o container do modelo): o app conversa com ele em «Outros
   serviços», endereço `http://localhost:8000/v1` (ou o da máquina onde o container roda) e a mesma
   chave do NGC. Custa a máquina, não a API.
2. **OpenRouter** (uma chave, vários modelos): os mesmos modelos que a NVIDIA hospeda aparecem com
   outro ID (`minimax/…`). É o caminho mais rápido quando a conta da NVIDIA não é liberada.
3. **Outra empresa do catálogo** com cota gratuita: Google Gemini, Groq, Mistral, ModelScope,
   Zhipu (CogView-3-Flash), SiliconFlow. Cada uma tem a sua própria página de chaves (link
   **Obter** no cartão da empresa).

## 6. Conferência dos endereços do catálogo

Um `POST {endereço}/chat/completions` sem chave deve responder `401`/`403`/`400`: quer dizer que o
caminho existe. `404` quer dizer caminho errado. Conferido em 10/12/2026, todos os endereços do
catálogo respondem no caminho certo, **menos a Perplexity**: o catálogo apontava para
`https://api.perplexity.ai/v1`, e a Perplexity não tem `/v1` (`404` em qualquer modelo). Corrigido
para `https://api.perplexity.ai`.

Dois `404` são esperados e não são endereço errado: a NVIDIA devolve `404` para um ID que não
atende, e a Fireworks devolve `404` com `"Model not found"` — o app trata os dois como "ID do
modelo" e não como "endereço".

## 7. Segurança da chave

- Uma chave colada em captura de tela, print de conversa ou vídeo deve ser **revogada** e gerada de
  novo em build.nvidia.com → API Keys. O app nunca mostra a chave inteira de volta.
- O teste de chave do app não grava a chave em log: só o resultado (`ok`, `auth`, `model_eol`…).
- Trocar de chave: **Adicionar modelo** de novo com a chave nova (a antiga fica para os modelos que
  já a usavam) ou editar o provedor em **Ajustes → Modelo**.

## 8. O que foi ajustado no código

| Arquivo | Ajuste |
|---|---|
| `companion/modules/model_probe.py` | prova de chave com uma chamada mínima; traduz `403 Authorization failed` (NVIDIA), `410`, `404`, `401`, `429` e tempo esgotado; só bloqueia erro definitivo |
| `companion/modules/models.py` | `add_preset` testa a chave **antes** de salvar; a saúde do modelo explica o 403 da NVIDIA |
| `companion/modules/model_catalog.py` | nota da NVIDIA com a permissão que falta + link para pedir; campo `help` no catálogo; endereço da Perplexity corrigido (era `…/v1`, a API não tem `/v1`) |
| `companion/server.py` | `companion.models.check` aceita `test` (testar a chave sem adicionar) |
| `web/src/companion/AddModelSheet.tsx` | botão **Testar chave**, resultado na hora e link de ajuda da empresa |
| `companion/tests/test_model_probe.py` | 11 testes cobrindo os casos acima |
| `web/src/companion/companion-api.ts` | tipos do catálogo e do teste de chave |
