import { useEffect, useMemo, useState, type FormEvent } from "react";

import type { McpPresetInfo, McpPresetsPayload } from "@/lib/types";
import { useClient } from "@/providers/ClientProvider";

import { addService, type NewService } from "./companion-api";
import { connectTitle, GOOGLE_OAUTH_PRESETS, isConnected, RECOMMENDED_GROUPS, ServiceLogo } from "./ConnectSheet";
import { normalizeServiceName, normalizeServiceUrl } from "@/lib/service-url";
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
      title={adding ? "Adicionar um servidor MCP" : "Adicionar outro serviço"}
      description={adding ? "Conecte ferramentas por um servidor MCP (URL ou comando). Para uma API de modelo, use Configurações → Modelos → Adicionar modelo." : "Notion, GitHub, n8n e outros serviços, ou adicione um servidor MCP."}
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
            Adicionar um servidor MCP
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
  const [apiKey, setApiKey] = useState("");
  const [env, setEnv] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const missing = !name.trim() || (kind === "url" ? !url.trim() : !command.trim());

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (missing || busy) return;

    if (kind === "command" && /^https?:\/\//i.test(command.trim())) {
      setKind("url");
      setUrl(normalizeServiceUrl(command.trim()));
      setCommand("");
      setError("Isso é uma URL. Mudei para a aba URL — confira o endereço e tente novamente.");
      return;
    }

    const cleanName = normalizeServiceName(name);
    if (!cleanName) {
      setError("O nome deve usar letras minúsculas, números e hífen, começando por uma letra.");
      return;
    }
    const cleanUrl = normalizeServiceUrl(url);
    const commandEnv = [
      kind === "command" && apiKey.trim() && !/^\s*API_KEY\s*=/m.test(env)
        ? `API_KEY=${apiKey.trim()}`
        : "",
      env,
    ].filter(Boolean).join("\n");

    setBusy(true);
    setError(null);
    try {
      const values: NewService =
        kind === "url"
          ? { kind, name: cleanName, url: cleanUrl, token }
          : { kind, name: cleanName, command: command.trim(), env: commandEnv };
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
          { value: "url", label: "URL (MCP)" },
          { value: "command", label: "Comando local" },
        ]}
        onChange={setKind}
      />
      <p className="c-muted text-[12px] leading-relaxed">
        URL e Comando conectam servidores <strong>MCP</strong>. Para uma API de modelo (OpenAI
        compatível), use <strong>Configurações → Modelos → Adicionar modelo</strong>.
      </p>
      <label className="flex flex-col gap-1.5">
        <span className="text-[14px] font-medium">Nome</span>
        <input value={name} onChange={(e) => setName(e.target.value)} onBlur={() => setName(normalizeServiceName(name))} placeholder={"Por exemplo: speek"} autoComplete="off"
          spellCheck={false} className={`${FIELD} min-h-11`} />
        <span className="c-muted px-1 text-[12px]">Vira um identificador: letras minúsculas, números e hífen</span>
      </label>
      {kind === "url" ? (
        <>
          <label className="flex flex-col gap-1.5">
            <span className="text-[14px] font-medium">URL do servidor MCP</span>
            <input value={url} onChange={(e) => setUrl(e.target.value)} onBlur={() => setUrl(normalizeServiceUrl(url))} placeholder="https://servidor.exemplo.com/mcp"
              autoComplete="off" spellCheck={false} className={`${FIELD} min-h-11`} />
            <span className="c-muted px-1 text-[12px]">
              Use o endereço do servidor MCP (normalmente termina em /mcp ou /sse), não a página inicial do site.
            </span>
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="text-[14px] font-medium">
              Chave<span className="c-muted font-normal"> (opcional, enviada como Bearer)</span>
            </span>
            <input value={token} onChange={(e) => setToken(e.target.value)} type="password" autoComplete="off"
              placeholder="Cole a chave de API" className={`${FIELD} min-h-11`} />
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
              Chave da API<span className="c-muted font-normal"> (opcional, vira API_KEY)</span>
            </span>
            <input value={apiKey} onChange={(e) => setApiKey(e.target.value)} type="password" autoComplete="off"
              placeholder="Cole a chave de API" className={`${FIELD} min-h-11`} />
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="text-[14px] font-medium">
              Outras configurações<span className="c-muted font-normal"> (opcional, NOME=valor por linha)</span>
            </span>
            <textarea value={env} onChange={(e) => setEnv(e.target.value)} rows={3} placeholder="API_KEY=..."
              spellCheck={false} className={`${FIELD} py-2.5`} />
            <span className="c-muted px-1 text-[12px]">Se colar só uma chave, ela vira API_KEY automaticamente.</span>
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
