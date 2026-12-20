import type { UIMediaAttachment, UIMessage } from "@/lib/types";

import { splitReply, type Card } from "./replyCards";
import { rememberedNotes } from "./fileKinds";
import type { ApprovalRecord, RoutingDecision } from "./companion-api";

/* ---------- Reply bubbles ---------- */

const FENCE = /^\s*(```|~~~)/;
const LIST_ITEM = /^\s*(?:[-*+]|\d+[.)])\s/;
const HEADING = /^\s*#{1,6}\s/;
/** Beyond this, a reply keeps its opening and closing lines and one body bubble. */
const MAX_BUBBLES = 4;

function paragraphs(content: string): string[] {
  const result: string[] = [];
  let current: string[] = [];
  let inFence = false;
  for (const line of content.split("\n")) {
    if (FENCE.test(line)) inFence = !inFence;
    if (!inFence && line.trim() === "") {
      if (current.length) result.push(current.join("\n"));
      current = [];
      continue;
    }
    current.push(line);
  }
  if (current.length) result.push(current.join("\n"));
  return result;
}

/* ---------- Generated media sent as links ---------- */

const MEDIA_URL = /https?:\/\/[A-Za-z0-9\-._~:/?#@!$&*+,;=%]+/g;
const VIDEO_PATH = /\.(?:mp4|m4v|mov|webm)$/i;
const IMAGE_PATH = /\.(?:png|jpe?g|gif|webp|avif)$/i;
const MARKDOWN_IMAGE = /!\[[^\]]*\]\([^)]*\)/g;
const MARKDOWN_LINK = /\[[^\]]*\]\(([^)\s]+)\)/g;

function mediaKind(url: string): "image" | "video" | null {
  let path: string;
  try {
    path = new URL(url).pathname;
  } catch {
    return null;
  }
  if (VIDEO_PATH.test(path)) return "video";
  if (IMAGE_PATH.test(path)) return "image";
  return null;
}

function mediaUrls(text: string): string[] {
  return [...text.replace(MARKDOWN_IMAGE, "").matchAll(MEDIA_URL)]
    .map((match) => match[0].replace(/[.,;:!?]+$/, ""))
    .filter((url) => mediaKind(url) !== null);
}

/**
 * Images and videos the companion links to. Generated media usually comes back
 * as a URL, so the chat shows it inline the way a person sends a photo.
 * Markdown images are left to the Markdown renderer.
 */
export function linkedMedia(content: string): UIMediaAttachment[] {
  const urls = [...new Set(mediaUrls(content))];
  return urls.map((url) => ({ kind: mediaKind(url) ?? "file", url }));
}

/** A paragraph that is nothing but a media link; the media itself replaces it. */
function isMediaOnly(paragraph: string): boolean {
  const urls = mediaUrls(paragraph);
  if (!urls.length) return false;
  let rest = paragraph.replace(MARKDOWN_LINK, (link, target: string) => (mediaKind(target) ? "" : link));
  for (const url of urls) rest = rest.split(url).join("");
  return rest.replace(/[\s\-*+>:：.,。、<>]/g, "") === "";
}

/** Fence marks with nothing inside (a model sometimes closes a card twice): no empty code bubble. */
const BARE_FENCE = /^(?:\s*(?:```|~~~)[\w-]*\s*(?:\n|$))+$/;

/**
 * Split an assistant reply into chat bubbles the way a person texts: each
 * paragraph is a bubble, while lists, code blocks and a heading with its body
 * stay together. Long replies become intro / body / closing, so a draft reads
 * "Here's a draft:" → the draft → "Good to send?".
 */
export function chunkReply(content: string): string[] {
  const merged: string[] = [];
  for (const paragraph of paragraphs(content)) {
    if (isMediaOnly(paragraph) || BARE_FENCE.test(paragraph)) continue;
    const previous = merged.at(-1);
    const continuesList =
      previous !== undefined &&
      LIST_ITEM.test(paragraph) &&
      LIST_ITEM.test(previous.split("\n").at(-1) ?? "");
    const followsHeading = previous !== undefined && HEADING.test(previous) && !previous.includes("\n");
    if (previous !== undefined && (continuesList || followsHeading)) {
      merged[merged.length - 1] = `${previous}\n\n${paragraph}`;
    } else {
      merged.push(paragraph);
    }
  }
  if (merged.length <= MAX_BUBBLES) return merged;
  return [merged[0], merged.slice(1, -1).join("\n\n"), merged[merged.length - 1]];
}

/* ---------- What the companion is doing right now ---------- */

export type ActivityKind =
  | "thinking"
  | "typing"
  | "search"
  | "read"
  | "files"
  | "run"
  | "image"
  | "schedule"
  | "send"
  | "recall"
  | "delegate"
  | "app"
  | "working";

export interface Activity {
  kind: ActivityKind;
  label: string;
}

const TOOL_ACTIVITY: Record<string, Activity> = {
  web_search: { kind: "search", label: "Pesquisando na web" },
  web_fetch: { kind: "read", label: "Lendo uma página web" },
  read_file: { kind: "files", label: "Folheando arquivos" },
  list_dir: { kind: "files", label: "Folheando arquivos" },
  find_files: { kind: "files", label: "Folheando arquivos" },
  grep: { kind: "files", label: "Folheando arquivos" },
  write_file: { kind: "files", label: "Organizando arquivos" },
  edit_file: { kind: "files", label: "Organizando arquivos" },
  apply_patch: { kind: "files", label: "Organizando arquivos" },
  exec: { kind: "run", label: "Executando um comando" },
  exec_session: { kind: "run", label: "Executando um comando" },
  generate_image: { kind: "image", label: "Desenhando um gráfico" },
  cron: { kind: "schedule", label: "Agendando um lembrete" },
  message: { kind: "send", label: "Enviando uma mensagem" },
  search_sessions: { kind: "recall", label: "Relembrando a conversa anterior" },
  read_session: { kind: "recall", label: "Relembrando a conversa anterior" },
  list_sessions: { kind: "recall", label: "Relembrando a conversa anterior" },
  spawn: { kind: "delegate", label: "Organizando a equipe" },
  subagent: { kind: "delegate", label: "Organizando a equipe" },
  create_goal: { kind: "delegate", label: "Elaborando um plano" },
  update_goal: { kind: "delegate", label: "Atualizando o plano" },
  rg: { kind: "files", label: "Folheando arquivos" },
  list_exec_sessions: { kind: "run", label: "Verificando comandos em execução" },
  run_cli_app: { kind: "run", label: "Usando um aplicativo de linha de comando" },
  send_session_message: { kind: "send", label: "Enviando mensagem para outra conversa" },
  my: { kind: "working", label: "Verificando as próprias configurações" },
  // Hermes Agent's tools (the agent behind the companion plugin).
  web_extract: { kind: "read", label: "Lendo uma página web" },
  terminal: { kind: "run", label: "Executando um comando" },
  execute_code: { kind: "run", label: "Executando código" },
  process_manage: { kind: "run", label: "Verificando comandos em execução" },
  search_files: { kind: "files", label: "Folheando arquivos" },
  patch: { kind: "files", label: "Organizando arquivos" },
  image_generate: { kind: "image", label: "Desenhando um gráfico" },
  vision_analyze: { kind: "read", label: "Analisando uma imagem" },
  cronjob_manage: { kind: "schedule", label: "Agendando um lembrete" },
  delegate_task: { kind: "delegate", label: "Organizando a equipe" },
  session_search: { kind: "recall", label: "Relembrando a conversa anterior" },
  memory: { kind: "recall", label: "Anotando" },
  todo_list: { kind: "working", label: "Montando uma lista de planos" },
  skill_view: { kind: "working", label: "Consultando as próprias notas" },
  skills_list: { kind: "working", label: "Consultando as próprias notas" },
  skill_manage: { kind: "working", label: "Organizando experiências" },
  text_to_speech: { kind: "app", label: "Gravando um áudio" },
  clarify: { kind: "thinking", label: "Pensando no que perguntar a você" },
  tool_search: { kind: "working", label: "Procurando a abordagem certa" },
  tool_describe: { kind: "working", label: "Procurando a abordagem certa" },
  // The companion plugin's own tools.
  trigger_add: { kind: "schedule", label: "Configurando um gatilho automático" },
  trigger_list: { kind: "schedule", label: "Verificando um gatilho automático" },
  trigger_remove: { kind: "schedule", label: "Excluindo um gatilho automático" },
  goal_list: { kind: "working", label: "Visualizando objetivo" },
  goal_add: { kind: "delegate", label: "Anotando objetivo" },
  goal_update: { kind: "delegate", label: "Atualizando progresso do objetivo" },
  goal_propose_plan: { kind: "delegate", label: "Ajustando plano" },
  browser_hand_over: { kind: "app", label: "Pedindo que você assuma o navegador" },
  helper_ask: { kind: "delegate", label: "Passando para o assistente" },
  browser_request: { kind: "delegate", label: "Pedindo ao assistente principal para usar o navegador" },
  credential_request: { kind: "app", label: "Pedindo que você preencha as credenciais" },
  avatar_create: { kind: "image", label: "Criando novo visual" },
  avatar_pick: { kind: "image", label: "Aplicando o visual escolhido" },
  avatar_reset: { kind: "image", label: "Restaurando o visual padrão" },
  avatar_animate: { kind: "image", label: "Animando o visual" },
  connect_request: { kind: "app", label: "Pedindo que você conecte o serviço" },
  helper_create: { kind: "delegate", label: "Criando novo assistente" },
  helper_note: { kind: "working", label: "Fazendo anotações de trabalho" },
  feed_post: { kind: "working", label: "Escrevendo publicação" },
};

/**
 * Parse Hermes MCP tool names in both current ``mcp__<server>__<tool>`` and
 * legacy ``mcp_<server>_<tool>`` forms.
 */
export function parseMcpToolName(name: string): { server: string; tool: string } | null {
  if (name.startsWith("mcp__")) {
    const rest = name.slice(5);
    const sep = rest.indexOf("__");
    if (sep > 0 && sep + 2 < rest.length) {
      return { server: rest.slice(0, sep), tool: rest.slice(sep + 2) };
    }
    return null;
  }
  if (name.startsWith("mcp_")) {
    const rest = name.slice(4);
    const sep = rest.indexOf("_");
    if (sep > 0 && sep + 1 < rest.length) {
      return { server: rest.slice(0, sep), tool: rest.slice(sep + 1) };
    }
    return null;
  }
  return null;
}

/** ``mcp__<server>__browser_click`` / ``mcp_<server>_browser_click`` or Hermes's own ``browser_click``. */
const BROWSER_TOOL = /^(?:mcp__?.+?__?)?(browser_[a-z_]+)$/;

const BROWSER_ACTIVITY: Record<string, string> = {
  browser_navigate: "Abrindo página da web",
  browser_navigate_back: "Voltando à página anterior",
  browser_snapshot: "Visualizando página da web",
  browser_take_screenshot: "Capturando tela",
  browser_click: "Clicando na página da web",
  browser_type: "Preenchendo página da web",
  browser_fill_form: "Preenchendo página da web",
  browser_select_option: "Preenchendo página da web",
  browser_press_key: "Operando página da web",
  browser_wait_for: "Aguardando carregamento da página",
  browser_tabs: "Alternando página da web",
  browser_back: "Voltando à página anterior",
  browser_press: "Operando página da web",
  browser_scroll: "Rolando página da web",
  browser_vision: "Visualizando página da web",
  browser_get_images: "Visualizando imagens na página da web",
};

export const THINKING: Activity = { kind: "thinking", label: "Pensando" };
const TYPING: Activity = { kind: "typing", label: "Digitando" };

export function toolActivity(name: string): Activity {
  const known = TOOL_ACTIVITY[name];
  if (known) return known;
  const mcp = parseMcpToolName(name);
  const browserTool = (mcp ? BROWSER_TOOL.exec(mcp.tool) : BROWSER_TOOL.exec(name))?.[1];
  if (browserTool) return { kind: "read", label: BROWSER_ACTIVITY[browserTool] ?? "Operando navegador" };
  const gated = approvalAction(name);
  if (gated) return { kind: "send", label: gated === "delete_event" ? "Preparando para excluir agenda" : "Preparando e-mail" };
  if (mcp) {
    if (mcp.server === "email") return { kind: "read", label: "Verificando caixa de entrada" };
    return { kind: "app", label: mcp.server ? `Em uso ${mcp.server}` : "Usando aplicativo" };
  }
  if (name.startsWith("mcp_")) {
    return { kind: "app", label: "Usando aplicativo" };
  }
  return { kind: "working", label: "Processando" };
}

/** Status for the header while a turn runs; ``null`` when idle. */
export function currentActivity(messages: UIMessage[], streaming: boolean): Activity | null {
  if (!streaming) return null;
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const message = messages[i];
    if (message.role === "user") break;
    const running = message.toolEvents?.filter((event) => event.phase === "start");
    if (running?.length) return toolActivity(String(running.at(-1)?.name ?? ""));
    if (message.role !== "assistant" || message.kind === "trace") continue;
    if (message.isStreaming && message.content.trim()) return TYPING;
    if (message.reasoningStreaming) return THINKING;
  }
  return THINKING;
}

/* ---------- Approvals ---------- */

/** Must match the gated actions in the server's ``approvals.py``. */
const GATED_MCP_ACTIONS: Record<string, ApprovalAction> = {
  send_email: "send_email",
  send_mail: "send_email",
  reply_email: "send_email",
  send_message: "send_email",
  forward_email: "forward_email",
  delete_emails: "delete_emails",
  delete_email: "delete_emails",
  trash_email: "delete_emails",
  email_command: "email_command",
  delete_event: "delete_event",
  remove_event: "delete_event",
};
const APPROVAL_TOOL = /^mcp__?.+?__?(send_email|send_mail|reply_email|send_message|forward_email|delete_emails|delete_email|trash_email|email_command|delete_event|remove_event)$/;
/** Local trigger that reports approval outcomes back into the chat. */
export const APPROVAL_TRIGGER_NAME = "Recibo de aprovação";

export type ApprovalAction =
  | "send_email"
  | "forward_email"
  | "delete_emails"
  | "email_command"
  | "delete_event"
  | "browser_submit"
  | "browser_upload"
  | "run_command"
  | "goal_plan"
  | "send_private"
  // Kinds the user set to 询问我 in 设置 → 权限.
  | "browse"
  | "payment"
  | "connector_read"
  | "connector_write"
  | "desktop"
  | "schedule";

/** Tools that always wait for approval; browser clicks depend on what they click. */
export function approvalAction(toolName: string): ApprovalAction | null {
  if (toolName === "goal_propose_plan") return "goal_plan";
  const mcp = parseMcpToolName(toolName);
  if (mcp && mcp.tool in GATED_MCP_ACTIONS) {
    return GATED_MCP_ACTIONS[mcp.tool];
  }
  const matched = APPROVAL_TOOL.exec(toolName)?.[1];
  return matched ? GATED_MCP_ACTIONS[matched] ?? null : null;
}

/** What an approval card is about, as decided by the server when the call was held. */
export function approvalKind(approval: ApprovalRecord): ApprovalAction {
  return (approval.action as ApprovalAction | undefined) || approvalAction(approval.tool_name) || "email_command";
}

/** The tool result the gateway returns for a call it held for approval. */
const DEFERRED_RESULT = "[Aguardando confirmação do usuário]";

function wasDeferred(event: { name?: string; result?: unknown }): boolean {
  return (
    Boolean(event.name && approvalAction(event.name)) ||
    (typeof event.result === "string" && event.result.startsWith(DEFERRED_RESULT))
  );
}

/**
 * Call ids of gated tool calls that have finished in the thread. A finished
 * call has its approval recorded on the server, so these drive refetching.
 */
export function approvalCallIds(messages: UIMessage[]): string[] {
  const ids = new Set<string>();
  for (const message of messages) {
    for (const event of message.toolEvents ?? []) {
      if (event.call_id && event.name && event.phase !== "start" && wasDeferred(event)) {
        ids.add(event.call_id);
      }
    }
  }
  return [...ids];
}

/* ---------- Chat stream items ---------- */

export type ChatItem =
  | { type: "day"; id: string; label: string }
  /** A small grey line, not a message (a helper learned one of the user's habits, or a memory was saved). */
  | { type: "notice"; id: string; text: string; kind?: "memory"; note?: string }
  | { type: "user"; id: string; message: UIMessage }
  | {
      type: "reply";
      id: string;
      message: UIMessage;
      /** The text bubbles alone. */
      bubbles: string[];
      /** Bubbles and cards in reply order. */
      blocks: ReplyBlock[];
      media: UIMediaAttachment[];
      /** Under a turn's last reply when it used tools: its steps and how long it took (做了 6 步 ›). */
      task?: TurnTask;
    }
  | { type: "approval"; id: string; approval: ApprovalRecord };

export interface TurnTask {
  steps: { id: string; title: string; failed: boolean }[];
  /** From the question to the last reply. */
  ms: number;
}

/** "8 秒", "1 分 12 秒", "1 小时 3 分". */
export function elapsedWords(ms: number): string {
  const seconds = Math.max(1, Math.floor(ms / 1000));
  const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
  if (seconds < 60) return plural(seconds, "segundo", "segundos");
  if (seconds < 3600) {
    const minutes = Math.floor(seconds / 60);
    const rest = seconds % 60;
    return `${plural(minutes, "minuto", "minutos")}${rest ? ` ${plural(rest, "segundo", "segundos")}` : ""}`;
  }
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${plural(hours, "hora", "horas")}${minutes ? ` ${plural(minutes, "minuto", "minutos")}` : ""}`;
}

/** Bookkeeping (recall, notes, tool lookups) stays out of 做过的事; the header still says it. */
const QUIET_TOOLS = new Set(["recall", "thinking", "working"]);

/** The plumbing of a task (shell commands, code, reading files and its own notes): how it worked,
 * not what it did for the user, so 做过的事 leaves it out
 * (while it runs, the header still says what it is doing). */
const BEHIND_THE_SCENES = new Set([
  "exec", "exec_session", "terminal", "execute_code", "process",
  "read_file", "list_dir", "find_files", "grep", "rg", "search_files",
  "skill_view", "skills_list", "todo", ...QUIET_TOOLS,
]);

/** Also looking things up for itself (its lists, its tools) and its own housekeeping. */
function behindTheScenes(name: string): boolean {
  return BEHIND_THE_SCENES.has(name) || /(^list_|_list$|_recent$|_describe$|^tool_search$)/.test(name)
    || toolActivity(name).kind === "working";
}

function replyItem(message: UIMessage): Extract<ChatItem, { type: "reply" }> {
  const blocks = replyBlocks(message.content, message.isStreaming);
  return {
    type: "reply",
    id: message.id,
    message,
    blocks,
    bubbles: blocks.flatMap((block) => (block.type === "bubble" ? [block.text] : [])),
    // A URL still streaming in would reload the player on every token.
    media: message.isStreaming ? [] : linkedMedia(message.content),
  };
}

export type ReplyBlock = { type: "bubble"; text: string } | { type: "card"; card: Card } | { type: "pending"; kind?: "ui" };

/** A reply as texting bubbles with its interactive cards in place. */
export function replyBlocks(content: string, streaming = false): ReplyBlock[] {
  return splitReply(content, streaming).flatMap((part): ReplyBlock[] =>
    part.type === "text" ? chunkReply(part.text).map((text) => ({ type: "bubble", text })) : [part],
  );
}

function isApprovalReceipt(message: UIMessage): boolean {
  return message.source?.label === APPROVAL_TRIGGER_NAME;
}

/** Proactive message (scheduled task, trigger) rather than a reply to the user. */
export function isProactive(message: UIMessage): boolean {
  return message.role === "assistant" && !!message.source && !isApprovalReceipt(message);
}

function isVisibleReply(message: UIMessage): boolean {
  if (message.role !== "assistant" || message.kind === "trace") return false;
  // Narration emitted between tool calls ("Let me look at…") is progress, not
  // a reply; the header status already says what the companion is doing.
  if (message.activityKind === "model") return false;
  // The gateway's "still working" notices (⏳ …): the chips and the header already show progress.
  if (message.content.trimStart().startsWith("⏳")) return false;
  return (
    message.content.trim().length > 0 ||
    Boolean(message.reasoning?.trim()) ||
    !!message.media?.length ||
    !!message.images?.length
  );
}

const DAY_GAP_MS = 60 * 60 * 1000;

export function dayLabel(timestamp: number, now = Date.now()): string {
  const date = new Date(timestamp);
  const time = date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
  const startOfToday = new Date(now);
  startOfToday.setHours(0, 0, 0, 0);
  const dayMs = 24 * 60 * 60 * 1000;
  // Next runs of scheduled tasks are in the future.
  const startOfTomorrow = new Date(startOfToday);
  startOfTomorrow.setDate(startOfTomorrow.getDate() + 1);
  const startOfDayAfter = new Date(startOfTomorrow);
  startOfDayAfter.setDate(startOfDayAfter.getDate() + 1);
  if (timestamp >= startOfDayAfter.getTime()) return `${date.getDate()}/${date.getMonth() + 1} ${time}`;
  if (timestamp >= startOfTomorrow.getTime()) return `Amanhã ${time}`;
  if (timestamp >= startOfToday.getTime()) return `Hoje ${time}`;
  if (timestamp >= startOfToday.getTime() - dayMs) return `Ontem ${time}`;
  return `${date.getDate()}/${date.getMonth() + 1} ${time}`;
}

/** Messages as a texting thread: user turns, chunked replies, approval cards, time separators. */
export function chatItems(messages: UIMessage[], now = Date.now(), approvals: ApprovalRecord[] = []): ChatItem[] {
  const items: ChatItem[] = [];
  const byCallId = new Map(approvals.map((approval) => [approval.call_id, approval]));
  const placed = new Set<string>();
  let lastTime: number | null = null;
  // What it saved about the user in a turn (已记住：…), shown after that turn's last reply.
  const remembered = new Map<string, string[]>();
  const lastReplyOf = new Map<string, number>();
  // Each turn's steps (one per tool call, its end replacing its start) and its first moment.
  const steps = new Map<string, Map<string, TurnTask["steps"][number]>>();
  const startOf = new Map<string, number>();
  // What it does on the way to a reply isn't listed in the thread: the header says it live
  // (正在操作浏览器…), and 做过的事 keeps the record.
  for (const message of messages) {
    // An approval card sits where the companion asked for it.
    for (const event of message.toolEvents ?? []) {
      const approval = event.call_id ? byCallId.get(event.call_id) : undefined;
      if (approval && !placed.has(approval.id)) {
        placed.add(approval.id);
        items.push({ type: "approval", id: approval.id, approval });
      }
      if (message.turnId && event.call_id && event.name && (event.phase === "end" || event.phase === "error")) {
        const turnSteps = steps.get(message.turnId) ?? new Map();
        turnSteps.set(event.call_id, {
          id: event.call_id,
          title: describeToolCall(String(event.name), event.arguments),
          failed: event.phase === "error" || Boolean(event.error),
        });
        steps.set(message.turnId, turnSteps);
      }
      const notes = message.turnId ? rememberedNotes(event) : [];
      if (notes.length && message.turnId) {
        const kept = remembered.get(message.turnId) ?? [];
        remembered.set(message.turnId, [...kept, ...notes.filter((note) => !kept.includes(note))]);
      }
    }
    if (message.turnId && message.createdAt && !startOf.has(message.turnId)) startOf.set(message.turnId, message.createdAt);
    if (message.source?.kind === "notice") {
      if (message.content.trim()) items.push({ type: "notice", id: message.id, text: message.content.trim() });
      continue;
    }
    const isUser = message.role === "user";
    if (!isUser && !isVisibleReply(message)) continue;
    if (message.createdAt && (lastTime === null || message.createdAt - lastTime > DAY_GAP_MS)) {
      items.push({ type: "day", id: `day-${message.id}`, label: dayLabel(message.createdAt, now) });
    }
    if (message.createdAt) lastTime = message.createdAt;
    items.push(isUser ? { type: "user", id: message.id, message } : replyItem(message));
    if (!isUser && message.turnId) lastReplyOf.set(message.turnId, items.length - 1);
  }
  for (const [turn, index] of lastReplyOf) {
    const reply = items[index];
    const turnSteps = [...(steps.get(turn)?.values() ?? [])];
    if (reply.type === "reply" && turnSteps.length) {
      reply.task = { steps: turnSteps, ms: Math.max(0, (reply.message.createdAt ?? 0) - (startOf.get(turn) ?? reply.message.createdAt ?? 0)) };
    }
  }
  // Last first, so the places of the earlier ones don't move.
  for (const [turn, index] of [...lastReplyOf].sort((a, b) => b[1] - a[1])) {
    const notes = remembered.get(turn) ?? [];
    items.splice(
      index + 1,
      0,
      ...notes.map((note, n) => ({
        type: "notice" as const,
        kind: "memory" as const,
        id: `remembered-${turn}-${n}`,
        text: `✓ Lembrado: ${note}`,
        note,
      })),
    );
  }
  // A card whose request is not in the loaded history still shows at the end
  // while it needs an answer, and briefly after, so the outcome stays visible.
  for (const approval of approvals) {
    if (placed.has(approval.id)) continue;
    const recentlyDecided =
      approval.decided_at_ms !== null && now - approval.decided_at_ms < RECENT_DECISION_MS;
    if (approval.status === "pending" || recentlyDecided) {
      items.push({ type: "approval", id: approval.id, approval });
    }
  }
  return items;
}

const RECENT_DECISION_MS = 15 * 60 * 1000;

/** Whether to show the "•••" bubble: a turn is running and no reply text has started yet. */
export function awaitingReply(messages: UIMessage[], streaming: boolean): boolean {
  if (!streaming) return false;
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const message = messages[i];
    if (message.role === "user") return true;
    if (isVisibleReply(message)) return !message.isStreaming;
  }
  return true;
}

/* ---------- Activity log ---------- */

export interface ActivityEntry {
  id: string;
  /** An approved/declined action, a scheduled-task run, or any other tool call. */
  kind: "approval" | "task" | "action";
  /** For tool calls: what sort of thing it did (picks the icon). */
  activity?: ActivityKind;
  title: string;
  /** Empty when there is nothing to add (a tool call that simply worked). */
  status: string;
  tone: "ok" | "bad" | "pending" | "muted";
  at: number;
}

const APPROVAL_VERBS: Record<ApprovalAction, string> = {
  send_email: "Enviar e-mail",
  forward_email: "Encaminhar e-mail",
  delete_emails: "Excluir e-mail",
  email_command: "Ações de e-mail",
  delete_event: "Excluir evento",
  browser_submit: "Clicar no botão na página",
  browser_upload: "Enviar arquivo para a página web",
  run_command: "Executar comando",
  goal_plan: "Modificar plano do objetivo",
  send_private: "Enviar informações para o site",
  browse: "Abrir página web",
  payment: "Pagar ou fazer pedido",
  connector_read: "Ler serviços conectados",
  connector_write: "Modificar nos serviços conectados",
  desktop: "Acessar arquivos/tela do computador",
  schedule: "Definir tarefa agendada",
};

const APPROVAL_STATUS: Record<ApprovalRecord["status"], [string, ActivityEntry["tone"]]> = {
  pending: ["Aguardando sua confirmação", "pending"],
  executed: ["Concluído", "ok"],
  failed: ["Não deu certo", "bad"],
  rejected: ["Você cancelou", "muted"],
};

/** Normalize string[], comma/semicolon-separated strings, or scalars into clean string items. */
export function normalizeAddressList(value: unknown): string[] {
  if (Array.isArray(value)) {
    return value
      .map((item) => (typeof item === "string" || typeof item === "number" ? String(item).trim() : ""))
      .filter(Boolean);
  }
  if (typeof value === "string") {
    return value
      .split(/[,;\n]+/)
      .map((item) => item.trim())
      .filter(Boolean);
  }
  return [];
}

/** Read email recipients from ``recipients`` or fallback ``to`` (matching backend ``_recipients``). */
export function approvalRecipients(args: Record<string, unknown>): string[] {
  const primary = normalizeAddressList(args.recipients);
  return primary.length > 0 ? primary : normalizeAddressList(args.to);
}

/** Normalize message/email/item IDs supplied as string[], number[], or comma-separated strings. */
export function normalizeIdList(value: unknown): string[] {
  if (Array.isArray(value)) {
    return value
      .filter(
        (item): item is string | number =>
          (typeof item === "string" && item.trim().length > 0) ||
          (typeof item === "number" && Number.isFinite(item)),
      )
      .map((item) => String(item).trim());
  }
  if (typeof value === "number" && Number.isFinite(value)) {
    return [String(value)];
  }
  if (typeof value === "string") {
    return value
      .split(/[,;\s]+/)
      .map((item) => item.trim())
      .filter(Boolean);
  }
  return [];
}

function approvalTitle(approval: ApprovalRecord): string {
  // "要在 apple.com.cn 上点「立即购买」": its first sentence says it all.
  const summary = approval.context?.browser?.summary;
  if (summary) return summary.split("。")[0];
  const verb = APPROVAL_VERBS[approvalKind(approval)];
  const to = approvalRecipients(approval.arguments).join("、");
  const subject = typeof approval.arguments.subject === "string" ? approval.arguments.subject : "";
  const element = typeof approval.arguments.element === "string" ? approval.arguments.element : "";
  const site = approval.context?.egress?.host ?? "";
  return [verb, to && `Para ${to}`, subject && `「${subject}」`, element && `「${element}」`, site && `（${site}）`]
    .filter(Boolean)
    .join(" ");
}

/* ---------- What a connection lets it do ---------- */

/** Tools whose name says they only look (``list_events``, ``get_email``…). */
const READ_ONLY_TOOL = /^(list|get|search|read|query|find|check|debug|fetch|view|describe|count|lookup)_/;

/** ``mcp__<server>__<tool>`` / ``mcp_<server>_<tool>`` → ``<tool>`` (including ``-`` → ``_`` sanitized server names). */
export function rawToolName(name: string, server: string): string {
  const sanitized = server.replace(/[^A-Za-z0-9_]/g, "_");
  for (const prefix of [`mcp__${sanitized}__`, `mcp__${server}__`, `mcp_${sanitized}_`, `mcp_${server}_`]) {
    if (name.startsWith(prefix)) return name.slice(prefix.length);
  }
  return name;
}

export function isReadOnlyTool(raw: string): boolean {
  return READ_ONLY_TOOL.test(raw);
}

const TOOL_LABELS: Record<string, string> = {
  list_calendars: "Ver calendário",
  list_events: "Ver agenda",
  create_event: "Adicionar evento",
  update_event: "Editar evento",
  delete_event: "Excluir evento",
  debug_calendar_connection: "Verificar conexão do calendário",
  send_email: "Enviar e-mail",
  forward_email: "Encaminhar e-mail",
  delete_emails: "Excluir e-mail",
  email_command: "Executar comando de protocolo de e-mail",
  generate_video: "Gerar vídeo",
  query_video_generation: "Ver progresso do vídeo",
  text_to_image: "Gerar imagem",
  text_to_audio: "Gerar voz",
  voice_clone: "Clonar voz",
  voice_design: "Projetar voz",
  list_voices: "Ver vozes disponíveis",
  play_audio: "Reproduzir áudio",
  browser_navigate: "Abrir página web",
  browser_navigate_back: "Voltar à página anterior",
  browser_snapshot: "Ver página web",
  browser_take_screenshot: "Captura de tela",
  browser_click: "Clique",
  browser_type: "Entrada",
  browser_fill_form: "Preencher formulário",
  browser_select_option: "Selecionar opção",
  browser_press_key: "Pressionar tecla",
  browser_hover: "Passar o mouse",
  browser_drag: "Arrastar",
  browser_drop: "Arrastar arquivo para dentro",
  browser_file_upload: "Enviar arquivo",
  browser_find: "Pesquisar na página web",
  browser_wait_for: "Aguardar carregamento da página",
  browser_tabs: "Alternar abas",
  browser_handle_dialog: "Tratar pop-up",
  browser_evaluate: "Executar script da página web",
  browser_resize: "Redimensionar janela",
  browser_emulate_media: "Alternar modo de exibição",
  browser_console_messages: "Ver console da página web",
  browser_network_requests: "Ver requisições de rede",
  browser_network_request: "Ver detalhes da requisição de rede",
  browser_close: "Fechar navegador",
};

/** A connector tool in plain words; unknown ones keep their own name, made readable. */
export function toolLabel(raw: string): string {
  return TOOL_LABELS[raw] ?? raw.replace(/_/g, " ");
}

/* ---------- What it did, in plain words ---------- */

function argText(args: unknown, ...keys: string[]): string {
  if (!args || typeof args !== "object") return "";
  for (const key of keys) {
    const value = (args as Record<string, unknown>)[key];
    if (typeof value === "string" && value.trim()) return value.trim();
  }
  return "";
}

function shorten(text: string, max = 36): string {
  const flat = text.replace(/\s+/g, " ");
  return flat.length > max ? `${flat.slice(0, max - 1)}…` : flat;
}

function siteOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return shorten(url);
  }
}

function fileOf(path: string): string {
  return path.split(/[\\/]/).filter(Boolean).at(-1) ?? path;
}

/** Connector tools by their last word (``mcp_<server>_<tool>``). */
const APP_ACTIONS: Record<string, (args: unknown) => string> = {
  list_events: () => "Visualizou a agenda",
  create_event: (args) => {
    const title = argText((args as Record<string, unknown>)?.create_event_request ?? args, "title", "summary");
    return title ? `Adicionou o agendamento «${shorten(title)}」` : "Adicionou um evento";
  },
  update_event: () => "Editou um evento",
  list_calendars: () => "Visualizou o calendário",
  generate_video: (args) => `Iniciando a geração do vídeo:${shorten(argText(args, "prompt"))}`,
  query_video_generation: () => "Visualizou o progresso da geração do vídeo",
  text_to_image: (args) => `Gerou a imagem:${shorten(argText(args, "prompt"))}`,
  text_to_audio: () => "Gerou um trecho de voz",
  browser_navigate: (args) => `Abriu a página ${siteOf(argText(args, "url"))}`,
  browser_navigate_back: () => "Voltou para a página anterior na web",
  browser_snapshot: () => "Visualizou o conteúdo da página web",
  browser_take_screenshot: () => "Capturou a tela da página web",
  browser_click: (args) => `Clicou em « na página${shorten(argText(args, "element"), 24)}」`,
  browser_type: (args) => `Em « na página${shorten(argText(args, "element"), 20)}» digitou conteúdo`,
  browser_fill_form: () => "Preencheu um formulário na página web",
  browser_select_option: (args) => `Selecionou « na página${shorten(argText(args, "element"), 20)}」`,
  browser_file_upload: () => "Enviou um arquivo para a página web",
  browser_press_key: (args) => `Pressionou  na página${argText(args, "key")}`.trim(),
  browser_tabs: () => "Mudou de aba do navegador",
  browser_close: () => "Fechou o navegador",
};

/** One finished tool call as a sentence, e.g. "搜索了「东京天气」". */
export function describeToolCall(name: string, args: unknown): string {
  switch (name) {
    case "helper_ask":
      return `Entregue a «${shorten(argText(args, "helper"), 12)}」：${shorten(argText(args, "task"), 24)}`;
    case "connect_request":
      return `Por favor, conecte ${shorten(argText(args, "service"), 16)}`;
    case "helper_create":
      return `Criou o assistente «${shorten(argText(args, "name", "title"), 12)}」`;
    case "web_search":
      return `Pesquisou «${shorten(argText(args, "query", "q"))}」`;
    case "web_fetch":
      return `Visualizou a página ${siteOf(argText(args, "url"))}`;
    case "read_file":
    case "list_dir":
    case "find_files":
    case "grep":
    case "rg":
      return `Folheou ${fileOf(argText(args, "path", "pattern")) || "文件"}`;
    case "list_sessions":
    case "read_session":
    case "search_sessions":
      return "Reviu conversas anteriores";
    case "write_file":
    case "edit_file":
    case "apply_patch":
      return `Organizou os arquivos ${fileOf(argText(args, "path"))}`.trim();
    case "exec":
    case "exec_session":
      return `Executou o comando ${shorten(argText(args, "command", "cmd"), 28)}`.trim();
    case "generate_image":
      return `Gerou uma imagem:${shorten(argText(args, "prompt"))}`;
    case "cron": {
      const action = argText(args, "action");
      if (action === "add") return `Agendou a tarefa programada「${shorten(argText(args, "name", "message"))}」`;
      if (action === "remove") return "Cancelou uma tarefa agendada";
      return "Verificou tarefas agendadas";
    }
    case "message":
      return "Enviou uma mensagem para você";
    case "spawn":
    case "subagent":
      return "Designou um assistente para fazer algo";
    case "create_goal":
      return "Criou um plano";
    case "update_goal":
      return "Atualizou o progresso do plano";
    case "my":
      return "Verificou as próprias configurações";
  }
  const mcp = parseMcpToolName(name);
  if (mcp) {
    const known = APP_ACTIONS[mcp.tool];
    if (known) return known(args);
    if (mcp.tool.startsWith("browser_")) return "Operou o navegador";
    if (mcp.server === "email") return "Verificou o e-mail";
    return `Usou ${mcp.server}（${mcp.tool}）`;
  }
  return toolActivity(name).label.replace(/^正在/, "");
}

/** Finished tool calls in the chat, newest first; actions shown as approval cards are left out. */

export function toolActions(messages: UIMessage[]): ActivityEntry[] {
  const entries = new Map<string, ActivityEntry>();
  for (const message of messages) {
    for (const event of message.toolEvents ?? []) {
      const name = String(event.name ?? "");
      if (!name || !event.call_id || wasDeferred(event) || behindTheScenes(name)) continue;
      if (event.phase !== "end" && event.phase !== "error") continue;
      const failed = event.phase === "error" || Boolean(event.error);
      entries.set(event.call_id, {
        id: event.call_id,
        kind: "action",
        activity: toolActivity(name).kind,
        title: describeToolCall(name, event.arguments),
        status: failed ? "Ocorreu um erro" : "",
        tone: failed ? "bad" : "muted",
        at: message.createdAt,
      });
    }
  }
  return [...entries.values()];
}

/** Everything done (or waiting to be done) on the user's behalf, newest first. */
export function activityLog(
  approvals: ApprovalRecord[],
  jobs: {
    id: string;
    name: string;
    runs?: { id?: string; at_ms: number; status: string }[];
    state?: { run_history?: { run_at_ms: number; status: string }[] };
  }[],
  messages: UIMessage[] = [],
  limit = 30,
): ActivityEntry[] {
  const entries: ActivityEntry[] = approvals.map((approval) => {
    const [status, tone] = APPROVAL_STATUS[approval.status];
    return {
      id: approval.id,
      kind: "approval",
      title: approvalTitle(approval),
      status,
      tone,
      at: approval.decided_at_ms ?? approval.created_at_ms,
    };
  });
  for (const job of jobs) {
    if (job.runs?.length) {
      for (const run of job.runs) {
        entries.push({
          id: `${job.id}-${run.id ?? run.at_ms}`,
          kind: "task",
          title: job.name,
          status: run.status === "ok" ? "Executado" : run.status === "skipped" ? "Ignorado" : "Ocorreu um erro",
          tone: run.status === "ok" ? "ok" : run.status === "skipped" ? "muted" : "bad",
          at: run.at_ms,
        });
      }
    } else {
      for (const run of job.state?.run_history ?? []) {
        entries.push({
          id: `${job.id}-${run.run_at_ms}`,
          kind: "task",
          title: job.name,
          status: run.status === "ok" ? "Executado" : run.status === "skipped" ? "Ignorado" : "Ocorreu um erro",
          tone: run.status === "ok" ? "ok" : run.status === "skipped" ? "muted" : "bad",
          at: run.run_at_ms,
        });
      }
    }
  }
  entries.push(...toolActions(messages));
  return entries.sort((a, b) => b.at - a.at).slice(0, limit);
}

/* ---------- Who answered ---------- */

export interface ReplyRoute {
  /** The preset (or model) that wrote this reply. */
  answeredBy: string;
  /** Why it was chosen, when the router made the choice. */
  why: string | null;
  /** The chosen model failed and a fallback answered instead. */
  fallback: boolean;
  /** Underlying model id when distinct from preset name. */
  model?: string | null;
  /** Provider label when supplied in sanitized model_meta. */
  provider?: string | null;
  /** Reasoning effort used for this reply, if any. */
  reasoningEffort?: string | null;
}

/** Shown under a reply when sanitized model_meta is present, or when the router/fallback acted. */
export function replyRoute(message: UIMessage, decisions: ReadonlyMap<string, RoutingDecision>): ReplyRoute | null {
  const decision = message.turnId ? decisions.get(message.turnId) : undefined;
  const source = message.responseSources?.at(-1);
  const meta = message.modelMeta;
  const fallback = Boolean(meta?.fallback || source?.fallback);
  if (!meta && !decision && !fallback) return null;
  const answeredBy =
    meta?.model_preset || meta?.model || source?.preset || source?.model || decision?.preset;
  if (!answeredBy) return null;
  const why = decision ? (decision.reason ? `${decision.rule}：${decision.reason}` : decision.rule) : null;
  const route: ReplyRoute = {
    answeredBy,
    why,
    fallback,
  };
  if (meta) {
    if (meta.model) route.model = meta.model;
    if (meta.provider) route.provider = meta.provider;
    if (meta.reasoning_effort) route.reasoningEffort = meta.reasoning_effort;
  }
  return route;
}
