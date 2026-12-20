# Jhow — Verificação OAuth do Google Workspace

Documento de trabalho para a verificação do app OAuth do Jhow (Gmail, Agenda, Drive, Sheets e Tasks).

## URLs que o Google vai revisar

- Homepage pública: https://jhowbot.com.br/
- Política de Privacidade: https://jhowbot.com.br/legal/privacidade.html
- Termos de Uso: https://jhowbot.com.br/legal/termos.html
- Exclusão de dados: https://jhowbot.com.br/legal/exclusao-de-dados.html
- Domínio autorizado: `jhowbot.com.br` (verificar no Google Search Console)

## Status atual do produto

- OAuth consent screen: **Testing** (confirmar no Google Cloud Console).
- Os escopos atuais são amplos e redundantes; ver abaixo.
- Status público correto: Google Workspace **em verificação / liberação gradual**. O público e o portal já foram ajustados para não prometer disponibilidade a todos.
- O Jhow pode continuar recebendo novos usuários com login e senha do portal, sem prometer o conector Google enquanto a verificação não termina.

## Ações no Google Cloud Console

1. Abrir o projeto que contém `google-oauth.json` (mesmo client ID usado pelo portal).
2. **OAuth consent screen → Branding**
   - Nome do app: `Jhow`
   - Logo: `web/public/brand/companion_apple_touch.png` (ou `companion_icon_192.png`)
   - Homepage: `https://jhowbot.com.br/`
   - Privacy policy: `https://jhowbot.com.br/legal/privacidade.html`
   - Terms of service: `https://jhowbot.com.br/legal/termos.html`
   - Support email e developer contact: definir e-mail funcional.
   - Authorized domain: `jhowbot.com.br`.
   - Salvar, clicar em **Verify Branding** e depois **Publish branding**.
3. **Data Access**
   - Declarar todos os escopos usados.
   - Remover os redundantes (proposta abaixo) e manter só o necessário.
4. **Publishing status**: Testing → Produção.
5. **Verification Center**: solicitar verificação de dados; anexar vídeo e justificativas.
6. Se houver escopos restritos, contratar o **CASA security assessment** com avaliador aprovado pelo Google.
7. Aguardar e responder aos pedidos do Trust & Safety.

Referências:

- https://developers.google.com/identity/protocols/oauth2/production-readiness/brand-verification
- https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification
- https://developers.google.com/terms/api-services-user-data-policy

## Auditoria de escopos

### Atuais em `deploy/jhow-portal/portal.py → GOOGLE_SCOPES`

- `openid`, `userinfo.email`, `userinfo.profile`
- Gmail: `gmail.readonly`, `gmail.modify`, `gmail.send`, `gmail.compose`, `gmail.labels`, `gmail.settings.basic`
- Agenda: `calendar`, `calendar.readonly`, `calendar.events`
- Drive: `drive`, `drive.readonly`, `drive.file`
- Sheets: `spreadsheets`, `spreadsheets.readonly`
- Tasks: `tasks`, `tasks.readonly`

### Proposta de conjunto mínimo (testar antes de publicar)

- Autenticação: `openid`, `userinfo.email`, `userinfo.profile`
- Gmail: `gmail.modify` + `gmail.send`
  - `gmail.modify` cobre leitura, alteração de mensagens/rótulos e rascunhos; `gmail.send` permite envio.
  - Remover `gmail.readonly`, `gmail.compose`, `gmail.labels` e `gmail.settings.basic` se os testes do `workspace-mcp` confirmarem que não mudam o comportamento.
- Agenda: `calendar.readonly` + `calendar.events`
  - Remover `calendar` (acesso total) se a lista de calendários e a edição de eventos bastarem.
- Drive: `drive.readonly` + `drive.file`
  - Remover `drive` (acesso total).
  - `drive.file` cobre arquivos criados/abertos pelo app; `drive.readonly` cobre leitura de arquivos existentes escolhidos pelo usuário.
- Sheets: `spreadsheets`
  - Remover `spreadsheets.readonly`.
- Tasks: `tasks`
  - Remover `tasks.readonly`.

Importante: Gmail (leitura/modificação) e Drive (leitura) tendem a exigir CASA. Remover redundâncias reduz o escopo, mas não elimina o CASA se o produto continuar lendo e-mail e arquivos do Drive.

### Justificativas para a submissão

- **Gmail**: ler, resumir e organizar mensagens e enviar e-mails a pedido do usuário.
- **Agenda**: consultar horários e criar/editar eventos.
- **Drive**: localizar, ler e organizar documentos escolhidos pelo usuário; criar arquivos do app.
- **Sheets**: consultar e atualizar planilhas a pedido.
- **Tasks**: listar, criar e concluir tarefas.
- **Perfil**: identificar a conta conectada e exibir o e-mail.

Cada ação é iniciada por solicitação do usuário ou por automação que ele configurou. Não usar dados do Google para anúncios, venda ou treinamento de modelos.

## Fluxo de dados para o revisor

1. Usuário entra no Jhow (`/entrar` ou `/companion.html`).
2. Abre Configurações → Chaves → Conectar Google.
3. É redirecionado ao consentimento Google; o app pede os escopos declarados.
4. O portal grava o refresh token no workspace isolado do usuário.
5. O agente usa o `workspace-mcp` para chamar as APIs do Google em nome do usuário.
6. O usuário pode revogar em `myaccount.google.com/permissions` ou em `/keys`.
7. Exclusão: `/legal/exclusao-de-dados.html` e remoção do token do workspace.

## Roteiro do vídeo (inglês, YouTube não listado)

O vídeo precisa mostrar o fluxo real e cada escopo. Sugestão:

1. Abrir `https://jhowbot.com.br/` e fazer login.
2. Mostrar a tela de consentimento do Google com o nome **Jhow** e o client ID visível na barra de endereço.
3. Autorizar os escopos.
4. **Gmail**: pedir para resumir um e-mail e enviar uma resposta; mostrar o resultado no Gmail.
5. **Agenda**: pedir para criar um evento; mostrar no Google Agenda.
6. **Drive**: pedir para localizar um documento e criar/editar um arquivo; mostrar no Drive.
7. **Sheets**: pedir para atualizar uma célula/intervalo; mostrar a planilha.
8. **Tasks**: pedir para criar uma tarefa; mostrar no Google Tasks.
9. Mostrar revogação/desconexão e a página de exclusão de dados.
10. Mostrar um fluxo automatizado com mais de uma API e a direção dos dados (entrada → processamento → saída), caso o revisor peça para task automation.

## Segurança e CASA

- Isolamento por workspace/tenant no servidor.
- Tokens OAuth armazenados por usuário; nunca expor refresh token no frontend.
- HTTPS obrigatório.
- Controle de acesso ao portal; sessões com cookie HttpOnly/Secure/SameSite.
- Política de privacidade com cláusula de Limited Use.
- Para escopos restritos: CASA anual com avaliador aprovado; orçar e agendar antes de enviar.
- Manter contatos de owner/editor e e-mail de suporte atualizados no projeto.

## Pendências antes de enviar ao Google

- [ ] Confirmar e-mail funcional de privacidade/suporte (hoje as páginas usam `privacidade@jhowbot.com.br` e `suporte@jhowbot.com.br`; é preciso existir caixa/encaminhamento).
- [ ] Confirmar razão social/CNPJ e dados do controlador para a política.
- [ ] Revisar juridicamente o texto (revisão jurídica recomendada).
- [ ] Publicar branding e confirmar status do app no Google Cloud.
- [ ] Testar o conjunto mínimo de escopos com o `workspace-mcp` em um tenant de teste.
- [ ] Gravar vídeo em inglês e obter aprovação do CASA.
- [ ] Confirmar que o portal não promete Google Workspace para todos.
