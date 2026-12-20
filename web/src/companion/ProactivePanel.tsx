import { useCallback, useEffect, useState } from "react";
import { AlertCircle } from "lucide-react";

import { useClient } from "@/providers/ClientProvider";

import {
  deviceTimezone,
  fetchRoutines,
  updateCompanionState,
  updateRoutines,
  type Routines,
} from "./companion-api";
import { Switch } from "./Menu";
import { SkeletonCard } from "./Skeleton";

export const DEFAULT_BRIEF_TIME = "08:00";
export const CHECKIN_INTERVAL_OPTIONS = [2, 3, 4, 6] as const;
const HOURS = Array.from({ length: 24 }, (_, h) => h);

function formatHourLabel(hour: number): string {
  const normalized = ((Math.trunc(hour) % 24) + 24) % 24;
  return `${String(normalized).padStart(2, "0")}:00`;
}

/** Daily brief and check-ins; shared by the menu sheet, settings page, and first-run setup. */
export function RoutineFields({
  value,
  onChange,
  disabled,
}: {
  value: Routines;
  onChange: (changes: Partial<Routines>) => void;
  disabled?: boolean;
}) {
  const briefOn = value.brief_time !== null;
  const quietStart = value.quiet_start ?? 22;
  const quietEnd = value.quiet_end ?? 9;
  const intervalH = value.checkin_interval_h ?? 3;

  return (
    <div className="flex flex-col gap-3">
      <div className="c-card rounded-[22px] p-4">
        <div className="flex items-center gap-3">
          <div className="min-w-0 flex-1">
            <p className="text-[16px] font-semibold">Resumo diário</p>
            <p className="c-muted mt-0.5 text-[13px] leading-snug">Agenda de hoje, e-mails importantes, coisas para lembrar</p>
          </div>
          <Switch
            checked={briefOn}
            disabled={disabled}
            label={"Resumo diário"}
            onChange={(on) => onChange({ brief_time: on ? DEFAULT_BRIEF_TIME : null })}
          />
        </div>
        {briefOn && (
          <label className="mt-3 flex items-center justify-between gap-3 border-t pt-3 c-divider">
            <span className="text-[15px]">Que horas todos os dias</span>
            <input
              type="time"
              step={300}
              value={value.brief_time ?? DEFAULT_BRIEF_TIME}
              disabled={disabled}
              onChange={(event) => event.target.value && onChange({ brief_time: event.target.value })}
              className="c-bubble-agent c-focus-ring min-h-11 rounded-xl px-3 text-[16px]"
            />
          </label>
        )}
      </div>
      <div className="c-card rounded-[22px] p-4">
        <div className="flex items-center gap-3">
          <div className="min-w-0 flex-1">
            <p className="text-[16px] font-semibold">Cuidado proativo</p>
            <p className="c-muted mt-0.5 text-[13px] leading-snug">
              Durante o dia, aproximadamente a cada {intervalH} horas, o Jhow confere seus projetos, compromissos e o que lembra. Ele pode investigar páginas, preços, entregas, e-mails e agenda para perceber mudanças e só entra em contato se houver algo novo e importante. Período de não perturbe: {formatHourLabel(quietStart)} até {formatHourLabel(quietEnd)}. Cada checagem consome um pouco da cota do modelo.
            </p>
          </div>
          <Switch
            checked={value.checkins}
            disabled={disabled}
            label={"Cuidado proativo"}
            onChange={(on) => onChange({ checkins: on })}
          />
        </div>
        {value.checkins && (
          <div className="mt-3 flex flex-col gap-3 border-t pt-3 c-divider">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[14.5px]">Frequência de cuidado</span>
              <div className="flex items-center gap-1.5" role="group" aria-label={"Frequência de cuidado"}>
                {CHECKIN_INTERVAL_OPTIONS.map((hours) => {
                  const active = intervalH === hours;
                  return (
                    <button
                      key={hours}
                      type="button"
                      disabled={disabled}
                      aria-pressed={active}
                      onClick={() => onChange({ checkin_interval_h: hours })}
                      className={`min-h-8 rounded-full px-3 text-[13px] font-medium transition-colors disabled:opacity-50 ${
                        active ? "c-primary" : "c-pressable c-muted"
                      }`}
                      style={active ? undefined : { background: "var(--c-fill)" }}
                    >
                      {hours} horas
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[14.5px]">Período de não perturbe</span>
              <div className="flex items-center gap-2">
                <select
                  aria-label={"Início do não perturbe"}
                  disabled={disabled}
                  value={quietStart}
                  onChange={(e) => onChange({ quiet_start: Number(e.target.value) })}
                  className="c-bubble-agent c-focus-ring min-h-9 rounded-xl px-2.5 text-[14px]"
                >
                  {HOURS.map((h) => (
                    <option key={h} value={h}>
                      {formatHourLabel(h)}
                    </option>
                  ))}
                </select>
                <span className="c-muted text-[13px]">até</span>
                <select
                  aria-label={"Fim do não perturbe"}
                  disabled={disabled}
                  value={quietEnd}
                  onChange={(e) => onChange({ quiet_end: Number(e.target.value) })}
                  className="c-bubble-agent c-focus-ring min-h-9 rounded-xl px-2.5 text-[14px]"
                >
                  {HOURS.map((h) => (
                    <option key={h} value={h}>
                      {formatHourLabel(h)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * Saves routines; any time-of-day or quiet-hours setting is stored with this phone's timezone
 * first, so local hours match the user's clock even when the server runs in another region.
 */
export function useSaveRoutines() {
  const { client } = useClient();
  return async (changes: Partial<Routines>): Promise<Routines> => {
    const timezone = deviceTimezone();
    const needsTimezone = Boolean(
      changes.brief_time ||
        changes.checkins ||
        changes.quiet_start !== undefined ||
        changes.quiet_end !== undefined ||
        changes.checkin_interval_h !== undefined,
    );
    if (needsTimezone && timezone) await updateCompanionState(client, { timezone });
    return updateRoutines(client, changes);
  };
}

/** Daily brief and check-ins, saved as soon as they change. */
export function ProactivePanel() {
  const { token } = useClient();
  const save = useSaveRoutines();
  const [routines, setRoutines] = useState<Routines | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  const reload = useCallback(() => {
    setError(null);
    setReloadTick((n) => n + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchRoutines(token)
      .then((value) => {
        if (!cancelled) {
          setRoutines(value);
          setError(null);
        }
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      });
    return () => {
      cancelled = true;
    };
  }, [token, reloadTick]);

  const change = async (changes: Partial<Routines>) => {
    if (!routines) return;
    setRoutines({ ...routines, ...changes });
    setBusy(true);
    setError(null);
    try {
      setRoutines(await save(changes));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setRoutines(await fetchRoutines(token).catch(() => routines));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <p className="c-muted mb-3 px-1 text-[13px] leading-snug">
        Ele ficará atento por conta própria e entrará em contato no momento adequado. As mensagens serão enviadas diretamente no «Chat principal»; com notificações ativadas, também serão enviadas ao celular.
      </p>
      {routines ? (
        <RoutineFields value={routines} onChange={change} disabled={busy} />
      ) : (
        !error && (
          <div role="status" aria-busy="true" aria-label={"Lendo lembretes proativos"} className="flex flex-col gap-3">
            <SkeletonCard lines={2} status={false} />
            <SkeletonCard lines={2} status={false} />
          </div>
        )
      )}
      {error && (
        <div className="c-card mt-3 flex items-center gap-2.5 rounded-2xl px-4 py-3" role="alert">
          <AlertCircle className="c-danger h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="c-danger min-w-0 flex-1 text-sm">{error}</span>
          <button
            type="button"
            onClick={reload}
            className="c-pressable shrink-0 rounded-full px-3 py-1 text-[12.5px] font-semibold"
            style={{ background: "var(--c-fill)" }}
          >
            Tentar novamente
          </button>
        </div>
      )}
    </div>
  );
}
