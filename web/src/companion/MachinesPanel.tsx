import { useEffect, useState } from "react";
import { Check, Laptop, LogIn, Monitor, Server, Save } from "lucide-react";

import { useClient } from "@/providers/ClientProvider";

type Names = Record<string, string>;
const IDS = ["mac", "desktop", "lovon"] as const;
const LABELS: Record<string, string> = { mac: "Mac", desktop: "Desktop", lovon: "Lovon" };
const ICONS: Record<string, typeof Monitor> = { mac: Monitor, desktop: Laptop, lovon: Server };
const PLACEHOLDERS: Record<string, string> = { mac: "ex.: Nexus", desktop: "ex.: Atlas", lovon: "ex.: Lumen" };

export function MachinesPanel() {
  const { token } = useClient();
  const [names, setNames] = useState<Names>({ mac: "Mac", desktop: "Desktop", lovon: "Lovon" });
  const [drafts, setDrafts] = useState<Names>({ mac: "Mac", desktop: "Desktop", lovon: "Lovon" });
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [loginBusy, setLoginBusy] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    fetch("/api/webui/machines", { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => r.json())
      .then((d) => {
        if (d?.machines) {
          setNames(d.machines);
          setDrafts(d.machines);
        }
      })
      .catch(() => setNote({ ok: false, text: "Não foi possível carregar os nomes." }));
  }, [token]);

  const save = async (id: string) => {
    if (!token) return;
    const name = (drafts[id] || "").trim();
    if (!name || name === names[id]) return;
    setBusy(id);
    setNote(null);
    try {
      const r = await fetch("/api/webui/machines", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ machine: id, name }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d?.error || "falhou");
      setNames(d.machines);
      setDrafts(d.machines);
      setNote({ ok: true, text: `Agora ${LABELS[id]} se chama ${d.machines[id]}.` });
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(null);
    }
  };

  const startLogin = async (id: string) => {
    if (!token) return;
    setLoginBusy(id);
    setNote(null);
    try {
      const r = await fetch("/api/webui/browser/login", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ machine: id }),
      });
      const d = await r.json();
      if (!r.ok) throw new Error(d?.error || "falhou");
      setNote({ ok: true, text: d.message });
    } catch (e) {
      setNote({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setLoginBusy(null);
    }
  };

  return (
    <div className="flex flex-col gap-4 pb-6">
      <p className="c-muted text-[13px] leading-relaxed">
        Dê um nome próprio a cada máquina. Salva ao sair do campo ou apertar Enter. Depois você pode dizer “Dell, abra o site…” ou usar o nome nas tarefas de equipe.
        <br />
        <span className="text-[12px]">Isso muda o nome da <b>máquina</b>. Para mudar o nome do <b>JHOW</b>, use “Mudar nome” na tela de identidade.</span>
        <br />
        <span className="text-[12px]">O login abre um navegador <b>próprio do JHOW</b>, com perfil separado — não é o seu Chrome. No Mac, deixe a janela aberta; no Windows, feche quando terminar.</span>
      </p>
      <div className="flex flex-col gap-2">
        {IDS.map((id) => {
          const Icon = ICONS[id];
          return (
            <div key={id} className="c-card flex items-center gap-3 rounded-2xl p-3.5">
              <span className="c-fill grid h-9 w-9 shrink-0 place-items-center rounded-xl" aria-hidden="true">
                <Icon className="h-4 w-4" />
              </span>
              <div className="min-w-0 flex-1">
                <span className="c-muted block text-[10px] uppercase tracking-[0.14em]">{LABELS[id]}</span>
                <input
                  value={drafts[id] ?? ""}
                  onChange={(e) => setDrafts((d) => ({ ...d, [id]: e.target.value }))}
                  onBlur={() => void save(id)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      void save(id);
                    }
                  }}
                  placeholder={PLACEHOLDERS[id]}
                  maxLength={40}
                  aria-label={`Nome da máquina ${LABELS[id]}`}
                  className="c-field mt-1 w-full rounded-xl px-3 py-2.5 text-[16px] outline-none focus:ring-2"
                />
                {(
                  <button
                    type="button"
                    onClick={() => void startLogin(id)}
                    disabled={loginBusy === id}
                    className="mt-2 inline-flex min-h-11 items-center gap-1.5 py-2 text-[12px] font-semibold underline decoration-2 underline-offset-2 disabled:opacity-40"
                  >
                    <LogIn className="h-3.5 w-3.5" />
                    {loginBusy === id ? "Abrindo…" : "Abrir navegador para login"}
                  </button>
                )}
              </div>
              {drafts[id] === names[id] ? (
                <span className="inline-flex items-center gap-1.5 px-2 text-[12px] font-medium" style={{ color: "var(--c-online)" }}>
                  <Check className="h-3.5 w-3.5" /> Salvo
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => void save(id)}
                  disabled={busy === id || !(drafts[id] || "").trim()}
                  className="inline-flex min-h-11 items-center gap-1.5 rounded-full px-4 py-2 text-[13px] font-semibold disabled:opacity-40"
                  style={{ background: "var(--c-primary)", color: "var(--c-primary-fg)" }}
                >
                  <Save className="h-3.5 w-3.5" />
                  {busy === id ? "Salvando…" : "Salvar"}
                </button>
              )}
            </div>
          );
        })}
      </div>
      {note && (
        <p className="text-[13px]" style={{ color: note.ok ? "var(--c-online)" : "var(--c-danger)" }} role="status">
          {note.text}
        </p>
      )}
    </div>
  );
}
