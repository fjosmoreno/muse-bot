import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  CalendarX,
  Check,
  CircleAlert,
  Clock,
  CreditCard,
  Globe,
  Loader2,
  Mail,
  Monitor,
  Plug,
  ShieldAlert,
  SquareTerminal,
  Target,
  Trash2,
  Upload,
  X,
} from "lucide-react";

import type { ApprovalRecord, ApprovalScope } from "./companion-api";
import {
  approvalKind,
  approvalRecipients,
  normalizeAddressList,
  normalizeIdList,
  type ApprovalAction,
} from "./presentation";

const ACTIONS: Record<ApprovalAction, { title: string; confirm: string; done: string }> = {
  send_email: { title: "E-mail", confirm: "Enviar", done: "Enviado" },
  forward_email: { title: "Encaminhar e-mail", confirm: "Encaminhar", done: "Encaminhado" },
  delete_emails: { title: "Excluir e-mail", confirm: "Excluir", done: "Excluído" },
  email_command: { title: "Ações de e-mail", confirm: "Executar", done: "Executado" },
  delete_event: { title: "Excluir evento", confirm: "Excluir", done: "Excluído" },
  browser_submit: { title: "Clicar no botão na página", confirm: "Clique", done: "Já cliquei" },
  browser_upload: { title: "Enviar arquivo para a página web", confirm: "Enviar", done: "Enviado" },
  run_command: { title: "Executar comando", confirm: "Executar", done: "Permitido" },
  goal_plan: { title: "Ajustar plano", confirm: "Usar novo plano", done: "Trocado para novo plano" },
  send_private: { title: "Enviar informações para o site", confirm: "Permitir envio", done: "Enviado" },
  browse: { title: "Abrir página web", confirm: "Permitir", done: "Permitido" },
  payment: { title: "Pagar ou fazer pedido", confirm: "Confirmar pagamento", done: "Confirmado" },
  connector_read: { title: "Ler serviços conectados", confirm: "Permitir", done: "Permitido" },
  connector_write: { title: "Modificar nos serviços conectados", confirm: "Permitir", done: "Permitido" },
  desktop: { title: "Acessar arquivos/tela do computador", confirm: "Permitir", done: "Permitido" },
  schedule: { title: "Definir tarefa agendada", confirm: "Permitir", done: "Permitido" },
};

const SCOPE_LABELS: Record<ApprovalScope, string> = { once: "Apenas desta vez", "24h": "Dentro de 24 horas", always: "Permitir sempre" };

/** What a standing yes covers, in words: "发给 a@x.com" for mail, the reason for a command. */
function grantSubject(approval: ApprovalRecord, action: ApprovalAction, args: Record<string, unknown>): string {
  if (action === "send_email" || action === "forward_email") {
    const to = approvalRecipients(args).join("、");
    return to ? `Enviar para ${to}` : "";
  }
  if (action === "send_private") return approval.context?.egress?.host ? `Enviar para ${approval.context.egress.host}` : "";
  if (action === "run_command") return text(args.reason);
  return "";
}

function standingLabel(scope: ApprovalScope, subject: string): string {
  const what = subject ? `「${subject}」` : "Mesma coisa";
  return scope === "24h" ? `Permitir tudo por 24 horas: ${what}` : `Permitir sempre: ${what}`;
}

const DESTRUCTIVE: ReadonlySet<ApprovalAction> = new Set(["delete_emails", "delete_event"]);

function ActionIcon({ action, paying }: { action: ApprovalAction; paying?: boolean }) {
  if (paying || action === "payment") return <CreditCard className="h-4 w-4" />;
  if (action === "delete_event") return <CalendarX className="h-4 w-4" />;
  if (action === "delete_emails") return <Trash2 className="h-4 w-4" />;
  if (action === "browser_submit" || action === "browse") return <Globe className="h-4 w-4" />;
  if (action === "browser_upload") return <Upload className="h-4 w-4" />;
  if (action === "run_command") return <SquareTerminal className="h-4 w-4" />;
  if (action === "goal_plan") return <Target className="h-4 w-4" />;
  if (action === "send_private") return <ShieldAlert className="h-4 w-4" />;
  if (action === "schedule") return <Clock className="h-4 w-4" />;
  if (action === "connector_read" || action === "connector_write") return <Plug className="h-4 w-4" />;
  if (action === "desktop") return <Monitor className="h-4 w-4" />;
  return <Mail className="h-4 w-4" />;
}

function list(value: unknown): string {
  return normalizeAddressList(value).join("、");
}

function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function scalarText(value: unknown): string {
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return "";
}

function Field({ label, value }: { label: string; value: string }) {
  if (!value) return null;
  return (
    <div className="flex gap-3 text-[14px] leading-5">
      <span className="c-muted w-12 shrink-0">{label}</span>
      <span className="min-w-0 flex-1 break-words">{value}</span>
    </div>
  );
}

/** The plan as it is (finished steps stay) next to the proposed remaining steps. */
function PlanChange({ current, proposed }: { current: { text: string; status: string }[]; proposed: string[] }) {
  const kept = current.filter((step) => step.status === "done");
  const replaced = current.filter((step) => step.status !== "done");
  return (
    <div className="mt-3 grid gap-3 text-[14px] leading-5">
      {replaced.length > 0 && (
        <div>
          <p className="c-muted mb-1 text-[12px]">Plano atual</p>
          <ol className="c-muted flex flex-col gap-1">
            {replaced.map((step) => (
              <li key={step.text} className="line-through">{step.text}</li>
            ))}
          </ol>
        </div>
      )}
      <div>
        <p className="c-muted mb-1 text-[12px]">{kept.length ? `Novo plano (as etapas concluídas de ${kept.length} são mantidas)` : "Novo plano"}</p>
        <ol className="flex list-decimal flex-col gap-1 pl-5">
          {proposed.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </div>
    </div>
  );
}

function StatusLine({ approval, done }: { approval: ApprovalRecord; done: string }) {
  if (approval.status === "executed") {
    return (
      <p className="flex items-center gap-1.5 text-[14px] font-medium" style={{ color: "var(--c-online)" }}>
        <Check className="h-4 w-4" aria-hidden="true" />
        {done}
      </p>
    );
  }
  if (approval.status === "rejected") {
    return (
      <p className="c-muted flex items-center gap-1.5 text-[14px]">
        <X className="h-4 w-4" aria-hidden="true" />
        {approval.action === "goal_plan" ? "Manter o plano original" : "Cancelado, não executado"}
      </p>
    );
  }
  return (
    <p className="c-danger flex items-start gap-1.5 text-[14px]">
      <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <span>Não foi possível:{approval.result || "erro desconhecido"}</span>
    </p>
  );
}

/**
 * The exact action the companion wants to take, shown before anything happens.
 * Only the buttons here can run it; the server executes the recorded arguments.
 */
export function ApprovalCard({
  approval,
  onDecide,
  bare = false,
  onLater,
}: {
  approval: ApprovalRecord;
  onDecide: (approval: ApprovalRecord, decision: "approve" | "reject", scope?: ApprovalScope) => Promise<void>;
  /** Inside a sheet: no card of its own. */
  bare?: boolean;
  /** Close without deciding (the sheet): the card stays in the chat. */
  onLater?: () => void;
}) {
  const action = approvalKind(approval);
  const browser = approval.context?.browser;
  // A press that may buy something reads as what it is, whatever kind of click it was held as.
  const copy = browser?.paying ? ACTIONS.payment : ACTIONS[action];
  const args = approval.arguments;
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  const standing = (approval.scopes ?? ["once"]).filter((option) => option !== "once");
  const subject = grantSubject(approval, action, args);
  const [scope, setScope] = useState<ApprovalScope>("once");
  const pending = approval.status === "pending";
  const destructive = DESTRUCTIVE.has(action);
  const paying = action === "payment" || Boolean(browser?.paying);
  const expiresAtMs = typeof approval.expires_at_ms === "number" ? approval.expires_at_ms : null;
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (!pending || expiresAtMs === null || nowMs >= expiresAtMs) return;
    const delay = Math.min(Math.max(1_000, expiresAtMs - Date.now()), 30_000);
    const timer = window.setTimeout(() => setNowMs(Date.now()), delay);
    return () => window.clearTimeout(timer);
  }, [pending, expiresAtMs, nowMs]);
  const expired = pending && expiresAtMs !== null && nowMs >= expiresAtMs;
  const body = text(args.body);
  // Offer "展开全文" only when the clamped body actually hides text (wrapping included).
  const bodyRef = useRef<HTMLParagraphElement>(null);
  const [clipped, setClipped] = useState(false);
  useLayoutEffect(() => {
    const el = bodyRef.current;
    if (el && !expanded) setClipped(el.scrollHeight > el.clientHeight + 1);
  }, [body, expanded]);

  const decide = async (decision: "approve" | "reject", chosen: ApprovalScope) => {
    if (busy) return;
    setBusy(decision);
    setScope(chosen);
    setError(null);
    try {
      await onDecide(approval, decision, chosen);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className={bare ? "" : "c-rise flex flex-col items-start"}>
      <section
        className={bare ? "w-full" : "c-card w-full max-w-[88%] rounded-[22px] p-4"}
        aria-label={`${copy.title}${pending ? "，aguardando sua confirmação" : ""}`}
      >
        <header className="flex items-center gap-2">
          <span
            className={`grid h-8 w-8 place-items-center rounded-full ${paying ? "bg-amber-500 text-white" : "c-primary"}`}
            aria-hidden="true"
          >
            <ActionIcon action={action} paying={paying} />
          </span>
          <span className="flex-1 text-[15px] font-semibold">{copy.title}</span>
          {pending && (
            <span className={expired ? "c-danger text-[12px] font-medium" : "c-muted text-[12px]"}>
              {expired
                ? "Expirou"
                : expiresAtMs !== null
                  ? `${new Date(expiresAtMs).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })} válido por`
                  : "Aguardando sua confirmação"}
            </span>
          )}
        </header>

        {browser?.summary && <p className="mt-3 text-[15px] leading-6">{browser.summary}</p>}

        <div className="mt-3 flex flex-col gap-1.5">
          <Field label={"Destinatário"} value={approvalRecipients(args).join("、")} />
          <Field label={"Cc"} value={list(args.cc)} />
          <Field label={"Cco"} value={list(args.bcc)} />
          <Field label={"Assunto"} value={text(args.subject)} />
          {action === "forward_email" && scalarText(args.email_id) && <Field label={"E-mail original"} value={`#${scalarText(args.email_id)}`} />}
          {action === "delete_emails" && normalizeIdList(args.email_ids).length > 0 && (
            <Field label={"Quantidade"} value={`${normalizeIdList(args.email_ids).length} mensagens`} />
          )}
          {action === "email_command" && <Field label={"Protocolo"} value={text(args.protocol).toUpperCase()} />}
          {action === "delete_event" && <Field label={"Agenda"} value={scalarText(args.event_id)} />}
          {browser?.host && !browser?.summary && <Field label={"Site"} value={browser.host} />}
          {(action === "browse" || action === "payment") && !browser?.summary && <Field label={"URL"} value={text(args.url)} />}
          {action === "browser_submit" && !browser && <Field label={"Clique"} value={text(args.element)} />}
          {action === "browser_upload" && !browser && <Field label={"Arquivo"} value={list(args.paths)} />}
          {action === "schedule" && <Field label={"Tarefa"} value={text(args.name) || text(args.message) || text(args.instruction)} />}
          {action === "schedule" && <Field label={"Hora"} value={text(args.schedule) || text(args.cron) || text(args.every)} />}
          {(action === "connector_read" || action === "connector_write") && <Field label={"Ação"} value={approval.tool_name} />}
          {action === "run_command" && <Field label={"Motivo"} value={text(args.reason)} />}
          {action === "goal_plan" && <Field label={"Objetivo"} value={approval.context?.goal?.title ?? ""} />}
          {action === "goal_plan" && <Field label={"Motivo"} value={text(args.reason)} />}
          {action === "send_private" && <Field label={"Site"} value={approval.context?.egress?.host ?? ""} />}
          {list(args.attachments) && <Field label={"Anexo"} value={list(args.attachments)} />}
        </div>

        {action === "goal_plan" && (
          <PlanChange
            current={approval.context?.goal?.steps ?? []}
            proposed={Array.isArray(args.steps) ? args.steps.filter((step): step is string => typeof step === "string") : []}
          />
        )}

        {action === "send_private" && (
          <>
            <p className="c-muted mt-3 text-[13px] leading-5">Esses conteúdos vêm do seu e-mail ou agenda e serão enviados para este site.</p>
            {approval.context?.egress?.what && (
              <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-all rounded-xl p-3 text-[13px] leading-5" style={{ background: "var(--c-fill)" }}>
                {approval.context.egress.what}
              </pre>
            )}
          </>
        )}

        {action === "run_command" && text(args.command) && (
          <pre className="mt-3 max-h-40 overflow-auto whitespace-pre-wrap break-all rounded-xl p-3 text-[13px] leading-5" style={{ background: "var(--c-fill)" }}>
            {text(args.command)}
          </pre>
        )}

        {body && (
          <div className="mt-3 border-t pt-3 c-divider">
            <p
              ref={bodyRef}
              className={`whitespace-pre-wrap text-[15px] leading-relaxed ${expanded ? "" : "line-clamp-6"}`}
            >
              {body}
            </p>
            {clipped || expanded ? (
              <button
                type="button"
                onClick={() => setExpanded((value) => !value)}
                className="c-muted mt-1 min-h-11 rounded-full px-2 text-[13px] font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--c-primary)] motion-reduce:transition-none"
                aria-expanded={expanded}
              >
                {expanded ? "Recolher" : "Expandir tudo"}
              </button>
            ) : null}
          </div>
        )}

        <div className="mt-4" aria-busy={busy !== null}>
          {pending ? (
            // As on nanoJhow: one stacked column — this once (the main button), the standing yeses, no.
            <div className="flex flex-col gap-2">
              <button
                type="button"
                disabled={busy !== null || expired}
                onClick={() => decide("approve", "once")}
                className={`inline-flex min-h-[46px] w-full items-center justify-center gap-1.5 rounded-full text-[15px] font-semibold transition active:scale-[0.98] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--c-primary)] disabled:opacity-60 motion-reduce:transition-none motion-reduce:active:scale-100 ${
                  destructive ? "text-white" : paying ? "bg-amber-600 text-white" : "c-primary"
                }`}
                style={destructive ? { background: "var(--c-danger-fill)" } : undefined}
              >
                {busy === "approve" && scope === "once" && (
                  <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
                )}
                {expired
                  ? "Expirou"
                  : busy === "approve" && scope === "once"
                    ? "Processando…"
                    : standing.length
                      ? `${copy.confirm}, apenas desta vez`
                      : copy.confirm}
              </button>
              {!expired &&
                standing.map((option) => (
                  <button
                    key={option}
                    type="button"
                    disabled={busy !== null}
                    onClick={() => decide("approve", option)}
                    className="c-pressable inline-flex min-h-11 w-full items-center justify-center gap-1.5 truncate rounded-full px-4 text-[15px] font-medium transition active:scale-[0.98] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--c-primary)] disabled:opacity-60 motion-reduce:transition-none motion-reduce:active:scale-100"
                    style={{ background: "var(--c-fill)" }}
                  >
                    {busy === "approve" && scope === option && (
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin motion-reduce:animate-none" aria-hidden="true" />
                    )}
                    <span className="truncate">
                      {busy === "approve" && scope === option ? "Processando…" : standingLabel(option, subject)}
                    </span>
                  </button>
                ))}
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => decide("reject", "once")}
                className="c-pressable inline-flex min-h-11 w-full items-center justify-center gap-1.5 rounded-full text-[15px] font-medium transition active:scale-[0.98] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--c-primary)] disabled:opacity-60 motion-reduce:transition-none motion-reduce:active:scale-100"
                style={{ background: "var(--c-fill)" }}
              >
                {busy === "reject" && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />}
                {busy === "reject" ? "Cancelando…" : action === "goal_plan" ? "Manter como está" : "Não"}
              </button>
              {onLater && (
                <button
                  type="button"
                  onClick={onLater}
                  disabled={busy !== null}
                  className="c-muted min-h-11 self-center rounded-full px-4 text-[13.5px] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[color:var(--c-primary)] motion-reduce:transition-none"
                >
                  Depois
                </button>
              )}
            </div>
          ) : (
            <StatusLine approval={approval} done={approval.scope && approval.scope !== "once" ? `${copy.done}, ${SCOPE_LABELS[approval.scope]}: não perguntar novamente` : copy.done} />
          )}
          {error && (
            <div className="mt-2.5 flex items-start gap-2 rounded-xl px-3 py-2 text-[13px]" style={{ background: "var(--c-fill)" }} role="alert">
              <CircleAlert className="c-danger mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="c-danger min-w-0 flex-1 leading-snug">{error}</span>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
