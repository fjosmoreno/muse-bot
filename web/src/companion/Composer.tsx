import { useCallback, useEffect, useMemo, useRef, useState, type ClipboardEvent, type DragEvent, type KeyboardEvent, type ReactNode } from "react";
import { ArrowUp, FileText, Loader2, Mic, Pin, Plus, Quote, Square, X } from "lucide-react";

import type { SendAttachment } from "@/hooks/useNanobotStream";
import { useVoiceRecorder, type VoiceRecorderErrorKey } from "@/hooks/useVoiceRecorder";
import { encodeImage } from "@/lib/imageEncode";

import { useClient } from "@/providers/ClientProvider";

import { androidShell, type PickedFile } from "./android-shell";
import {
  expandSnippetTemplate,
  fetchHelpers,
  fetchSkills,
  fetchSnippets,
  hasClipboardSnippetVar,
  resolveSnippetTemplate,
  SNIPPETS_CHANGED_EVENT,
  type Helper,
  type PromptSnippet,
  type SkillInfo,
} from "./companion-api";
import { GOAL_COMMAND } from "./GoalBanner";

/**
 * What "/" offers at the start of a message: a way of working (long task, tidying the context),
 * or a request it fills in for the user to finish. ``text`` replaces the box.
 */
export const SLASH_PRESETS: { key: string; label: string; detail: string; text: string }[] = [
  { key: "goal", label: "Tarefa longa", detail: "Continue até concluir, sem você precisar acompanhar", text: GOAL_COMMAND },
  { key: "compact", label: "Organizar contexto", detail: "Compacte quando a conversa estiver longa, mais rápido e econômico", text: "/compact" },
  { key: "draw", label: "Desenhar uma imagem", detail: "Gerar com modelo de imagem", text: "Desenhar uma imagem:" },
  { key: "search", label: "Pesquisar na web", detail: "Buscar as informações mais recentes e citar fontes", text: "Pesquisar na web:" },
  { key: "routine", label: "Definir rotina", detail: "Agendar uma tarefa para você", text: "Crie uma tarefa agendada para mim:" },
];


/** AAA effects exposed directly in the "/" menu, one stable ID per option. */
export const MOTION_EFFECTS: { id: string; name: string; category: string }[] = [
  { id: "aaa-webgl-chrome", name: "Esfera cromada WebGL", category: "webgl" },
  { id: "aaa-cinematic-device", name: "Device cinematográfico 3D", category: "hero" },
  { id: "aaa-aurora-shader", name: "Aurora shader", category: "background" },
  { id: "aaa-liquid-metal", name: "Texto metal líquido", category: "text" },
  { id: "aaa-editorial-split", name: "Hero editorial", category: "hero" },
  { id: "aaa-film-grain", name: "Filme e grão", category: "overlay" },
  { id: "aaa-kinetic-marquee", name: "Marquee gigante", category: "text" },
  { id: "aaa-bento-reveal", name: "Bento grid", category: "layout" },
  { id: "aaa-horizontal-story", name: "Story horizontal", category: "scroll" },
  { id: "aaa-image-mask", name: "Imagem com máscara", category: "image" },
  { id: "aaa-cursor-blend", name: "Cursor blend", category: "interaction" },
  { id: "aaa-testimonial-carousel", name: "Carrossel de depoimentos", category: "social" },
  { id: "aaa-scroll-progress", name: "Progresso de leitura", category: "navigation" },
  { id: "aaa-video-hero", name: "Hero com vídeo", category: "hero" },
  { id: "aaa-pricing-toggle", name: "Preço animado", category: "sales" },
  { id: "aaa-hotspots", name: "Produto com hotspots", category: "product" },
  { id: "aaa-diagonal-sections", name: "Seções diagonais", category: "transitions" },
  { id: "aaa-mesh-gradient", name: "Mesh gradient", category: "background" },
  { id: "aaa-portfolio-hover", name: "Portfólio com preview", category: "interaction" },
  { id: "aaa-canvas-wave", name: "Ondas canvas", category: "canvas" },
  { id: "aaa-page-reveal", name: "Transição de página", category: "transitions" },
];

const VOICE_ERRORS: Record<VoiceRecorderErrorKey, string> = {
  failed: "Falha no reconhecimento de voz, tente novamente",
  insecureContext: "É necessário HTTPS para usar voz",
  noDevice: "Nenhum microfone encontrado",
  notConfigured: "O reconhecimento de voz ainda não está ativado, digite para mim primeiro",
  permission: "Sem permissão de microfone",
  tooLong: "Falou por muito tempo, divida em partes",
  tooShort: "Fale mais um pouco antes de soltar",
  unsupported: "Este navegador não suporta entrada de voz",
};

const MAX_TEXTAREA_PX = 132;
const MAX_FILES = 6;
const MAX_FILE_BYTES = 20 * 1024 * 1024;
const CHAR_COUNT_THRESHOLD = 600;

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
const BLUR_SETTLE_MS = 180;

/** Keep focus (and the iOS keyboard) in the field when tapping composer buttons. */
const keepFocus = (event: { preventDefault: () => void }) => event.preventDefault();

function tapHaptic(ms = 8): void {
  try {
    navigator.vibrate?.(ms);
  } catch {
    // Ignore environments where vibration is unsupported or blocked.
  }
}

const MAIN_ONLY_PRESET_KEYS = new Set(["goal", "compact"]);

interface SlashOption {
  id: string;
  kind: "snippet" | "preset" | "skill" | "effect";
  key: string;
  label: string;
  detail: string;
  text: string;
  category?: string;
  pinned?: boolean;
}

export function Composer({
  value,
  onChange,
  onSend,
  onStop,
  streaming,
  connected,
  transcribeAudio,
  onFocusChange,
  focusRequest,
  quote,
  onClearQuote,
  voiceEnabled = true,
  droppedFiles = null,
  sentHistory,
  toolbar,
  aboveBar,
  mentionScope,
  isHelperChat = false,
}: {
  value: string;
  onChange: (next: string) => void;
  /** ``spoken``: the text came from voice input (its answer may be read out). Return ``false`` on failure to keep attachments. */
  onSend: (text: string, images: SendAttachment[], spoken?: boolean) => boolean | void | Promise<boolean | void>;
  onStop: () => void;
  streaming: boolean;
  connected: boolean;
  transcribeAudio: (dataUrl: string, options?: { durationMs?: number }) => Promise<string>;
  onFocusChange?: (focused: boolean) => void;
  /** Changes when the box was filled in for the user to finish (换形象): focus it, the caret at the end. */
  focusRequest?: number;
  /** What this message answers (long-press → 引用), shown above the box until sent or cleared. */
  quote?: string | null;
  onClearQuote?: () => void;
  /** False when backend reports STT capability is unavailable; hides the guaranteed-to-fail mic button. */
  voiceEnabled?: boolean;
  /** External files dropped on the surrounding chat area to attach to the next message. */
  droppedFiles?: { files: File[]; seq: number } | null;
  /** Recent user messages sent in this chat (oldest -> newest) for desktop Up/Down recall. */
  sentHistory?: string[];
  /** Compact inline tool pills embedded inside the lower command bar (e.g. ChatModelBar). */
  toolbar?: ReactNode;
  /** Optional compact bar rendered directly above the composer shell (e.g. group @ mention strip). */
  aboveBar?: ReactNode;
  /** When inside a group chat, restrict @ mentions strictly to this member list without truncating. */
  mentionScope?: Helper[];
  /** Inside helper or group chats, hide main-thread-only control commands while keeping prompt snippets & skills. */
  isHelperChat?: boolean;
}) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const slashListRef = useRef<HTMLUListElement>(null);
  const mentionListRef = useRef<HTMLUListElement>(null);
  useEffect(() => {
    const box = textareaRef.current;
    if (!focusRequest || !box) return;
    box.focus();
    box.setSelectionRange(box.value.length, box.value.length);
  }, [focusRequest]);
  const fileRef = useRef<HTMLInputElement>(null);
  const blurTimerRef = useRef<number | null>(null);
  const [images, setImages] = useState<SendAttachment[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const dragDepthRef = useRef(0);
  const lastDropSeqRef = useRef(0);
  const [slashIndex, setSlashIndex] = useState(0);
  const [mentionIndex, setMentionIndex] = useState(0);
  const [dismissedValue, setDismissedValue] = useState<string | null>(null);
  const activeValueDismissed = dismissedValue === value;
  const [historyIndex, setHistoryIndex] = useState<number | null>(null);
  const stashedDraftRef = useRef("");
  const snippetExpandSeqRef = useRef(0);
  const valueRef = useRef(value);
  valueRef.current = value;
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;
  const [caretPos, setCaretPos] = useState<number | null>(null);

  const effectiveCaret = caretPos !== null && caretPos <= value.length ? caretPos : value.length;
  const beforeCaret = value.slice(0, effectiveCaret);
  const afterCaret = value.slice(effectiveCaret);

  /* @名字: name a helper to hand this to. Typing "@" lists them; picking one fills its name in. */
  const { token } = useClient();
  const [helpers, setHelpers] = useState<Helper[] | null>(null);
  const mentionMatch = /(?:^|\s)@([^\s@]{0,20})$/.exec(beforeCaret);
  const mention = mentionMatch?.[1];
  const mentionOpen = mention !== undefined;
  useEffect(() => {
    if (!mentionOpen || mentionScope) return;
    let cancelled = false;
    fetchHelpers(token)
      .then((payload) => {
        if (!cancelled) setHelpers(payload.helpers);
      })
      .catch(() => {
        if (!cancelled) setHelpers((prev) => prev ?? []);
      });
    return () => {
      cancelled = true;
    };
  }, [mentionOpen, mentionScope, token]);

  const mentionSource = mentionScope ?? helpers ?? [];
  const mentionable = useMemo(() => {
    if (activeValueDismissed || mention === undefined) return [];
    const lowered = mention.toLowerCase();
    const matched = mentionSource.filter(
      (h) => !lowered || h.name.toLowerCase().includes(lowered) || h.title.toLowerCase().includes(lowered),
    );
    return mentionScope ? matched : matched.slice(0, 12);
  }, [activeValueDismissed, mention, mentionScope, mentionSource]);

  const pickHelper = (helper: Helper) => {
    setMentionIndex(0);
    setDismissedValue(null);
    const replacedBefore = beforeCaret.replace(/@[^\s@]{0,20}$/, `@${helper.name} `);
    const nextValue = `${replacedBefore}${afterCaret}`;
    const nextCaret = replacedBefore.length;
    setCaretPos(nextCaret);
    onChange(nextValue);
    window.requestAnimationFrame(() => {
      const box = textareaRef.current;
      if (!box) return;
      box.focus();
      box.setSelectionRange(nextCaret, nextCaret);
    });
  };

  /* "/" menu: custom prompt snippets + built-in presets + learned skills (works in helper/group chats too). */
  const [skills, setSkills] = useState<SkillInfo[] | null>(null);
  const [snippets, setSnippets] = useState<PromptSnippet[] | null>(null);
  const [snippetsTick, setSnippetsTick] = useState(0);
  const slashMatch = /(?:^|\s)\/([^\s/]{0,32})$/.exec(beforeCaret);
  const slash = slashMatch?.[1];
  const slashOpen = slash !== undefined;

  useEffect(() => {
    const onSnippetsChanged = () => setSnippetsTick((n) => n + 1);
    window.addEventListener(SNIPPETS_CHANGED_EVENT, onSnippetsChanged);
    return () => window.removeEventListener(SNIPPETS_CHANGED_EVENT, onSnippetsChanged);
  }, []);

  useEffect(() => {
    if (!slashOpen) return;
    let cancelled = false;
    fetchSkills(token)
      .then((payload) => {
        if (!cancelled) setSkills(payload.learned);
      })
      .catch(() => {
        if (!cancelled) setSkills((prev) => prev ?? []);
      });
    fetchSnippets(token)
      .then((payload) => {
        if (!cancelled) setSnippets(payload.snippets);
      })
      .catch(() => {
        if (!cancelled) setSnippets((prev) => prev ?? []);
      });
    return () => {
      cancelled = true;
    };
  }, [slashOpen, snippetsTick, token]);

  const slashItems = useMemo<SlashOption[]>(() => {
    const snippetItems: SlashOption[] = (snippets ?? []).map((s) => ({
      id: `snippet:${s.id}`,
      kind: "snippet",
      key: s.command,
      label: s.title,
      detail: s.body.replace(/\s+/g, " ").trim(),
      text: s.body,
      category: s.category,
      pinned: s.pinned,
    }));
    const snippetKeys = new Set(snippetItems.map((item) => item.key.toLowerCase()));
    const presetItems: SlashOption[] = SLASH_PRESETS
      .filter((p) => !isHelperChat || !MAIN_ONLY_PRESET_KEYS.has(p.key))
      .map((p) => ({
        id: `preset:${p.key}`,
        kind: "preset",
        key: p.key,
        label: p.label,
        detail: p.detail,
        text: p.text,
      }));
    const presetKeys = new Set(presetItems.map((item) => item.key.toLowerCase()));
    const skillItems: SlashOption[] = (skills ?? [])
      .filter((s) => !presetKeys.has(s.name.toLowerCase()) && !snippetKeys.has(s.name.toLowerCase()))
      .map((s) => ({
        id: `skill:${s.name}`,
        kind: "skill",
        key: s.name,
        label: s.name,
        detail: s.description || "Habilidade aprendida",
        text: `Usar a habilidade «${s.name}» para me ajudar:`,
      }));
    const effectItems: SlashOption[] = MOTION_EFFECTS.map((e) => ({
      id: `effect:${e.id}`,
      kind: "effect",
      key: e.id,
      label: e.name,
      detail: `Efeito AAA · ${e.category} · ${e.id}`,
      text: `Use exatamente o efeito «${e.id}» da motion_library na criação. Consulte com action=get id="${e.id}" e use o HTML/CSS/JS como base.`,
    }));
    return [...snippetItems, ...presetItems, ...skillItems, ...effectItems];
  }, [isHelperChat, skills, snippets]);

  const pickable = useMemo(() => {
    if (activeValueDismissed || slash === undefined) return [];
    const lowered = slash.toLowerCase();
    if (!lowered) return slashItems;
    return slashItems.filter(
      (p) =>
        p.key.toLowerCase().includes(lowered) ||
        p.label.toLowerCase().includes(lowered) ||
        (p.category ?? "").toLowerCase().includes(lowered) ||
        p.detail.toLowerCase().includes(lowered),
    );
  }, [activeValueDismissed, slash, slashItems]);

  const pickPreset = (preset: SlashOption) => {
    setSlashIndex(0);
    setDismissedValue(null);
    const prefixWithoutToken = beforeCaret.replace(/(?:^|\s)\/[^\s/]{0,32}$/, "").trim();
    const suffixText = afterCaret.trim();
    const draftRemainder = [prefixWithoutToken, suffixText].filter(Boolean).join("\n");
    const hasPlaceholder = /\{\{\s*input\s*\}\}/i.test(preset.text);
    const hasDynamicVar = /\{\{\s*(?:date|time|weekday|datetime|clipboard)\s*\}\}/i.test(preset.text);
    const usedQuote = !draftRemainder && hasPlaceholder && Boolean(quote?.trim());
    const inputToFill = draftRemainder || (usedQuote ? (quote ?? "").trim() : "");

    const applyExpanded = (nextText: string, cursorStart: number, cursorEnd: number) => {
      if (usedQuote) onClearQuote?.();
      setCaretPos(cursorStart);
      onChangeRef.current(nextText);
      window.requestAnimationFrame(() => {
        const box = textareaRef.current;
        if (!box) return;
        box.focus();
        box.setSelectionRange(cursorStart, cursorEnd);
      });
    };

    if ((preset.kind === "snippet" || hasPlaceholder || hasDynamicVar) && hasClipboardSnippetVar(preset.text)) {
      const seq = ++snippetExpandSeqRef.current;
      void resolveSnippetTemplate(preset.text, inputToFill).then((expanded) => {
        if (snippetExpandSeqRef.current !== seq) return;
        applyExpanded(expanded.text, expanded.cursorStart, expanded.cursorEnd);
      });
      return;
    }

    let nextText: string;
    let cursorStart: number;
    let cursorEnd: number;

    if (preset.kind === "snippet" || hasPlaceholder || hasDynamicVar) {
      const expanded = expandSnippetTemplate(preset.text, inputToFill);
      nextText = expanded.text;
      cursorStart = expanded.cursorStart;
      cursorEnd = expanded.cursorEnd;
    } else if (draftRemainder) {
      nextText = `${preset.text}${preset.text.endsWith("：") || preset.text.endsWith(" ") ? "" : " "}${draftRemainder}`;
      cursorStart = nextText.length;
      cursorEnd = nextText.length;
    } else {
      nextText = preset.text;
      cursorStart = nextText.length;
      cursorEnd = nextText.length;
    }

    applyExpanded(nextText, cursorStart, cursorEnd);
  };

  useEffect(() => {
    if (dismissedValue !== null && dismissedValue !== value) {
      setDismissedValue(null);
    }
  }, [dismissedValue, value]);

  useEffect(() => {
    setSlashIndex(0);
  }, [slash, pickable.length]);

  useEffect(() => {
    setMentionIndex(0);
  }, [mention, mentionable.length]);

  useEffect(() => {
    if (pickable.length === 0) return;
    slashListRef.current?.querySelector<HTMLElement>('[data-active="true"]')?.scrollIntoView?.({ block: "nearest" });
  }, [slashIndex, pickable.length]);

  useEffect(() => {
    if (mentionable.length === 0) return;
    mentionListRef.current?.querySelector<HTMLElement>('[data-active="true"]')?.scrollIntoView?.({ block: "nearest" });
  }, [mentionIndex, mentionable.length]);

  useEffect(() => () => {
    if (blurTimerRef.current !== null) window.clearTimeout(blurTimerRef.current);
  }, []);

  // Grow with the text up to a few lines, like Messages.
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_TEXTAREA_PX)}px`;
  }, [value]);

  // Whether what is in the box was said rather than typed (cleared with the box).
  const dictated = useRef(false);
  useEffect(() => {
    if (!value) dictated.current = false;
  }, [value]);

  const voice = useVoiceRecorder({
    disabled: !connected,
    onClearError: () => setNotice(null),
    onError: (key) => setNotice(VOICE_ERRORS[key] ?? VOICE_ERRORS.failed),
    onTranscript: (text) => {
      dictated.current = true;
      const latest = valueRef.current;
      onChangeRef.current(latest ? `${latest} ${text}` : text);
    },
    onTranscribeAudio: transcribeAudio,
  });

  const canSend = connected && !streaming && (value.trim().length > 0 || images.length > 0);

  const submit = useCallback(() => {
    if (!canSend) return;
    tapHaptic(8);
    androidShell()?.haptic?.("light");
    const sentImages = images;
    const result = onSend(value.trim(), sentImages, dictated.current);
    if (result === false) return;
    if (result && typeof (result as Promise<boolean | void>).then === "function") {
      void Promise.resolve(result)
        .then((ok) => {
          if (ok === false) return;
          setImages((current) => current.filter((item) => !sentImages.includes(item)));
          setNotice(null);
          setHistoryIndex(null);
          stashedDraftRef.current = "";
        })
        .catch(() => {
          // Keep selected attachments intact when asynchronous delivery fails.
        });
      return;
    }
    setImages([]);
    setNotice(null);
    setHistoryIndex(null);
    stashedDraftRef.current = "";
  }, [canSend, images, onSend, value]);

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    const coarse = window.matchMedia?.("(any-pointer: coarse)").matches;
    if (!event.nativeEvent.isComposing) {
      if (pickable.length > 0) {
        if (event.key === "ArrowDown") {
          event.preventDefault();
          setSlashIndex((idx) => (idx + 1) % pickable.length);
          return;
        }
        if (event.key === "ArrowUp") {
          event.preventDefault();
          setSlashIndex((idx) => (idx - 1 + pickable.length) % pickable.length);
          return;
        }
        if (event.key === "Escape") {
          event.preventDefault();
          setDismissedValue(value);
          return;
        }
        if ((event.key === "Enter" && !event.shiftKey) || event.key === "Tab") {
          event.preventDefault();
          const chosen = pickable[slashIndex] ?? pickable[0];
          if (chosen) pickPreset(chosen);
          return;
        }
      } else if (mentionable.length > 0) {
        if (event.key === "ArrowDown") {
          event.preventDefault();
          setMentionIndex((idx) => (idx + 1) % mentionable.length);
          return;
        }
        if (event.key === "ArrowUp") {
          event.preventDefault();
          setMentionIndex((idx) => (idx - 1 + mentionable.length) % mentionable.length);
          return;
        }
        if (event.key === "Escape") {
          event.preventDefault();
          setDismissedValue(value);
          return;
        }
        if ((event.key === "Enter" && !event.shiftKey) || event.key === "Tab") {
          event.preventDefault();
          const chosen = mentionable[mentionIndex] ?? mentionable[0];
          if (chosen) pickHelper(chosen);
          return;
        }
      } else if (!coarse && sentHistory && sentHistory.length > 0) {
        const box = event.currentTarget;
        const start = box.selectionStart ?? 0;
        const end = box.selectionEnd ?? 0;
        const atStart = start === 0 && end === 0;
        const onFirstLine = !value.slice(0, start).includes("\n");
        const onLastLine = !value.slice(end).includes("\n");
        if (event.key === "ArrowUp" && (value.length === 0 || atStart || (historyIndex !== null && onFirstLine))) {
          event.preventDefault();
          if (historyIndex === null) {
            stashedDraftRef.current = value;
            const nextIdx = sentHistory.length - 1;
            setHistoryIndex(nextIdx);
            onChange(sentHistory[nextIdx]);
          } else {
            const nextIdx = Math.max(0, historyIndex - 1);
            setHistoryIndex(nextIdx);
            onChange(sentHistory[nextIdx]);
          }
          window.requestAnimationFrame(() => {
            textareaRef.current?.setSelectionRange(0, 0);
          });
          return;
        }
        if (event.key === "ArrowDown" && historyIndex !== null && (atStart || onLastLine)) {
          event.preventDefault();
          if (historyIndex < sentHistory.length - 1) {
            const nextIdx = historyIndex + 1;
            setHistoryIndex(nextIdx);
            onChange(sentHistory[nextIdx]);
            window.requestAnimationFrame(() => {
              textareaRef.current?.setSelectionRange(0, 0);
            });
          } else {
            const restored = stashedDraftRef.current;
            setHistoryIndex(null);
            onChange(restored);
            window.requestAnimationFrame(() => {
              textareaRef.current?.setSelectionRange(restored.length, restored.length);
            });
          }
          return;
        }
      }
    }
    // Touch keyboards insert newlines; hardware keyboards send on Enter.
    if (event.key === "Enter" && !event.shiftKey && !coarse && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  /** Any file: pictures are shrunk for the trip, everything else goes as it is (up to 20 MB). */
  const addFiles = async (files: FileList | File[] | null) => {
    if (!files?.length) return;
    const room = MAX_FILES - images.length;
    const picked = Array.from(files).slice(0, room);
    const encoded: SendAttachment[] = [];
    for (const file of picked) {
      if (file.type.startsWith("image/") && file.type !== "image/svg+xml") {
        const result = await encodeImage(file);
        if (result.ok) {
          encoded.push({
            media: { data_url: result.dataUrl, name: file.name },
            preview: { kind: "image", url: result.dataUrl, name: file.name },
          });
          continue;
        }
      }
      if (file.size > MAX_FILE_BYTES) {
        setNotice(`「${file.name}» excede 20 MB, não é possível enviar`);
        continue;
      }
      try {
        const dataUrl = await readAsDataUrl(file);
        // Some files come without a type: send them as plain bytes.
        const typed = dataUrl.startsWith("data:;") ? dataUrl.replace("data:;", "data:application/octet-stream;") : dataUrl;
        encoded.push({ media: { data_url: typed, name: file.name }, preview: { kind: "file", url: typed, name: file.name } });
      } catch {
        setNotice(`「${file.name}» não pode ser lido, tente outro`);
      }
    }
    if (files.length > room) setNotice(`Máximo de ${MAX_FILES} arquivos por vez`);
    setImages((current) => [...current, ...encoded]);
  };

  /* The Android app's ＋ sheet (camera, latest photos, files): it hands over what was picked, and
     the page fetches each file from the app itself. Browsers use the file input below. */
  const addFilesRef = useRef(addFiles);
  addFilesRef.current = addFiles;
  useEffect(() => {
    if (!droppedFiles || droppedFiles.seq === lastDropSeqRef.current) return;
    lastDropSeqRef.current = droppedFiles.seq;
    void addFilesRef.current(droppedFiles.files);
  }, [droppedFiles]);

  useEffect(() => {
    const take = (event: Event) => {
      const picked = (event as CustomEvent<PickedFile[]>).detail ?? [];
      void Promise.all(
        picked.map(async (file) => {
          const blob = await (await fetch(file.url)).blob();
          return new File([blob], file.name, { type: file.type || blob.type });
        }),
      )
        .then((files) => addFilesRef.current(files))
        .catch(() => setNotice("Não é possível ler este arquivo, tente outro"));
    };
    window.addEventListener("companion:attach", take);
    return () => window.removeEventListener("companion:attach", take);
  }, []);
  const pickFiles = () => {
    const android = androidShell();
    if (android?.attach) android.attach();
    else fileRef.current?.click();
  };

  const onPaste = (event: ClipboardEvent<HTMLTextAreaElement>) => {
    const pastedFiles: File[] = [];
    const directFiles = event.clipboardData?.files;
    if (directFiles && directFiles.length > 0) {
      pastedFiles.push(...Array.from(directFiles));
    } else if (event.clipboardData?.items) {
      for (const item of Array.from(event.clipboardData.items)) {
        if (item.kind === "file") {
          const file = item.getAsFile();
          if (file) pastedFiles.push(file);
        }
      }
    }
    if (pastedFiles.length > 0) {
      event.preventDefault();
      void addFiles(pastedFiles);
    }
  };

  const hasDraggedFiles = (event: DragEvent) =>
    Boolean(event.dataTransfer?.types?.includes("Files") || (event.dataTransfer?.files?.length ?? 0) > 0);
  const onDragEnter = (event: DragEvent<HTMLDivElement>) => {
    if (!connected || !hasDraggedFiles(event)) return;
    event.preventDefault();
    dragDepthRef.current += 1;
    setDragging(true);
  };
  const onDragOver = (event: DragEvent<HTMLDivElement>) => {
    if (!connected || !hasDraggedFiles(event)) return;
    event.preventDefault();
    if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
    if (!dragging) setDragging(true);
  };
  const onDragLeave = (event: DragEvent<HTMLDivElement>) => {
    if (!dragging) return;
    event.preventDefault();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) setDragging(false);
  };
  useEffect(() => {
    if (!connected) {
      dragDepthRef.current = 0;
      setDragging(false);
    }
  }, [connected]);

  useEffect(() => {
    if (!dragging) return;
    const resetDrag = () => {
      dragDepthRef.current = 0;
      setDragging(false);
    };
    window.addEventListener("dragend", resetDrag);
    window.addEventListener("blur", resetDrag);
    return () => {
      window.removeEventListener("dragend", resetDrag);
      window.removeEventListener("blur", resetDrag);
    };
  }, [dragging]);

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    dragDepthRef.current = 0;
    setDragging(false);
    if (!connected) return;
    const files = event.dataTransfer?.files;
    if (files && files.length > 0) {
      event.preventDefault();
      // Do not stopPropagation so enclosing CompanionScreen can clear its full-screen drag overlay
      // while seeing `event.defaultPrevented === true` to avoid duplicate attachment handling.
      void addFiles(files);
    }
  };

  const recording = voice.isRecording;
  const transcribing = voice.state === "transcribing";

  return (
    <div
      className="flex flex-col gap-1.5"
      onDragEnter={onDragEnter}
      onDragOver={onDragOver}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
    >
      {dragging && (
        <div
          data-testid="composer-drop-overlay"
          className="c-glass-panel pointer-events-none flex items-center justify-center rounded-2xl border-2 border-dashed px-4 py-2.5 text-[13px] font-medium"
          style={{
            borderColor: "var(--c-primary)",
            background: "color-mix(in oklab, var(--c-surface) 88%, transparent)",
          }}
        >
          Solte para enviar imagem ou arquivo
        </div>
      )}
      {notice && (
        <p className="c-float mx-auto rounded-full px-3 py-1.5 text-[13px]" role="alert">
          {notice}
        </p>
      )}
      {pickable.length > 0 && (
        <div className="c-glass-panel c-rise overflow-hidden rounded-[22px]">
          <div
            data-testid="slash-menu-header"
            className="c-muted flex items-center justify-between gap-2 border-b px-3.5 py-2 text-[11.5px]"
            style={{ borderColor: "var(--c-border)" }}
          >
            <span className="font-medium">Comandos rápidos</span>
            <span className="hidden items-center gap-1.5 sm:inline-flex" aria-hidden="true">
              <kbd
                className="rounded border px-1 py-0.5 font-mono text-[10.5px] leading-none"
                style={{ borderColor: "var(--c-border)", background: "var(--c-fill)" }}
              >
                ↑↓
              </kbd>
              <span>Selecionar</span>
              <span className="opacity-45">·</span>
              <kbd
                className="rounded border px-1 py-0.5 font-mono text-[10.5px] leading-none"
                style={{ borderColor: "var(--c-border)", background: "var(--c-fill)" }}
              >
                Enter
              </kbd>
              <span>Confirmar</span>
            </span>
          </div>
          <ul ref={slashListRef} className="max-h-[38vh] overflow-y-auto p-1.5" aria-label={"Comandos rápidos"}>
            {pickable.map((preset, index) => {
              const active = index === slashIndex;
              return (
                <li key={preset.id}>
                  <button
                    type="button"
                    data-active={active ? "true" : undefined}
                    aria-current={active ? "true" : undefined}
                    onPointerDown={keepFocus}
                    onMouseEnter={() => setSlashIndex(index)}
                    onClick={() => pickPreset(preset)}
                    className="c-pressable flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left transition-colors"
                    style={
                      active
                        ? { background: "color-mix(in oklab, var(--c-primary) 13%, transparent)" }
                        : undefined
                    }
                  >
                    <span className="inline-flex shrink-0 items-center gap-1 text-[14.5px] font-medium">
                      {preset.pinned && <Pin className="h-3 w-3" style={{ color: "var(--c-primary)" }} aria-hidden="true" />}
                      {preset.label}
                    </span>
                    <span className="c-muted min-w-0 flex-1 truncate text-[12.5px]">{preset.detail}</span>
                    <kbd
                      className="c-muted shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[11.5px] leading-none"
                      style={{
                        borderColor: active ? "color-mix(in oklab, var(--c-primary) 30%, transparent)" : "var(--c-border)",
                        background: active ? "color-mix(in oklab, var(--c-surface) 75%, transparent)" : "var(--c-fill)",
                        color: active ? "var(--c-primary)" : undefined,
                      }}
                    >
                      /{preset.key}
                    </kbd>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {mentionable.length > 0 && (
        <div className="c-glass-panel c-rise overflow-hidden rounded-[22px]">
          <div
            data-testid="mention-menu-header"
            className="c-muted flex items-center justify-between gap-2 border-b px-3.5 py-2 text-[11.5px]"
            style={{ borderColor: "var(--c-border)" }}
          >
            <span className="font-medium">Mencionar assistente</span>
            <span className="hidden items-center gap-1.5 sm:inline-flex" aria-hidden="true">
              <kbd
                className="rounded border px-1 py-0.5 font-mono text-[10.5px] leading-none"
                style={{ borderColor: "var(--c-border)", background: "var(--c-fill)" }}
              >
                ↑↓
              </kbd>
              <span>Selecionar</span>
              <span className="opacity-45">·</span>
              <kbd
                className="rounded border px-1 py-0.5 font-mono text-[10.5px] leading-none"
                style={{ borderColor: "var(--c-border)", background: "var(--c-fill)" }}
              >
                Enter
              </kbd>
              <span>Confirmar</span>
            </span>
          </div>
          <ul ref={mentionListRef} className="max-h-[38vh] overflow-y-auto p-1.5" aria-label={"Qual assistente chamar"}>
            {mentionable.map((helper, index) => {
              const active = index === mentionIndex;
              return (
                <li key={helper.id}>
                  <button
                    type="button"
                    data-active={active ? "true" : undefined}
                    aria-current={active ? "true" : undefined}
                    onPointerDown={keepFocus}
                    onMouseEnter={() => setMentionIndex(index)}
                    onClick={() => pickHelper(helper)}
                    className="c-pressable flex w-full items-center gap-3 rounded-xl px-3 py-2 text-left transition-colors"
                    style={
                      active
                        ? { background: "color-mix(in oklab, var(--c-primary) 13%, transparent)" }
                        : undefined
                    }
                  >
                    <span className="text-[20px]" aria-hidden="true">{helper.emoji}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[14.5px] font-medium">{helper.name}</span>
                      {helper.title && <span className="c-muted block truncate text-[12.5px]">{helper.title}</span>}
                    </span>
                    <kbd
                      className="c-muted shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[11px] leading-none"
                      style={{ borderColor: "var(--c-border)", background: "var(--c-fill)" }}
                    >
                      @{helper.name}
                    </kbd>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {aboveBar}
      <div data-testid="composer-command-deck" className="c-float c-composer-shell flex flex-col rounded-[26px]">
        {quote && (
          <div className="px-3 pt-2.5">
            <div
              className="flex items-center gap-2 rounded-xl border-l-[3px] py-1.5 pl-2.5 pr-1"
              style={{
                borderLeftColor: "var(--c-primary)",
                background: "color-mix(in oklab, var(--c-accent-soft) 32%, var(--c-fill))",
              }}
            >
              <Quote className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--c-primary)" }} aria-hidden="true" />
              <span className="c-muted min-w-0 flex-1 truncate text-[13px]">{quote}</span>
              <button
                type="button"
                aria-label={"Não citar mais"}
                onPointerDown={keepFocus}
                onClick={onClearQuote}
                className="c-pressable grid h-7 w-7 shrink-0 place-items-center rounded-full"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>
        )}
        {images.length > 0 && (
          <div className="flex gap-2 overflow-x-auto px-3.5 pt-3">
            {images.map((image, index) => (
              <div key={index} className="c-rise relative shrink-0 motion-reduce:animate-none">
                {image.preview.kind === "image" ? (
                  <img
                    src={image.preview.url}
                    alt={image.preview.name ?? "Imagem"}
                    className="h-16 w-16 rounded-2xl border object-cover"
                    style={{ borderColor: "var(--c-border)" }}
                  />
                ) : (
                  <span
                    className="flex h-16 w-28 flex-col justify-center gap-1 rounded-2xl border px-2.5"
                    style={{ background: "var(--c-fill)", borderColor: "var(--c-border)" }}
                  >
                    <FileText className="c-muted h-4 w-4" aria-hidden="true" />
                    <span className="line-clamp-2 text-[11.5px] leading-tight">{image.preview.name}</span>
                  </span>
                )}
                <button
                  type="button"
                  aria-label={"Remover"}
                  title={image.preview.name ? `Remover ${image.preview.name}` : "Remover"}
                  onClick={() => setImages((current) => current.filter((_, i) => i !== index))}
                  className="c-float absolute -right-1.5 -top-1.5 grid h-6 w-6 place-items-center rounded-full transition-transform active:scale-90 after:absolute after:-inset-2 after:content-[''] motion-reduce:transition-none"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>
        )}
        <div className="px-4 pb-1 pt-2.5">
          {recording ? (
            <p className="c-danger flex min-h-[36px] items-center gap-2 text-[15px]" role="status">
              <span className="c-dot h-2 w-2 rounded-full bg-current" aria-hidden="true" />
              Ouvindo… {voice.elapsedLabel}
            </p>
          ) : (
            <textarea
              ref={textareaRef}
              rows={1}
              value={value}
              onChange={(event) => {
                if (historyIndex !== null) setHistoryIndex(null);
                setCaretPos(event.target.selectionStart);
                onChange(event.target.value);
              }}
              onSelect={(event) => setCaretPos(event.currentTarget.selectionStart)}
              onClick={(event) => setCaretPos(event.currentTarget.selectionStart)}
              onKeyUp={(event) => setCaretPos(event.currentTarget.selectionStart)}
              onKeyDown={onKeyDown}
              onPaste={onPaste}
              onFocus={() => {
                if (blurTimerRef.current !== null) window.clearTimeout(blurTimerRef.current);
                onFocusChange?.(true);
              }}
              // Report blur a beat later: showing the tab bar immediately would
              // move the composer while a tap on it is still in progress.
              onBlur={() => {
                blurTimerRef.current = window.setTimeout(() => onFocusChange?.(false), BLUR_SETTLE_MS);
              }}
              placeholder={transcribing ? "Convertendo em texto…" : value.startsWith(GOAL_COMMAND) ? "O que você quer alcançar? Quanto mais específico, melhor" : "Enviar mensagem"}
              aria-label={"Enviar mensagem"}
              // 16px keeps iOS from zooming into the field on focus.
              className="min-h-[36px] w-full resize-none bg-transparent py-1 text-[16px] leading-[24px] outline-none placeholder:text-[color:var(--c-text-muted)]"
            />
          )}
        </div>
        <div data-testid="composer-toolbar" className="flex items-center justify-between gap-2 px-2 pb-2 pt-0.5">
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
            <button
              type="button"
              aria-label={"Adicionar arquivo"}
              onClick={pickFiles}
              disabled={!connected}
              className="c-pressable grid h-9 w-9 shrink-0 place-items-center rounded-full border transition-colors active:scale-95 disabled:opacity-40 motion-reduce:transition-none"
              style={{
                borderColor: "var(--c-border)",
                background: "color-mix(in oklab, var(--c-fill) 65%, transparent)",
              }}
            >
              <Plus className="h-[18px] w-[18px]" aria-hidden="true" />
            </button>
            <input
              ref={fileRef}
              type="file"
              multiple
              hidden
              onChange={(event) => {
                void addFiles(event.target.files);
                event.target.value = "";
              }}
            />
            {toolbar}
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {value.length > CHAR_COUNT_THRESHOLD && !recording ? (
              <span data-testid="composer-char-count" className="c-muted text-[11px] tabular-nums">
                {value.length.toLocaleString()} caracteres
              </span>
            ) : !recording && !streaming ? (
              <span
                className="c-muted hidden select-none items-center gap-1 text-[11px] opacity-75 sm:inline-flex"
                aria-hidden="true"
              >
                <kbd
                  className="rounded border px-1 py-0.5 font-mono text-[10px] leading-none"
                  style={{ borderColor: "var(--c-border)", background: "var(--c-fill)" }}
                >
                  Enter
                </kbd>
                <span>Enviar</span>
              </span>
            ) : null}
            {streaming ? (
              <button
                type="button"
                aria-label={"Parar"}
                onPointerDown={keepFocus}
                onClick={() => {
                  tapHaptic(10);
                  onStop();
                }}
                className="c-pressable group grid h-9 w-9 shrink-0 place-items-center rounded-full"
              >
                <span
                  className="grid h-8 w-8 place-items-center rounded-full transition-transform duration-150 group-active:scale-90 motion-reduce:transition-none"
                  style={{ background: "var(--c-danger-fill)" }}
                >
                  <Square className="h-3 w-3 text-white" style={{ fill: "currentColor" }} aria-hidden="true" />
                </span>
              </button>
            ) : canSend ? (
              <button
                type="button"
                aria-label={"Enviar"}
                onPointerDown={keepFocus}
                onClick={submit}
                className="c-pressable group grid h-9 w-9 shrink-0 place-items-center rounded-full"
              >
                <span className="c-primary grid h-8 w-8 place-items-center rounded-full shadow-sm transition-transform duration-150 group-active:scale-90 motion-reduce:transition-none">
                  <ArrowUp className="h-[18px] w-[18px]" aria-hidden="true" />
                </span>
              </button>
            ) : voiceEnabled ? (
              <button
                type="button"
                aria-label={recording ? "Parar gravação" : "Entrada de voz"}
                onPointerDown={keepFocus}
                aria-pressed={recording}
                onClick={voice.handleClick}
                disabled={voice.buttonDisabled}
                className={`c-pressable grid h-9 w-9 shrink-0 place-items-center rounded-full transition-transform active:scale-95 disabled:opacity-40 motion-reduce:transition-none ${recording ? "c-danger" : ""}`}
              >
                {transcribing ? (
                  <Loader2 className="h-[18px] w-[18px] animate-spin motion-reduce:animate-none" aria-hidden="true" />
                ) : (
                  <Mic className="h-[18px] w-[18px]" aria-hidden="true" />
                )}
              </button>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
