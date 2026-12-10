import { GraduationCap } from "lucide-react";

import { SoulMemoryPane } from "./jhow/Identity";

export function TeachPanel({ onOpenSkills }: { onOpenSkills: () => void }) {
  return (
    <div className="flex flex-col gap-4 pb-6">
      <p className="c-muted text-[13px] leading-relaxed">
        Aqui você ensina direto no app: <b>personalidade</b> (SOUL.md), <b>conhecimento</b> (MEMORY.md) e <b>habilidades</b> (passo a passo).
      </p>
      <SoulMemoryPane />
      <button
        type="button"
        onClick={onOpenSkills}
        className="c-card c-pressable flex items-center gap-3 rounded-2xl p-4 text-left"
      >
        <span className="grid h-9 w-9 place-items-center rounded-xl" style={{ background: "var(--c-primary)", color: "var(--c-primary-fg)" }}>
          <GraduationCap className="h-4 w-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-[15px] font-semibold">Habilidades</span>
          <span className="c-muted block text-[12.5px]">Criar, editar ou ensinar uma nova habilidade.</span>
        </span>
      </button>
    </div>
  );
}
