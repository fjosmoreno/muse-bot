import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Bell, Check, ChevronLeft, Plus } from "lucide-react";

import { fetchMcpPresets } from "@/lib/api";
import type { McpPresetInfo } from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

import { AddModelSheet } from "./AddModelSheet";
import { androidShell } from "./android-shell";
import { deviceTimezone, fetchModels, updateCompanionState, type CompanionState, type Routines } from "./companion-api";
import { ConnectSheet, recommendedPresets, RecommendedServices } from "./ConnectSheet";
import { NameAndLookFields, PersonalityFields, personaChanges, personaDraft } from "./IdentityPanel";
import { useNotifications } from "./NotificationsAction";
import { PetView } from "./Pet";
import { DEFAULT_BRIEF_TIME, RoutineFields, useSaveRoutines } from "./ProactivePanel";
import { SkeletonRows } from "./Skeleton";

const BASE_STEPS = ["welcome", "look", "personality", "proactive", "connect"] as const;
const MODEL_STEPS = ["welcome", "look", "personality", "model", "proactive", "connect"] as const;
type Step = (typeof MODEL_STEPS)[number];

/**
 * First-run setup, like Jhow's: name it, pick how it talks, decide when it may
 * reach out, and connect the first services. Every step can be changed later
 * from the menu, so "跳过" finishes right away without changing anything.
 */
export function Onboarding({
  companion,
  onDone,
}: {
  companion: CompanionState;
  onDone: (companion: CompanionState) => void;
}) {
  const { client, token } = useClient();
  const saveRoutines = useSaveRoutines();
  const [step, setStep] = useState<Step>("welcome");
  const [draft, setDraft] = useState(() => personaDraft(companion));
  const [routines, setRoutines] = useState<Routines>({ brief_time: DEFAULT_BRIEF_TIME, checkins: true });
  const [needsModel, setNeedsModel] = useState(false);
  const [addedModels, setAddedModels] = useState<string[]>([]);
  const [addingModel, setAddingModel] = useState(false);
  const notifications = useNotifications();
  const [notifPerm, setNotifPerm] = useState<NotificationPermission | "unsupported">(() =>
    typeof Notification === "undefined" ? "unsupported" : Notification.permission,
  );
  const [presets, setPresets] = useState<McpPresetInfo[] | null>(null);
  const [connecting, setConnecting] = useState<McpPresetInfo | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchModels(token)
      .then((payload) => {
        if (cancelled) return;
        if (payload.presets.length === 0) setNeedsModel(true);
        else setAddedModels(payload.presets.map((m) => m.name));
      })
      .catch(() => {
        // Offline or mocked environment without models endpoint: keep standard steps.
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  useEffect(() => {
    if (step !== "connect") return;
    let cancelled = false;
    fetchMcpPresets(token)
      .then((payload) => {
        if (!cancelled) setPresets(payload.presets);
      })
      .catch(() => {
        if (!cancelled) setPresets([]);
      });
    return () => {
      cancelled = true;
    };
  }, [step, token]);

  const steps: readonly Step[] = useMemo(() => (needsModel ? MODEL_STEPS : BASE_STEPS), [needsModel]);
  const index = Math.max(0, steps.indexOf(step));
  const next = () => setStep(steps[Math.min(index + 1, steps.length - 1)]);
  const back = () => setStep(steps[Math.max(index - 1, 0)]);

  const finish = async (keep: boolean) => {
    setSaving(true);
    setError(null);
    try {
      if (keep) await saveRoutines(routines);
      const timezone = deviceTimezone();
      const saved = await updateCompanionState(client, {
        ...(keep ? personaChanges(draft) : {}),
        ...(timezone ? { timezone } : {}),
        onboarded: true,
      });
      onDone(saved);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setSaving(false);
    }
  };

  const name = draft.name.trim() || companion.name;

  return (
    <div className="flex h-full flex-col" style={{ background: "var(--c-bg)" }}>
      <header
        className="flex min-h-14 items-center justify-between px-3"
        style={{ paddingTop: "env(safe-area-inset-top)" }}
      >
        {index > 0 ? (
          <button type="button" onClick={back} className="c-pressable grid h-11 w-11 place-items-center rounded-full" aria-label={"Anterior"}>
            <ChevronLeft className="h-5 w-5" aria-hidden="true" />
          </button>
        ) : (
          <span className="h-11 w-11" />
        )}
        <div className="flex gap-1.5" aria-label={`Parágrafo ${index + 1} passos, total ${steps.length} passos`}>
          {steps.map((key, i) => (
            <span
              key={key}
              className="h-1.5 w-5 rounded-full"
              style={{ background: i <= index ? "var(--c-primary)" : "var(--c-border)" }}
              aria-hidden="true"
            />
          ))}
        </div>
        <button
          type="button"
          onClick={() => void finish(false)}
          disabled={saving}
          className="c-muted c-pressable min-h-11 rounded-full px-3 text-[15px]"
        >
          Pular
        </button>
      </header>

      <main className="min-h-0 flex-1 overflow-y-auto px-5 pb-4">
        {step === "welcome" && (
          <StepIntro mascot={<PetView value={draft.avatar} animation="waving" size={120} />} title={"Oi, sou seu parceiro pessoal"}>
            Posso pesquisar informações, escrever e-mails e gerenciar sua agenda para você, vou lembrar do que você se importa e também vou te procurar na hora certa. Que tal gastar um minuto para me conhecer?
          </StepIntro>
        )}
        {step === "look" && (
          <div className="flex flex-col gap-5">
            <StepTitle title={"Me dê um nome"} subtitle={"Vou me chamar por esse nome. Se quiser mudar a aparência, depois é só me dizer “mude o avatar para…”."} />
            <NameAndLookFields draft={draft} onChange={setDraft} />
          </div>
        )}
        {step === "personality" && (
          <div className="flex flex-col gap-5">
            <StepTitle title={`Você quer ${name} como falar?`} subtitle={"Você pode mudar a qualquer momento no menu."} />
            <PersonalityFields draft={draft} onChange={setDraft} showNote={false} />
          </div>
        )}
        {step === "model" && (
          <div className="flex flex-col gap-5">
            <StepTitle
              title={`Primeiro dê um nome ao ${name} e configure um modelo de conversa`}
              subtitle={"Ainda não há um modelo de conversa disponível configurado. Escolha uma plataforma comum e preencha a API key, ou entre direto com uma conta de membro."}
            />
            {addedModels.length > 0 && (
              <div className="c-card flex items-center gap-2.5 rounded-2xl px-4 py-3 text-[15px]">
                <Check className="h-4 w-4 shrink-0" style={{ color: "var(--c-primary)" }} aria-hidden="true" />
                <span className="truncate">Já configurado:{addedModels.join("、")}</span>
              </div>
            )}
            <button
              type="button"
              onClick={() => setAddingModel(true)}
              className="c-card c-pressable flex min-h-12 items-center justify-center gap-2 rounded-2xl px-4 py-3 text-[15.5px] font-medium"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              {addedModels.length > 0 ? "Adicionar outro modelo" : "Selecionar e adicionar modelo"}
            </button>
          </div>
        )}
        {step === "proactive" && (() => {
          const wantsProactive = routines.brief_time !== null || routines.checkins;
          const pushSupported = notifications.status.kind !== "unsupported";
          const fallbackBrowserNotif = !pushSupported && !androidShell() && notifPerm !== "unsupported";
          const isNotifOn =
            notifications.status.kind === "on" || (fallbackBrowserNotif && notifPerm === "granted");
          const canEnableNotif =
            notifications.status.kind === "off" ||
            notifications.status.kind === "busy" ||
            notifications.status.kind === "error" ||
            (fallbackBrowserNotif && notifPerm === "default");
          const notifBusy = notifications.status.kind === "busy";

          return (
            <div className="flex flex-col gap-5">
              <StepTitle title={"Quer que eu te procure?"} subtitle={"As mensagens aparecem em «Atividades» e, com as notificações ativadas, também são enviadas para o celular."} />
              <RoutineFields value={routines} onChange={(changes) => setRoutines({ ...routines, ...changes })} />
              {wantsProactive && companion.capabilities?.push !== false && canEnableNotif && (
                <div className="c-card flex items-center justify-between gap-3 rounded-2xl px-4 py-3">
                  <div className="min-w-0">
                    <p className="text-[15px] font-medium">Ativar também as notificações do sistema</p>
                    <p className="c-muted text-[13px]">
                      {notifications.status.kind === "error"
                        ? notifications.status.message
                        : "Quando o resumo matinal ou um lembrete chegar, eu te aviso na tela de bloqueio."}
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={notifBusy}
                    onClick={() => {
                      if (pushSupported) {
                        void notifications.toggle();
                      } else {
                        void Notification.requestPermission()
                          .then((perm) => setNotifPerm(perm))
                          .catch(() => undefined);
                      }
                    }}
                    className="c-primary shrink-0 rounded-full px-3.5 py-2 text-[14px] font-semibold disabled:opacity-50"
                  >
                    {notifBusy ? "Ativando…" : "Ativar notificações"}
                  </button>
                </div>
              )}
              {wantsProactive && isNotifOn && (
                <p className="c-muted flex items-center gap-1.5 px-1 text-[13px]">
                  <Bell className="h-3.5 w-3.5" aria-hidden="true" /> Lembretes de notificação ativados
                </p>
              )}
            </div>
          );
        })()}
        {step === "connect" && (
          <div className="flex flex-col gap-5">
            <StepTitle
              title={"Conecte seus serviços favoritos"}
              subtitle={`Depois de conectar, ${name} já pode ver seus e-mails, agendar compromissos e fazer vídeos por você. As credenciais ficam só no seu próprio bot; conectar agora é opcional.`}
            />
            {presets === null ? (
              <SkeletonRows rows={3} label={"Lendo serviços recomendados"} />
            ) : (
              <RecommendedServices presets={recommendedPresets(presets)} onConnect={setConnecting} />
            )}
          </div>
        )}
        {error && (
          <p className="c-danger mt-4 text-sm" role="alert">
            {error}
          </p>
        )}
      </main>

      <footer className="px-5 pt-2" style={{ paddingBottom: "max(1.25rem, env(safe-area-inset-bottom))" }}>
        <button
          type="button"
          disabled={saving || (step === "look" && !draft.name.trim())}
          onClick={() => (step === "connect" ? void finish(true) : next())}
          className="c-primary min-h-12 w-full rounded-full text-[16px] font-semibold disabled:opacity-50"
        >
          {step === "welcome" ? "Iniciar" : step === "connect" ? (saving ? "Salvando…" : "Concluir") : "Próximo"}
        </button>
      </footer>

      <AddModelSheet
        open={addingModel}
        kind="text"
        onClose={() => setAddingModel(false)}
        onAdded={(payload) => {
          setAddedModels(payload.presets.map((m) => m.name));
          setAddingModel(false);
        }}
      />

      <ConnectSheet
        preset={connecting}
        onClose={() => setConnecting(null)}
        onChanged={(payload) => setPresets(payload.presets)}
      />
    </div>
  );
}

function StepTitle({ title, subtitle }: { title: string; subtitle: string }) {
  return (
    <div className="pt-2">
      <h1 className="text-[26px] font-bold leading-tight">{title}</h1>
      <p className="c-muted mt-1.5 text-[15px]">{subtitle}</p>
    </div>
  );
}

function StepIntro({ mascot, title, children }: { mascot: ReactNode; title: string; children: ReactNode }) {
  return (
    <div className="flex min-h-full flex-col items-center justify-center gap-4 text-center">
      {mascot}
      <h1 className="text-[26px] font-bold leading-tight">{title}</h1>
      <p className="c-muted max-w-sm text-[16px] leading-relaxed">{children}</p>
    </div>
  );
}
