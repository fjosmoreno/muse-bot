/** The guest's view of a shared space, rendered inside the Jhow app. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, Menu, Send } from "lucide-react";

import type { UIMessage } from "@/lib/types";

import {
  fetchSharedSpaceThread,
  sendSharedSpaceMessage,
  type RoutingDecision,
  type SharedSpaceMessage,
  type SharedWithMeSpace,
} from "../companion-api";
import { ChatThread, type Speaker } from "../ChatThread";
import type { ChatItem } from "../presentation";

function createdAtMs(value: unknown): number {
  const raw = Number(value || 0);
  if (!Number.isFinite(raw) || raw <= 0) return Date.now();
  // The tenant reports milliseconds when available; tolerate older second values.
  return raw < 100_000_000_000 ? raw * 1000 : raw;
}

function readableSharedError(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error);
  if (/unauthor|forbidden|not found|404|401|403/i.test(message)) {
    return "Este espaço não está disponível para esta conta. O convite pode ter sido revogado ou a sessão expirou.";
  }
  if (/too long|muito long|empty|vazi/i.test(message)) {
    return "A mensagem está vazia ou muito longa.";
  }
  return message || "Não foi possível concluir a operação.";
}

function toChatItems(messages: SharedSpaceMessage[], ownerEmail?: string): ChatItem[] {
  return messages.map((message) => {
    const createdAt = createdAtMs(message.at);
    const reply = (sender?: UIMessage["sender"]): ChatItem => {
      const text = message.text;
      const ui: UIMessage = {
        id: message.id,
        role: "assistant",
        content: text,
        createdAt,
        ...(sender ? { sender } : {}),
      };
      return {
        type: "reply",
        id: message.id,
        message: ui,
        bubbles: [text],
        blocks: [{ type: "bubble", text }],
        media: [],
      };
    };
    if (message.author === "assistant") return reply();
    if (message.author === "owner") {
      return reply({ kind: "team_owner", email: ownerEmail });
    }
    return {
      type: "user",
      id: message.id,
      message: { id: message.id, role: "user", content: message.text, createdAt },
    };
  });
}

export function SharedSpaceChat({
  space,
  onClose,
  onOpenMenu,
}: {
  space: SharedWithMeSpace;
  onClose: () => void;
  onOpenMenu?: () => void;
}) {
  const [messages, setMessages] = useState<SharedSpaceMessage[]>([]);
  const [threadTitle, setThreadTitle] = useState(space.title || "Espaço compartilhado");
  const [ownerLabel, setOwnerLabel] = useState("");
  const [active, setActive] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState("");
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const busyRef = useRef(false);
  const aliveRef = useRef(true);
  const nearBottomRef = useRef(true);

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
    };
  }, []);

  const refresh = useCallback(
    async (showLoading = false) => {
      if (busyRef.current) {
        if (showLoading) setLoading(false);
        return;
      }
      busyRef.current = true;
      if (showLoading) setLoading(true);
      try {
        const data = await fetchSharedSpaceThread(space);
        if (!aliveRef.current) return;
        setMessages(Array.isArray(data.messages) ? data.messages : []);
        setThreadTitle(data.title || space.title || "Espaço compartilhado");
        setOwnerLabel(data.owner_label || "");
        setActive(Boolean(data.active));
        setLoadError("");
      } catch (error) {
        if (aliveRef.current) setLoadError(readableSharedError(error));
      } finally {
        busyRef.current = false;
        if (showLoading) setLoading(false);
      }
    },
    [space],
  );

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    const schedule = () => {
      if (cancelled) return;
      timer = window.setTimeout(() => void tick(), 1500);
    };
    const tick = async () => {
      await refresh(false);
      schedule();
    };
    setLoading(true);
    void refresh(true).finally(() => {
      if (!cancelled) schedule();
    });
    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [refresh]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    if (nearBottomRef.current || loading) {
      window.requestAnimationFrame(() => {
        el.scrollTop = el.scrollHeight;
      });
    }
  }, [messages.length, active, loading]);

  const items = useMemo(
    () => toChatItems(messages, space.owner_email),
    [messages, space.owner_email],
  );
  const displayOwner = ownerLabel.trim();
  const ownerTitle = displayOwner ? `Dono · ${displayOwner}` : "Dono";
  const ownerInitial = (displayOwner || space.owner_email || "D").trim().charAt(0).toUpperCase() || "D";
  const routes = useMemo(() => new Map<string, RoutingDecision>(), []);
  const decide = useCallback(async (): Promise<void> => {}, []);
  const messenger = useMemo(
    () => ({
      speaker: (message: UIMessage): Speaker => {
        if (message.sender?.kind === "team_owner") {
          return {
            face: (
              <span
                aria-hidden="true"
                className="grid h-7 w-7 shrink-0 place-items-center rounded-full text-[11px] font-bold"
                style={{ background: "var(--c-team-soft)", color: "var(--c-team)", border: "1px solid var(--c-team-border)" }}
              >
                {ownerInitial}
              </span>
            ),
            name: ownerTitle,
          };
        }
        // Jhow keeps the app's ordinary reply layout (no face).
        return undefined as unknown as Speaker;
      },
      me: null,
    }),
    [ownerInitial, ownerTitle],
  );

  const submit = useCallback(
    async (raw?: string) => {
      const text = (raw ?? draft).trim();
      if (!text || sending) return;
      if (text.startsWith("/")) {
        setSendError("Mensagens que começam com / não são executadas neste espaço.");
        return;
      }
      setSending(true);
      setSendError("");
      nearBottomRef.current = true;
      try {
        await sendSharedSpaceMessage(space, text);
        setDraft("");
        await refresh(false);
      } catch (error) {
        setSendError(readableSharedError(error));
      } finally {
        setSending(false);
      }
    },
    [draft, refresh, sending, space],
  );

  const hasMessages = messages.length > 0;
  return (
    <div className="relative flex h-full min-h-0 flex-col" data-testid="shared-space-chat">
      <header
        className="flex shrink-0 items-center gap-2 px-3 pb-2"
        style={{ paddingTop: "max(env(safe-area-inset-top), 10px)" }}
      >
        <button
          type="button"
          aria-label="Voltar ao Jhow"
          onClick={onClose}
          className="c-pressable grid h-10 w-10 shrink-0 place-items-center rounded-full"
          style={{ background: "var(--c-fill)" }}
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
        </button>
        {onOpenMenu && (
          <button
            type="button"
            aria-label="Abrir menu"
            onClick={onOpenMenu}
            className="c-pressable grid h-10 w-10 shrink-0 place-items-center rounded-full"
            style={{ background: "var(--c-fill)" }}
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>
        )}
        <img src="/brand/companion_mark.svg" alt="" aria-hidden="true" className="h-9 w-9 shrink-0" />
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-2">
            <h1 className="min-w-0 truncate text-[16px] font-semibold leading-tight">{threadTitle}</h1>
            <span
              className="shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-semibold leading-none"
              style={{
                background: "var(--c-team-soft)",
                color: "var(--c-team)",
                border: "1px solid var(--c-team-border)",
              }}
            >
              Equipe
            </span>
          </div>
          <p className="c-muted truncate text-[12px]">
            {displayOwner ? `Conversa compartilhada com ${displayOwner}` : "Conversa compartilhada"}
          </p>
        </div>
      </header>
      <div className="relative min-h-0 flex-1 overflow-hidden">
        <div className="c-ambient-bg" aria-hidden="true" />
        <div
          ref={scrollRef}
          onScroll={() => {
            const el = scrollRef.current;
            if (el) nearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
          }}
          className="absolute inset-0 overflow-y-auto overscroll-contain"
        >
          <div className="mx-auto min-h-full max-w-3xl px-2 pb-5 pt-3">
            {loading && !hasMessages && (
              <p className="c-muted px-4 text-center text-[13px]" role="status">
                Carregando conversa…
              </p>
            )}
            {!loading && !hasMessages && loadError && (
              <div
                className="c-card mx-auto mt-4 max-w-md rounded-2xl p-4 text-center"
                role="alert"
              >
                <h2 className="text-[17px] font-semibold">Conversa indisponível</h2>
                <p className="c-muted mt-1 text-[13px]">{loadError}</p>
              </div>
            )}
            {!loading && !hasMessages && !loadError && (
              <p className="c-muted mt-6 text-center text-[13px]">
                Ainda não há mensagens neste espaço. Escreva para o Jhow abaixo.
              </p>
            )}
            {hasMessages && (
              <>
                {loadError && (
                  <p className="c-danger mx-auto mb-2 rounded-xl px-3 py-2 text-center text-[12px]" role="alert">
                    {loadError}
                  </p>
                )}
                <ChatThread
                  items={items}
                  typing={active}
                  active={active}
                  routes={routes}
                  onDecide={decide}
                  onSend={(text) => void submit(text)}
                  messenger={messenger}
                />
              </>
            )}
          </div>
        </div>
      </div>
      <form
        className="shrink-0 px-3 pt-2"
        style={{ paddingBottom: "max(env(safe-area-inset-bottom), 12px)" }}
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <div
          className="mx-auto flex w-full max-w-3xl items-end gap-2 rounded-[26px] border px-3 py-2"
          style={{ background: "var(--c-surface)", borderColor: "var(--c-border)", boxShadow: "var(--c-composer-shadow)" }}
        >
          <textarea
            rows={1}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void submit();
              }
            }}
            placeholder="Escreva para o Jhow..."
            aria-label="Mensagem para o espaço compartilhado"
            className="max-h-32 min-h-[40px] flex-1 resize-none bg-transparent px-1 py-2 text-[15px] outline-none"
            style={{ color: "var(--c-text)" }}
          />
          <button
            type="submit"
            aria-label="Enviar mensagem"
            disabled={sending || !draft.trim()}
            className="c-primary grid h-10 w-10 shrink-0 place-items-center rounded-full disabled:opacity-40"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
        {sendError && (
          <p className="c-danger mx-auto mt-1 max-w-3xl text-[12px]" role="alert">
            {sendError}
          </p>
        )}
      </form>
    </div>
  );
}
