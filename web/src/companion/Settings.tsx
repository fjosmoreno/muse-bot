import { useCallback, useEffect, useState, type ReactNode } from "react";
import {
  Archive,
  BarChart3,
  Bell,
  Clock,
  Cpu,
  Globe,
  GraduationCap,
  KeyRound,
  Mic,
  MonitorPlay,
  Users,
  Palette,
  PlugZap,
  Server,
  ShieldCheck,
  Smartphone,
  Terminal,
  Trash2,
  Volume2,
} from "lucide-react";

import { fetchMcpPresets } from "@/lib/api";
import { useClient } from "@/providers/ClientProvider";

import { androidShell } from "./android-shell";
import {
  changeChat,
  fetchCompanionState,
  fetchModels,
  fetchRoutines,
  fetchSkills,
  fetchSnippets,
  fetchUsage,
  type CompanionState,
  type ModelsPayload,
  type Routines,
  type UsagePayload,
} from "./companion-api";
import { isConnected } from "./ConnectSheet";
import { MenuGroup, MenuRow, Switch } from "./Menu";
import { readsAfterVoice, setReadsAfterVoice } from "./MessageActions";
import { usePetSize, useThemeMode } from "./appearance";
import { MODE_LABEL, SIZE_LABEL } from "./AppearanceDock";
import { NotificationsRow, notificationsNote, useNotifications, type PushStatus } from "./NotificationsAction";
import { LazyBoundary, lazyScreen, PageSheet } from "./Screen";
import { ConnectionsView } from "./TabViews";
import { formatCost, formatTokens, UsagePanel } from "./UsagePanel";

const ModelPanel = lazyScreen(() => import("./ModelPanel").then((m) => ({ default: m.ModelPanel })));
const ModelDetail = lazyScreen(() => import("./ModelPanel").then((m) => ({ default: m.ModelDetail })));
const SkillsPanel = lazyScreen(() => import("./SkillsPanel").then((m) => ({ default: m.SkillsPanel })));
const MachinesPanel = lazyScreen(() => import("./MachinesPanel").then((m) => ({ default: m.MachinesPanel })));
const TeachPanel = lazyScreen(() => import("./TeachPanel").then((m) => ({ default: m.TeachPanel })));
const PromptsPanel = lazyScreen(() => import("./PromptsPanel").then((m) => ({ default: m.PromptsPanel })));
const ProactivePanel = lazyScreen(() => import("./ProactivePanel").then((m) => ({ default: m.ProactivePanel })));
const BackupPanel = lazyScreen(() => import("./BackupPanel").then((m) => ({ default: m.BackupPanel })));
const PermissionLevels = lazyScreen(() => import("./PermissionLevels").then((m) => ({ default: m.PermissionLevels })));
const VaultPanel = lazyScreen(() => import("./VaultPanel").then((m) => ({ default: m.VaultPanel })));
const DevicesPanel = lazyScreen(() => import("./DevicesPanel").then((m) => ({ default: m.DevicesPanel })));

export type SettingsPage =
  | "root"
  | "models"
  | "model"
  | "usage"
  | "skills"
  | "machines"
  | "teach"
  | "prompts"
  | "proactive"
  | "connections"
  | "permissions"
  | "vault"
  | "devices"
  | "backup";

const TITLES: Record<SettingsPage, string> = {
  root: "Configurações",
  models: "Modelo",
  model: "Modelo",
  usage: "Uso",
  skills: "Habilidades",
  machines: "Máquinas",
  teach: "Ensinar",
  prompts: "Prompts rápidos",
  proactive: "Cuidado proativo e resumo matinal",
  connections: "Conectar",
  permissions: "Permissões",
  vault: "Credenciais de segurança",
  devices: "Dispositivos",
  backup: "Backup e migração",
};

/** "早报 08:00 · 关心", "关闭"; nothing while loading. */
export function routinesShort(routines: Routines | null): string | undefined {
  if (!routines) return undefined;
  const parts = [routines.brief_time ? `Boletim matinal ${routines.brief_time}` : null, routines.checkins ? "Cuidado" : null];
  return parts.filter(Boolean).join(" · ") || "Desativado";
}

/** "自动", the pinned model, or the default one. */
export function modelsShort(models: ModelsPayload | null): string | undefined {
  if (!models) return undefined;
  if (models.settings.enabled) return "Automático";
  return models.settings.fixed ?? models.default ?? undefined;
}

function usageShort(usage: UsagePayload | null): string | undefined {
  if (!usage) return undefined;
  const total = Object.values(usage.today.by_source).reduce((sum, n) => sum + n, 0);
  // What it cost reads at a glance, but only when every model used has a price (a partial sum would
  // look far too cheap); tokens and the cache share are on the 用量 page itself.
  const priced = [...usage.today.by_model, ...(usage.today.media ?? [])].every((row) => row.cost !== null);
  const cost = priced ? formatCost(usage.today.cost) : null;
  return cost ? `Hoje ${cost}` : `Hoje ${formatTokens(total)} token`;
}

export type CapabilityTone = "ok" | "warn" | "bad" | "off" | "neutral";

export interface CapabilityDiagnostic {
  key: "stt" | "push" | "browser";
  label: string;
  status: string;
  tone: CapabilityTone;
  guidance: string;
}

export function describeCapabilities(
  companion: CompanionState | null,
  pushStatus: PushStatus,
  hasAndroidReminders = false,
): CapabilityDiagnostic[] {
  const caps = companion?.capabilities;

  const stt: CapabilityDiagnostic =
    caps?.stt === true
      ? {
          key: "stt",
          label: "Reconhecimento de voz",
          status: "Pronto",
          tone: "ok",
          guidance: "Mantenha pressionado o microfone à direita da caixa de entrada do chat para converter voz em texto.",
        }
      : caps?.stt === false
        ? {
            key: "stt",
            label: "Reconhecimento de voz",
            status: "Não pronto",
            tone: "off",
            guidance: "É necessário instalar o ffmpeg no servidor e configurar um modelo de reconhecimento de voz ou o mecanismo local SenseVoice.",
          }
        : {
            key: "stt",
            label: "Reconhecimento de voz",
            status: companion === null ? "Verificando" : "Disponível por padrão",
            tone: "neutral",
            guidance:
              companion === null
                ? "Lendo o status de execução do reconhecimento de voz do servidor…"
                : "Mantenha pressionado o microfone à direita da caixa de entrada do chat para falar; se a transcrição falhar, verifique o ffmpeg e o modelo de voz do servidor.",
          };

  const note = notificationsNote(pushStatus, caps?.push);
  const push: CapabilityDiagnostic =
    caps?.push === false && !hasAndroidReminders
      ? {
          key: "push",
          label: "Notificações push",
          status: "Servidor não ativado",
          tone: "off",
          guidance: "O servidor ainda não configurou as chaves Web Push (VAPID); após ativar, será possível enviar lembretes para a tela de bloqueio e em segundo plano.",
        }
      : pushStatus.kind === "on"
        ? {
            key: "push",
            label: "Notificações push",
            status: "Ativado",
            tone: "ok",
            guidance: note ?? "A tela de bloqueio e o segundo plano podem receber o resumo matinal, lembretes agendados e notificações de atenção proativa.",
          }
        : pushStatus.kind === "denied"
          ? {
              key: "push",
              label: "Notificações push",
              status: "Permissão negada",
              tone: "bad",
              guidance: note ?? "Permita a permissão de notificação nas configurações de notificação do sistema do celular ou navegador.",
            }
          : pushStatus.kind === "unsupported"
            ? {
                key: "push",
                label: "Notificações push",
                status: "Atualmente restrito",
                tone: "off",
                guidance: pushStatus.reason,
              }
            : pushStatus.kind === "error"
              ? {
                  key: "push",
                  label: "Notificações push",
                  status: "Conexão anormal",
                  tone: "bad",
                  guidance: note ?? pushStatus.message,
                }
              : pushStatus.kind === "off"
                ? {
                    key: "push",
                    label: "Notificações push",
                    status: "Aguardando ativação",
                    tone: "warn",
                    guidance:
                      caps?.push === true
                        ? "O push do servidor está pronto; ative a chave em «Geral → Notificações» acima para receber lembretes."
                        : (note ?? "Ative a chave em «Geral → Notificações» acima para receber o resumo matinal e lembretes."),
                  }
                : {
                    key: "push",
                    label: "Notificações push",
                    status: "Verificando",
                    tone: "neutral",
                    guidance: "Verificando as permissões de notificação e o serviço de push em segundo plano deste dispositivo…",
                  };

  const browser: CapabilityDiagnostic =
    caps?.browser === true
      ? {
          key: "browser",
          label: "Navegador compartilhado",
          status: "Pronto",
          tone: "ok",
          guidance: "O parceiro pode abrir páginas da web de forma autônoma para buscar informações; em caso de login ou código de verificação, ele pode passar o controle para você a qualquer momento.",
        }
      : caps?.browser === false
        ? {
            key: "browser",
            label: "Navegador compartilhado",
            status: "Não pronto",
            tone: "off",
            guidance: "O servidor não detectou um ambiente de navegador disponível; é necessário instalar o Playwright e o Chromium (playwright install chromium).",
          }
        : {
            key: "browser",
            label: "Navegador compartilhado",
            status: companion === null ? "Verificando" : "Iniciar sob demanda",
            tone: "neutral",
            guidance:
              companion === null
                ? "Lendo o status de execução do navegador compartilhado do servidor…"
                : "O parceiro iniciará automaticamente um navegador headless quando precisar navegar na internet.",
          };

  return [stt, push, browser];
}

const CAPABILITY_ICONS: Record<CapabilityDiagnostic["key"], ReactNode> = {
  stt: <Mic className="h-4 w-4" />,
  push: <Bell className="h-4 w-4" />,
  browser: <Globe className="h-4 w-4" />,
};

function CapabilityBadge({ tone, label }: { tone: CapabilityTone; label: string }) {
  const dotStyle: React.CSSProperties =
    tone === "ok"
      ? { background: "var(--c-online)" }
      : tone === "bad"
        ? { background: "var(--c-danger)" }
        : tone === "warn"
          ? { background: "var(--c-primary)" }
          : { background: "var(--c-text-muted)" };
  const textStyle: React.CSSProperties | undefined =
    tone === "ok"
      ? { color: "var(--c-online)" }
      : tone === "bad"
        ? { color: "var(--c-danger)" }
        : tone === "warn"
          ? { color: "var(--c-primary)" }
          : undefined;
  return (
    <span className="inline-flex shrink-0 items-center gap-1.5 text-[12.5px] font-medium">
      <span className="h-2 w-2 rounded-full" style={dotStyle} aria-hidden="true" />
      <span className={textStyle ? undefined : "c-muted"} style={textStyle}>
        {label}
      </span>
    </span>
  );
}

type SettingsData = {
  companion: CompanionState | null;
  models: ModelsPayload | null;
  usage: UsagePayload | null;
  routines: Routines | null;
  connected: number | null;
  skills: number | null;
  snippetsCount: number | null;
};
let settingsCache: { at: number; token: string; data: SettingsData } | null = null;

async function loadSettingsData(token: string): Promise<SettingsData> {
  const [companion, models, usage, routines, skills, snippets, presets] = await Promise.all([
    fetchCompanionState(token).catch(() => null),
    fetchModels(token).catch(() => null),
    fetchUsage(token).catch(() => null),
    fetchRoutines(token).catch(() => null),
    fetchSkills(token).catch(() => null),
    fetchSnippets(token).catch(() => null),
    fetchMcpPresets(token).catch(() => null),
  ]);
  return {
    companion,
    models,
    usage,
    routines,
    connected: presets ? presets.presets.filter(isConnected).length : null,
    skills: skills ? skills.learned.length : null,
    snippetsCount: snippets ? snippets.snippets.length : null,
  };
}

/** Warm the settings chunk and its seven endpoints before the user opens the sheet. */
export async function prefetchSettings(token: string): Promise<void> {
  if (!token) return;
  if (settingsCache && settingsCache.token === token && Date.now() - settingsCache.at < 120_000) return;
  const data = await loadSettingsData(token);
  settingsCache = { at: Date.now(), token, data };
}

/** The settings list: 通用 / 模型 / 能力 / 能力与诊断 / 连接 / 安全, like Jhow's settings. */
function SettingsRoot({ onOpen, onAppearance }: { onOpen: (page: SettingsPage) => void; onAppearance: () => void }) {
  const { client, token } = useClient();
  const [clearingMain, setClearingMain] = useState(false);
  const clearMainChat = async () => {
    const chatId = companion?.chat_id;
    if (!chatId || clearingMain) return;
    if (!window.confirm("Apagar a conversa principal? O histórico será removido e uma conversa nova será aberta.")) return;
    setClearingMain(true);
    try {
      await changeChat(client, chatId, "delete");
      window.location.reload();
    } catch {
      setClearingMain(false);
      window.alert("Não consegui apagar a conversa principal. Tente de novo.");
    }
  };
  const mode = useThemeMode();
  const size = usePetSize();
  const notifications = useNotifications();
  const android = androidShell();
  const [readAfterVoice, setReadAfterVoice] = useState(readsAfterVoice);
  const cached = settingsCache && settingsCache.token === token ? settingsCache.data : null;
  const [companion, setCompanion] = useState<CompanionState | null>(cached?.companion ?? null);
  const [models, setModels] = useState<ModelsPayload | null>(cached?.models ?? null);
  const [usage, setUsage] = useState<UsagePayload | null>(cached?.usage ?? null);
  const [routines, setRoutines] = useState<Routines | null>(cached?.routines ?? null);
  const [connected, setConnected] = useState<number | null>(cached?.connected ?? null);
  const [skills, setSkills] = useState<number | null>(cached?.skills ?? null);
  const [snippetsCount, setSnippetsCount] = useState<number | null>(cached?.snippetsCount ?? null);

  useEffect(() => {
    let cancelled = false;
    void prefetchSettings(token).then(() => {
      const data = settingsCache?.token === token ? settingsCache.data : null;
      if (!data || cancelled) return;
      setCompanion(data.companion);
      setModels(data.models);
      setUsage(data.usage);
      setRoutines(data.routines);
      setConnected(data.connected);
      setSkills(data.skills);
      setSnippetsCount(data.snippetsCount);
    });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const diagnostics = describeCapabilities(companion, notifications.status, Boolean(android?.remindersEnabled));

  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-1.5">
        <h2 className="c-muted px-3.5 text-[13px]">Geral</h2>
        <MenuGroup footnote={notificationsNote(notifications.status, companion?.capabilities?.push)}>
          <NotificationsRow
            status={notifications.status}
            serverPush={companion?.capabilities?.push}
            onToggle={() => void notifications.toggle()}
          />
          <MenuRow
            icon={<Palette className="h-4 w-4" />}
            label={"Aparência"}
            value={`${MODE_LABEL[mode]} · Persona ${SIZE_LABEL[size]}`}
            onSelect={onAppearance}
          />
          <MenuRow
            icon={<Clock className="h-4 w-4" />}
            label={"Cuidado proativo e resumo matinal"}
            value={routinesShort(routines)}
            onSelect={() => onOpen("proactive")}
          />
          {android?.speak && (
            <MenuRow
              icon={<Volume2 className="h-4 w-4" />}
              label={"Ler a resposta em voz alta após a entrada de voz"}
              trailing={
                <Switch
                  checked={readAfterVoice}
                  label={"Ler a resposta em voz alta após a entrada de voz"}
                  onChange={() => {
                    setReadsAfterVoice(!readAfterVoice);
                    setReadAfterVoice(!readAfterVoice);
                  }}
                />
              }
            />
          )}
        </MenuGroup>
      </section>

      <section className="flex flex-col gap-1.5">
        <h2 className="c-muted px-3.5 text-[13px]">Modelo</h2>
        <MenuGroup>
          <MenuRow icon={<Cpu className="h-4 w-4" />} label={"Modelo"} value={modelsShort(models)} onSelect={() => onOpen("models")} />
          <MenuRow icon={<BarChart3 className="h-4 w-4" />} label={"Uso"} value={usageShort(usage)} onSelect={() => onOpen("usage")} />
        </MenuGroup>
      </section>

      <section className="flex flex-col gap-1.5">
        <h2 className="c-muted px-3.5 text-[13px]">Equipe e aprendizado</h2>
        <MenuGroup>
          <MenuRow
            icon={<Users className="h-4 w-4" />}
            label={"Máquinas"}
            value={"Definir nomes"}
            onSelect={() => onOpen("machines")}
          />
          <MenuRow
            icon={<GraduationCap className="h-4 w-4" />}
            label={"Ensinar o JHOW"}
            value={"Personalidade · Conhecimento · Habilidades"}
            onSelect={() => onOpen("teach")}
          />
        </MenuGroup>
      </section>

      <section className="flex flex-col gap-1.5">
        <h2 className="c-muted px-3.5 text-[13px]">Capacidades</h2>
        <MenuGroup>
          <MenuRow
            icon={<GraduationCap className="h-4 w-4" />}
            label={"Habilidades"}
            value={skills === null ? undefined : skills ? `Aprendeu ${skills} ` : "Ainda não há"}
            onSelect={() => onOpen("skills")}
          />
          <MenuRow
            icon={<Terminal className="h-4 w-4" />}
            label={"Prompts rápidos"}
            value={snippetsCount === null ? undefined : `${snippetsCount} itens`}
            onSelect={() => onOpen("prompts")}
          />
        </MenuGroup>
      </section>

      <section className="flex flex-col gap-1.5" aria-label={"Equipe"}>
        <h2 className="c-muted px-3.5 text-[13px]">Equipe</h2>
        <MenuGroup>
          <MenuRow
            icon={<Users className="h-4 w-4" />}
            label={"Tarefas de equipe"}
            value={"Definir nomes"}
            onSelect={() => window.open("/team.html", "_blank", "noopener")}
          />
        </MenuGroup>
      </section>

      <section className="flex flex-col gap-1.5" aria-label={"Telas ao vivo"}>
        <h2 className="c-muted px-3.5 text-[13px]">Telas ao vivo</h2>
        <MenuGroup>
          <MenuRow
            icon={<MonitorPlay className="h-4 w-4" />}
            label={"Ver navegadores ao vivo"}
            value={"Lovon · Desktop"}
            onSelect={() => window.open("/live.html", "_blank", "noopener")}
          />
        </MenuGroup>
      </section>

      <section className="flex flex-col gap-1.5" aria-label={"Capacidades e diagnóstico"}>
        <h2 className="c-muted px-3.5 text-[13px]">Capacidades e diagnóstico</h2>
        <MenuGroup>
          {diagnostics.map((item) => (
            <div key={item.key} className="flex items-start gap-3 px-3.5 py-3">
              <span
                className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg"
                style={{ background: "var(--c-fill)" }}
                aria-hidden="true"
              >
                {CAPABILITY_ICONS[item.key]}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[15px] font-medium leading-snug">{item.label}</span>
                  <CapabilityBadge tone={item.tone} label={item.status} />
                </div>
                <p className="c-muted mt-0.5 text-[12px] leading-relaxed">{item.guidance}</p>
              </div>
            </div>
          ))}
        </MenuGroup>
      </section>

      <section className="flex flex-col gap-1.5">
        <h2 className="c-muted px-3.5 text-[13px]">Conectar</h2>
        <MenuGroup>
          <MenuRow
            icon={<PlugZap className="h-4 w-4" />}
            label={"Serviços conectados"}
            value={connected === null ? undefined : connected ? `${connected} ` : "Ainda não há"}
            onSelect={() => onOpen("connections")}
          />
        </MenuGroup>
      </section>

      <section className="flex flex-col gap-1.5">
        <h2 className="c-muted px-3.5 text-[13px]">Dados</h2>
        <MenuGroup>
          <MenuRow
            icon={<Trash2 className="h-4 w-4" />}
            label={clearingMain ? "Apagando a conversa principal…" : "Apagar conversa principal"}
            detail="Remove o histórico e abre uma conversa nova"
            danger
            onSelect={() => void clearMainChat()}
          />
        </MenuGroup>
      </section>

      <section className="flex flex-col gap-1.5">
        <h2 className="c-muted px-3.5 text-[13px]">Segurança</h2>
        <MenuGroup>
          <MenuRow
            icon={<ShieldCheck className="h-4 w-4" />}
            label={"Permissões"}
            onSelect={() => onOpen("permissions")}
          />
          <MenuRow icon={<KeyRound className="h-4 w-4" />} label={"Credenciais de segurança"} onSelect={() => onOpen("vault")} />
          <MenuRow icon={<Smartphone className="h-4 w-4" />} label={"Dispositivos"} onSelect={() => onOpen("devices")} />
          <MenuRow
            icon={<Archive className="h-4 w-4" />}
            label={"Backup e migração"}
            value={"Sem chave"}
            onSelect={() => onOpen("backup")}
          />
        </MenuGroup>
      </section>

      {android && (
        <section className="flex flex-col gap-1.5">
          <h2 className="c-muted px-3.5 text-[13px]">Avançado</h2>
          <MenuGroup>
            <MenuRow icon={<Server className="h-4 w-4" />} label={"Alterar endereço do servidor"} onSelect={() => android.changeServer()} />
          </MenuGroup>
        </section>
      )}
    </div>
  );
}

/**
 * Full-screen settings with page navigation: each item pushes a page with a
 * back button, and back (the button, Escape, or the phone's back key through
 * the Android app) returns one level, then closes.
 */
export function SettingsScreen({
  start,
  onClose,
  onLogout,
  onDraft,
  onTeach,
  onAppearance,
  onRestored,
}: {
  /** The page to open on; deeper pages keep 设置 underneath, so back leads there. */
  start: SettingsPage;
  onClose: () => void;
  onLogout: () => void;
  /** Start a message in the main chat (a skill's 用一次 / 定时做). */
  onDraft: (text: string) => void;
  /** 教它一个新技能: the browser, to do a task while it watches. */
  onTeach: () => void;
  /** 外观: chosen on the main chat itself (see AppearanceDock). */
  onAppearance: () => void;
  /** Called after a profile backup restore finishes so the parent shell refreshes state. */
  onRestored?: () => void;
}) {
  const [stack, setStack] = useState<SettingsPage[]>(start === "root" ? ["root"] : ["root", start]);
  const page = stack[stack.length - 1];
  // The model the "model" page shows; its title is the model's name.
  const [modelName, setModelName] = useState<string | null>(null);
  const title = (entry: SettingsPage) => (entry === "model" && modelName ? modelName : TITLES[entry]);
  const push = useCallback((next: SettingsPage) => setStack((current) => [...current, next]), []);
  const back = useCallback(() => {
    if (stack.length > 1) setStack((current) => current.slice(0, -1));
    else onClose();
  }, [stack.length, onClose]);

  return (
    <PageSheet
      title={title(page)}
      backLabel={stack.length > 1 ? `Voltar para ${title(stack[stack.length - 2])}` : undefined}
      onBack={back}
      onClose={onClose}
      pageKey={page === "model" ? `model:${modelName}` : page}
      flush={page === "connections"}
    >
      {page === "root" && <SettingsRoot onOpen={push} onAppearance={onAppearance} />}
      {page !== "root" && (
        <LazyBoundary key={page}>
          {page === "models" && (
            <ModelPanel
              active
              onOpenModel={(name) => {
                setModelName(name);
                push("model");
              }}
            />
          )}
          {page === "model" && modelName && <ModelDetail name={modelName} />}
          {page === "usage" && <UsagePanel active />}
          {page === "skills" && <SkillsPanel onDraft={onDraft} onTeach={onTeach} />}
          {page === "machines" && <MachinesPanel />}
          {page === "teach" && <TeachPanel onOpenSkills={() => push("skills")} />}
          {page === "prompts" && <PromptsPanel onDraft={onDraft} />}
          {page === "proactive" && <ProactivePanel />}
          {page === "connections" && <ConnectionsView active />}
          {page === "permissions" && <PermissionLevels />}
          {page === "vault" && <VaultPanel />}
          {page === "devices" && <DevicesPanel onDisconnect={onLogout} />}
          {page === "backup" && <BackupPanel onRestored={onRestored} />}
        </LazyBoundary>
      )}
    </PageSheet>
  );
}
