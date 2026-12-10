import { useCallback, useEffect, useRef, useState } from "react";
import { Laptop, RefreshCw, Smartphone } from "lucide-react";

import { copyTextToClipboard } from "@/lib/clipboard";
import { useClient } from "@/providers/ClientProvider";

import { fetchDevices, newPairCode, type PairedDevice } from "./device";
import { dayLabel } from "./presentation";
import { Skeleton } from "./Skeleton";

/** The device this page runs on (set once it has signed in), to mark it and keep it out of 移除. */
let currentDeviceId: string | null = null;

export function setCurrentDevice(id: string | null): void {
  currentDeviceId = id;
}

/** 设置 → 设备: what is connected to this server, a code for one more, and removing one. */
export function DevicesPanel({ onDisconnect }: { onDisconnect: () => void }) {
  const { client, token } = useClient();
  const [devices, setDevices] = useState<PairedDevice[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [code, setCode] = useState<{ code: string; expires_at: number; link: string } | null>(null);
  const [codeExpired, setCodeExpired] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [confirmRemoveId, setConfirmRemoveId] = useState<string | null>(null);
  const [removingId, setRemovingId] = useState<string | null>(null);
  const copyTimerRef = useRef<number | null>(null);

  const load = useCallback(() => {
    setLoadFailed(false);
    fetchDevices(token)
      .then((rows) => {
        setDevices(rows);
        setLoadFailed(false);
      })
      .catch(() => {
        setLoadFailed(true);
      });
  }, [token]);
  useEffect(load, [load]);

  useEffect(() => {
    if (!code) {
      setCodeExpired(false);
      return;
    }
    const remaining = code.expires_at - Date.now();
    if (remaining <= 0) {
      setCodeExpired(true);
      return;
    }
    setCodeExpired(false);
    const timer = window.setTimeout(() => setCodeExpired(true), remaining);
    return () => window.clearTimeout(timer);
  }, [code]);

  useEffect(
    () => () => {
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
    },
    [],
  );

  const addDevice = () => {
    if (generating) return;
    setGenerating(true);
    setError(null);
    setCopied(false);
    newPairCode(token)
      .then((next) => {
        setCode(next);
        setCodeExpired(next.expires_at <= Date.now());
      })
      .catch(() => setError("Não recebi o código de pareamento, tente novamente mais tarde"))
      .finally(() => setGenerating(false));
  };
  const remove = (id: string) => {
    if (removingId) return;
    setRemovingId(id);
    setError(null);
    client
      .requestMutation<{ devices: PairedDevice[] }>("companion.devices.remove", { id })
      .then((body) => {
        setDevices(body.devices);
        setConfirmRemoveId(null);
      })
      .catch(() => setError("Não foi possível remover, tente novamente mais tarde"))
      .finally(() => setRemovingId(null));
  };

  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-1.5">
        <h2 className="c-muted px-3.5 text-[13px]">Dispositivos conectados</h2>
        <ul className="c-card flex flex-col overflow-hidden rounded-2xl">
          {loadFailed ? (
            <li className="flex items-center justify-between gap-3 px-4 py-3 text-[14px]">
              <span className="c-danger">Não foi possível ler a lista de dispositivos, verifique a rede</span>
              <button
                type="button"
                onClick={load}
                className="c-pressable min-h-11 rounded-full px-4 text-[13.5px] font-medium"
                style={{ background: "var(--c-fill)" }}
              >
                Tentar novamente
              </button>
            </li>
          ) : devices === null ? (
            <li>
              <div role="status" aria-busy="true" aria-label={"Lendo dispositivos"} className="divide-y c-divider">
                {[0, 1].map((index) => (
                  <div key={index} className="flex items-center gap-3 px-4 py-3">
                    <Skeleton className="h-5 w-5 shrink-0 rounded-md" />
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <Skeleton className={index === 0 ? "h-3.5 w-32" : "h-3.5 w-24"} />
                      <Skeleton className="h-2.5 w-40" />
                    </div>
                  </div>
                ))}
              </div>
            </li>
          ) : devices.length === 0 ? (
            <li className="c-muted px-4 py-3 text-[14px]">Este é o próprio servidor, não precisa de pareamento.</li>
          ) : (
            devices.map((device) => {
              const mine = device.id === currentDeviceId;
              const Icon = /电脑|Mac|浏览器/.test(device.name) ? Laptop : Smartphone;
              return (
                <li key={device.id} className="c-divider flex items-center gap-3 border-b px-4 py-3 last:border-b-0">
                  <Icon className="c-muted h-5 w-5 shrink-0" aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[15px]">
                      {device.name}
                      {mine && <span className="c-muted text-[13px]"> · Este</span>}
                    </p>
                    <p className="c-muted text-[12.5px]">
                      Conectado em {dayLabel(device.paired_at)} · Recente {dayLabel(device.last_seen)}
                    </p>
                  </div>
                  {!mine &&
                    (confirmRemoveId === device.id ? (
                      <div className="flex shrink-0 items-center gap-1.5">
                        <button
                          type="button"
                          disabled={removingId === device.id}
                          onClick={() => setConfirmRemoveId(null)}
                          className="c-pressable min-h-9 rounded-full px-3 text-[13px]"
                          style={{ background: "var(--c-fill)" }}
                        >
                          Cancelar
                        </button>
                        <button
                          type="button"
                          disabled={removingId === device.id}
                          onClick={() => remove(device.id)}
                          className="min-h-9 rounded-full px-3 text-[13px] font-semibold text-white disabled:opacity-50"
                          style={{ background: "var(--c-danger-fill)" }}
                        >
                          {removingId === device.id ? "Removendo…" : "Confirmar remoção"}
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmRemoveId(device.id)}
                        className="c-danger c-pressable min-h-11 rounded-full px-3 text-[14px]"
                      >
                        Remover
                      </button>
                    ))}
                </li>
              );
            })
          )}
        </ul>
        <p className="c-muted px-3.5 text-[12.5px] leading-relaxed">
          Cada dispositivo só precisa de pareamento uma vez, depois é só abrir e usar. Após remover, esse dispositivo precisará parear de novo para se reconectar.
        </p>
      </section>

      <section className="flex flex-col gap-1.5">
        <h2 className="c-muted px-3.5 text-[13px]">Adicionar novo dispositivo</h2>
        <div className="c-card flex flex-col items-center gap-2 rounded-2xl px-4 py-4 text-center">
          {code ? (
            <>
              <p className={`font-mono text-[28px] font-semibold tracking-[0.2em] ${codeExpired ? "line-through opacity-45" : ""}`}>
                {code.code}
              </p>
              {codeExpired ? (
                <>
                  <p className="c-danger text-[13px] font-medium" role="status">
                    O código de pareamento expirou, gere novamente
                  </p>
                  <button
                    type="button"
                    disabled={generating}
                    onClick={addDevice}
                    className="c-primary inline-flex min-h-11 items-center gap-1.5 rounded-full px-5 text-[14.5px] font-semibold disabled:opacity-50"
                  >
                    <RefreshCw className={`h-4 w-4 ${generating ? "animate-spin" : ""}`} aria-hidden="true" />
                    {generating ? "Gerando…" : "Gerar novamente"}
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={() =>
                      void copyTextToClipboard(code.link).then((ok) => {
                        if (!ok) return;
                        setCopied(true);
                        if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
                        copyTimerRef.current = window.setTimeout(() => {
                          setCopied(false);
                          copyTimerRef.current = null;
                        }, 2_000);
                      })
                    }
                    className="c-pressable min-h-10 rounded-full px-4 text-[14px] font-medium"
                    style={{ background: "var(--c-fill)" }}
                  >
                    {copied ? "Link de conexão copiado" : "Copiar link de conexão"}
                  </button>
                  <p className="c-muted text-[13px] leading-relaxed">
                    Abra este link no novo dispositivo para conectar automaticamente; você também pode preencher o servidor no parceiro {window.location.host} e o código de pareamento.
                    <br />
                    {new Date(code.expires_at).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })} válido, uso único.
                  </p>
                  <div className="mt-1 flex flex-wrap justify-center gap-2">
                    <button type="button" onClick={load} className="c-pressable min-h-10 rounded-full px-4 text-[14px]" style={{ background: "var(--c-fill)" }}>
                      Pareado, atualize a lista
                    </button>
                    <button
                      type="button"
                      disabled={generating}
                      onClick={addDevice}
                      className="c-pressable inline-flex min-h-10 items-center gap-1 rounded-full px-4 text-[14px] disabled:opacity-50"
                      style={{ background: "var(--c-fill)" }}
                    >
                      <RefreshCw className={`h-3.5 w-3.5 ${generating ? "animate-spin" : ""}`} aria-hidden="true" />
                      Gerar novamente
                    </button>
                  </div>
                </>
              )}
            </>
          ) : (
            <button type="button" disabled={generating} onClick={addDevice} className="c-primary min-h-11 w-full rounded-full text-[15px] font-semibold disabled:opacity-50">
              {generating ? "Gerando…" : "Gerar código de pareamento"}
            </button>
          )}
          {error && (
            <p className="c-danger text-[13px]" role="alert">
              {error}
            </p>
          )}
        </div>
      </section>

      {currentDeviceId && (
        <section className="flex flex-col gap-1.5">
          {confirming ? (
            <div className="c-card flex flex-col gap-2 rounded-2xl p-4">
              <p className="text-[14px] leading-relaxed">Após desconectar, este dispositivo precisará inserir o código de pareamento novamente para se reconectar. As tarefas e registros no servidor não são afetados.</p>
              <div className="flex gap-2">
                <button type="button" onClick={onDisconnect} className="min-h-11 flex-1 rounded-full text-[15px] font-semibold text-white" style={{ background: "var(--c-danger-fill)" }}>
                  Desconectar
                </button>
                <button type="button" onClick={() => setConfirming(false)} className="c-pressable min-h-11 flex-1 rounded-full text-[15px]" style={{ background: "var(--c-fill)" }}>
                  Cancelar
                </button>
              </div>
            </div>
          ) : (
            <button type="button" onClick={() => setConfirming(true)} className="c-card c-danger c-pressable min-h-12 rounded-2xl text-[15px]">
              Desconectar este dispositivo
            </button>
          )}
        </section>
      )}
    </div>
  );
}
