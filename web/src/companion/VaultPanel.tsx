/*
 * 设置 → 安全凭证: site logins and API keys for the companion. Passwords are stored encrypted on the
 * server and only ever filled into the matching site's login page; keys go into the server's
 * environment for the services that need them. Nothing typed here appears in a chat. The same
 * forms show up as a card in the chat when the companion needs a login or a key
 * (``CredentialForm``).
 */
import { AlertCircle, Globe, KeyRound, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { useClient } from "@/providers/ClientProvider";

import {
  fetchVault,
  removeCredential,
  saveKey,
  saveLogin,
  type VaultPayload,
} from "./companion-api";
import { JhowSheet } from "./jhow/Sheet";
import { SkeletonRows } from "./Skeleton";

const field = "c-card c-focus-ring min-h-11 w-full rounded-2xl px-3.5 text-[16px] outline-none";

/** A login or an API key, typed in by the user; shared by the settings page and the chat card. */
export function CredentialForm({
  kind,
  service = "",
  origin = "",
  env = "",
  onSaved,
}: {
  kind: "login" | "api_key";
  service?: string;
  origin?: string;
  env?: string;
  onSaved: (payload: VaultPayload) => void;
}) {
  const { client } = useClient();
  const [label, setLabel] = useState(service);
  const [site, setSite] = useState(origin);
  const [identifier, setIdentifier] = useState("");
  const [secret, setSecret] = useState("");
  const [variable, setVariable] = useState(env);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ready = kind === "login" ? site.trim() && identifier.trim() && secret : variable.trim() && secret.trim();

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const next =
        kind === "login"
          ? await saveLogin(client, { label: label.trim(), origin: site.trim(), identifier: identifier.trim(), password: secret })
          : await saveKey(client, { label: label.trim(), env: variable.trim(), value: secret.trim() });
      setSecret("");
      onSaved(next);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form
      className="flex flex-col gap-2.5"
      onSubmit={(event) => {
        event.preventDefault();
        if (ready && !busy) void save();
      }}
    >
      {kind === "login" ? (
        <>
          <input value={site} onChange={(e) => setSite(e.target.value)} placeholder={"Endereço do site, por exemplo github.com"} aria-label={"Endereço do site"} inputMode="url" autoComplete="off" className={field} />
          <input value={identifier} onChange={(e) => setIdentifier(e.target.value)} placeholder={"Conta (e-mail, telefone ou nome de usuário)"} aria-label={"Conta"} autoComplete="username" className={field} />
          <input value={secret} onChange={(e) => setSecret(e.target.value)} type="password" placeholder={"Senha"} aria-label={"Senha"} autoComplete="current-password" className={field} />
        </>
      ) : (
        <>
          <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder={"Nome, por exemplo GitHub"} aria-label={"Nome"} className={field} />
          <input
            value={variable}
            onChange={(e) => setVariable(e.target.value.toUpperCase())}
            placeholder={"Nome da variável, por exemplo GITHUB_TOKEN"}
            aria-label={"Nome da variável"}
            autoCapitalize="characters"
            autoComplete="off"
            className={`${field} font-mono`}
          />
          <input value={secret} onChange={(e) => setSecret(e.target.value)} type="password" placeholder={"Chave"} aria-label={"Chave"} autoComplete="off" className={field} />
        </>
      )}
      {error && <p className="c-danger text-[13.5px]">{error}</p>}
      <button type="submit" disabled={!ready || busy} className="c-primary min-h-11 rounded-full text-[15px] font-semibold disabled:opacity-40">
        {busy ? "Salvando…" : "Salvar criptografado"}
      </button>
      <p className="c-muted text-[12px] leading-snug">Fica só no seu servidor, salvo criptografado. Só pode ser usado para te ajudar no site ou serviço correspondente, sem que o conteúdo seja visível.</p>
    </form>
  );
}

export function VaultPanel() {
  const { client, token } = useClient();
  const [data, setData] = useState<VaultPayload | null>(null);
  const [adding, setAdding] = useState<"login" | "api_key" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmRemove, setConfirmRemove] = useState<{ kind: "login" | "key"; id: string } | null>(null);
  const [removingKey, setRemovingKey] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    fetchVault(token)
      .then((next) => {
        setData(next);
        setError(null);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
  }, [token]);

  useEffect(load, [load]);

  const remove = async (kind: "login" | "key", id: string) => {
    const key = `${kind}:${id}`;
    if (removingKey) return;
    setRemovingKey(key);
    setError(null);
    try {
      setData(await removeCredential(client, kind, id));
      setConfirmRemove(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRemovingKey(null);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <p className="c-muted px-3.5 text-[13px] leading-snug">O login do site e a chave de serviço são armazenados criptografados no seu servidor. Quando necessário, um cartão aparecerá no chat para você preencher, sem precisar enviar a senha no chat.</p>
      {error && (
        <div className="c-card flex items-center gap-2.5 rounded-2xl px-4 py-3" role="alert">
          <AlertCircle className="c-danger h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="c-danger min-w-0 flex-1 text-[13px]">{error}</span>
          <button
            type="button"
            onClick={load}
            className="c-pressable shrink-0 rounded-full px-3 py-1 text-[12.5px] font-semibold"
            style={{ background: "var(--c-fill)" }}
          >
            Tentar novamente
          </button>
        </div>
      )}

      <section className="flex flex-col gap-1.5">
        <div className="flex items-center px-3.5">
          <h2 className="c-muted flex-1 text-[13px]">Login do site</h2>
          <button
            type="button"
            onClick={() => setAdding("login")}
            className="c-pressable -mr-2.5 min-h-11 rounded-xl px-2.5 text-[13.5px] font-medium"
            style={{ color: "var(--c-primary)" }}
          >
            Adicionar
          </button>
        </div>
        {!data && !error ? (
          <SkeletonRows rows={2} label={"Lendo login do site"} />
        ) : data && data.logins.length === 0 ? (
          <div className="c-card rounded-2xl px-4 py-4">
            <p className="c-muted text-[13.5px]">Ainda não.</p>
          </div>
        ) : (
          <ul className="c-card divide-y overflow-hidden rounded-2xl" style={{ borderColor: "var(--c-border)" }}>
            {(data?.logins ?? []).map((login) => {
              const confirming = confirmRemove?.kind === "login" && confirmRemove.id === login.id;
              const removing = removingKey === `login:${login.id}`;
              return (
                <li key={login.id} className="flex items-center gap-3 py-2 pl-4 pr-2">
                  <Globe className="c-muted h-4 w-4 shrink-0" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[15px] font-medium">{login.label}</span>
                    <span className="c-muted block truncate text-[12.5px]">
                      {login.identifier} · {login.origin.replace(/^https?:\/\//, "")}
                    </span>
                  </span>
                  {confirming ? (
                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        type="button"
                        disabled={removing}
                        onClick={() => setConfirmRemove(null)}
                        className="c-pressable min-h-8 rounded-full px-2.5 text-[12px]"
                        style={{ background: "var(--c-fill)" }}
                      >
                        Cancelar
                      </button>
                      <button
                        type="button"
                        disabled={removing}
                        onClick={() => void remove("login", login.id)}
                        className="min-h-8 rounded-full px-3 text-[12px] font-semibold text-white disabled:opacity-50"
                        style={{ background: "var(--c-danger-fill)" }}
                      >
                        {removing ? "Excluindo…" : "Confirmar exclusão"}
                      </button>
                    </div>
                  ) : (
                    <>
                      <span className="c-muted shrink-0 text-[13px] tracking-widest">••••••</span>
                      <button
                        type="button"
                        aria-label={`Excluir login ${login.label}`}
                        onClick={() => setConfirmRemove({ kind: "login", id: login.id })}
                        className="c-muted c-pressable grid min-h-11 min-w-11 shrink-0 place-items-center rounded-xl"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-1.5">
        <div className="flex items-center px-3.5">
          <h2 className="c-muted flex-1 text-[13px]">Chave de API</h2>
          <button
            type="button"
            onClick={() => setAdding("api_key")}
            className="c-pressable -mr-2.5 min-h-11 rounded-xl px-2.5 text-[13.5px] font-medium"
            style={{ color: "var(--c-primary)" }}
          >
            Adicionar
          </button>
        </div>
        {!data && !error ? (
          <SkeletonRows rows={2} label={"Lendo chave"} />
        ) : data && data.keys.length === 0 ? (
          <div className="c-card rounded-2xl px-4 py-4">
            <p className="c-muted text-[13.5px] leading-snug">Ainda não. As chaves dos modelos são gerenciadas em «Modelos».</p>
          </div>
        ) : (
          <ul className="c-card divide-y overflow-hidden rounded-2xl" style={{ borderColor: "var(--c-border)" }}>
            {(data?.keys ?? []).map((key) => {
              const confirming = confirmRemove?.kind === "key" && confirmRemove.id === key.env;
              const removing = removingKey === `key:${key.env}`;
              return (
                <li key={key.env} className="flex items-center gap-3 py-2 pl-4 pr-2">
                  <KeyRound className="c-muted h-4 w-4 shrink-0" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[15px] font-medium">{key.label}</span>
                    <span className="c-muted block truncate font-mono text-[12px]">{key.env}</span>
                  </span>
                  {confirming ? (
                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        type="button"
                        disabled={removing}
                        onClick={() => setConfirmRemove(null)}
                        className="c-pressable min-h-8 rounded-full px-2.5 text-[12px]"
                        style={{ background: "var(--c-fill)" }}
                      >
                        Cancelar
                      </button>
                      <button
                        type="button"
                        disabled={removing}
                        onClick={() => void remove("key", key.env)}
                        className="min-h-8 rounded-full px-3 text-[12px] font-semibold text-white disabled:opacity-50"
                        style={{ background: "var(--c-danger-fill)" }}
                      >
                        {removing ? "Excluindo…" : "Confirmar exclusão"}
                      </button>
                    </div>
                  ) : (
                    <>
                      <span className="c-muted shrink-0 text-[12.5px]">{key.set ? "Já configurado" : "Sem valor"}</span>
                      <button
                        type="button"
                        aria-label={`Excluir chave ${key.label}`}
                        onClick={() => setConfirmRemove({ kind: "key", id: key.env })}
                        className="c-muted c-pressable grid min-h-11 min-w-11 shrink-0 place-items-center rounded-xl"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <JhowSheet open={adding !== null} onClose={() => setAdding(null)} title={adding === "login" ? "Adicionar login do site" : "Adicionar chave de API"}>
        {adding && (
          <div className="pb-2">
            <CredentialForm
              kind={adding}
              onSaved={(next) => {
                setData(next);
                setAdding(null);
              }}
            />
          </div>
        )}
      </JhowSheet>
    </div>
  );
}
