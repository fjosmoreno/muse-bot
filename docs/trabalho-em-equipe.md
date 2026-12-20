# Trabalho em equipe

O dono de um Jhow pode compartilhar **um espaço** (um chat lateral) com outra pessoa.
O convidado recebe um e-mail, aceita o convite e passa a usar apenas aquele espaço.
As demais conversas, a memória pessoal e as ferramentas do dono continuam fora do alcance dele.

## Fluxo

1. O dono abre **Configurações do espaço → Compartilhar espaço**, informa o e-mail do convidado e escolhe **Enviar convite**.
2. O servidor cria um convite válido por 7 dias e envia o link pelo **e-mail já conectado ao Jhow** (Google Workspace/Gmail, ou outro conector de e-mail ativo) — o mesmo caminho usado quando o dono pede ao Jhow para enviar um e-mail.
   O convite sai pelo Gmail **do dono**; a conexão de Gmail do convidado não é necessária. Se o Gmail do dono estiver expirado (por exemplo, o token de teste do Google expira em 7 dias), o painel e a página `/keys` mostram a conexão como expirada e oferecem **Reconectar Gmail**; o convite também pode ser copiado como link.
   Se não houver e-mail conectado, o convite é criado e o link aparece no diálogo para copiar e enviar manualmente.
3. O convidado abre o link, confirma o e-mail e aceita. O espaço compartilhado aparece na barra lateral do dono com a cor de destaque azul e o selo **Equipe**.
4. Se o convidado também tiver uma conta no portal, o espaço aceito aparece no app dele em **Compartilhados comigo**, com a mesma cor e o selo **Equipe**. Ao clicar, o histórico existente abre **dentro do próprio app**, no layout do chat do Jhow, sem navegar para outra página. Ele não precisa reabrir o link do e-mail nem guardar um token local: o portal autentica a conta e libera somente os espaços aceitos para aquele e-mail.
5. Os dois usam o mesmo chat: o dono pelo app normal; o convidado pela visão de espaço dentro do app (ou pela página `/equipe/espaco/<id>` quando entra pelo link do e-mail, sem conta no portal).
5. O dono pode **revogar** o acesso a qualquer momento; a revogação invalida o token do convidado imediatamente.

## Escopo e privacidade

- O convidado só recebe as mensagens do chat compartilhado. As rotas do convidado não listam conversas, não abrem arquivos e não aceitam comandos que comecem com `/`.
- Enquanto houver um convite pendente ou aceito, o chat funciona em **modo equipe**: o agente não recebe ferramentas (arquivos, terminal, navegador, e-mail, agenda, MCP etc.), não recebe memória de longo prazo nem habilidades do dono, não herda as instruções do chat principal e não vê resultados de ferramentas antigas. O `SOUL.md` pessoal também é substituído pela personalidade oficial do produto.
- O chat compartilhado não pode ser o chat principal. Apenas espaços (chats laterais) podem ser compartilhados.
- O convidado não precisa de conta no portal. O link do convite é o segredo de acesso.
- O código do convidado não tem acesso às rotas normais do Jhow. O token de convidado não é um token de dispositivo e não abre `/api/*`, configurações ou outros chats.
- Os tokens de convite e de convidado são guardados apenas como SHA-256 em `companion/team_spaces.json`; o arquivo usa permissão `0600`.
- O convidado recebe um token de sessão no navegador (armazenamento local). O link já aceito pode ser aberto novamente para **Entrar novamente no espaço**; isso gera um novo token de convidado e invalida as sessões antigas. O dono continua controlando o acesso pela opção **Revogar**.
- Se o convidado estiver logado no portal, o acesso também é autenticado pela sessão do portal: o portal só envia o e-mail da sessão para o tenant e somente em rotas `/equipe`, após remover qualquer cabeçalho enviado pelo navegador. O tenant só aceita esse e-mail se houver um convite **aceito** para aquele espaço e aquele endereço. Um convite pendente ou outro e-mail continuam sem acesso.
- O convidado sem conta no portal continua usando o link do e-mail.
- Na barra lateral do dono, espaços com convite pendente ou aceito são destacados com a cor de destaque azul e o selo **Equipe**. No app do convidado, os espaços aceitos aparecem em **Compartilhados comigo**, também destacados.
- No histórico enviado ao modelo, mensagens de usuário são marcadas como `[Dono]` ou `[Convidado: e-mail]`; o convidado nunca é tratado como o dono. Respostas antigas que possam ter usado o nome do dono para o convidado não devem ser repetidas.
- O compartilhamento expõe o histórico que já existe naquele espaço. O painel de compartilhamento avisa isso antes de convidar.

## Limites atuais

- O convidado interage por texto na página própria; anexos, cartões de aprovação, ferramentas e memória não fazem parte do modo equipe.
- O espaço compartilhado é o mesmo chat para os dois, mas seu Jhow roda sem as ferramentas pessoais do dono. Para usar o Jhow completo, o dono continua usando seus chats privados.
- O e-mail do convite é enviado pelo conector já configurado; não há servidor SMTP próprio.
- O link do convite é de uso único para o primeiro aceite, mas pode ser reaberto para recuperar o acesso (gerando um novo token e derrubando as sessões antigas). Para convidar outra pessoa, o dono revoga e cria um novo convite.
- Contas diferentes no mesmo navegador compartilham o cookie de sessão do portal e o token de dispositivo do app; para testar as duas contas ao mesmo tempo, use perfis de navegador separados (ou dispositivos separados).
- A verificação de conexão do Gmail consulta o Google sem enviar e-mail. O app OAuth em modo de teste expira o refresh token em 7 dias; reconecte em `/keys` para renovar.

## Quando atrás do portal

O portal (`deploy/jhow-portal`) encaminha `/equipe/...` para o tenant do dono do espaço indicado pelo parâmetro `t`. O convidado não precisa entrar no portal e o caminho continua restrito às rotas públicas do convite/chat — ele não vira uma porta de entrada para as APIs pessoais do tenant. O cabeçalho interno `x-jhow-tenant` é definido pelo portal e sobrescrito em toda requisição.

## Rotas adicionadas

- Dono (Bearer de sessão): `GET|POST /api/webui/team` (`share`, `revoke`, consulta).
- Convidado: `/equipe`, `/equipe/convite/{token}`, `/equipe/espaco/{space_id}` e a API restrita `/equipe/api/...`.
- A contract de rotas em `companion/tests/test_wire_contract.py` foi atualizada para 53 rotas HTTP + 2 WebSocket.
