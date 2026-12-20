import { useEffect, useState } from "react";
import { Check, Loader2, Sparkles } from "lucide-react";

import { JhowMascot } from "./Mascot";
import { POINDS, poindById } from "./poinds";
import { JhowSheet } from "./jhow/Sheet";

/**
 * Poinds: the JHOW mascot collection. The user picks which official pose
 * represents Jhow on this account; it is used in the chat header, status and
 * working indicator. The principal mascot also plays as the welcome video.
 */
export function PoindsSheet({
  open,
  onClose,
  selected,
  onSelect,
}: {
  open: boolean;
  onClose: () => void;
  selected: string;
  onSelect: (id: string) => Promise<void> | void;
}) {
  const current = poindById(selected);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) setError(null);
  }, [open]);

  const choose = async (id: string) => {
    if (busy) return;
    setError(null);
    setBusy(id);
    try {
      await onSelect(id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <JhowSheet
      open={open}
      onClose={onClose}
      title="Poinds"
      footer={
        <button
          type="button"
          onClick={onClose}
          className="h-12 w-full rounded-full bg-om-accent text-[16px] font-semibold text-om-accent-fg"
        >
          Concluído
        </button>
      }
    >
      <div className="max-h-[68vh] overflow-y-auto pb-4">
        <p className="c-muted px-1 pb-3 text-[13px] leading-relaxed">
          Conheça o novo mascote oficial do JHOW. Escolha a pose que representa o Jhow nesta conta;
          ela aparece no cabeçalho e no chat.
        </p>

        <div
          className="relative mb-4 overflow-hidden rounded-[28px] border border-om-border p-5"
          style={{
            background: `radial-gradient(circle at 18% 20%, color-mix(in oklab, ${current.accent} 38%, transparent), transparent 58%), linear-gradient(140deg, color-mix(in oklab, ${current.accent} 16%, var(--c-surface)), var(--c-surface) 74%)`,
          }}
        >
          <div className="pointer-events-none absolute -right-10 -top-12 h-44 w-44 rounded-full opacity-35 blur-3xl" style={{ background: current.accent }} />
          <div className="relative flex items-center gap-4">
            <div
              className="grid h-40 w-40 shrink-0 place-items-center overflow-hidden rounded-[32px] border border-white/50 bg-white/50 backdrop-blur-xl"
              style={{ boxShadow: `0 18px 45px color-mix(in oklab, ${current.accent} 34%, transparent)` }}
            >
              <JhowMascot
                poind={current}
                animated
                size={158}
                label={current.name}
                className="drop-shadow-[0_14px_20px_rgba(24,39,75,0.18)]"
              />
            </div>
            <div className="min-w-0 flex-1">
              <span className="c-muted inline-flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.16em]">
                <Sparkles className="h-3 w-3" style={{ color: current.accent }} aria-hidden="true" />
                Novo mascote oficial
              </span>
              <p className="mt-1 truncate text-[23px] font-semibold tracking-[-0.02em]">{current.name}</p>
              <p className="c-muted mt-1 text-[12.5px] leading-relaxed">{current.description}</p>
              <span className="mt-3 inline-flex items-center rounded-full border border-white/45 bg-white/45 px-2.5 py-1 text-[11px] font-medium backdrop-blur-xl">
                {current.principal ? "Mascote principal · com vídeo" : "Pose oficial"}
              </span>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2.5">
          {POINDS.map((poind) => {
            const active = poind.id === current.id;
            return (
              <button
                key={poind.id}
                type="button"
                aria-pressed={active}
                disabled={!!busy}
                onClick={() => void choose(poind.id)}
                className="c-pressable relative flex flex-col gap-2 rounded-[22px] border p-3 text-left transition-transform active:scale-[0.98] disabled:opacity-70"
                style={{
                  borderColor: active ? poind.accent : "var(--c-border)",
                  background: active
                    ? `color-mix(in oklab, ${poind.accent} 14%, var(--c-surface))`
                    : "var(--c-surface)",
                  boxShadow: active ? `0 12px 28px color-mix(in oklab, ${poind.accent} 24%, transparent)` : undefined,
                }}
              >
                <span
                  className="grid h-28 w-full place-items-center overflow-hidden rounded-[18px] border border-white/35"
                  style={{
                    background: `radial-gradient(circle at 30% 16%, color-mix(in oklab, ${poind.accent} 38%, white), color-mix(in oklab, ${poind.accent} 12%, var(--c-surface)) 74%)`,
                  }}
                >
                  <JhowMascot
                    poind={poind}
                    size={104}
                    label={poind.name}
                    className="drop-shadow-[0_10px_14px_rgba(24,39,75,0.16)]"
                  />
                </span>
                <span className="min-w-0">
                  <span className="flex items-center gap-1.5 text-[13px] font-semibold">
                    <span className="truncate">{poind.name}</span>
                    {active && <Check className="h-3.5 w-3.5 shrink-0" style={{ color: poind.accent }} aria-hidden="true" />}
                  </span>
                  <span className="c-muted mt-0.5 block truncate text-[11px]">{poind.description}</span>
                </span>
                {busy === poind.id && (
                  <span className="absolute right-2 top-2 grid h-6 w-6 place-items-center rounded-full bg-white/80">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <p className="c-muted mt-4 rounded-2xl border border-om-border bg-om-surface-2 px-3.5 py-3 text-[12px] leading-relaxed">
          A pose escolhida vale para todas as conversas desta conta. O mascote principal também
          aparece em movimento na página de chat.
        </p>
        {error && (
          <p className="c-danger mt-2 text-[12.5px]" role="alert">
            {error}
          </p>
        )}
      </div>
    </JhowSheet>
  );
}
