import { useCallback, useEffect, useState } from "react";
import { Bell, BellOff } from "lucide-react";

import { useClient } from "@/providers/ClientProvider";

import { androidShell } from "./android-shell";
import { fetchPushConfig, sendTestPush, subscribePush, unsubscribePush } from "./companion-api";
import { MenuRow } from "./Menu";
import { Switch } from "./Menu";

export type PushStatus =
  | { kind: "checking" }
  | { kind: "unsupported"; reason: string }
  | { kind: "denied" }
  | { kind: "off" }
  | { kind: "on" }
  | { kind: "busy"; label: string }
  | { kind: "error"; message: string };

function applicationServerKey(base64: string): Uint8Array<ArrayBuffer> {
  const padded = base64.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (base64.length % 4)) % 4);
  const raw = atob(padded);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

function unsupportedReason(): string | null {
  const ios = /iPhone|iPad|iPod/.test(navigator.userAgent);
  // iOS installed PWAs expose navigator.standalone; some WebKit versions do not report
  // display-mode: standalone even inside the installed app.
  const standalone = Boolean(
    window.matchMedia?.("(display-mode: standalone)").matches ||
      window.matchMedia?.("(display-mode: fullscreen)").matches ||
      (navigator as Navigator & { standalone?: boolean }).standalone,
  );
  if (androidShell() && !androidShell()?.remindersEnabled) return "O app Android ainda não consegue enviar notificações nesta versão";
  if (!window.isSecureContext) return "É preciso abrir via HTTPS para ativar as notificações";
  if (ios && !standalone) return "Primeiro adicione à tela de início no Safari, abra pela tela de início e depois ative";
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
    return "Este navegador não suporta notificações";
  }
  return null;
}

const SW_READY_TIMEOUT_MS = 4_000;

function serviceWorkerReady(timeoutMs = SW_READY_TIMEOUT_MS): Promise<ServiceWorkerRegistration> {
  return Promise.race([
    navigator.serviceWorker.ready,
    new Promise<never>((_, reject) => {
      window.setTimeout(() => reject(new Error("O serviço de notificações em segundo plano não está pronto, atualize a página e tente de novo")), timeoutMs);
    }),
  ]);
}

/** Phone notifications for this device: whether they are on, and turning them on or off. */
export function useNotifications() {
  const { client, token } = useClient();
  const [status, setStatus] = useState<PushStatus>({ kind: "checking" });

  const refresh = useCallback(async () => {
    const android = androidShell();
    // The Android app (0.3+) notifies on its own when a reminder is due; there is no push.
    if (android?.remindersEnabled) return setStatus({ kind: android.remindersEnabled() ? "on" : "off" });
    const reason = unsupportedReason();
    if (reason) return setStatus({ kind: "unsupported", reason });
    if (Notification.permission === "denied") return setStatus({ kind: "denied" });
    const registration = await serviceWorkerReady();
    const subscription = await registration.pushManager.getSubscription();
    setStatus({ kind: subscription && Notification.permission === "granted" ? "on" : "off" });
  }, []);

  useEffect(() => {
    void refresh().catch((e: unknown) => setStatus({ kind: "error", message: e instanceof Error ? e.message : String(e) }));
  }, [refresh]);

  const toggle = async () => {
    const android = androidShell();
    if (android?.setRemindersEnabled) {
      android.setRemindersEnabled(status.kind !== "on");
      return void refresh();
    }
    try {
      const registration = await serviceWorkerReady();
      const existing = await registration.pushManager.getSubscription();
      if (status.kind === "on" && existing) {
        setStatus({ kind: "busy", label: "Fechando…" });
        await unsubscribePush(client, existing.endpoint);
        await existing.unsubscribe();
        return setStatus({ kind: "off" });
      }
      setStatus({ kind: "busy", label: "Ativando…" });
      if ((await Notification.requestPermission()) !== "granted") return setStatus({ kind: "denied" });
      const config = await fetchPushConfig(token);
      const subscription =
        existing ??
        (await registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: applicationServerKey(config.public_key),
        }));
      await subscribePush(client, subscription.toJSON());
      await sendTestPush(client);
      setStatus({ kind: "on" });
    } catch (e) {
      setStatus({ kind: "error", message: e instanceof Error ? e.message : String(e) });
    }
  };

  return { status, toggle };
}

/** Why the switch cannot be used right now, shown under the settings group. */
export function notificationsNote(status: PushStatus, serverPush?: boolean): string | null {
  if (androidShell()?.remindersEnabled && (status.kind === "on" || status.kind === "off")) {
    return "Quando o lembrete chegar, o celular vai te avisar. Outras mensagens (respostas, contatos proativos) só aparecem ao abrir o app.";
  }
  if (serverPush === false && !androidShell()?.remindersEnabled) {
    return "O servidor não tem o serviço de push Web Push ativado no momento; configure as chaves VAPID para ativar notificações entre dispositivos.";
  }
  if (status.kind === "unsupported") return status.reason;
  if (status.kind === "denied") return "A permissão de notificações foi negada; ative nas configurações do sistema do celular ou do navegador";
  if (status.kind === "error") return `Erro na notificação:${status.message}`;
  return null;
}

/** 通知 row: a switch, or a short word when it cannot be switched here. */
export function NotificationsRow({
  status,
  onToggle,
  serverPush,
}: {
  status: PushStatus;
  onToggle: () => void;
  serverPush?: boolean;
}) {
  const blockedByServer = serverPush === false && !androidShell()?.remindersEnabled;
  const usable = !blockedByServer && (status.kind === "on" || status.kind === "off" || status.kind === "busy");
  return (
    <MenuRow
      icon={status.kind === "on" && !blockedByServer ? <Bell className="h-4 w-4" /> : <BellOff className="h-4 w-4" />}
      label={"Notificações"}
      value={
        blockedByServer
          ? "Não ativado"
          : status.kind === "busy"
            ? status.label
            : usable
              ? undefined
              : status.kind === "checking"
                ? "Verificando"
                : "Indisponível"
      }
      trailing={
        usable ? (
          <Switch checked={status.kind === "on"} disabled={status.kind === "busy"} label={"Notificações"} onChange={onToggle} />
        ) : undefined
      }
    />
  );
}
