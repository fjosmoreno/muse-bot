/* A side chat's settings: its name, folder assignment, three-format export, and deleting it. */
import { useEffect, useState } from "react";

import type { ChatFolder, ChatSummary } from "@/lib/types";

import {
  CHAT_FOLDER_COLORS,
  fetchMailConnection,
  fetchTeamSpaces,
  revokeTeamAccess,
  shareTeamSpace,
  type MailConnectionStatus,
  type TeamShareResult,
  type TeamSpace,
} from "../companion-api";
import type { ExportFormat } from "../exportThread";
import { JhowSheet } from "./Sheet";

function folderDotColor(color?: string): string {
  return CHAT_FOLDER_COLORS.find((item) => item.id === color)?.dot ?? "#64748b";
}

export function SideChatSheet({
  chat,
  folders = [],
  apiToken,
  onClose,
  onRename,
  onPin,
  onArchive,
  onMoveFolder,
  onDelete,
  onExport,
  onOpenInstructions,
  onTeamChanged,
}: {
  chat: ChatSummary | null;
  folders?: ChatFolder[];
  apiToken?: string;
  onClose: () => void;
  onRename: (chatId: string, title: string) => void;
  onPin?: (chatId: string, pinned: boolean) => void;
  onArchive?: (chatId: string, archived: boolean) => void;
  onMoveFolder?: (chatId: string, folderId: string | null) => Promise<void> | void;
  onDelete: (chatId: string) => void;
  onExport?: (chat: ChatSummary, format?: ExportFormat) => Promise<void> | void;
  onOpenInstructions?: (chat: ChatSummary) => void;
  onTeamChanged?: (spaces: TeamSpace[]) => void;
}) {
  const [name, setName] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [exportingFormat, setExportingFormat] = useState<ExportFormat | null>(null);
  const [movingFolder, setMovingFolder] = useState(false);
  const [teamOpen, setTeamOpen] = useState(false);
  const [teamSpaces, setTeamSpaces] = useState<TeamSpace[]>([]);
  const [teamLoading, setTeamLoading] = useState(false);
  const [teamError, setTeamError] = useState("");
  const [teamEmail, setTeamEmail] = useState("");
  const [teamBusy, setTeamBusy] = useState(false);
  const [teamResult, setTeamResult] = useState<TeamShareResult | null>(null);
  const [teamCopied, setTeamCopied] = useState(false);
  const [mailStatus, setMailStatus] = useState<MailConnectionStatus | null>(null);
  const [mailLoading, setMailLoading] = useState(false);
  const [mailError, setMailError] = useState("");
  useEffect(() => {
    if (!chat) return;
    setName(chat.title || "");
    setConfirmDelete(false);
    setExportingFormat(null);
    setMovingFolder(false);
    setTeamOpen(false);
    setTeamSpaces([]);
    setTeamLoading(false);
    setTeamError("");
    setTeamEmail("");
    setTeamBusy(false);
    setTeamResult(null);
    setTeamCopied(false);
    setMailStatus(null);
    setMailLoading(false);
    setMailError("");
  }, [chat]);

  const loadTeam = async () => {
    if (!apiToken || !chat) return;
    setTeamLoading(true);
    setTeamError("");
    try {
      const data = await fetchTeamSpaces(apiToken);
      setTeamSpaces(data.spaces);
      onTeamChanged?.(data.spaces);
    } catch (e) {
      setTeamError(e instanceof Error ? e.message : String(e));
    } finally {
      setTeamLoading(false);
    }
  };

  const loadMail = async () => {
    if (!apiToken) return;
    setMailLoading(true);
    setMailError("");
    try {
      setMailStatus(await fetchMailConnection());
    } catch (e) {
      setMailStatus(null);
      setMailError(e instanceof Error ? e.message : String(e));
    } finally {
      setMailLoading(false);
    }
  };

  const handleShare = async () => {
    if (!apiToken || !chat || teamBusy) return;
    const email = teamEmail.trim();
    if (!email) return;
    setTeamBusy(true);
    setTeamError("");
    setTeamCopied(false);
    try {
      const result = await shareTeamSpace(apiToken, chat.chatId, email);
      setTeamSpaces(result.spaces);
      setTeamResult(result);
      setTeamEmail("");
      onTeamChanged?.(result.spaces);
    } catch (e) {
      setTeamError(e instanceof Error ? e.message : String(e));
    } finally {
      setTeamBusy(false);
      void loadMail();
    }
  };

  const handleRevoke = async (grantId: string) => {
    if (!apiToken || !chat || teamBusy) return;
    setTeamBusy(true);
    setTeamError("");
    try {
      const data = await revokeTeamAccess(apiToken, chat.chatId, grantId);
      setTeamSpaces(data.spaces);
      setTeamResult(null);
      onTeamChanged?.(data.spaces);
    } catch (e) {
      setTeamError(e instanceof Error ? e.message : String(e));
    } finally {
      setTeamBusy(false);
    }
  };

  const copyInvite = async () => {
    if (!teamResult) return;
    try {
      if (!navigator.clipboard?.writeText) return;
      await navigator.clipboard.writeText(teamResult.invite_url);
      setTeamCopied(true);
      setTimeout(() => setTeamCopied(false), 1800);
    } catch {
      // The read-only field above still lets the owner select and copy the link.
    }
  };

  const teamPeople = teamSpaces.find((space) => space.chat_id === chat?.chatId)?.people ?? [];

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
    <JhowSheet open={chat !== null} onClose={onClose} title={"Configurações do espaço"}>
      {chat && (
        <div className="flex flex-col gap-3 pb-2" data-testid="side-chat-sheet">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={30}
            placeholder={"Nome"}
            aria-label={"Nome do espaço"}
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
                  {chat.pinned ? "Desafixar" : "Fixar espaço"}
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
                  {chat.archived ? "Cancelar arquivamento" : "Arquivar espaço"}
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
          {apiToken && (
            <div
              className="flex flex-col gap-2 rounded-2xl p-3"
              style={{ background: "var(--c-fill)" }}
              data-testid="sidechat-team"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[13px] font-semibold">Trabalho em equipe</div>
                  <div className="c-muted text-[12px]">Convide uma pessoa por e-mail para este espaço.</div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    const next = !teamOpen;
                    setTeamOpen(next);
                    if (next) {
                      void loadTeam();
                      void loadMail();
                    }
                  }}
                  className="c-pressable min-h-9 shrink-0 rounded-full px-3 text-[12px] font-medium"
                  style={{ background: "var(--c-accent-soft)", color: "var(--c-primary)" }}
                >
                  {teamOpen ? "Fechar" : "Compartilhar espaço"}
                </button>
              </div>
              {teamOpen && (
                <div className="flex flex-col gap-2" data-testid="team-share-panel">
                  {mailLoading && <p className="c-muted text-[12px]">Verificando a conexão do Gmail…</p>}
                  {mailError && !mailStatus && (
                    <p className="c-muted text-[12px]">
                      Não consegui verificar a conexão do Gmail agora. O envio ainda tentará pelo e-mail conectado.
                    </p>
                  )}
                  {mailStatus && (
                    <div
                      role={mailStatus.connected ? "status" : "alert"}
                      className="flex flex-col gap-1 rounded-xl px-2.5 py-2 text-[12px]"
                      style={{
                        background: mailStatus.connected ? "var(--c-accent-soft)" : "var(--c-fill)",
                        color: mailStatus.connected ? "var(--c-primary)" : "var(--c-danger)",
                      }}
                    >
                      {mailStatus.connected ? (
                        <p>
                          <strong>Gmail conectado</strong>
                          {mailStatus.email ? `: ${mailStatus.email}` : ""}. Os convites saem por este e-mail.
                        </p>
                      ) : (
                        <p>
                          <strong>Gmail desconectado.</strong>{" "}
                          {mailStatus.message || "Reconecte o Google para enviar convites por e-mail."}
                        </p>
                      )}
                      {!mailStatus.connected && (
                        <a href={mailStatus.reconnect_url || "/keys"} className="self-start font-medium underline">
                          Reconectar Gmail
                        </a>
                      )}
                    </div>
                  )}
                  <p className="c-muted text-[12px]">
                    O convite sai pelo <strong>seu</strong> Gmail conectado — o Gmail do convidado não é
                    necessário. O histórico que já está neste espaço fica visível para o convidado. No modo
                    equipe, o Jhow não usa sua memória pessoal nem ferramentas.
                  </p>
                  <label htmlFor="team-share-email" className="c-muted px-1 text-[12px] font-medium">
                    E-mail do convidado
                  </label>
                  <input
                    id="team-share-email"
                    type="email"
                    autoComplete="email"
                    value={teamEmail}
                    onChange={(e) => setTeamEmail(e.target.value)}
                    placeholder="pessoa@exemplo.com"
                    aria-label="E-mail do convidado"
                    className="c-card min-h-11 w-full rounded-2xl px-3.5 text-[16px] outline-none"
                  />
                  <button
                    type="button"
                    disabled={!teamEmail.trim() || teamBusy}
                    onClick={() => void handleShare()}
                    className="c-primary min-h-11 rounded-full text-[15px] font-semibold disabled:opacity-40"
                  >
                    {teamBusy ? "Enviando convite…" : "Enviar convite"}
                  </button>
                  {teamLoading && <p className="c-muted text-[12px]">Carregando pessoas…</p>}
                  {teamError && (
                    <p className="c-danger text-[13px]" role="alert">
                      {teamError}
                    </p>
                  )}
                  {teamResult && (
                    <div
                      className="flex flex-col gap-1.5 rounded-xl p-2.5"
                      style={{ background: "var(--c-fill)" }}
                    >
                      <p className={teamResult.email_sent ? "text-[13px] font-medium" : "c-danger text-[13px] font-medium"}>
                        {teamResult.email_sent
                          ? "Convite enviado pelo seu e-mail conectado."
                          : teamResult.email_error || "Não foi possível enviar o e-mail automaticamente."}
                      </p>
                      {!teamResult.email_sent && (
                        <>
                          <p className="c-muted text-[12px]">
                            Copie o link e envie manualmente. Para voltar a enviar pelo Gmail,{" "}
                            <a href="/keys" className="underline">
                              reconecte o Google
                            </a>.
                          </p>
                          <input
                            readOnly
                            value={teamResult.invite_url}
                            aria-label="Link do convite"
                            onFocus={(e) => e.currentTarget.select()}
                            className="c-card w-full rounded-xl px-2.5 py-2 text-[12px]"
                          />
                          <button
                            type="button"
                            onClick={() => void copyInvite()}
                            className="c-pressable min-h-9 rounded-full text-[12px] font-medium"
                            style={{ background: "var(--c-fill)" }}
                          >
                            {teamCopied ? "Link copiado" : "Copiar link"}
                          </button>
                        </>
                      )}
                    </div>
                  )}
                  {teamPeople.length > 0 && (
                    <div className="flex flex-col gap-1.5" data-testid="team-people">
                      <span className="c-muted px-1 text-[12px] font-medium">Pessoas com acesso</span>
                      {teamPeople.map((person) => (
                        <div
                          key={person.id}
                          className="flex items-center justify-between gap-2 rounded-xl px-2.5 py-2"
                          style={{ background: "var(--c-fill)" }}
                        >
                          <div className="min-w-0">
                            <div className="truncate text-[13px] font-medium">{person.email}</div>
                            <div className="c-muted text-[11px]">
                              {person.status === "accepted" ? "Aceito" : "Convite pendente"}
                            </div>
                          </div>
                          <button
                            type="button"
                            disabled={teamBusy}
                            onClick={() => void handleRevoke(person.id)}
                            className="c-danger min-h-8 shrink-0 rounded-full px-2 text-[12px] font-medium disabled:opacity-40"
                          >
                            Revogar
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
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
              Excluir este espaço
            </button>
          )}
        </div>
      )}
    </JhowSheet>
  );
}
