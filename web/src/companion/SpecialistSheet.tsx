import { Check } from "lucide-react";

import { JhowSheet } from "./jhow/Sheet";
import { SPECIALISTS } from "./specialists";

/** Pick the personality the JHOW uses in every chat of this account. */
export function SpecialistSheet({
  open,
  onClose,
  current,
  onSelect,
  onOpenStatus,
  onOpenPoinds,
}: {
  open: boolean;
  onClose: () => void;
  current: string;
  onSelect: (id: string) => void;
  onOpenStatus: () => void;
  onOpenPoinds: () => void;
}) {
  return (
    <JhowSheet open={open} onClose={onClose} title="Personalidade do JHOW">
      <div className="px-5 pb-2">
        <p className="c-muted text-[13px] leading-relaxed">
          Escolha como o JHOW pensa e entrega. Vale para todas as conversas desta conta; o ícone no
          topo muda para mostrar o especialista ativo.
        </p>
      </div>
      <div className="flex flex-col gap-2 px-4 pb-4">
        {SPECIALISTS.map((specialist) => {
          const selected = specialist.id === current;
          return (
            <button
              key={specialist.id}
              type="button"
              onClick={() => onSelect(specialist.id)}
              aria-pressed={selected}
              className="c-pressable flex w-full items-start gap-3 rounded-2xl border px-3.5 py-3 text-left"
              style={{
                borderColor: selected ? specialist.color : "var(--c-border)",
                background: selected ? `color-mix(in oklab, ${specialist.color} 12%, var(--c-surface))` : "var(--c-surface)",
              }}
            >
              <span
                className="grid h-14 w-14 shrink-0 place-items-center overflow-hidden rounded-2xl shadow-sm"
                style={{ background: `color-mix(in oklab, ${specialist.color} 16%, var(--c-surface))` }}
              >
                <img src={specialist.image} alt="" className="h-full w-full object-contain" loading="lazy" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-center justify-between gap-2">
                  <span className="text-[15px] font-semibold">{specialist.name}</span>
                  {selected && <Check className="h-4 w-4 shrink-0" style={{ color: specialist.color }} aria-hidden="true" />}
                </span>
                <span className="c-muted mt-0.5 block text-[12px] font-medium">{specialist.short}</span>
                <span className="c-muted mt-1 block text-[12px] leading-relaxed">{specialist.description}</span>
              </span>
            </button>
          );
        })}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-om-border px-5 py-3">
        <button type="button" onClick={onOpenStatus} className="c-muted text-[13px] font-medium">
          Ver status, memória e aprovações
        </button>
        <button type="button" onClick={onOpenPoinds} className="rounded-full bg-om-surface px-3 py-1.5 text-[13px] font-medium">
          Poinds
        </button>
      </div>
    </JhowSheet>
  );
}
