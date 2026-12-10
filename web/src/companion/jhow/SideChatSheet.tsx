/* A side chat's settings: its name, folder assignment, three-format export, and deleting it. */
import { useEffect, useState } from "react";

import type { ChatFolder, ChatSummary } from "@/lib/types";

import { CHAT_FOLDER_COLORS } from "../companion-api";
import type { ExportFormat } from "../exportThread";
import { JhowSheet } from "./Sheet";

function folderDotColor(color?: string): string {
  return CHAT_FOLDER_COLORS.find((item) => item.id === color)?.dot ?? "#64748b";
}

export function SideChatSheet({
  chat,
  folders = [],
  onClose,
  onRename,
  onPin,
  onArchive,
  onMoveFolder,
  onDelete,
  onExport,
  onOpenInstructions,
}: {
  chat: ChatSummary | null;
  folders?: ChatFolder[];
  onClose: () => void;
  onRename: (chatId: string, title: string) => void;
  onPin?: (chatId: string, pinned: boolean) => void;
  onArchive?: (chatId: string, archived: boolean) => void;
  onMoveFolder?: (chatId: string, folderId: string | null) => Promise<void> | void;
  onDelete: (chatId: string) => void;
  onExport?: (chat: ChatSummary, format?: ExportFormat) => Promise<void> | void;
  onOpenInstructions?: (chat: ChatSummary) => void;
}) {
  const [name, setName] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [exportingFormat, setExportingFormat] = useState<ExportFormat | null>(null);
  const [movingFolder, setMovingFolder] = useState(false);
  useEffect(() => {
    if (!chat) return;
    setName(chat.title || "");
    setConfirmDelete(false);
    setExportingFormat(null);
    setMovingFolder(false);
  }, [chat]);

  const triggerExport = async (format: ExportFormat) => {
    if (!chat || !onExport || exportingFormat) return;
    setExportingFormat(format);
    try {
      if (format === "md") {
        await onExport(chat);
      } else {
        await onExport(chat, format);
      }
    } finally {
      setExportingFormat(null);
    }
  };

  return (
    <JhowSheet open={chat !== null} onClose={onClose} title={"Configurações de chat paralelo"}>
      {chat && (
        <div className="flex flex-col gap-3 pb-2" data-testid="side-chat-sheet">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={30}
            placeholder={"Nome"}
            aria-label={"Nome do chat paralelo"}
            className="c-card min-h-11 w-full rounded-2xl px-3.5 text-[16px] outline-none"
          />
          <button
            type="button"
            disabled={!name.trim() || name.trim() === (chat.title || "")}
            onClick={() => {
              onRename(chat.chatId, name.trim());
              onClose();
            }}
            className="c-primary min-h-11 rounded-full text-[15px] font-semibold disabled:opacity-40"
          >
            Renomear
          </button>
          {(onPin || onArchive) && (
            <div className="flex gap-2">
              {onPin && (
                <button
                  type="button"
                  onClick={() => {
                    onPin(chat.chatId, !chat.pinned);
                    onClose();
                  }}
                  className="c-pressable min-h-11 flex-1 rounded-full text-[14.5px] font-medium"
                  style={
                    chat.pinned
                      ? { background: "var(--c-accent-soft)", color: "var(--c-primary)" }
                      : { background: "var(--c-fill)" }
                  }
                >
                  {chat.pinned ? "Desafixar" : "Fixar chat paralelo"}
                </button>
              )}
              {onArchive && (
                <button
                  type="button"
                  onClick={() => {
                    onArchive(chat.chatId, !chat.archived);
                    onClose();
                  }}
                  className="c-pressable min-h-11 flex-1 rounded-full text-[14.5px] font-medium"
                  style={{ background: "var(--c-fill)" }}
                >
                  {chat.archived ? "Cancelar arquivamento" : "Arquivar chat paralelo"}
                </button>
              )}
            </div>
          )}
          {onMoveFolder && folders.length > 0 && (
            <div className="flex flex-col gap-1.5" data-testid="sidechat-folder-picker">
              <span className="c-muted px-1 text-[12px] font-medium">Pasta de destino</span>
              <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={"Selecionar pasta de destino"}>
                <button
                  type="button"
                  role="radio"
                  aria-checked={!chat.folderId}
                  disabled={movingFolder}
                  onClick={async () => {
                    if (!chat.folderId) return;
                    setMovingFolder(true);
                    try {
                      await onMoveFolder(chat.chatId, null);
                      onClose();
                    } finally {
                      setMovingFolder(false);
                    }
                  }}
                  className="c-pressable inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-[13px] font-medium disabled:opacity-50"
                  style={
                    !chat.folderId
                      ? { background: "var(--c-accent-soft)", color: "var(--c-primary)" }
                      : { background: "var(--c-fill)" }
                  }
                >
                  Sem grupo
                </button>
                {folders.map((folder) => {
                  const selected = chat.folderId === folder.id;
                  return (
                    <button
                      key={folder.id}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      disabled={movingFolder}
                      onClick={async () => {
                        if (selected) return;
                        setMovingFolder(true);
                        try {
                          await onMoveFolder(chat.chatId, folder.id);
                          onClose();
                        } finally {
                          setMovingFolder(false);
                        }
                      }}
                      className="c-pressable inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-[13px] font-medium disabled:opacity-50"
                      style={
                        selected
                          ? { background: "var(--c-accent-soft)", color: "var(--c-primary)" }
                          : { background: "var(--c-fill)" }
                      }
                    >
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ background: folderDotColor(folder.color) }}
                        aria-hidden="true"
                      />
                      {folder.name}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          {onOpenInstructions && (
            <button
              type="button"
              onClick={() => {
                onClose();
                onOpenInstructions(chat);
              }}
              className="c-pressable min-h-11 rounded-full px-4 text-[14.5px] font-medium"
              style={
                chat.hasInstructions || chat.systemInstructions?.trim() || (chat.pinnedKnowledgeIds?.length ?? 0) > 0
                  ? { background: "var(--c-accent-soft)", color: "var(--c-primary)" }
                  : { background: "var(--c-fill)" }
              }
            >
              Instruções da sessão e conhecimento fixado
              {(() => {
                const parts: string[] = [];
                if (chat.hasInstructions || chat.systemInstructions?.trim()) parts.push("Instrução definida");
                if (chat.pinnedKnowledgeIds?.length) parts.push(`Conhecimento ${chat.pinnedKnowledgeIds.length}`);
                return parts.length ? `（${parts.join(" · ")}）` : "";
              })()}
            </button>
          )}
          {onExport && (
            <div className="flex flex-col gap-1.5" data-testid="sidechat-export-group">
              <span className="c-muted px-1 text-[12px] font-medium">Exportar conversa</span>
              <div className="grid grid-cols-3 gap-1.5">
                <button
                  type="button"
                  disabled={exportingFormat !== null}
                  aria-label={"Exportar conversa (.md)"}
                  onClick={() => void triggerExport("md")}
                  className="c-pressable min-h-10 rounded-full px-2 text-[13px] font-medium disabled:opacity-50"
                  style={{ background: "var(--c-fill)" }}
                >
                  {exportingFormat === "md" ? "Exportando…" : "Markdown"}
                </button>
                <button
                  type="button"
                  data-testid="sidechat-export-html"
                  disabled={exportingFormat !== null}
                  aria-label={"Exportar página offline (.html)"}
                  onClick={() => void triggerExport("html")}
                  className="c-pressable min-h-10 rounded-full px-2 text-[13px] font-medium disabled:opacity-50"
                  style={{ background: "var(--c-fill)" }}
                >
                  {exportingFormat === "html" ? "Exportando…" : "Página offline"}
                </button>
                <button
                  type="button"
                  data-testid="sidechat-export-json"
                  disabled={exportingFormat !== null}
                  aria-label={"Exportar conversa (.json)"}
                  onClick={() => void triggerExport("json")}
                  className="c-pressable min-h-10 rounded-full px-2 text-[13px] font-medium disabled:opacity-50"
                  style={{ background: "var(--c-fill)" }}
                >
                  {exportingFormat === "json" ? "Exportando…" : "JSON"}
                </button>
              </div>
            </div>
          )}
          {confirmDelete ? (
            <div className="flex gap-2">
              <button type="button" onClick={() => setConfirmDelete(false)} className="c-pressable min-h-11 flex-1 rounded-full text-[15px]" style={{ background: "var(--c-fill)" }}>
                Cancelar
              </button>
              <button
                type="button"
                onClick={() => {
                  onDelete(chat.chatId);
                  onClose();
                }}
                className="min-h-11 flex-1 rounded-full text-[15px] font-semibold text-white"
                style={{ background: "var(--c-danger-fill)" }}
              >
                Excluir
              </button>
            </div>
          ) : (
            <button type="button" onClick={() => setConfirmDelete(true)} className="c-danger min-h-10 text-[14px]">
              Excluir este chat paralelo
            </button>
          )}
        </div>
      )}
    </JhowSheet>
  );
}
