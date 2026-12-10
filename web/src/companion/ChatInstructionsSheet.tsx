import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, BookOpen, Check, Loader2, Search, Sparkles, Trash2, X } from "lucide-react";

import { useClient } from "@/providers/ClientProvider";

import {
  fetchKnowledge,
  setChatInstructions,
  type KnowledgeDocument,
} from "./companion-api";
import { JhowSheet } from "./jhow/Sheet";

export const MAX_CHAT_INSTRUCTIONS_CHARS = 4000;
export const MAX_PINNED_KNOWLEDGE_DOCS = 5;

export const INSTRUCTION_TEMPLATES: ReadonlyArray<{ label: string; text: string }> = [
  {
    label: "Conclusão concisa",
    text: "Apresente diretamente a conclusão central e os pontos acionáveis, evitando saudações e introduções redundantes; quando houver vários pontos, use uma lista curta.",
  },
  {
    label: "Bilíngue chinês-inglês",
    text: "Responda em formato bilíngue chinês-inglês: primeiro apresente o chinês simplificado natural e fluente, depois inclua a versão em inglês idiomática e profissional.",
  },
  {
    label: "Revisão de código rigorosa",
    text: "Revise o código rigorosamente sob a perspectiva de um engenheiro sênior: priorize apontar vulnerabilidades de segurança, condições de corrida de concorrência, bugs de limite e gargalos de desempenho, e forneça patches de correção mínimos e aplicáveis.",
  },
  {
    label: "Orientação socrática",
    text: "Não entregue a resposta final diretamente; em vez disso, faça de 1 a 2 perguntas orientadoras-chave por vez para me ajudar a chegar à conclusão passo a passo por conta própria.",
  },
];

export interface ChatInstructionsSheetProps {
  open: boolean;
  chatId: string;
  chatTitle?: string;
  initialInstructions?: string | null;
  initialPinnedIds?: string[];
  onClose: () => void;
  onSaved?: (next: { system_instructions: string | null; pinned_knowledge_ids: string[] }) => void;
}

/**
 * Lazy-loaded sheet for configuring per-chat custom system instructions and up to 5 pinned
 * knowledge vault documents injected into this conversation's context window.
 */
export function ChatInstructionsSheet({
  open,
  chatId,
  chatTitle,
  initialInstructions,
  initialPinnedIds,
  onClose,
  onSaved,
}: ChatInstructionsSheetProps) {
  const { client, token } = useClient();
  const [instructions, setInstructions] = useState(initialInstructions ?? "");
  const [selectedIds, setSelectedIds] = useState<string[]>(() => (initialPinnedIds ?? []).slice(0, MAX_PINNED_KNOWLEDGE_DOCS));
  const [docs, setDocs] = useState<KnowledgeDocument[] | null>(null);
  const [docsLoading, setDocsLoading] = useState(false);
  const [docsError, setDocsError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const latestInitialRef = useRef({ initialInstructions, initialPinnedIds });
  latestInitialRef.current = { initialInstructions, initialPinnedIds };
  const initializedForRef = useRef<{ open: boolean; chatId: string }>({ open: false, chatId: "" });

  useEffect(() => {
    if (!open) {
      initializedForRef.current.open = false;
      return;
    }
    // Only hydrate form drafts on closed->open transitions or when switching target chatId,
    // so background 15s polling re-renders with new array references never wipe active edits.
    if (initializedForRef.current.open && initializedForRef.current.chatId === chatId) {
      return;
    }
    initializedForRef.current = { open: true, chatId };
    const { initialInstructions: nextInstructions, initialPinnedIds: nextPinnedIds } = latestInitialRef.current;
    setInstructions(nextInstructions ?? "");
    setSelectedIds((nextPinnedIds ?? []).slice(0, MAX_PINNED_KNOWLEDGE_DOCS));
    setQuery("");
    setSaveError(null);
  }, [open, chatId]);

  const loadKnowledge = useCallback(
    (signal?: AbortSignal) => {
      setDocsLoading(true);
      setDocsError(null);
      fetchKnowledge(token, { signal })
        .then((payload) => {
          if (signal?.aborted) return;
          setDocs(payload.documents ?? []);
        })
        .catch((err: unknown) => {
          if (signal?.aborted) return;
          setDocsError(err instanceof Error ? err.message : String(err));
        })
        .finally(() => {
          if (!signal?.aborted) setDocsLoading(false);
        });
    },
    [token],
  );

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    loadKnowledge(controller.signal);
    return () => controller.abort();
  }, [open, loadKnowledge]);

  const validDocIds = useMemo(() => new Set((docs ?? []).map((doc) => doc.id)), [docs]);
  const effectiveSelectedIds = useMemo(() => {
    if (docs === null) return selectedIds;
    return selectedIds.filter((id) => validDocIds.has(id));
  }, [docs, selectedIds, validDocIds]);
  const selectedSet = useMemo(() => new Set(effectiveSelectedIds), [effectiveSelectedIds]);

  const filteredDocs = useMemo(() => {
    const list = docs ?? [];
    const q = query.trim().toLowerCase();
    const matched = q
      ? list.filter(
          (doc) =>
            doc.title.toLowerCase().includes(q) ||
            doc.collection.toLowerCase().includes(q) ||
            doc.filename.toLowerCase().includes(q),
        )
      : list;
    return [...matched].sort((a, b) => Number(selectedSet.has(b.id)) - Number(selectedSet.has(a.id)));
  }, [docs, query, selectedSet]);

  const applyTemplate = (templateText: string) => {
    setSaveError(null);
    setInstructions((prev) => {
      const current = prev.trim();
      if (!current) return templateText;
      if (current.includes(templateText)) return prev;
      return `${current}\n${templateText}`.slice(0, MAX_CHAT_INSTRUCTIONS_CHARS);
    });
  };

  const toggleDoc = (docId: string) => {
    setSaveError(null);
    setSelectedIds((prev) => {
      const clean = docs === null ? prev : prev.filter((id) => validDocIds.has(id));
      if (clean.includes(docId)) {
        return clean.filter((id) => id !== docId);
      }
      if (clean.length >= MAX_PINNED_KNOWLEDGE_DOCS) {
        return clean;
      }
      return [...clean, docId];
    });
  };

  const handleSave = async () => {
    if (saving) return;
    setSaving(true);
    setSaveError(null);
    const trimmed = instructions.trim().slice(0, MAX_CHAT_INSTRUCTIONS_CHARS);
    const nextInstructions = trimmed || null;
    const nextPinned = effectiveSelectedIds.slice(0, MAX_PINNED_KNOWLEDGE_DOCS);
    try {
      const res = await setChatInstructions(client, chatId, {
        system_instructions: nextInstructions,
        pinned_knowledge_ids: nextPinned,
      });
      onSaved?.({
        system_instructions: res?.system_instructions !== undefined ? res.system_instructions : nextInstructions,
        pinned_knowledge_ids: Array.isArray(res?.pinned_knowledge_ids) ? res.pinned_knowledge_ids : nextPinned,
      });
      onClose();
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : "Falha ao salvar instruções da sessão");
    } finally {
      setSaving(false);
    }
  };

  const atLimit = effectiveSelectedIds.length >= MAX_PINNED_KNOWLEDGE_DOCS;

  return (
    <JhowSheet open={open} onClose={onClose} title={chatTitle ? `Instrução da conversa · ${chatTitle}` : "Instruções da sessão e conhecimento fixado"}>
      <div className="flex flex-col gap-4 pb-2" data-testid="chat-instructions-sheet">
        {/* Custom System Instructions Section */}
        <section className="flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[14px] font-semibold">
              <Sparkles className="h-4 w-4" style={{ color: "var(--c-primary)" }} aria-hidden="true" />
              Instruções exclusivas desta sessão
            </span>
            {instructions.trim() && (
              <button
                type="button"
                disabled={saving}
                onClick={() => setInstructions("")}
                className="c-muted c-pressable inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[12px]"
                style={{ background: "var(--c-fill)" }}
              >
                <Trash2 className="h-3 w-3" aria-hidden="true" />
                Limpar
              </button>
            )}
          </div>

          <div className="flex flex-wrap gap-1.5" role="group" aria-label={"Modelos de instruções rápidas"}>
            {INSTRUCTION_TEMPLATES.map((tpl) => (
              <button
                key={tpl.label}
                type="button"
                disabled={saving}
                onClick={() => applyTemplate(tpl.text)}
                className="c-pressable rounded-full px-3 py-1 text-[12px] font-medium"
                style={{ background: "var(--c-accent-soft)", color: "var(--c-primary)" }}
              >
                + {tpl.label}
              </button>
            ))}
          </div>

          <textarea
            value={instructions}
            onChange={(e) => {
              setInstructions(e.target.value);
              if (saveError) setSaveError(null);
            }}
            rows={4}
            maxLength={MAX_CHAT_INSTRUCTIONS_CHARS}
            disabled={saving}
            aria-label={"Instruções de sistema exclusivas desta sessão"}
            placeholder={"Exemplo: responda apenas em chinês simplificado, dê a conclusão primeiro e depois os passos, evite linguagem excessivamente formal…"}
            className="c-card c-focus-ring w-full resize-y rounded-2xl px-3.5 py-3 text-[14px] leading-relaxed outline-none"
          />
          <div className="flex items-center justify-between text-[11.5px]">
            <span className="c-muted">Vale apenas para a conversa atual e não altera as configurações globais de personalidade do parceiro.</span>
            <span className="c-muted tabular-nums">
              {instructions.length} / {MAX_CHAT_INSTRUCTIONS_CHARS}
            </span>
          </div>
        </section>

        {/* Pinned Knowledge Vault Documents Section */}
        <section className="flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[14px] font-semibold">
              <BookOpen className="h-4 w-4" style={{ color: "var(--c-primary)" }} aria-hidden="true" />
              Documentos da base de conhecimento fixados
            </span>
            <span
              data-testid="pinned-knowledge-counter"
              className="rounded-full px-2.5 py-0.5 text-[12px] font-medium tabular-nums"
              style={
                effectiveSelectedIds.length > 0
                  ? { background: "var(--c-accent-soft)", color: "var(--c-primary)" }
                  : { background: "var(--c-fill)", color: "var(--c-text-muted)" }
              }
            >
              Selecionado {effectiveSelectedIds.length} / {MAX_PINNED_KNOWLEDGE_DOCS}
            </span>
          </div>

          <p className="c-muted text-[12px] leading-snug">
            Quando marcados, trechos de resumo desses documentos de conhecimento serão continuamente fixados e injetados no contexto desta sessão (máximo de {MAX_PINNED_KNOWLEDGE_DOCS} documentos).
          </p>

          {(docs?.length ?? 0) > 4 && (
            <div className="relative flex items-center">
              <Search className="c-muted pointer-events-none absolute left-3.5 h-3.5 w-3.5" aria-hidden="true" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                aria-label={"Filtrar documentos da base de conhecimento"}
                placeholder={"Filtrar documentos por título ou grupo…"}
                className="c-card min-h-9 w-full rounded-full pl-9 pr-8 text-[13px] outline-none placeholder:opacity-60"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery("")}
                  aria-label={"Limpar filtro de documentos"}
                  className="c-muted absolute right-1.5 grid h-7 w-7 place-items-center rounded-full"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
          )}

          {docsLoading && docs === null ? (
            <div className="c-card flex items-center justify-center gap-2 rounded-2xl py-5 text-[13px] c-muted" role="status">
              <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
              Lendo documentos da base de conhecimento…
            </div>
          ) : docsError ? (
            <div className="c-card flex items-center gap-2.5 rounded-2xl px-3.5 py-3 text-[13px]" role="alert">
              <AlertCircle className="c-danger h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="c-danger min-w-0 flex-1 truncate">{docsError}</span>
              <button
                type="button"
                onClick={() => loadKnowledge()}
                className="c-pressable shrink-0 rounded-full px-3 py-1 text-[12px] font-semibold"
                style={{ background: "var(--c-fill)" }}
              >
                Tentar novamente
              </button>
            </div>
          ) : !docs || docs.length === 0 ? (
            <div className="c-card rounded-2xl px-4 py-4 text-center text-[13px] c-muted">
              A base de conhecimento ainda não tem documentos. Você pode enviá-los em "Biblioteca de recursos → Base de conhecimento" e depois voltar para fixá-los.
            </div>
          ) : filteredDocs.length === 0 ? (
            <div className="c-card rounded-2xl px-4 py-4 text-center text-[13px] c-muted">
              Nenhum documento da base de conhecimento corresponde a "{query.trim()}".
            </div>
          ) : (
            <ul className="c-card max-h-52 divide-y overflow-y-auto rounded-2xl c-divider" aria-label={"Documentos de conhecimento opcionais para fixar"}>
              {filteredDocs.map((doc) => {
                const checked = selectedSet.has(doc.id);
                const disabled = saving || (!checked && atLimit);
                return (
                  <li key={doc.id}>
                    <button
                      type="button"
                      role="checkbox"
                      aria-checked={checked}
                      disabled={disabled}
                      onClick={() => toggleDoc(doc.id)}
                      className="c-pressable flex w-full items-center gap-3 px-3.5 py-2.5 text-left transition-colors disabled:opacity-45"
                      style={checked ? { background: "var(--c-accent-soft)" } : undefined}
                    >
                      <span
                        className="grid h-5 w-5 shrink-0 place-items-center rounded-md border"
                        style={
                          checked
                            ? { background: "var(--c-primary)", borderColor: "var(--c-primary)", color: "#fff" }
                            : { borderColor: "var(--c-border)" }
                        }
                        aria-hidden="true"
                      >
                        {checked && <Check className="h-3.5 w-3.5" />}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[13.5px] font-medium">{doc.title}</span>
                        <span className="c-muted block truncate text-[11.5px]">
                          {doc.collection || "Geral"} · {doc.char_count} caracteres
                        </span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}

          {atLimit && (
            <p className="c-muted text-[11.5px]">
              Limite de fixação por sessão atingido ({MAX_PINNED_KNOWLEDGE_DOCS} documentos). Desmarque qualquer um para continuar selecionando outros documentos.
            </p>
          )}
        </section>

        {saveError && (
          <p className="c-danger flex items-center gap-1.5 text-[13px]" role="alert">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {saveError}
          </p>
        )}

        <div className="flex gap-2 pt-1">
          <button
            type="button"
            disabled={saving}
            onClick={onClose}
            className="c-pressable min-h-11 flex-1 rounded-full text-[15px] disabled:opacity-50"
            style={{ background: "var(--c-fill)" }}
          >
            Cancelar
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => void handleSave()}
            className="c-primary inline-flex min-h-11 flex-1 items-center justify-center gap-1.5 rounded-full text-[15px] font-semibold disabled:opacity-50"
          >
            {saving && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />}
            {saving ? "Salvando…" : "Salvar configurações"}
          </button>
        </div>
      </div>
    </JhowSheet>
  );
}
