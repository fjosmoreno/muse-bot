/*
 * 帮手: the helpers the companion calls on (as OpenBot's coworkers). Each has a name, an emoji, a
 * one-line job and a role description; the companion hands them work on its own, or when the user
 * names one in a message (@记账 …). This page lists them with what they are doing, opens one to see
 * what it did and the notes it keeps, and makes new ones from scratch or from a template.
 */
import { Check, ChevronDown, Copy, CopyPlus, Download, FileDown, ImagePlus, Loader2, MessageCircle, Plus, Search, Sparkles, Trash2, UserPlus, Users, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { fetchAutomations, runAutomationAction } from "@/lib/api";
import { copyTextToClipboard } from "@/lib/clipboard";
import type { SessionAutomationJob } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useClient } from "@/providers/ClientProvider";

import {
  changeGroup,
  changeHabit,
  changeHelper,
  drawHelperAvatar,
  fetchHelpers,
  helperShareText,
  parseHelperShare,
  fetchModels,
  type Helper,
  type HelperFields,
  type HelperGroup,
  type HelperHabit,
  type HelpersPayload,
} from "../companion-api";
import { MarkdownText } from "@/components/MarkdownText";
import { downloadTextFile } from "../fileKinds";
import { Switch } from "../Menu";
import { dayLabel } from "../presentation";
import { describeSchedule, PageTitle } from "../TabViews";
import { EmojiIcon } from "../EmojiIcon";
import { FACE_CHOICES } from "../icons";
import { SwipeRow } from "./Drawer";
import { Avatar, chatTime, GroupFace, markSeen, seenAt } from "./helperPrimitives";
import { TriggerList } from "./Shell";
import { JhowSheet } from "./Sheet";

export { Avatar, chatTime, GroupFace, markSeen, seenAt };

const field = "c-card w-full rounded-2xl px-3.5 text-[16px] outline-none";

function MenuItem({ icon, label, onClick }: { icon: ReactNode; label: string; onClick: () => void }) {
  return (
    <li>
      <button type="button" role="menuitem" onClick={onClick} className="c-pressable flex min-h-11 w-full items-center gap-2.5 px-3.5 text-left text-[15px]">
        {icon}
        {label}
      </button>
    </li>
  );
}

/** A photo from the phone, cut square and made small enough to keep with the helper. */
function shrinkPhoto(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => {
      const side = Math.min(image.width, image.height);
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = 192;
      canvas.getContext("2d")?.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, 192, 192);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.85));
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Não foi possível abrir esta imagem"));
    };
    image.src = url;
  });
}

/** A labelled field with a line under the label saying what it is for. */
function Field({ label, hint, children }: { label: string; hint: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-[14px] font-semibold">{label}</span>
      {children}
      <span className="c-muted text-[12.5px] leading-snug">{hint}</span>
    </div>
  );
}

/** Name, avatar, what it is for, how it works and its model: for a new helper or an existing one. */
function HelperEditor({
  open,
  start,
  helperId,
  title,
  models,
  canReset,
  onClose,
  onSave,
  onReset,
}: {
  open: boolean;
  start: HelperFields | null;
  /** An existing helper (it can have a face drawn for it). */
  helperId?: string;
  title: string;
  /** The models on the 模型 page it can run on. */
  models: string[];
  /** A default helper that was changed: it can go back as it came. */
  canReset: boolean;
  onClose: () => void;
  onSave: (fields: HelperFields) => Promise<void>;
  onReset: () => Promise<void>;
}) {
  const { client } = useClient();
  const [emoji, setEmoji] = useState("🤖");
  const [avatar, setAvatar] = useState("");
  const [choosing, setChoosing] = useState(false);
  const [drawing, setDrawing] = useState(false);
  const photo = useRef<HTMLInputElement>(null);
  const [name, setName] = useState("");
  const [job, setJob] = useState("");
  const [instructions, setInstructions] = useState("");
  const [model, setModel] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    setEmoji(start?.emoji || "🤖");
    setAvatar(start?.avatar ?? "");
    setName(start?.name ?? "");
    setJob(start?.title ?? "");
    setInstructions(start?.instructions ?? "");
    setModel(start?.model ?? "");
    setChoosing(false);
    setError(null);
  }, [open, start]);

  const draw = async () => {
    if (!helperId) return;
    setDrawing(true);
    setError(null);
    try {
      const next = await drawHelperAvatar(client, helperId, `${name.trim()}，${job.trim()}`);
      setAvatar(next.helpers.find((h) => h.id === helperId)?.avatar ?? "");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setDrawing(false);
    }
  };

  const run = async (task: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await task();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <JhowSheet open={open} onClose={onClose} title={title}>
      <div className="flex flex-col gap-5 pb-2">
        <Field label={"Nome"} hint={"Digite «@nome» no chat para chamá-lo."}>
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              aria-label={"Trocar avatar"}
              aria-expanded={choosing}
              onClick={() => setChoosing((v) => !v)}
              className="relative shrink-0 rounded-full text-[22px]"
            >
              <Avatar emoji={emoji} avatar={avatar} size={44} />
              {drawing && (
                <span className="absolute inset-0 grid place-items-center rounded-full bg-black/40 text-white">
                  <Loader2 className="h-4 w-4 animate-spin" />
                </span>
              )}
            </button>
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={12} placeholder={"Exemplo: registrar despesas"} aria-label={"Nome"} className={`${field} min-h-11`} />
          </div>
          {choosing && (
            <div className="flex flex-wrap gap-2">
              <input
                ref={photo}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file)
                    void shrinkPhoto(file)
                      .then((url) => {
                        setAvatar(url);
                        setChoosing(false);
                      })
                      .catch((err: unknown) => setError(err instanceof Error ? err.message : String(err)));
                }}
              />
              <button type="button" onClick={() => photo.current?.click()} className="c-pressable flex min-h-9 items-center gap-1.5 rounded-full px-3 text-[13.5px]" style={{ background: "var(--c-fill)" }}>
                <ImagePlus className="h-4 w-4" /> Usar foto
              </button>
              {helperId && (
                <button
                  type="button"
                  disabled={drawing}
                  onClick={() => void draw()}
                  className="c-pressable flex min-h-9 items-center gap-1.5 rounded-full px-3 text-[13.5px] disabled:opacity-50"
                  style={{ background: "var(--c-fill)" }}
                >
                  <Sparkles className="h-4 w-4" /> {drawing ? "Desenhando, cerca de um minuto…" : "Pedir ao AI para desenhar"}
                </button>
              )}
              {avatar && (
                <button type="button" onClick={() => setAvatar("")} className="c-muted min-h-9 px-2 text-[13.5px]">
                  Sem imagem
                </button>
              )}
            </div>
          )}
          {choosing && (
            <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={"Avatar"}>
              {FACE_CHOICES.map((e) => (
                <button
                  key={e}
                  type="button"
                  role="radio"
                  aria-checked={!avatar && emoji === e}
                  aria-label={e}
                  onClick={() => {
                    setEmoji(e);
                    setAvatar("");
                    setChoosing(false);
                  }}
                  className={cn("grid h-11 w-11 place-items-center rounded-full", !avatar && emoji === e && "ring-2")}
                  style={{ background: "var(--c-fill)", ["--tw-ring-color" as string]: "var(--c-primary)" }}
                >
                  <EmojiIcon emoji={e} size={32} />
                </button>
              ))}
            </div>
          )}
        </Field>

        <Field label={"Do que ele cuida"} hint={"Uma frase. Aparece na lista de ajudantes; o assistente principal também lê esta frase para decidir o que delegar a ele."}>
          <input value={job} onChange={(e) => setJob(e.target.value)} maxLength={16} placeholder={"Exemplo: anotar cada receita e despesa, calcular as contas por mês"} aria-label={"Do que ele cuida"} className={`${field} min-h-11`} />
        </Field>

        <Field label={"Requisitos de execução"} hint={"Ele seguirá isto sempre que executar uma tarefa: como fazer, que tipo de resultado entregar e o que não pode fazer. Uma linha por item."}>
          <textarea
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            rows={6}
            maxLength={2000}
            placeholder={"ex.:\n- anote data, valor e categoria em cada lançamento\n- me dê um resumo mensal\n- não faça pagamentos por mim"}
            aria-label={"Requisitos de execução"}
            className={`${field} resize-none py-3 leading-relaxed`}
          />
        </Field>

        <Field label={"Qual modelo usar"} hint={"Para tarefas difíceis, você pode configurar um modelo mais potente; para as simples, use um barato e rápido. Os modelos são adicionados em «Configurações → Modelos»."}>
          <select value={model} onChange={(e) => setModel(e.target.value)} aria-label={"Qual modelo usar"} className={`${field} min-h-11 appearance-none`}>
            <option value="">Igual ao assistente principal</option>
            {model && !models.includes(model) && (
              <option value={model}>{model}(Removido, recomenda-se escolher outro)</option>
            )}
            {models.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
          {model && !models.includes(model) && (
            <span className="c-danger text-[12px]" role="status">
              O modelo da configuração original «{model}» não existe mais. Recomenda-se escolher outro modelo ou voltar para «Igual ao assistente principal».
            </span>
          )}
        </Field>

        {error && <p className="c-danger text-[14px]">{error}</p>}
        <button
          type="button"
          disabled={busy || drawing || !name.trim()}
          onClick={() => void run(() => onSave({ emoji, avatar, name: name.trim(), title: job.trim(), instructions: instructions.trim(), model }))}
          className="c-primary min-h-11 rounded-full text-[15px] font-semibold disabled:opacity-40"
        >
          {busy ? "Salvando…" : "Salvar"}
        </button>
        {canReset && (
          <button type="button" disabled={busy} onClick={() => void run(onReset)} className="c-muted -mt-2 min-h-10 text-[14px]">
            Restaurar configurações padrão
          </button>
        )}
      </div>
    </JhowSheet>
  );
}

/** One thing it was asked, with its answer folded until tapped. */
function WorkRow({ work }: { work: Helper["work"][number] }) {
  const [open, setOpen] = useState(false);
  return (
    <li>
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="flex w-full items-start gap-2 py-3 text-left">
        <span className="min-w-0 flex-1">
          <span className="c-muted block text-[12.5px]">
            {work.from} · {dayLabel(work.at)}
            {!work.done && " · em andamento"}
          </span>
          <span className={cn("mt-0.5 block text-[15px] leading-snug", !open && "line-clamp-2")}>{work.task}</span>
        </span>
        <ChevronDown size={16} className={cn("c-muted mt-1 shrink-0 transition-transform", open && "rotate-180")} />
      </button>
      {open && work.answer && (
        <div className="c-card mb-3 rounded-2xl px-3.5 py-2.5 text-[14.5px] leading-relaxed">
          <MarkdownText>{work.answer}</MarkdownText>
        </div>
      )}
    </li>
  );
}

/** What runs on its own for this helper: the scheduled jobs it set up from its chat. */
function HelperRoutines({ helper }: { helper: Helper }) {
  const { client, token } = useClient();
  const [jobs, setJobs] = useState<SessionAutomationJob[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const mine = (all: SessionAutomationJob[]) => all.filter((job) => job.owner?.id === helper.id);
  useEffect(() => {
    fetchAutomations(token).then((p) => setJobs(mine(p.jobs))).catch(() => setJobs([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, helper.id]);
  const act = (action: "enable" | "disable" | "delete", job: SessionAutomationJob) => {
    setError(null);
    return runAutomationAction(client, action, job.id)
      .then((p) => setJobs(mine(p.jobs)))
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Falha na operação de tarefas rotineiras, tente novamente mais tarde"));
  };

  return (
    <>
      <h4 className="c-muted mt-5 text-[13px] font-medium">Rotina</h4>
      {error && (
        <p className="c-danger py-1 text-[13px]" role="alert">
          {error}
        </p>
      )}
      {jobs && jobs.length === 0 ? (
        <p className="c-muted py-2 text-[13.5px] leading-snug">Não. Basta avisar no chat dele (por exemplo, «me lembre de registrar as despesas todas as noites às nove»), e ele configurará sozinho.</p>
      ) : (
        <ul className="c-divider divide-y">
          {(jobs ?? []).map((job) => (
            <li key={job.id} className="flex items-center gap-2 py-2">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[14.5px] font-medium">{job.name}</span>
                <span className="c-muted block truncate text-[12.5px]">
                  {describeSchedule(job)}
                  {job.enabled && job.state.next_run_at_ms ? ` · Próxima vez ${dayLabel(job.state.next_run_at_ms)}` : ""}
                </span>
              </span>
              <Switch checked={job.enabled} label={job.name} onChange={() => void act(job.enabled ? "disable" : "enable", job)} />
              <button type="button" aria-label={`Excluir${job.name}`} onClick={() => void act("delete", job)} className="c-muted grid h-9 w-9 shrink-0 place-items-center">
                <Trash2 className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** 分享设定: its settings copied as text or exported as JSON, for someone to paste into 新建帮手 → 导入. */
function ShareButton({ helper }: { helper: Helper }) {
  const [copied, setCopied] = useState<boolean | null>(null);
  const timerRef = useRef<number | null>(null);
  useEffect(
    () => () => {
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    },
    [],
  );
  const text = helperShareText(helper);
  const copy = async () => {
    if (await copyTextToClipboard(text)) {
      setCopied(true);
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      timerRef.current = window.setTimeout(() => {
        setCopied(null);
        timerRef.current = null;
      }, 2000);
    } else {
      setCopied(false); // no clipboard here: show the text to copy by hand
    }
  };
  const exportJson = () => {
    const safeName = (helper.name || "helper").replace(/[\\/:*?"<>|\r\n\t]+/g, "_");
    downloadTextFile(`${text}\n`, `${safeName}-helper.json`, "application/json;charset=utf-8");
  };
  return (
    <>
      <button type="button" onClick={() => void copy()} className="c-pressable flex min-h-11 flex-1 items-center justify-center gap-1.5 rounded-full text-[15px]" style={{ background: "var(--c-fill)" }}>
        {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />} {copied ? "Copiado" : "Compartilhar configuração"}
      </button>
      <JhowSheet open={copied === false} onClose={() => setCopied(null)} title={"Compartilhar configuração"}>
        <p className="c-muted pb-2 text-[13px]">Pressione e segure para selecionar tudo e copiar, depois envie para outra pessoa; ela cola em «Novo ajudante → Importar» ou exporta diretamente um arquivo JSON.</p>
        <textarea readOnly value={text} rows={8} aria-label={"Configuração do ajudante"} className={`${field} resize-none py-3 font-mono text-[13px]`} onFocus={(e) => e.target.select()} />
        <button
          type="button"
          onClick={exportJson}
          className="c-pressable mt-3 inline-flex min-h-10 w-full items-center justify-center gap-1.5 rounded-full text-[14px] font-medium"
          style={{ background: "var(--c-fill)" }}
        >
          <FileDown className="h-4 w-4" aria-hidden="true" />
          Exportar arquivo JSON
        </button>
      </JhowSheet>
    </>
  );
}

const HABIT_SOURCE: Record<HelperHabit["by"], string> = { you: "O que você contou a ele", chat: "O que você disse no chat", learned: "Descoberto aos poucos" };

/** 它摸清的你的习惯: what it does your way by default, learned from the chats or told here. */
function HelperHabits({ helper, onChanged }: { helper: Helper; onChanged: (payload: HelpersPayload) => void }) {
  const { client } = useClient();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const change = async (what: { text: string } | { habit: string }) => {
    setBusy(true);
    setError(null);
    try {
      onChanged(await changeHabit(client, helper.id, what));
      if ("text" in what) setText("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Falha ao salvar hábitos, tente novamente mais tarde");
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <h4 className="c-muted mt-5 text-[13px] font-medium">Os hábitos que ele descobriu sobre você</h4>
      {error && (
        <p className="c-danger py-1 text-[13px]" role="alert">
          {error}
        </p>
      )}
      {helper.habits.length === 0 ? (
        <p className="c-muted py-2 text-[13.5px] leading-snug">Ainda não. As preferências que você expressou no chat (por exemplo, «não aperte demais a agenda»), ele vai memorizando aos poucos e seguirá por padrão daqui em diante.</p>
      ) : (
        <ul className="c-divider divide-y">
          {helper.habits.map((habit) => (
            <li key={habit.id} className="flex items-start gap-2 py-2">
              <span className="min-w-0 flex-1 pt-0.5">
                <span className="block text-[14.5px] leading-snug">{habit.text}</span>
                <span className="c-muted block text-[12px]">
                  {HABIT_SOURCE[habit.by] ?? ""} · {dayLabel(habit.at)}
                </span>
              </span>
              <button
                type="button"
                aria-label={`Esquecer:${habit.text}`}
                disabled={busy}
                onClick={() => void change({ habit: habit.id })}
                className="c-muted grid h-8 w-8 shrink-0 place-items-center"
              >
                <X className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <form
        className="mt-1.5 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (text.trim() && !busy) void change({ text: text.trim() });
        }}
      >
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={120}
          placeholder={"Contar um hábito a ele"}
          aria-label={"Contar um hábito a ele"}
          className={`${field} min-h-10 flex-1 text-[14.5px]`}
        />
        <button type="submit" disabled={!text.trim() || busy} className="c-primary min-h-10 shrink-0 rounded-full px-4 text-[14px] font-semibold disabled:opacity-40">
          Lembrar
        </button>
      </form>
    </>
  );
}

function HelperDetail({
  helper,
  onClose,
  onEdit,
  onDuplicate,
  onChanged,
}: {
  helper: Helper | null;
  onClose: () => void;
  onEdit: (helper: Helper) => void;
  onDuplicate?: (helper: Helper) => void;
  onChanged: (payload: HelpersPayload) => void;
}) {
  const { client } = useClient();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  useEffect(() => {
    setConfirmDelete(false);
    setDeleting(false);
    setActionError(null);
  }, [helper]);
  if (!helper) return <JhowSheet open={false} onClose={onClose}>{null}</JhowSheet>;
  const dropNote = (index: number) => {
    setActionError(null);
    return changeHelper(client, "update", { id: helper.id, notes: helper.notes.filter((_, i) => i !== index) })
      .then(onChanged)
      .catch((e: unknown) => setActionError(e instanceof Error ? e.message : "Falha ao excluir a nota, tente novamente mais tarde"));
  };
  const exportHelperFile = () => {
    const safeName = (helper.name || "helper").replace(/[\\/:*?"<>|\r\n\t]+/g, "_");
    downloadTextFile(`${helperShareText(helper)}\n`, `${safeName}-helper.json`, "application/json;charset=utf-8");
  };

  return (
    <JhowSheet open onClose={onClose}>
      <div className="flex flex-col pb-2">
        <div className="flex flex-col items-center text-center">
          <Avatar emoji={helper.emoji} avatar={helper.avatar} size={64} />
          <h3 className="mt-2 text-[21px] font-semibold">{helper.name}</h3>
          {helper.title && <p className="c-muted text-[14px]">{helper.title}</p>}
        </div>
        <div className="mt-4 flex gap-2">
          <button type="button" onClick={() => onEdit(helper)} className="c-pressable min-h-11 flex-1 rounded-full text-[15px]" style={{ background: "var(--c-fill)" }}>
            Editar perfil
          </button>
          <ShareButton helper={helper} />
        </div>
        <div className="mt-2 flex gap-2">
          {onDuplicate && (
            <button
              type="button"
              onClick={() => onDuplicate(helper)}
              className="c-pressable flex min-h-10 flex-1 items-center justify-center gap-1.5 rounded-full text-[13.5px]"
              style={{ background: "var(--c-fill)" }}
            >
              <CopyPlus className="h-4 w-4" aria-hidden="true" />
              Copiar como novo ajudante
            </button>
          )}
          <button
            type="button"
            onClick={exportHelperFile}
            className="c-pressable flex min-h-10 flex-1 items-center justify-center gap-1.5 rounded-full text-[13.5px]"
            style={{ background: "var(--c-fill)" }}
          >
            <FileDown className="h-4 w-4" aria-hidden="true" />
            Exportar JSON
          </button>
        </div>

        {helper.instructions && <p className="c-muted mt-4 whitespace-pre-wrap text-[14px] leading-relaxed">{helper.instructions}</p>}
        <p className="c-muted mt-3 text-[13px]">Modelo:{helper.model || "igual ao assistente principal"}</p>

        <HelperHabits helper={helper} onChanged={onChanged} />

        <h4 className="c-muted mt-5 text-[13px] font-medium">Tarefas recentes</h4>
        {helper.work.length === 0 ? (
          <p className="c-muted py-2 text-[14px]">Tarefas ainda não realizadas</p>
        ) : (
          <ul className="c-divider divide-y">{helper.work.map((w) => <WorkRow key={w.turn_id} work={w} />)}</ul>
        )}

        <HelperRoutines helper={helper} />
        <TriggerList name={helper.name} owner={helper.id} />

        {helper.notes.length > 0 && (
          <>
            <h4 className="c-muted mt-4 text-[13px] font-medium">Notas de trabalho</h4>
            <ul className="c-divider divide-y">
              {helper.notes.map((note, index) => (
                <li key={`${index}-${note}`} className="flex items-start gap-2 py-2 text-[14px] leading-snug">
                  <span className="min-w-0 flex-1 pt-1">{note}</span>
                  <button type="button" aria-label={"Excluir esta nota"} onClick={() => void dropNote(index)} className="c-muted grid h-8 w-8 shrink-0 place-items-center">
                    <X className="h-4 w-4" />
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}

        {actionError && (
          <p className="c-danger mt-3 text-[13.5px]" role="alert">
            {actionError}
          </p>
        )}

        {confirmDelete ? (
          <div className="mt-5 flex gap-2">
            <button
              type="button"
              disabled={deleting}
              onClick={() => setConfirmDelete(false)}
              className="c-pressable min-h-11 flex-1 rounded-full text-[15px] disabled:opacity-50"
              style={{ background: "var(--c-fill)" }}
            >
              Cancelar
            </button>
            <button
              type="button"
              disabled={deleting}
              onClick={async () => {
                setDeleting(true);
                setActionError(null);
                try {
                  const next = await changeHelper(client, "delete", { id: helper.id });
                  onChanged(next);
                  onClose();
                } catch (e) {
                  setActionError(e instanceof Error ? e.message : "Falha ao excluir o assistente, tente novamente mais tarde");
                } finally {
                  setDeleting(false);
                }
              }}
              className="min-h-11 flex-1 rounded-full text-[15px] font-semibold text-white disabled:opacity-50"
              style={{ background: "var(--c-danger-fill)" }}
            >
              {deleting ? "Excluindo…" : "Excluir"}
            </button>
          </div>
        ) : (
          <button type="button" onClick={() => setConfirmDelete(true)} className="c-danger mt-5 min-h-10 text-[14px]">
            Excluir este assistente
          </button>
        )}
      </div>
    </JhowSheet>
  );
}

/** The helpers and models, loaded for a sheet that is opened from elsewhere (a helper's chat). */
function useHelpersData(open: boolean) {
  const { token } = useClient();
  const [data, setData] = useState<HelpersPayload | null>(null);
  const [models, setModels] = useState<string[]>([]);
  useEffect(() => {
    if (!open) return;
    fetchHelpers(token).then(setData).catch(() => undefined);
    fetchModels(token).then((m) => setModels(m.presets.map((p) => p.name))).catch(() => undefined);
  }, [open, token]);
  return { data, setData, models };
}

/**
 * A helper's profile, from the top of its chat (as Grok Bot's conversation details): what it does,
 * what it did, its notes, and 编辑 (name, avatar, job, how it works, model) or 删除.
 */
export function HelperProfileSheet({
  chatId,
  onClose,
  onChanged,
  onDeleted,
}: {
  /** The helper's chat; null when closed. */
  chatId: string | null;
  onClose: () => void;
  onChanged: () => void;
  onDeleted: () => void;
}) {
  const { client } = useClient();
  const { data, setData, models } = useHelpersData(chatId !== null);
  const [editing, setEditing] = useState(false);
  const [duplicating, setDuplicating] = useState<HelperFields | null>(null);
  useEffect(() => {
    setEditing(false);
    setDuplicating(null);
  }, [chatId]);
  const helper = data?.helpers.find((h) => h.chat_id === chatId) ?? null;
  const full = data ? data.helpers.length >= data.max : false;
  const changed = (next: HelpersPayload) => {
    setData(next);
    onChanged();
  };
  return (
    <>
      <HelperDetail
        helper={chatId && !editing && !duplicating ? helper : null}
        onClose={onClose}
        onEdit={() => setEditing(true)}
        onDuplicate={
          !full
            ? (src) =>
                setDuplicating({
                  emoji: src.emoji,
                  avatar: src.avatar,
                  name: `${src.name}Cópia`.slice(0, 12),
                  title: src.title,
                  instructions: src.instructions,
                  model: src.model,
                })
            : undefined
        }
        onChanged={(next) => {
          changed(next);
          if (!next.helpers.some((h) => h.chat_id === chatId)) onDeleted();
        }}
      />
      <HelperEditor
        open={editing && helper !== null}
        start={helper}
        helperId={helper?.id}
        title={"Editar assistente"}
        models={models}
        canReset={Boolean(helper?.preset && !helper.is_default)}
        onReset={async () => {
          if (helper) changed(await changeHelper(client, "reset", { id: helper.id }));
        }}
        onClose={() => setEditing(false)}
        onSave={async (fields) => {
          if (helper) changed(await changeHelper(client, "update", { id: helper.id, ...fields }));
        }}
      />
      <HelperEditor
        open={duplicating !== null}
        start={duplicating}
        title={"Copiar como novo ajudante"}
        models={models}
        canReset={false}
        onReset={async () => undefined}
        onClose={() => setDuplicating(null)}
        onSave={async (fields) => {
          changed(await changeHelper(client, "create", fields));
        }}
      />
    </>
  );
}

/** 群聊: a name and which helpers are in it (2~6); for a new one, or an existing one with 删除. */
export function GroupSheet({
  open,
  group,
  onClose,
  onSaved,
  onDeleted,
}: {
  open: boolean;
  /** The group to change; null for a new one. */
  group: HelperGroup | null;
  onClose: () => void;
  /** Saved; for a new group, its chat to open. */
  onSaved: (opened?: string) => void;
  onDeleted?: () => void;
}) {
  const { client } = useClient();
  const { data } = useHelpersData(open);
  const [name, setName] = useState("");
  const [members, setMembers] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  useEffect(() => {
    if (!open) return;
    setName(group?.name ?? "");
    setMembers(group?.members ?? []);
    setError(null);
    setConfirmDelete(false);
  }, [open, group]);
  const max = data?.max_group ?? 6;
  const toggle = (id: string) =>
    setMembers((current) => (current.includes(id) ? current.filter((m) => m !== id) : current.length < max ? [...current, id] : current));

  return (
    <JhowSheet open={open} onClose={onClose} title={group ? "Configurações do chat em grupo" : "Novo grupo de chat"}>
      <div className="flex flex-col gap-4 pb-2">
        <Field label={"Nome do grupo"} hint={"Se não preencher, use os nomes dos membros."}>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={20} placeholder={"Por exemplo: grupo de compra de casa"} aria-label={"Nome do grupo"} className={`${field} min-h-11`} />
        </Field>
        <Field label={`Membro · ${members.length}/${max}`} hint={`Escolha de 2 a${max} ajudantes. No grupo, quem for marcado com @ recebe a tarefa; sem @, o assistente principal distribui.`}>
          <ul className="c-card divide-y overflow-hidden rounded-2xl" style={{ borderColor: "var(--c-border)" }}>
            {(data?.helpers ?? []).map((h) => {
              const on = members.includes(h.id);
              return (
                <li key={h.id}>
                  <button
                    type="button"
                    role="checkbox"
                    aria-checked={on}
                    onClick={() => toggle(h.id)}
                    className="flex w-full items-center gap-3 px-3.5 py-2.5 text-left"
                  >
                    <Avatar emoji={h.emoji} avatar={h.avatar} size={34} />
                    <span className="min-w-0 flex-1">
                      <span className="block text-[15px] font-medium">{h.name}</span>
                      {h.title && <span className="c-muted block truncate text-[12.5px]">{h.title}</span>}
                    </span>
                    <span
                      className="grid h-6 w-6 shrink-0 place-items-center rounded-full text-[13px] font-bold"
                      style={on ? { background: "var(--c-primary)", color: "var(--c-primary-text)" } : { boxShadow: "inset 0 0 0 1.5px var(--c-border)" }}
                      aria-hidden="true"
                    >
                      {on ? "✓" : ""}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </Field>
        {error && <p className="c-danger text-[14px]">{error}</p>}
        <button
          type="button"
          disabled={busy || members.length < 2}
          onClick={async () => {
            setBusy(true);
            setError(null);
            try {
              const next = group
                ? await changeGroup(client, "update", { id: group.id, name: name.trim() || group.name, members })
                : await changeGroup(client, "create", { name: name.trim(), members });
              onSaved(next.opened);
              onClose();
            } catch (e) {
              setError(e instanceof Error ? e.message : String(e));
            } finally {
              setBusy(false);
            }
          }}
          className="c-primary min-h-11 rounded-full text-[15px] font-semibold disabled:opacity-40"
        >
          {busy ? "Salvando…" : group ? "Salvar" : "Criado, comece a conversar"}
        </button>
        {group &&
          (confirmDelete ? (
            <div className="flex gap-2">
              <button type="button" onClick={() => setConfirmDelete(false)} className="c-pressable min-h-11 flex-1 rounded-full text-[15px]" style={{ background: "var(--c-fill)" }}>
                Cancelar
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  setError(null);
                  try {
                    await changeGroup(client, "delete", { id: group.id });
                    onClose();
                    onDeleted?.();
                  } catch (e) {
                    setError(e instanceof Error ? e.message : String(e));
                  } finally {
                    setBusy(false);
                  }
                }}
                className="min-h-11 flex-1 rounded-full text-[15px] font-semibold text-white disabled:opacity-50"
                style={{ background: "var(--c-danger-fill)" }}
              >
                {busy ? "Excluindo…" : "Excluir"}
              </button>
            </div>
          ) : (
            <button type="button" onClick={() => setConfirmDelete(true)} className="c-danger min-h-10 text-[14px]">
              Excluir este grupo de chat
            </button>
          ))}
      </div>
    </JhowSheet>
  );
}

export function HelpersScreen({ active, onOpenChat }: { active: boolean; onOpenChat: (chatId: string) => void }) {
  const { client, token } = useClient();
  const [data, setData] = useState<HelpersPayload | null>(null);
  const [picking, setPicking] = useState(false);
  const [grouping, setGrouping] = useState(false);
  const [importing, setImporting] = useState(false);
  const [pasted, setPasted] = useState("");
  const [imported, setImported] = useState<HelperFields | null>(null);
  const [importModels, setImportModels] = useState<string[]>([]);
  useEffect(() => {
    if (!imported) return;
    fetchModels(token)
      .then((payload) => setImportModels(payload.presets.map((p) => p.name)))
      .catch(() => setImportModels([]));
  }, [imported, token]);
  // The one row swiped open to show 删除, the one asked about, and the one held for its profile.
  const [swiped, setSwiped] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<{ kind: "helper" | "group"; id: string; name: string } | null>(null);
  const [profile, setProfile] = useState<string | null>(null);
  const [editingGroup, setEditingGroup] = useState<HelperGroup | null>(null);
  const [menu, setMenu] = useState(false);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoadError(null);
    fetchHelpers(token)
      .then((next) => {
        setData(next);
        setLoadError(null);
      })
      .catch((e: unknown) => {
        setLoadError(e instanceof Error ? e.message : String(e));
      });
  }, [token]);
  useEffect(() => {
    if (active) load();
  }, [active, load]);
  // While one is working, look again now and then: it finishes on its own.
  const busy = data?.helpers.some((h) => h.working) ?? false;
  useEffect(() => {
    if (!active || !busy) return;
    const timer = setInterval(load, 5_000);
    return () => clearInterval(timer);
  }, [active, busy, load]);

  const helpers = data?.helpers ?? [];
  const unused = (data?.templates ?? []).filter((t) => !helpers.some((h) => h.name === t.name));
  const full = data ? helpers.length >= data.max : false;
  // A new helper opens straight into its chat: a blank one asks what it should do.
  const [idea, setIdea] = useState("");
  const make = async (task: () => Promise<HelpersPayload>) => {
    setPicking(false);
    setIdea("");
    setError(null);
    try {
      const next = await task();
      setData(next);
      if (next.opened) onOpenChat(next.opened);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  // One list of conversations, as a chat app's: helpers and groups together, the latest on top.
  const conversations = useMemo(
    () =>
      [
        ...helpers.map((h) => ({ kind: "helper" as const, id: h.id, chat: h.chat_id, at: h.last?.at || h.created_at || 0, helper: h })),
        ...(data?.groups ?? []).map((g) => ({ kind: "group" as const, id: g.id, chat: g.chat_id, at: g.last?.at || g.created_at || 0, group: g })),
      ].sort((a, b) => b.at - a.at),
    [data?.groups, helpers],
  );
  const memberList = useCallback(
    (g: HelperGroup) => g.members.map((id) => helpers.find((h) => h.id === id)).filter((h): h is Helper => h !== undefined),
    [helpers],
  );
  const filteredConversations = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter((row) => {
      if (row.kind === "helper") {
        return (
          row.helper.name.toLowerCase().includes(q) ||
          row.helper.title.toLowerCase().includes(q) ||
          row.helper.instructions.toLowerCase().includes(q)
        );
      }
      const names = memberList(row.group).map((m) => m.name).join(" ");
      return row.group.name.toLowerCase().includes(q) || names.toLowerCase().includes(q);
    });
  }, [conversations, memberList, query]);

  return (
    <div className="pb-4">
      <PageTitle
        title={"Assistente"}
        trailing={
          <div className="relative">
            <button
              type="button"
              aria-label={"Novo"}
              aria-expanded={menu}
              onClick={() => setMenu((v) => !v)}
              className="c-pressable grid h-11 w-11 shrink-0 place-items-center rounded-full"
              style={{ background: "var(--c-fill)" }}
            >
              <Plus className="h-5 w-5" />
            </button>
            {menu && (
              <>
                <button type="button" aria-label={"Fechar menu"} className="fixed inset-0 z-30 cursor-default" onClick={() => setMenu(false)} />
                <ul className="c-float absolute right-0 top-full z-40 mt-2 w-44 overflow-hidden rounded-2xl py-1 shadow-lg" role="menu">
                  {!full && (
                    <MenuItem icon={<UserPlus className="h-4 w-4" />} label={"Novo assistente"} onClick={() => { setMenu(false); setPicking(true); }} />
                  )}
                  {helpers.length >= 2 && (
                    <MenuItem icon={<Users className="h-4 w-4" />} label={"Iniciar chat em grupo"} onClick={() => { setMenu(false); setGrouping(true); }} />
                  )}
                  {!full && (
                    <MenuItem
                      icon={<Download className="h-4 w-4" />}
                      label={"Importar configurações"}
                      onClick={() => {
                        setMenu(false);
                        setPasted("");
                        setImporting(true);
                      }}
                    />
                  )}
                </ul>
              </>
            )}
          </div>
        }
      />
      {error && (
        <div className="c-card mx-4 mb-2 flex items-center gap-2.5 rounded-2xl px-4 py-2.5 text-[13.5px]" role="alert">
          <span className="c-danger min-w-0 flex-1">{error}</span>
          <button
            type="button"
            onClick={() => setError(null)}
            className="c-muted c-pressable shrink-0 rounded-full px-2.5 py-1 text-[12px]"
          >
            Fechar
          </button>
        </div>
      )}

      {loadError && !data && (
        <div className="c-card mx-4 mt-2 flex items-center gap-3 rounded-2xl px-4 py-3.5" role="alert">
          <div className="min-w-0 flex-1">
            <p className="text-[14.5px] font-semibold">A lista de ajudantes não carregou</p>
            <p className="c-muted truncate text-[12.5px]">{loadError}</p>
          </div>
          <button
            type="button"
            onClick={load}
            className="c-primary shrink-0 rounded-full px-4 py-1.5 text-[13px] font-semibold"
          >
            Tentar novamente
          </button>
        </div>
      )}

      {busy && (
        <div
          className="c-card mx-4 mb-2 flex items-center gap-2.5 rounded-2xl px-4 py-2.5 text-[13px]"
          role="status"
        >
          <span className="h-2 w-2 shrink-0 animate-pulse rounded-full" style={{ background: "var(--c-primary)" }} aria-hidden="true" />
          <span style={{ color: "var(--c-primary)" }} className="font-medium">
            {helpers.filter((h) => h.working).length} ajudantes estão processando tarefas em segundo plano
          </span>
        </div>
      )}

      {conversations.length > 0 && (
        <div className="px-4 pb-2">
          <div className="relative flex items-center">
            <Search className="c-muted pointer-events-none absolute left-3.5 z-10 h-4 w-4" aria-hidden="true" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label={"Pesquisar ajudantes ou chats em grupo"}
              placeholder={"Pesquisar nome, função ou chat em grupo do ajudante…"}
              className="c-card min-h-10 w-full rounded-full pl-9 pr-9 text-[14px] outline-none placeholder:opacity-60 focus-visible:outline-2 focus-visible:outline-[color:var(--c-primary)]"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery("")}
                aria-label={"Limpar pesquisa de ajudantes"}
                className="c-muted absolute right-1.5 grid h-7 w-7 place-items-center rounded-full"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      )}

      {data && conversations.length === 0 && (
        <div className="c-card mx-5 mt-3 flex flex-col items-center rounded-3xl px-6 py-7 text-center">
          <span className="text-[36px] leading-none" aria-hidden="true">🧑‍💼</span>
          <p className="mt-3 text-[16px] font-semibold">Ainda não há ajudantes</p>
          <p className="c-muted mt-1 max-w-xs text-[13.5px] leading-relaxed">
            Crie um ajudante dedicado a controlar contas, comparar preços, acompanhar entregas ou organizar notas; converse um pouco com ele e ele saberá o que fazer.
          </p>
          <button
            type="button"
            onClick={() => setPicking(true)}
            className="c-primary mt-4 inline-flex min-h-10 items-center gap-1.5 rounded-full px-5 text-[14px] font-semibold"
          >
            <UserPlus className="h-4 w-4" aria-hidden="true" /> Criar o primeiro ajudante
          </button>
        </div>
      )}
      {conversations.length > 0 && filteredConversations.length === 0 && (
        <div className="px-6 py-8 text-center">
          <p className="c-muted text-[14px]">Nenhum ajudante ou chat em grupo correspondente a «{query.trim()}» foi encontrado.</p>
        </div>
      )}
      <ul className="flex flex-col gap-2 px-4" data-testid="helpers-conversation-list">
        {filteredConversations.map((row) => {
          const last = row.kind === "helper" ? row.helper.last : row.group.last;
          const unread = !!last && last.who !== "我" && last.at > seenAt(row.chat);
          const working = row.kind === "helper" && row.helper.working;
          const preview = working
            ? "Fazendo algo…"
            : row.kind === "helper" && row.helper.setup
              ? "Ainda não configurado, clique para conversar com ele"
              : last
                ? `${last.who ? `${last.who}：` : ""}${last.text}`
                : row.kind === "helper"
                  ? row.helper.title || "ainda sem conversa"
                  : // The name is usually the members already: say what to do instead.
                    `${row.group.members.length} ajudantes, ainda não conversaram, diga algo que todos possam ver`;
          return (
            <SwipeRow
              key={row.id}
              rounded="rounded-[20px]"
              className="c-card c-pressable min-h-[72px] items-center gap-3 rounded-[20px] px-3.5 py-3"
              swiped={swiped === row.id}
              onSwipe={(open) => setSwiped(open ? row.id : null)}
              onOpen={() => onOpenChat(row.chat)}
              onEdit={() => (row.kind === "helper" ? setProfile(row.chat) : setEditingGroup(row.group))}
              onDelete={() => {
                setSwiped(null);
                setDeleting(row.kind === "helper" ? { kind: "helper", id: row.id, name: row.helper.name } : { kind: "group", id: row.id, name: row.group.name });
              }}
            >
              {/* Avatar with a soft status ring: glowing in the primary color while it works. */}
              <span
                className={cn("relative shrink-0 rounded-full", row.kind === "group" && "rounded-[30%]")}
                style={{
                  boxShadow: working
                    ? "0 0 0 2px var(--c-surface), 0 0 0 4px var(--c-primary), 0 0 16px 2px var(--c-accent-soft)"
                    : "0 0 0 2px var(--c-surface), 0 0 0 3.5px var(--c-fill)",
                }}
              >
                {row.kind === "helper" ? (
                  <Avatar emoji={row.helper.emoji} avatar={row.helper.avatar} size={48} />
                ) : (
                  <GroupFace members={memberList(row.group)} size={48} />
                )}
                {unread && (
                  <span
                    className="absolute -right-0.5 -top-0.5 h-3 w-3 rounded-full"
                    style={{ background: "var(--c-danger)", boxShadow: "0 0 0 2px var(--c-bg)" }}
                    aria-label={"Nova mensagem"}
                  />
                )}
              </span>
              <span className="min-w-0 flex-1" data-testid={`helper-row-${row.kind}`}>
                <span className="flex items-center gap-1.5">
                  <span className="min-w-0 truncate text-[16px] font-semibold">{row.kind === "helper" ? row.helper.name : row.group.name}</span>
                  {row.kind === "group" && (
                    <span
                      className="shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium tabular-nums"
                      style={{ background: "var(--c-segment)", color: "var(--c-text-muted)" }}
                      data-testid="helper-row-group-badge"
                    >
                      Chat em grupo · {row.group.members.length + 1}pessoas
                    </span>
                  )}
                  {working && (
                    <span
                      className="inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold"
                      style={{ background: "var(--c-accent-soft)", color: "var(--c-primary)" }}
                      data-testid="helper-row-working-badge"
                    >
                      <span className="h-1.5 w-1.5 animate-pulse rounded-full motion-reduce:animate-none" style={{ background: "var(--c-primary)" }} aria-hidden="true" />
                      Trabalhando
                    </span>
                  )}
                  {last && <span className="c-muted ml-auto shrink-0 pl-1 text-[12px] tabular-nums">{chatTime(last.at)}</span>}
                </span>
                <span
                  className={cn("mt-0.5 block truncate text-[14px]", !working && "c-muted")}
                  style={working ? { color: "var(--c-primary)" } : undefined}
                >
                  {preview}
                </span>
              </span>
            </SwipeRow>
          );
        })}
      </ul>

      {/* New: set one up by talking, or start from a template. */}
      <JhowSheet open={picking} onClose={() => setPicking(false)} title={"Novo assistente"}>
        <div className="flex flex-col gap-2 pb-2">
          {/* A name or a sentence is enough: it works out the rest and proposes it in its chat. */}
          <input
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                void make(() => changeHelper(client, "blank", { idea: idea.trim() }));
              }
            }}
            maxLength={60}
            placeholder={"Dê um nome a ele, ou diga do que ele é responsável"}
            aria-label={"Do que o novo assistente é responsável"}
            className={field}
          />
          <p className="c-muted px-1 text-[12.5px] leading-snug">Por exemplo, «triagem de e-mails», «acompanhar minhas encomendas», «personal trainer», ele mesmo pensará em como fazer e mostrará para você aprovar.</p>
          <button
            type="button"
            onClick={() => void make(() => changeHelper(client, "blank", { idea: idea.trim() }))}
            className="c-primary flex min-h-12 items-center justify-center gap-2 rounded-full text-[15px] font-semibold"
          >
            <MessageCircle className="h-4 w-4" /> {idea.trim() ? "Criar e deixar ele propor um plano" : "Conversando para configurar um novo ajudante"}
          </button>
          {unused.length > 0 && <p className="c-muted px-1 pt-2 text-[13px]">Ou comece com estes</p>}
          {unused.length > 0 && (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2" data-testid="helper-template-grid">
              {unused.map((t) => (
                <button
                  key={t.name}
                  type="button"
                  onClick={() => void make(() => changeHelper(client, "create", t))}
                  data-testid="helper-template-card"
                  className="c-card c-card-interactive c-pressable flex min-h-[64px] min-w-0 items-center gap-3 rounded-[18px] p-3 text-left transition duration-200 hover:-translate-y-0.5 hover:shadow-md motion-reduce:transform-none motion-reduce:transition-none"
                >
                  <Avatar emoji={t.emoji} size={40} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[15px] font-semibold">{t.name}</span>
                    <span className="c-muted block truncate text-[13px]">{t.title}</span>
                  </span>
                  <Plus className="c-muted h-4 w-4 shrink-0" aria-hidden="true" />
                </button>
              ))}
            </div>
          )}
        </div>
      </JhowSheet>

      <JhowSheet open={deleting !== null} onClose={() => setDeleting(null)} title={`Excluir「${deleting?.name ?? ""}」？`}>
        <div className="flex flex-col gap-3 pb-2">
          <p className="c-muted text-[14px] leading-snug">
            {deleting?.kind === "group" ? "Os registros de chat do grupo serão excluídos junto, mas os ajudantes continuam." : "O histórico de chat, as notas de trabalho, os hábitos aprendidos e as rotinas definidas serão excluídos junto, e não poderão ser recuperados."}
          </p>
          <div className="flex gap-2">
            <button type="button" onClick={() => setDeleting(null)} className="c-pressable min-h-11 flex-1 rounded-full text-[15px]" style={{ background: "var(--c-fill)" }}>
              Cancelar
            </button>
            <button
              type="button"
              onClick={() => {
                const target = deleting;
                setDeleting(null);
                if (target)
                  void (target.kind === "group" ? changeGroup(client, "delete", { id: target.id }) : changeHelper(client, "delete", { id: target.id }))
                    .then(setData)
                    .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
              }}
              className="min-h-11 flex-1 rounded-full text-[15px] font-semibold text-white"
              style={{ background: "var(--c-danger-fill)" }}
            >
              Excluir
            </button>
          </div>
        </div>
      </JhowSheet>
      <HelperProfileSheet
        chatId={profile}
        onClose={() => setProfile(null)}
        onChanged={load}
        onDeleted={() => setProfile(null)}
      />

      <JhowSheet open={importing} onClose={() => setImporting(false)} title={"Importar configurações"}>
        <div className="flex flex-col gap-3 pb-2">
          <textarea
            value={pasted}
            onChange={(e) => setPasted(e.target.value)}
            rows={7}
            placeholder={"Cole aqui o conteúdo de \"compartilhar configuração\" de outra pessoa"}
            aria-label={"Configuração do ajudante"}
            className={`${field} resize-none py-3 text-[14px]`}
          />
          {pasted.trim() && !parseHelperShare(pasted) && <p className="c-danger text-[13.5px]">Isto não parece ser uma configuração de ajudante.</p>}
          <button
            type="button"
            disabled={!parseHelperShare(pasted)}
            onClick={() => {
              setImporting(false);
              setImported(parseHelperShare(pasted));
            }}
            className="c-primary min-h-11 rounded-full text-[15px] font-semibold disabled:opacity-40"
          >
            Próximo: revisar e salvar
          </button>
        </div>
      </JhowSheet>
      <HelperEditor
        open={imported !== null}
        start={imported}
        title={"Ajudante importado"}
        models={importModels}
        canReset={false}
        onReset={async () => undefined}
        onClose={() => setImported(null)}
        onSave={async (fields) => {
          setData(await changeHelper(client, "create", fields));
        }}
      />

      <GroupSheet
        open={editingGroup !== null}
        group={editingGroup}
        onClose={() => setEditingGroup(null)}
        onSaved={load}
        onDeleted={load}
      />
      <GroupSheet
        open={grouping}
        group={null}
        onClose={() => setGrouping(false)}
        onSaved={(opened) => {
          load();
          if (opened) onOpenChat(opened);
        }}
      />
    </div>
  );
}
