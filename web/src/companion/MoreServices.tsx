import { useEffect, useMemo, useState, type FormEvent } from "react";

import type { McpPresetInfo, McpPresetsPayload } from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

import { addService, type NewService } from "./companion-api";
import { connectTitle, GOOGLE_OAUTH_PRESETS, isConnected, RECOMMENDED_GROUPS, ServiceLogo } from "./ConnectSheet";
import { Segmented } from "./Menu";
import { Sheet } from "./Sheet";

const FIELD =
  "c-card w-full rounded-2xl px-3.5 text-[15px] outline-none focus-visible:outline-2 focus-visible:outline-[color:var(--c-primary)]";
const SUGGESTED = new Set(RECOMMENDED_GROUPS.flatMap((group) => group.names));

/**
 * 添加其他服务: every service in the catalog beyond the suggested ones (searchable), and a
 * form for one the user sets up themselves — by its web address or the command that starts it.
 */
export function MoreServicesSheet({
  open,
  presets,
  onClose,
  onConnect,
  onChanged,
}: {
  open: boolean;
  presets: McpPresetInfo[] | null;
  onClose: () => void;
  /** Opens the usual connect form for a catalog service. */
  onConnect: (preset: McpPresetInfo) => void;
  onChanged: (payload: McpPresetsPayload) => void;
}) {
  const [query, setQuery] = useState("");
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    if (!open) {
      setQuery("");
      setAdding(false);
    }
  }, [open]);
  const catalog = useMemo(() => {
    const words = query.trim().toLowerCase();
    const googleConnected = (presets ?? []).some((preset) => preset.name === "google-workspace" && isConnected(preset));
    return (presets ?? []).filter(
      (preset) =>
        preset.source !== "custom" &&
        preset.install_supported &&
        !isConnected(preset) &&
        !SUGGESTED.has(preset.name) &&
        !(googleConnected && GOOGLE_OAUTH_PRESETS.has(preset.name)) &&
        (!words || `${preset.display_name} ${preset.name} ${preset.description}`.toLowerCase().includes(words)),
    );
  }, [presets, query]);

  return (
    <Sheet
      open={open}
      onOpenChange={(next) => !next && onClose()}
      title={adding ? "Adicionar um serviço você mesmo" : "Adicionar outro serviço"}
      description={adding ? "Preencha o URL dele, ou o comando para iniciá-lo no servidor (serviço MCP)." : "Notion, GitHub, n8n e outros serviços, ou adicione um você mesmo."}
    >
      {adding ? (
        <CustomServiceForm
          onBack={() => setAdding(false)}
          onSynced={onChanged}
          onAdded={(payload) => {
            onChanged(payload);
            setAdding(false);
            onClose();
          }}
        />
      ) : (
        <div className="flex flex-col gap-3">
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={"Pesquisar serviços"}
            aria-label={"Pesquisar serviços"}
            className={`${FIELD} min-h-11`}
          />
          <ul className="flex max-h-[50vh] flex-col overflow-y-auto">
            {catalog.map((preset) => (
              <li key={preset.name} className="flex min-h-14 items-center gap-3 py-1.5">
                <ServiceLogo preset={preset} size={28} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[15px]">{preset.display_name || preset.name}</span>
                  <span className="c-muted block truncate text-[12px]">{preset.description}</span>
                </span>
                <button
                  type="button"
                  onClick={() => onConnect(preset)}
                  className="c-primary min-h-11 shrink-0 rounded-full px-4 text-[13.5px] font-semibold"
                  aria-label={connectTitle(preset)}
                >
                  Conectar
                </button>
              </li>
            ))}
            {catalog.length === 0 && <li className="c-muted py-6 text-center text-[14px]">Não encontrado, você pode adicionar um você mesmo.</li>}
          </ul>
          <button
            type="button"
            onClick={() => setAdding(true)}
            className="c-pressable min-h-11 rounded-full text-[15px] font-medium"
            style={{ background: "var(--c-fill)" }}
          >
            Adicionar um você mesmo
          </button>
        </div>
      )}
    </Sheet>
  );
}

function CustomServiceForm({
  onBack,
  onSynced,
  onAdded,
}: {
  onBack: () => void;
  onSynced: (payload: McpPresetsPayload) => void;
  onAdded: (payload: McpPresetsPayload) => void;
}) {
  const { client } = useClient();
  const [kind, setKind] = useState<NewService["kind"]>("url");
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [token, setToken] = useState("");
  const [command, setCommand] = useState("");
  const [env, setEnv] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const missing = !name.trim() || (kind === "url" ? !url.trim() : !command.trim());

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (missing || busy) return;
    setBusy(true);
    setError(null);
    try {
      const values: NewService =
        kind === "url" ? { kind, name, url, token } : { kind, name, command, env };
      const payload = await addService(client, values);
      if (payload.hot_reload?.ok === false) {
        onSynced(payload);
        setError(`Adicionado, mas ${payload.hot_reload.message}`);
      } else {
        onAdded(payload);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <Segmented
        label={"Como conectar"}
        value={kind}
        options={[
          { value: "url", label: "URL" },
          { value: "command", label: "Comando" },
        ]}
        onChange={setKind}
      />
      <label className="flex flex-col gap-1.5">
        <span className="text-[14px] font-medium">Nome</span>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder={"Por exemplo: notes"} autoComplete="off"
          spellCheck={false} className={`${FIELD} min-h-11`} />
        <span className="c-muted px-1 text-[12px]">letras minúsculas, números e hífen</span>
      </label>
      {kind === "url" ? (
        <>
          <label className="flex flex-col gap-1.5">
            <span className="text-[14px] font-medium">URL</span>
            <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com/mcp"
              autoComplete="off" spellCheck={false} className={`${FIELD} min-h-11`} />
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="text-[14px] font-medium">
              Chave<span className="c-muted font-normal">(Opcional)</span>
            </span>
            <input value={token} onChange={(e) => setToken(e.target.value)} type="password" autoComplete="off"
              className={`${FIELD} min-h-11`} />
          </label>
        </>
      ) : (
        <>
          <label className="flex flex-col gap-1.5">
            <span className="text-[14px] font-medium">Comando de inicialização</span>
            <input value={command} onChange={(e) => setCommand(e.target.value)} placeholder="npx -y some-mcp-server"
              autoComplete="off" spellCheck={false} className={`${FIELD} min-h-11`} />
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="text-[14px] font-medium">
              Configurações<span className="c-muted font-normal">(opcional, um nome=valor por linha)</span>
            </span>
            <textarea value={env} onChange={(e) => setEnv(e.target.value)} rows={3} placeholder="API_KEY=..."
              spellCheck={false} className={`${FIELD} py-2.5`} />
          </label>
        </>
      )}
      {error && (
        <p className="c-danger text-[13px]" role="alert">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <button type="button" onClick={onBack} className="c-pressable min-h-11 flex-1 rounded-full text-[15px]"
          style={{ background: "var(--c-fill)" }}>
          Voltar
        </button>
        <button type="submit" disabled={missing || busy}
          className="c-primary min-h-11 flex-1 rounded-full text-[15px] font-semibold disabled:opacity-50">
          {busy ? "Conectando…" : "Adicionar"}
        </button>
      </div>
    </form>
  );
}
