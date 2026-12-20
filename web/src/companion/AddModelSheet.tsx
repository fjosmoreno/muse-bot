import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowUpRight,
  Check,
  ChevronLeft,
  Copy,
  Eye,
  Loader2,
  LogIn,
  Plus,
  RefreshCw,
  Sparkles,
} from "lucide-react";

import { copyTextToClipboard } from "@/lib/clipboard";
import { normalizeServiceUrl } from "@/lib/service-url";
import { useClient } from "@/providers/ClientProvider";

import {
  addModel,
  checkVendorModels,
  fetchModelCatalog,
  fetchVendorModels,
  importLogin,
  loginStatus,
  removeModel,
  startLogin,
  testModelKey,
  type KeyTest,
  type LoginState,
  type ModelKind,
  type ModelsPayload,
  type ModelVendor,
  type VendorModel,
  type VendorModels,
} from "./companion-api";
import { JhowSheet } from "./jhow/Sheet";
import { priceSummary, priceUnitHint } from "./pricing";
import { SkeletonGrid, SkeletonRows } from "./Skeleton";

export const KIND_LABELS: Record<ModelKind, string> = {
  text: "Conversa",
  image: "Imagem",
  video: "Vídeo",
};
const GROUP_LABELS: Record<ModelVendor["group"], string> = {
  sub: "Entrar com conta de membro",
  cn: "Nacional",
  global: "Internacional",
  hub: "Plataforma agregadora",
};

/** A colada key identifies most providers; sk- is OpenAI or DeepSeek. */
function detectKeyProvider(key: string): string | "ambiguous" | "speek" | null {
  const value = key.trim();
  if (!value) return null;
  if (value.startsWith("spk_live_")) return "speek";
  if (value.startsWith("sk-ant-")) return "anthropic";
  if (value.startsWith("sk-or-")) return "openrouter";
  if (value.startsWith("sk-proj-") || value.startsWith("sk-svcacct-")) return "openai";
  if (value.startsWith("AIza")) return "google";
  if (value.startsWith("gsk_")) return "groq";
  if (value.startsWith("xai-")) return "xai";
  if (value.startsWith("sk-")) return "ambiguous";
  return null;
}

const QUICK_PROVIDER_NAMES: Record<string, string> = {
  openai: "OpenAI",
  deepseek: "DeepSeek",
  anthropic: "Claude",
  google: "Gemini",
  groq: "Groq",
  openrouter: "OpenRouter",
  xai: "xAI",
};
const ACCOUNT: Record<string, string> = { chatgpt: "ChatGPT", grok: "Grok" };
const COLLAPSED = 6;
/** The registry describes models in English: in this Chinese list only a Chinese note is shown. */
const CJK = /[一-鿿]/;

/** A company's mark: its icon, or its first letter on its color when the icon cannot load. */
export function VendorLogo({
  vendor,
  size = 28,
}: {
  vendor: Pick<ModelVendor, "name" | "logo_url" | "color"> | null;
  size?: number;
}) {
  const logoUrl = vendor?.logo_url?.trim() || "";
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    setFailed(false);
    setLoaded(false);
  }, [logoUrl]);
  const box = {
    width: size,
    height: size,
    borderRadius: Math.round(size * 0.26),
  };
  const initial = (vendor?.name ?? "").trim().charAt(0).toUpperCase();
  const showImg = Boolean(logoUrl && !failed);
  return (
    <span
      className="relative grid shrink-0 place-items-center overflow-hidden font-semibold"
      style={{
        ...box,
        background: showImg && loaded ? "#fff" : vendor?.color ?? "var(--c-fill)",
        color: vendor?.color ? "#fff" : undefined,
        fontSize: Math.round(size * 0.46),
      }}
      aria-hidden="true"
    >
      {(!showImg || !loaded) && (initial || <Sparkles className="h-1/2 w-1/2" />)}
      {showImg && (
        <img
          key={logoUrl}
          src={logoUrl}
          alt=""
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onLoad={() => setLoaded(true)}
          onError={(event) => {
            event.currentTarget.style.display = "none";
            setFailed(true);
          }}
          className={`h-full w-full bg-white object-contain p-[3px] ${loaded ? "" : "pointer-events-none absolute inset-0 opacity-0"}`}
        />
      )}
    </span>
  );
}

/** "128K", "1M" */
function context(tokens: number | null): string | null {
  if (!tokens) return null;
  return tokens >= 1_000_000
    ? `${Math.round(tokens / 100_000) / 10}M`
    : `${Math.round(tokens / 1024)}K`;
}

/** "刚刚", "5 分钟前", "3 天前" */
function ago(seconds: number): string {
  const minutes = Math.floor((Date.now() / 1000 - seconds) / 60);
  if (minutes < 1) return "Agora mesmo";
  if (minutes < 60) return `${minutes} minutos atrás`;
  if (minutes < 60 * 24) return `${Math.floor(minutes / 60)} horas atrás`;
  return `${Math.floor(minutes / 60 / 24)} dias atrás`;
}

function ModelOption({
  model,
  kind,
  selected,
  subscription,
  onSelect,
}: {
  model: VendorModel;
  kind: ModelKind;
  selected: boolean;
  subscription: boolean;
  onSelect: () => void;
}) {
  const facts = [
    model.vision ? (kind === "text" ? "Ver imagem" : "Editar imagem") : null,
    model.reasoning ? "Pensamento profundo" : null,
    kind === "text" ? context(model.context) : null,
  ].filter(Boolean);
  const summary = subscription ? null : priceSummary(model.price);
  const cost = subscription ? "Cota de membro" : summary?.main ?? null;
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onSelect}
      className="c-pressable flex w-full items-start gap-3 px-3.5 py-3 text-left"
    >
      <span
        className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border-[1.5px]"
        style={
          selected
            ? {
                background: "var(--c-primary)",
                borderColor: "var(--c-primary)",
              }
            : { borderColor: "var(--c-border)" }
        }
        aria-hidden="true"
      >
        {selected && (
          <Check
            className="h-3 w-3"
            style={{ color: "var(--c-primary-text)" }}
            strokeWidth={3}
          />
        )}
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline gap-2">
          <span className="truncate text-[15px] font-medium">{model.name}</span>
          {cost && (
            <span className="c-muted ml-auto shrink-0 text-[12px] tabular-nums">
              {cost}
            </span>
          )}
        </span>
        <span className="c-muted mt-0.5 block truncate text-[12.5px]">
          {[
            model.missing ? "Não encontrei mais no site oficial" : null,
            ...facts,
            (CJK.test(model.note) ? model.note : null) ||
              (model.name !== model.id ? model.id : null),
          ]
            .filter(Boolean)
            .join(" · ")}
        </span>
        {summary && summary.rows.length > 0 && (
          // The price per spec (resolution, length, tier): the headline is only the cheapest.
          <span className="c-muted mt-0.5 block text-[12px] leading-snug tabular-nums">
            {summary.rows.join(" · ")}
          </span>
        )}
      </span>
    </button>
  );
}

/**
 * Sign in with a subscription: the server asks for a short code, the user enters it on the
 * company's sign-in page (on this phone), and the server notices when that is done.
 */
function SubscriptionSignIn({
  vendor,
  onSignedIn,
}: {
  vendor: ModelVendor;
  onSignedIn: () => void;
}) {
  const { client } = useClient();
  const [login, setLogin] = useState<LoginState | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const account = ACCOUNT[vendor.login ?? ""] ?? vendor.name;
  const waiting = login?.status === "waiting";

  useEffect(() => {
    if (!login || !waiting) return;
    const timer = window.setInterval(() => {
      loginStatus(client, login.id)
        .then((next) => {
          setLogin(next);
          if (next.status === "done") onSignedIn();
          if (next.status === "failed")
            setError(next.error ?? "O login não foi concluído, tente novamente");
        })
        .catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [client, login, waiting, onSignedIn]);

  const begin = async () => {
    setBusy(true);
    setError(null);
    try {
      setLogin(await startLogin(client, vendor.login ?? ""));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const importHere = async () => {
    setBusy(true);
    setError(null);
    try {
      await importLogin(client, vendor.login ?? "");
      onSignedIn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  if (vendor.has_key || login?.status === "done") {
    return (
      <p
        className="flex items-center gap-1.5 text-[14px] font-medium"
        style={{ color: "var(--c-online)" }}
      >
        <Check className="h-4 w-4" /> Já conectado {account} Conta
      </p>
    );
  }
  return (
    <section className="c-card flex flex-col gap-3 rounded-2xl p-4">
      {waiting && login ? (
        <>
          <p className="text-[13.5px] leading-relaxed">
            Abrir {account} página de login, entre na sua conta de membro e depois insira este código:
          </p>
          <div className="flex items-center gap-2">
            <span className="flex-1 select-all text-center font-mono text-[26px] font-semibold tracking-[0.18em]">
              {login.user_code}
            </span>
            <button
              type="button"
              onClick={() =>
                void copyTextToClipboard(login.user_code).then((ok) => ok && setCopied(true))
              }
              className="c-pressable grid h-10 w-10 place-items-center rounded-full"
              style={{ background: "var(--c-fill)" }}
              aria-label={"Copiar código"}
            >
              {copied ? (
                <Check className="h-4 w-4" />
              ) : (
                <Copy className="h-4 w-4" />
              )}
            </button>
          </div>
          <a
            href={login.url}
            target="_blank"
            rel="noreferrer"
            className="c-primary flex min-h-11 items-center justify-center gap-1 rounded-full text-[15px] font-semibold"
          >
            Abrir página de login <ArrowUpRight className="h-4 w-4" />
          </a>
          <p className="c-muted flex items-center justify-center gap-1.5 text-[12.5px]">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />{" "}
            Após o login, continuará automaticamente aqui
          </p>
        </>
      ) : (
        <>
          <p className="c-muted text-[13.5px] leading-relaxed">{vendor.note}</p>
          {vendor.local_login ? (
            <>
              {/* Signed in on this machine already (Codex CLI / app): use that, no second sign-in. */}
              <button
                type="button"
                disabled={busy}
                onClick={() => void importHere()}
                className="c-primary flex min-h-11 items-center justify-center gap-1.5 rounded-full text-[15px] font-semibold disabled:opacity-50"
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />} Usar a conta já conectada neste computador {account}
              </button>
              <button type="button" disabled={busy} onClick={() => void begin()} className="c-muted min-h-9 text-[13px]">
                Entrar com outra conta
              </button>
            </>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={() => void begin()}
              className="c-primary flex min-h-11 items-center justify-center gap-1.5 rounded-full text-[15px] font-semibold disabled:opacity-50"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <LogIn className="h-4 w-4" />} Usar {account} Entrar com conta
            </button>
          )}
        </>
      )}
      {error && (
        <p className="c-danger text-[13px]" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

/**
 * 添加模型 for one kind: pick a company (only those with that kind), paste its key once, pick a
 * model from its catalog (recommended first, prices per million tokens), or type a model id.
 */
export function AddModelSheet({
  open,
  kind,
  onClose,
  onAdded,
}: {
  open: boolean;
  kind: ModelKind;
  onClose: () => void;
  onAdded: (payload: ModelsPayload) => void;
}) {
  const { client, token } = useClient();
  const [vendors, setVendors] = useState<ModelVendor[] | null>(null);
  const [vendor, setVendor] = useState<ModelVendor | null>(null);
  const [models, setModels] = useState<VendorModel[] | null>(null);
  // 检测: when the company's platform was last read, and whether it is being read now.
  const [checkedAt, setCheckedAt] = useState<VendorModels["checked"]>(null);
  const [canCheck, setCanCheck] = useState(false);
  const [checking, setChecking] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [picked, setPicked] = useState<string>("");
  const [ownId, setOwnId] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [quickKey, setQuickKey] = useState("");
  const [quickBusy, setQuickBusy] = useState(false);
  const [quickError, setQuickError] = useState<string | null>(null);
  const [quickVendor, setQuickVendor] = useState<string | "ambiguous" | "speek" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Testar: one minimal call with the key that was just typed, before the model is saved.
  const [testing, setTesting] = useState(false);
  const [test, setTest] = useState<KeyTest | null>(null);
  const vendorReqSeq = useRef(0);

  const loadCatalog = useCallback(() => {
    setError(null);
    fetchModelCatalog(token)
      .then(setVendors)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [token]);

  useEffect(() => {
    vendorReqSeq.current += 1;
    setVendor(null);
    setModels(null);
    setCheckedAt(null);
    setCanCheck(false);
    setChecking(false);
    setShowAll(false);
    setPicked("");
    setOwnId("");
    setApiKey("");
    setBaseUrl("");
    setError(null);
    setTest(null);
    setTesting(false);
    setQuickKey("");
    setQuickError(null);
    setQuickVendor(null);
    setQuickBusy(false);
    if (!open) return;
    loadCatalog();
  }, [open, loadCatalog]);

  const choose = (next: ModelVendor) => {
    vendorReqSeq.current += 1;
    setVendor(next);
    setModels(null);
    setChecking(false);
    setShowAll(false);
    setPicked("");
    setOwnId("");
    setApiKey("");
    setBaseUrl("");
    setError(null);
    setTest(null);
    setTesting(false);
    if (next.id === "custom") {
      setModels([]);
      return;
    }
    loadModels(next);
  };

  const loadModels = (next: ModelVendor) => {
    const seq = ++vendorReqSeq.current;
    if (next.login && !next.has_key) {
      setModels([]);
      return;
    }
    setModels(null);
    setCheckedAt(null);
    fetchVendorModels(client, next.id, kind)
      .then((body) => {
        if (seq !== vendorReqSeq.current) return;
        setModels(body.models);
        setCheckedAt(body.checked ?? null);
        setCanCheck(!!body.can_check);
        setPicked(body.models.find((m) => m.recommended)?.id ?? "");
      })
      .catch((e) => {
        if (seq !== vendorReqSeq.current) return;
        setModels([]);
        setError(e instanceof Error ? e.message : String(e));
      });
  };

  /** 检测: read the company's platform now for its current model IDs and prices. */
  const checkNow = () => {
    if (!vendor || checking) return;
    const seq = ++vendorReqSeq.current;
    setChecking(true);
    setError(null);
    checkVendorModels(client, vendor.id, kind)
      .then((body) => {
        if (seq !== vendorReqSeq.current) return;
        setModels(body.models);
        setCheckedAt(body.checked);
        // Keep the pick when the platform still has it; else its newest.
        setPicked((current) =>
          current === "__own" || body.models.some((m) => m.id === current) ? current : body.models.find((m) => m.recommended)?.id ?? "",
        );
      })
      .catch((e) => {
        if (seq !== vendorReqSeq.current) return;
        setError(`Falha na detecção:${e instanceof Error ? e.message : String(e)}`);
      })
      .finally(() => {
        if (seq === vendorReqSeq.current) setChecking(false);
      });
  };

  const offered = useMemo(
    () => (vendors ?? []).filter((v) => v.kinds.includes(kind)),
    [vendors, kind],
  );
  const custom = vendor?.id === "custom";
  const modelId = picked === "__own" || custom ? ownId.trim() : picked;
  const subscription = !!vendor?.login;
  const ready =
    !!vendor &&
    !!modelId &&
    (vendor.has_key || (!subscription && !!apiKey.trim())) &&
    (!custom || /^https?:\/\/\S+$/i.test(normalizeServiceUrl(baseUrl)));
  // Signed in: the plan's models can be listed now (ChatGPT's come from the account).
  const signedIn = useCallback(() => {
    if (!vendor) return;
    const next = { ...vendor, has_key: true };
    setVendor(next);
    setVendors((list) => list?.map((v) => (v.id === next.id ? next : v)) ?? list);
    loadModels(next);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vendor, kind]);

  const submit = async () => {
    if (!vendor || !ready || busy) return;
    setBusy(true);
    setError(null);
    try {
      const payload = await addModel(client, {
        kind,
        vendor: vendor.id,
        model: modelId,
        api_key: apiKey.trim(),
        ...(custom ? { base_url: normalizeServiceUrl(baseUrl) } : {}),
      });
      const health = payload.added
        ? payload.health?.[payload.added]
        : undefined;
      if (health && !health.ok) {
        setError(`Adicionado, mas não está funcionando agora:${health.error ?? "Ocorreu um erro"}`);
        onAdded(payload);
      } else {
        onAdded(payload);
        onClose();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const canTest = !!vendor && !!modelId && !!apiKey.trim() && (!custom || /^https?:\/\/\S+$/i.test(normalizeServiceUrl(baseUrl)));
  const testKey = () => {
    if (!vendor || !canTest || testing) return;
    setTesting(true);
    setTest(null);
    testModelKey(client, {
      vendor: vendor.id,
      ...(custom ? { base_url: normalizeServiceUrl(baseUrl) } : {}),
      model: modelId,
      api_key: apiKey.trim(),
    })
      .then(setTest)
      .catch((e) =>
        setTest({
          ok: false,
          blocked: false,
          code: "error",
          message: e instanceof Error ? e.message : String(e),
          status: null,
          detail: "",
          latency_ms: null,
        }),
      )
      .finally(() => setTesting(false));
  };

  // A test talks about one key and one model: change either and it no longer applies.
  useEffect(() => {
    setTest(null);
  }, [apiKey, modelId, baseUrl, vendor?.id]);

  const quickConnect = async (providerId: string, pastedKey?: string) => {
    const key = (pastedKey ?? quickKey).trim();
    if (!key || quickBusy) return;
    setQuickBusy(true);
    setQuickError(null);
    try {
      const body = await fetchVendorModels(client, providerId, kind);
      const modelId = body.models.find((m) => m.recommended)?.id ?? body.models[0]?.id;
      if (!modelId) throw new Error("Não encontrei um modelo disponível para essa chave.");
      const payload = await addModel(client, { kind, vendor: providerId, model: modelId, api_key: key });
      const health = payload.added ? payload.health?.[payload.added] : undefined;
      if (health && !health.ok) {
        // A bad key should not leave a broken model saved: let the user paste the right key.
        await removeModel(client, payload.added!).catch(() => undefined);
        setQuickError(`A chave não funcionou: ${health.error ?? "verifique a chave e tente novamente"}`);
        return;
      }
      onAdded(payload);
      onClose();
    } catch (e) {
      setQuickError(e instanceof Error ? e.message : String(e));
    } finally {
      setQuickBusy(false);
    }
  };

  const onQuickKey = (raw: string) => {
    setQuickKey(raw);
    setQuickError(null);
    setQuickVendor(detectKeyProvider(raw));
  };

  const onQuickPaste = (event: React.ClipboardEvent<HTMLInputElement>) => {
    const text = event.clipboardData.getData("text").trim();
    if (!text) return;
    event.preventDefault();
    onQuickKey(text);
    const detected = detectKeyProvider(text);
    if (detected && detected !== "ambiguous" && detected !== "speek") {
      void quickConnect(detected, text);
    }
  };

  const listed = models ?? [];
  const recommended = listed.filter((m) => m.recommended);
  const rest = listed.filter((m) => !m.recommended);
  const visibleRest = showAll
    ? rest
    : rest.slice(0, Math.max(0, COLLAPSED - recommended.length));

  return (
    <JhowSheet
      open={open}
      onClose={onClose}
      title={
        vendor ? (
          <span className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setVendor(null)}
              aria-label={"Trocar de provedor"}
              className="c-pressable -ml-2 grid h-9 w-9 place-items-center rounded-full"
            >
              <ChevronLeft className="h-5 w-5" />
            </button>
            <VendorLogo vendor={vendor} size={24} />
            <span className="truncate">{vendor.name}</span>
          </span>
        ) : (
          `Adicionar modelo de ${(KIND_LABELS[kind] ?? "").toLowerCase()}`
        )
      }
      footer={
        // A subscription shows its add button once signed in.
        vendor && !(subscription && !vendor.has_key) ? (
          <div className="flex flex-col gap-2 pb-1">
            {error && (
              <p className="c-danger text-[13px]" role="alert">
                {error}
              </p>
            )}
            <button
              type="button"
              disabled={!ready || busy || !!test?.blocked}
              onClick={() => void submit()}
              className="c-primary min-h-12 w-full rounded-full text-[16px] font-semibold disabled:opacity-40"
            >
              {busy ? (kind === "text" ? "Adicionando e verificando…" : "Adicionando…") : "Adicionar"}
            </button>
          </div>
        ) : undefined
      }
    >
      {!vendor ? (
        <div className="pb-2">
          <div className="mb-4 rounded-2xl border border-om-border bg-om-surface-2 p-3">
            <label className="flex flex-col gap-1.5">
              <span className="text-[13.5px] font-semibold">Colar chave de API</span>
              <input
                type="password"
                value={quickKey}
                onChange={(e) => onQuickKey(e.target.value)}
                onPaste={onQuickPaste}
                autoComplete="off"
                spellCheck={false}
                placeholder="sk-...  AIza...  gsk_...  spk_live_..."
                className={`${FIELD} min-h-11`}
              />
            </label>
            <p className="c-muted mt-2 text-[12px] leading-relaxed">
              Cole a chave: detecto o provedor e escolho um modelo sozinho — sem preencher endereço.
            </p>
            {quickVendor && quickVendor !== "ambiguous" && quickVendor !== "speek" && (
              <button
                type="button"
                disabled={quickBusy}
                onClick={() => void quickConnect(quickVendor)}
                className="c-primary mt-2 min-h-10 w-full rounded-full text-[13.5px] font-semibold disabled:opacity-50"
              >
                {quickBusy ? "Conectando…" : `Conectar ${QUICK_PROVIDER_NAMES[quickVendor] ?? quickVendor}`}
              </button>
            )}
            {quickVendor === "ambiguous" && (
              <div className="mt-2 flex gap-2">
                {(["openai", "deepseek"] as const).map((providerId) => (
                  <button
                    key={providerId}
                    type="button"
                    disabled={quickBusy}
                    onClick={() => void quickConnect(providerId)}
                    className="c-primary min-h-10 flex-1 rounded-full text-[13px] font-semibold disabled:opacity-50"
                  >
                    {QUICK_PROVIDER_NAMES[providerId]}
                  </button>
                ))}
              </div>
            )}
            {quickVendor === "speek" && (
              <p className="c-muted mt-2 text-[12.5px] leading-relaxed">
                Essa é uma chave do Speek. Feche esta tela e use <strong>Conectar → Seus apps → Speek</strong>.
              </p>
            )}
            {quickVendor === null && quickKey.trim() && (
              <p className="c-muted mt-2 text-[12.5px] leading-relaxed">
                Não reconheci o provedor dessa chave. Escolha o provedor abaixo.
              </p>
            )}
            {quickError && (
              <p className="mt-2 text-[12.5px] text-om-danger" role="alert">
                {quickError}
              </p>
            )}
          </div>
          <p className="c-muted mb-3 text-[13.5px] leading-relaxed">
            {kind === "text"
              ? "Entre com uma conta de membro, ou escolha um provedor, insira a API key e selecione um modelo."
              : kind === "image"
                ? "O parceiro usa isso para desenhar imagens e criar avatares."
                : "O parceiro usa isso para fazer vídeos."}
          </p>
          {vendors === null ? (
            <SkeletonGrid count={6} variant="vendor" label={"Lendo provedor"} />
          ) : (
            <div className="flex flex-col gap-4">
              {(Object.keys(GROUP_LABELS) as ModelVendor["group"][]).map(
                (group) => {
                  const members = offered.filter((v) => v.group === group);
                  if (!members.length) return null;
                  return (
                    <section key={group} className="flex flex-col gap-2">
                      <h3 className="c-muted px-1 text-[12px] font-medium">
                        {GROUP_LABELS[group]}
                      </h3>
                      <div className="grid grid-cols-3 gap-2">
                        {members.map((v) => (
                          <button
                            key={v.id}
                            type="button"
                            onClick={() => choose(v)}
                            className="c-card c-pressable flex flex-col items-center gap-2 rounded-2xl px-1 pb-2.5 pt-3.5"
                          >
                            {v.id === "custom" ? (
                              <span
                                className="grid h-10 w-10 place-items-center rounded-[11px]"
                                style={{ background: "var(--c-fill)" }}
                              >
                                <Plus className="h-5 w-5" />
                              </span>
                            ) : (
                              <VendorLogo vendor={v} size={40} />
                            )}
                            <span className="w-full truncate text-center text-[12.5px] leading-tight">
                              {v.name}
                            </span>
                            {v.has_key && (
                              <span className="c-muted -mt-1.5 text-[10.5px]">
                                {v.login ? "Já conectado" : "Key preenchida"}
                              </span>
                            )}
                          </button>
                        ))}
                      </div>
                    </section>
                  );
                },
              )}
            </div>
          )}
          {error && (
            <div className="mt-3 flex items-center gap-2 text-[13px]" role="alert">
              <p className="c-danger min-w-0 flex-1">{error}</p>
              {vendors === null && (
                <button
                  type="button"
                  onClick={loadCatalog}
                  className="c-pressable shrink-0 rounded-full px-3 py-1 text-[12.5px] font-semibold"
                  style={{ background: "var(--c-fill)" }}
                >
                  Tentar novamente
                </button>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="flex flex-col gap-5 pb-3">
          {vendor.note && !subscription && (
            <p className="c-muted text-[13px] leading-relaxed">{vendor.note}</p>
          )}

          {vendor.help && (
            <a
              href={vendor.help.url}
              target="_blank"
              rel="noreferrer"
              className="-mt-2 flex items-center gap-0.5 text-[13px]"
              style={{ color: "var(--c-primary)" }}
            >
              {vendor.help.label} <ArrowUpRight className="h-3.5 w-3.5 shrink-0" />
            </a>
          )}

          {custom && (
            <label className="flex flex-col gap-1.5">
              <span className="text-[13px] font-medium">Endereço do serviço</span>
              <input
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                onBlur={() => setBaseUrl((value) => normalizeServiceUrl(value))}
                placeholder="https://api.example.com/v1"
                inputMode="url"
                autoComplete="off"
                spellCheck={false}
                className={FIELD}
              />
            </label>
          )}

          {subscription ? (
            <SubscriptionSignIn vendor={vendor} onSignedIn={signedIn} />
          ) : (
            <div className="flex flex-col gap-1.5">
              <label className="flex flex-col gap-1.5">
                <span className="flex items-center text-[13px] font-medium">
                  API key
                  {vendor.console && (
                    <a
                      href={vendor.console}
                      target="_blank"
                      rel="noreferrer"
                      className="ml-auto flex items-center gap-0.5 font-normal"
                      style={{ color: "var(--c-primary)" }}
                    >
                      Obter <ArrowUpRight className="h-3.5 w-3.5" />
                    </a>
                  )}
                </span>
                <input
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={
                    vendor.has_key ? "Salvo, deixe em branco para manter" : "Colar API key"
                  }
                  type="password"
                  autoComplete="off"
                  spellCheck={false}
                  className={FIELD}
                />
              </label>
              <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                <button
                  type="button"
                  onClick={testKey}
                  disabled={!canTest || testing || busy}
                  className="c-pressable flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-[12.5px] font-semibold disabled:opacity-45"
                  style={{ background: "var(--c-fill)" }}
                >
                  {testing ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <RefreshCw className="h-3.5 w-3.5" />
                  )}
                  {testing ? "Testando…" : "Testar chave"}
                </button>
                {test && (
                  <p
                    className={test.ok ? "c-muted min-w-0 flex-1 text-[12.5px]" : "c-danger min-w-0 flex-1 text-[12.5px]"}
                    role="status"
                    data-testid="key-test"
                  >
                    {test.message}
                  </p>
                )}
              </div>
            </div>
          )}

          {subscription && !vendor.has_key ? null : custom ? (
            <label className="flex flex-col gap-1.5">
              <span className="text-[13px] font-medium">ID do modelo</span>
              <input
                value={ownId}
                onChange={(e) => setOwnId(e.target.value)}
                placeholder={"ex.: qwen-plus"}
                autoComplete="off"
                spellCheck={false}
                className={FIELD}
              />
            </label>
          ) : (
            <section
              className="flex flex-col gap-1.5"
              role="radiogroup"
              aria-label={"Selecionar modelo"}
            >
              <div className="flex items-center">
                <span className="text-[13px] font-medium">Selecionar modelo</span>
                {canCheck && !subscription && (
                  <button
                    type="button"
                    onClick={checkNow}
                    disabled={checking || models === null}
                    className="ml-auto flex items-center gap-1 text-[13px] disabled:opacity-60"
                    style={{ color: "var(--c-primary)" }}
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${checking ? "animate-spin" : ""}`} />
                    {checking ? "Verificando" : "Verificar ID e preço"}
                  </button>
                )}
              </div>
              {!subscription && (checking || checkedAt || canCheck || priceUnitHint(listed.map((m) => m.price))) && (
                <p className="c-muted -mt-0.5 text-[11.5px] leading-snug">
                  {checking
                    ? `Lendo modelos e preços de ${vendor.name} no site oficial, cerca de meio minuto…`
                    : [
                        checkedAt ? `Verificado conforme o site oficial · ${ago(checkedAt.at)}` : canCheck ? "Ainda não conferido com o site oficial, modelos e preços podem não estar atualizados" : null,
                        priceUnitHint(listed.map((m) => m.price)),
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                </p>
              )}
              {models === null ? (
                <SkeletonRows rows={4} withIcon={false} label={"Lendo modelos"} />
              ) : (
                <div className="c-card divide-y divide-[color:var(--c-border)] overflow-hidden rounded-2xl">
                  {recommended.length > 0 && (
                    <p className="c-muted flex items-center gap-1 px-3.5 pb-1 pt-2.5 text-[11.5px] font-medium">
                      <Sparkles className="h-3 w-3" /> Recomendados: os mais recentes
                    </p>
                  )}
                  {[...recommended, ...visibleRest].map((model) => (
                    <ModelOption
                      key={model.id}
                      model={model}
                      kind={kind}
                      subscription={subscription}
                      selected={picked === model.id}
                      onSelect={() => setPicked(model.id)}
                    />
                  ))}
                  {!showAll && rest.length > visibleRest.length && (
                    <button
                      type="button"
                      onClick={() => setShowAll(true)}
                      className="c-pressable w-full px-3.5 py-2.5 text-left text-[13.5px]"
                      style={{ color: "var(--c-primary)" }}
                    >
                      Mostrar todos {listed.length} itens
                    </button>
                  )}
                  <div className="px-3.5 py-2.5">
                    <button
                      type="button"
                      role="radio"
                      aria-checked={picked === "__own"}
                      onClick={() => setPicked("__own")}
                      className="flex w-full items-center gap-3 text-left text-[14px]"
                    >
                      <span
                        className="grid h-5 w-5 shrink-0 place-items-center rounded-full border-[1.5px]"
                        style={
                          picked === "__own"
                            ? {
                                background: "var(--c-primary)",
                                borderColor: "var(--c-primary)",
                              }
                            : { borderColor: "var(--c-border)" }
                        }
                        aria-hidden="true"
                      >
                        {picked === "__own" && (
                          <Check
                            className="h-3 w-3"
                            style={{ color: "var(--c-primary-text)" }}
                            strokeWidth={3}
                          />
                        )}
                      </span>
                      {listed.length
                        ? "Não está na lista? Preencha o ID do modelo"
                        : "Preencha o ID do modelo"}
                    </button>
                    {picked === "__own" && (
                      <input
                        autoFocus
                        value={ownId}
                        onChange={(e) => setOwnId(e.target.value)}
                        placeholder={"ID do modelo"}
                        autoComplete="off"
                        spellCheck={false}
                        className={`${FIELD} mt-2`}
                      />
                    )}
                  </div>
                </div>
              )}
              {kind === "text" && listed.some((m) => m.vision) && (
                <p className="c-muted flex items-center gap-1 px-1 text-[11.5px]">
                  <Eye className="h-3 w-3" /> Modelos com visão podem ver diretamente as fotos que você envia
                </p>
              )}
            </section>
          )}
        </div>
      )}
    </JhowSheet>
  );
}

const FIELD =
  "c-card min-h-11 w-full rounded-2xl px-3.5 text-[15px] outline-none focus-visible:outline-2 focus-visible:outline-[color:var(--c-primary)]";
