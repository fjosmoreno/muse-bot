# WhatsApp no JHOW — estudo guardado

**Status:** ideia em pausa; não implementar agora.
**Registrado em:** 22/12/2026.
**Decisão:** aguardar uma necessidade concreta de uso antes de gastar tempo com a integração.

## Por que ficou em pausa

O JHOW já tem app web, Android e iPhone. Para quem já usa o app no dia a dia, um canal de WhatsApp
pode ser redundante. O ganho real seria outro: **notificação proativa, captura rápida e continuidade
fora do app** — por exemplo, mandar um áudio no caminho do trabalho ou receber o resumo da manhã no
WhatsApp.

O WhatsApp não deixa o agente mais inteligente, não substitui as telas de chat/criação/metas e não
deve atender contatos aleatórios. Se retomarmos, o escopo inicial será um número dedicado e uma
allowlist: **só o número do próprio owner fala com o JHOW**. Todos os outros contatos são ignorados
antes de chegar ao agente, para não gastar a chave de API do usuário nem responder em nome dele.

## Como seria, se retomarmos

1. Número dedicado, nunca o número principal do owner ou de cliente.
2. Um gateway pequeno e isolado; não misturar a sessão do WhatsApp ao processo de cada tenant.
3. Entrada apenas de mensagens do número autorizado; ignorar grupos, status, broadcast e desconhecidos.
4. Deduplicar pelo ID da mensagem; receber/responder de forma assíncrona.
5. Mapear instância → tenant → conversa, com segredo por conta.
6. Começar somente com texto; áudio e mídia depois.

O `companion/modules/triggers.py` tem webhooks, mas são unidirecionais (notificações para tarefas).
Não é um inbox de WhatsApp e não deve ser confundido com a integração.

## Comparação feita em dezembro/2026

| Projeto | Licença / custo | Situação na pesquisa | Veredito |
|---|---|---|---|
| [Evolution API](https://github.com/evolution-foundation/evolution-api) | Apache-2.0, self-host gratuito. A partir de 2.4 exige ativação `community` gratuita com e-mail/telefone e envia telemetria. O arquivo LICENSE também traz condições adicionais de marca/aviso de uso. | Versão estável 2.3.8; linha 2.4.0 em release candidates. Precisa PostgreSQL/MySQL e Redis. Usa Baileys. | **Melhor atalho para um MVP**, se retomar. Fixar versão; evitar `latest`. |
| [Baileys](https://github.com/WhiskeySockets/Baileys) | MIT, sem cadastro ou licenciamento; sem telemetria própria. | Biblioteca TypeScript, não um servidor. Node 20+. Exige construir sessão, QR, persistência, reconexão, API e fila. | **Melhor base de longo prazo** se houver tempo de desenvolvimento. |
| [WPPConnect Server](https://github.com/wppconnect-team/wppconnect-server) | Apache-2.0; self-host grátis; WPPConnect Cloud é opcional a partir de US$ 9,99/conexão/mês. | Usa Puppeteer e Chromium, Node 22.22.2; mais pesado e com mais partes móveis. | **Não escolher agora.** |

Atividade observada em 22/12/2026: os três repositórios tinham commits recentes. O tamanho aproximado
de comunidade era Baileys ~12 mil estrelas, Evolution API ~10 mil e WPPConnect Server ~1,1 mil.

## Riscos e custos que precisam estar claros

- **Não são oficiais.** Usam WhatsApp Web/Baileys por engenharia reversa. A Meta alerta que apps não
  oficiais podem causar bloqueio temporário ou permanente do número. Nunca usar número pessoal.
- **A API oficial da Meta não é grátis para este caso.** Como provedor de IA de uso geral, o Brasil
  está listado na política de AI Providers desde 11/03/2026, com cobrança por mensagem de serviço e
  aprovação da Meta. A franquia comum de 1.000 mensagens de serviço não deve ser assumida.
  Referência: <https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers>
- **Infra:** a KVM 2 atual tinha apenas ~1,5 GB de RAM disponível no último smoke. Evolution com
  Postgres/Redis/Manager, ou WPPConnect com Chromium, não deve ser colocado nela com folga. Usar VPS
  separada ou upgrade.
- **Privacidade:** conectar um WhatsApp faz o gateway *ver* eventos de outras conversas mesmo que a
  regra de negócio os ignore. A filtragem precisa acontecer imediatamente e nunca persistir conteúdo
  não autorizado.

## Critério para retomar

Retomar se um usuário (inclusive o owner) começar a pedir de verdade “me avisa no WhatsApp”, ou se
houver evidência de que notificações do app não são suficientes. Proposta de teste antes de integrar:
30 dias com número dedicado e allowlist, texto + resumo diário. Se o hábito não pegar, não investir.

Quando retomar, revalidar versões e licenças atuais — principalmente a licença e a ativação da
Evolution API, que mudaram recentemente.

## Referências consultadas

- <https://docs.evolutionfoundation.com.br/licensing>
- <https://github.com/evolution-foundation/evolution-api/blob/main/LICENSE>
- <https://github.com/WhiskeySockets/Baileys>
- <https://github.com/wppconnect-team/wppconnect-server/blob/main/README.pt-BR.md>
- <https://faq.whatsapp.com/1848531392146538?locale=pt-br>
- <https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers>
