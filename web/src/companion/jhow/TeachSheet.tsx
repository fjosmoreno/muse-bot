/*
 * 教它做, after 做完了: the steps the user did, in words; what the task was; then the skill the
 * companion wrote from them, to read and change before it is saved (nothing is kept unless saved).
 */
import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";

import { useClient } from "@/providers/ClientProvider";

import { draftSkill, saveSkill, type TaughtStep } from "../companion-api";
import { JhowSheet } from "./Sheet";

export function stepText(step: TaughtStep): string {
  switch (step.do) {
    case "open":
      return `Abrir ${step.url ?? ""}`;
    case "click":
      return `Clicar em ${step.target ?? "Página"}`;
    case "type":
      return `Digitar «${step.text ?? ""}» em ${step.target ?? "Campo de entrada"}`;
    case "key":
      return `Pressione ${step.key === "Enter" ? "Enter" : step.key}`;
    case "back":
      return "Voltar à página anterior";
  }
}

const field = "c-card w-full rounded-2xl px-3.5 outline-none";

export function TeachSheet({ steps, name, onClose }: { steps: TaughtStep[] | null; name: string; onClose: () => void }) {
  const { client } = useClient();
  const [goal, setGoal] = useState("");
  const [draft, setDraft] = useState<{ name: string; content: string } | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setGoal("");
    setDraft(null);
    setSaved(null);
    setError(null);
  }, [steps]);

  const run = async (task: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await task();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <JhowSheet open={steps !== null} onClose={onClose} title={saved ? "Aprendi" : draft ? "Ver esta habilidade" : `Anotado ${steps?.length ?? 0} passos`}>
      {steps && (
        <div className="flex flex-col gap-4 pb-2">
          {saved ? (
            <>
              <p className="text-[15px] leading-relaxed">
                {name}Aprendi "{saved}". Da próxima vez, digite / no chat para selecioná-la, ou diga "faça igual a "{saved}""; você pode alterar em "Configurações → Habilidades".
              </p>
              <button type="button" onClick={onClose} className="c-primary min-h-11 rounded-full text-[15px] font-semibold">
                OK
              </button>
            </>
          ) : draft ? (
            <>
              <label className="flex flex-col gap-1.5">
                <span className="text-[14px] font-semibold">Nome da habilidade</span>
                <input
                  value={draft.name}
                  onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                  className={`${field} min-h-11 text-[16px]`}
                  aria-label={"Nome da habilidade"}
                />
                <span className="c-muted text-[12.5px]">Letras minúsculas em inglês e hífens, por exemplo book-train-ticket</span>
              </label>
              <label className="flex flex-col gap-1.5">
                <span className="text-[14px] font-semibold">Etapas</span>
                <textarea
                  value={draft.content}
                  onChange={(e) => setDraft({ ...draft, content: e.target.value })}
                  rows={14}
                  spellCheck={false}
                  aria-label={"Conteúdo da habilidade"}
                  className={`${field} resize-y py-3 font-mono text-[13.5px] leading-relaxed`}
                />
                <span className="c-muted text-[12.5px]">Ela seguirá isto daqui em diante. Se algum passo estiver errado, edite diretamente.</span>
              </label>
              {error && <p className="c-danger text-[14px]">{error}</p>}
              <button
                type="button"
                disabled={busy || !draft.name.trim() || !draft.content.trim()}
                onClick={() =>
                  void run(async () => {
                    await saveSkill(client, draft.name.trim(), draft.content, true);
                    setSaved(draft.name.trim());
                  })
                }
                className="c-primary min-h-11 rounded-full text-[15px] font-semibold disabled:opacity-40"
              >
                {busy ? "Salvando…" : "Salvar habilidade"}
              </button>
            </>
          ) : (
            <>
              <ol className="c-card max-h-[35vh] list-decimal overflow-y-auto rounded-2xl py-2.5 pl-9 pr-3.5 text-[14px] leading-relaxed">
                {steps.map((step, i) => (
                  <li key={i} className="break-all">
                    {stepText(step)}
                  </li>
                ))}
              </ol>
              <label className="flex flex-col gap-1.5">
                <span className="text-[14px] font-semibold">O que isso está fazendo?</span>
                <input
                  value={goal}
                  onChange={(e) => setGoal(e.target.value)}
                  maxLength={200}
                  placeholder={"Por exemplo: consultar no 12306 o trem-bala para Xangai amanhã"}
                  aria-label={"O que isso está fazendo"}
                  className={`${field} min-h-11 text-[16px]`}
                />
                <span className="c-muted text-[12.5px]">Explique claramente para que ela saiba quando usar da próxima vez e quais partes precisam ser substituídas por novos conteúdos.</span>
              </label>
              {error && <p className="c-danger text-[14px]">{error}</p>}
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(async () => setDraft(await draftSkill(client, goal, steps)))}
                className="c-primary flex min-h-11 items-center justify-center gap-2 rounded-full text-[15px] font-semibold disabled:opacity-60"
              >
                {busy && <Loader2 className="h-4 w-4 animate-spin" />}
                {busy ? "Organizando…" : "Organizar como habilidade"}
              </button>
            </>
          )}
        </div>
      )}
    </JhowSheet>
  );
}
