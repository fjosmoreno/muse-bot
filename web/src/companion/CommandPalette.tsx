import {
  Archive,
  BarChart3,
  BookOpen,
  Bot,
  Clock,
  CornerDownLeft,
  Download,
  MessageCircle,
  Moon,
  Palette,
  Pin,
  Plus,
  Search,
  Settings,
  Sparkles,
  Star,
  Sun,
  Terminal,
  Trash2,
  X,
} from "lucide-react";
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import type { ChatSummary } from "@/lib/types";

import { setThemeMode, themeMode } from "./appearance";
import {
  expandSnippetTemplate,
  fetchSnippets,
  hasClipboardSnippetVar,
  resolveSnippetTemplate,
  searchChats,
  type ChatSearchHit,
  type Helper,
  type PromptSnippet,
  type SearchScope,
} from "./companion-api";
import { TABS, type JhowTab } from "./jhow/Shell";
import type { ExportFormat } from "./exportThread";
import { useBackKey, useDialogFocus } from "./Screen";
import type { SettingsPage } from "./Settings";

export interface CommandPaletteProps {
  token: string;
  activeChatId: string;
  activeChatTitle: string;
  sideChats: ChatSummary[];
  helpers: Helper[];
  snippets?: PromptSnippet[];
  canExport?: boolean;
  onClose: () => void;
  onSelectTab: (tab: JhowTab) => void;
  onSelectSideChat: (chatId: string) => void;
  onNewSideChat: () => void;
  onSelectHelper: (helperId: string) => void;
  onOpenSettings: (page?: SettingsPage) => void;
  onOpenAppearance?: () => void;
  onOpenKnowledge?: () => void;
  onOpenBookmarks?: () => void;
  onPruneEmptyChats?: () => void;
  emptySideChatCount?: number;
  onOpenMemory: () => void;
  onExportChat: (format?: ExportFormat) => void;
  onUsePrompt?: (text: string) => void;
  onToggleTheme?: () => void;
  onJumpToHit: (hit: ChatSearchHit) => void;
}

const SCOPE_OPTIONS: Array<{ id: SearchScope; label: string }> = [
  { id: "all", label: "Todos" },
  { id: "main", label: "Conversa principal" },
  { id: "sides", label: "Conversa paralela" },
  { id: "helpers", label: "Assistente" },
];

interface PaletteItem {
  id: string;
  section: string;
  label: string;
  detail?: string;
  keywords: string;
  icon: ReactNode;
  run: () => void;
  hit?: ChatSearchHit;
  /** 可选快捷键提示（右侧键帽）。 */
  shortcut?: string;
}

function isApplePlatform(): boolean {
  if (typeof navigator === "undefined") return false;
  return /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent || "");
}

/** Raycast 风格键帽。 */
function Keycap({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={`c-muted inline-flex h-5 min-w-5 items-center justify-center rounded-[6px] border px-1 font-sans text-[10.5px] font-medium leading-none ${className}`}
      style={{
        borderColor: "var(--c-border)",
        background: "color-mix(in srgb, var(--c-surface) 70%, transparent)",
        boxShadow: "inset 0 -1px 0 var(--c-border)",
      }}
    >
      {children}
    </kbd>
  );
}

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function resolveCurrentlyDark(): boolean {
  const mode = themeMode();
  if (mode === "dark") return true;
  if (mode === "light") return false;
  if (typeof document !== "undefined" && document.documentElement.classList.contains("dark")) return true;
  return typeof window !== "undefined" && Boolean(window.matchMedia?.("(prefers-color-scheme: dark)").matches);
}

/**
 * Render search result text with `<b>` highlights using server `matches: [[start, end], ...]`
 * intervals, falling back to token matching when precomputed offsets are absent.
 */
export function renderMatchedSnippet(
  text: string,
  matches?: Array<[number, number]>,
  fallbackQuery?: string,
): ReactNode {
  const source = text || "";
  if (!source) return null;

  let ranges: Array<[number, number]> = [];
  if (Array.isArray(matches) && matches.length > 0) {
    const sorted = matches
      .map(([s, e]) => [Math.max(0, Math.min(source.length, Number(s))), Math.max(0, Math.min(source.length, Number(e)))] as [number, number])
      .filter(([s, e]) => Number.isFinite(s) && Number.isFinite(e) && e > s)
      .sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    for (const [start, end] of sorted) {
      const prev = ranges[ranges.length - 1];
      if (prev && start <= prev[1]) {
        prev[1] = Math.max(prev[1], end);
      } else {
        ranges.push([start, end]);
      }
    }
  } else if (fallbackQuery) {
    const tokens = fallbackQuery
      .trim()
      .split(/\s+/)
      .filter(Boolean)
      .sort((a, b) => b.length - a.length);
    if (tokens.length > 0) {
      const pattern = new RegExp(tokens.map(escapeRegExp).join("|"), "gi");
      for (const match of source.matchAll(pattern)) {
        const idx = match.index ?? 0;
        if (match[0]) ranges.push([idx, idx + match[0].length]);
      }
      ranges = ranges.slice(0, 24);
    }
  }

  if (ranges.length === 0) return source;

  const nodes: ReactNode[] = [];
  let cursor = 0;
  ranges.forEach(([start, end], index) => {
    if (start > cursor) {
      nodes.push(<Fragment key={`t-${index}`}>{source.slice(cursor, start)}</Fragment>);
    }
    nodes.push(
      <b
        key={`m-${index}`}
        className="rounded px-0.5 font-semibold"
        style={{
          color: "var(--c-primary)",
          background: "color-mix(in srgb, var(--c-primary) 16%, transparent)",
        }}
      >
        {source.slice(start, end)}
      </b>,
    );
    cursor = end;
  });
  if (cursor < source.length) {
    nodes.push(<Fragment key="t-tail">{source.slice(cursor)}</Fragment>);
  }
  return <>{nodes}</>;
}

function formatHitDate(ms: number): string {
  if (!ms) return "";
  const date = new Date(ms);
  const now = new Date();
  return date.toDateString() === now.toDateString()
    ? date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false })
    : `${date.getDate()}/${date.getMonth() + 1}`;
}

/**
 * Global Cmd/Ctrl+K command palette for navigation, quick actions, and scoped cross-session search.
 */
export function CommandPalette({
  token,
  activeChatTitle,
  sideChats,
  helpers,
  snippets: providedSnippets,
  canExport = true,
  onClose,
  onSelectTab,
  onSelectSideChat,
  onNewSideChat,
  onSelectHelper,
  onOpenSettings,
  onOpenAppearance,
  onOpenKnowledge,
  onOpenBookmarks,
  onPruneEmptyChats,
  emptySideChatCount = 0,
  onOpenMemory,
  onExportChat,
  onUsePrompt,
  onToggleTheme,
  onJumpToHit,
}: CommandPaletteProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState<SearchScope>("all");
  const [hits, setHits] = useState<ChatSearchHit[]>([]);
  const [loadedSnippets, setLoadedSnippets] = useState<PromptSnippet[]>([]);
  const snippets = providedSnippets ?? loadedSnippets;
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [activeIndex, setActiveIndex] = useState(0);
  const isDark = resolveCurrentlyDark();
  const isApple = useMemo(() => isApplePlatform(), []);
  const newSideShortcut = isApple ? "⌘⇧O" : "Ctrl⇧O";

  const screenId = useBackKey(onClose, true);
  useDialogFocus(panelRef, true, screenId);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    if (providedSnippets !== undefined || !onUsePrompt || !token) return;
    let cancelled = false;
    const controller = new AbortController();
    fetchSnippets(token, controller.signal)
      .then((payload) => {
        if (!cancelled) setLoadedSnippets(payload.snippets);
      })
      .catch(() => {
        if (!cancelled) setLoadedSnippets([]);
      });
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [onUsePrompt, providedSnippets, token]);

  const trimmed = query.trim();

  useEffect(() => {
    if (!trimmed) {
      setHits([]);
      setSearching(false);
      setSearchError(null);
      return;
    }
    if (!token) return;
    let cancelled = false;
    const controller = new AbortController();
    setSearching(true);
    setSearchError(null);
    const timer = window.setTimeout(() => {
      searchChats(token, trimmed, { scope, limit: 25, signal: controller.signal })
        .then((results) => {
          if (cancelled) return;
          setHits(results);
          setSearching(false);
        })
        .catch((err) => {
          if (cancelled) return;
          if (err instanceof DOMException && err.name === "AbortError") return;
          setHits([]);
          setSearching(false);
          setSearchError("Pesquisa temporariamente indisponível");
        });
    }, 150);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [scope, token, trimmed]);

  const baseItems = useMemo<PaletteItem[]>(() => {
    const items: PaletteItem[] = [];

    for (const tab of TABS) {
      items.push({
        id: `tab:${tab.id}`,
        section: "Interface principal",
        label: tab.label,
        detail: "Alternar abas",
        keywords: `${tab.label} ${tab.id} aba`,
        icon: <span className="inline-flex scale-[0.72] opacity-80">{tab.icon(false)}</span>,
        run: () => {
          onSelectTab(tab.id);
          onClose();
        },
      });
    }

    const orderedSideChats = [...sideChats]
      .filter((c) => !c.archived)
      .sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)));

    for (const chat of orderedSideChats.slice(0, 6)) {
      const title = chat.title || "Conversa paralela sem nome";
      items.push({
        id: `side:${chat.chatId}`,
        section: "Conversas paralelas recentes",
        label: chat.pinned ? `📌 ${title}` : title,
        detail: chat.preview || "Conversa paralela",
        keywords: `${title} chat lateral${chat.pinned ? " fixado no topo" : ""}`,
        icon: chat.pinned ? (
          <Pin className="h-4 w-4" style={{ color: "var(--c-primary)" }} aria-hidden="true" />
        ) : (
          <MessageCircle className="h-4 w-4" aria-hidden="true" />
        ),
        run: () => {
          onSelectSideChat(chat.chatId);
          onClose();
        },
      });
    }

    if (onOpenKnowledge) {
      items.push({
        id: "tab:knowledge",
        section: "Interface principal",
        label: "Base de conhecimento",
        detail: "Pesquisa completa e leitura em blocos de materiais de conhecimento pessoal",
        keywords: "Base de conhecimento materiais documentos pesquisa knowledge vault rag fts",
        icon: <BookOpen className="h-4 w-4" aria-hidden="true" />,
        run: () => {
          onOpenKnowledge();
          onClose();
        },
      });
    }

    if (onOpenBookmarks) {
      items.push({
        id: "action:bookmarks",
        section: "Interface principal",
        label: "Meus favoritos",
        detail: "Ver mensagens selecionadas entre sessões e notas favoritas",
        keywords: "Meus favoritos favoritos marcadores estrelas bookmarks starred saved",
        icon: <Star className="h-4 w-4" aria-hidden="true" />,
        run: () => {
          onClose();
          onOpenBookmarks();
        },
      });
    }

    for (const helper of helpers) {
      items.push({
        id: `helper:${helper.id}`,
        section: "Assistente",
        label: helper.name,
        detail: helper.title || "Ajudante especialista",
        keywords: `${helper.name} ${helper.title} assistente`,
        icon: helper.emoji ? (
          <span className="text-[16px] leading-none" aria-hidden="true">{helper.emoji}</span>
        ) : (
          <Bot className="h-4 w-4" aria-hidden="true" />
        ),
        run: () => {
          onSelectHelper(helper.id);
          onClose();
        },
      });
    }

    const settingShortcuts: Array<{ id: string; label: string; detail: string; keywords: string; icon?: ReactNode; run: () => void }> = [
      {
        id: "setting:models",
        label: "Configurações do modelo",
        detail: "Alternar modelo padrão ou de roteamento",
        keywords: "Modelo models settings configurações",
        run: () => {
          onOpenSettings("models");
          onClose();
        },
      },
      {
        id: "setting:usage",
        label: "Estatísticas de uso",
        detail: "Ver tendências dos últimos 14 dias, economia com cache e estimativa de gastos",
        keywords: "Uso estatísticas custos cache usage cost tokens analytics",
        icon: <BarChart3 className="h-4 w-4" aria-hidden="true" />,
        run: () => {
          onOpenSettings("usage");
          onClose();
        },
      },
      ...(onOpenAppearance
        ? [
            {
              id: "setting:appearance",
              label: "Configurações de aparência",
              detail: "Ajustar modo claro/escuro e tamanho do pet",
              keywords: "Aparência tema pet tamanho appearance theme dock",
              icon: <Palette className="h-4 w-4" aria-hidden="true" />,
              run: () => {
                onClose();
                onOpenAppearance();
              },
            },
          ]
        : []),
      {
        id: "setting:memory",
        label: "Gerenciamento de memória",
        detail: "Ver, editar e fixar memórias de longo prazo",
        keywords: "Memória memory identity identidade settings configurações",
        run: () => {
          onClose();
          onOpenMemory();
        },
      },
      {
        id: "setting:skills",
        label: "Gerenciamento de habilidades",
        detail: "Ver habilidades aprendidas pelo parceiro",
        keywords: "habilidades skills ajustes settings",
        run: () => {
          onOpenSettings("skills");
          onClose();
        },
      },
      {
        id: "setting:prompts",
        label: "Prompts rápidos",
        detail: "Gerenciar modelos de /comando e placeholders {{input}}",
        keywords: "prompts atalhos modelos slash snippets ajustes settings",
        icon: <Terminal className="h-4 w-4" aria-hidden="true" />,
        run: () => {
          onOpenSettings("prompts");
          onClose();
        },
      },
      {
        id: "setting:proactive",
        label: "Cuidado proativo e resumo matinal",
        detail: "Resumo diário, frequência de cuidado e horário de silêncio",
        keywords: "acompanhamento resumo diário silencioso rotinas proactive routines quiet ajustes settings",
        icon: <Clock className="h-4 w-4" aria-hidden="true" />,
        run: () => {
          onOpenSettings("proactive");
          onClose();
        },
      },
      {
        id: "setting:connections",
        label: "Configurações de conexão",
        detail: "Conexões MCP e ferramentas externas",
        keywords: "conexões connections mcp ajustes settings",
        run: () => {
          onOpenSettings("connections");
          onClose();
        },
      },
      {
        id: "setting:permissions",
        label: "Configurações de permissões",
        detail: "Regras de aprovação e restrições de sandbox",
        keywords: "permissões permissions aprovação approval ajustes settings",
        run: () => {
          onOpenSettings("permissions");
          onClose();
        },
      },
      {
        id: "setting:backup",
        label: "Backup e migração",
        detail: "Exportação e restauração de perfil pessoal com anonimização sem chave",
        keywords: "backup migração exportar restaurar perfil export import profile ajustes settings",
        icon: <Archive className="h-4 w-4" aria-hidden="true" />,
        run: () => {
          onOpenSettings("backup");
          onClose();
        },
      },
    ];
    for (const entry of settingShortcuts) {
      items.push({
        id: entry.id,
        section: "Configurações frequentes",
        label: entry.label,
        detail: entry.detail,
        keywords: entry.keywords,
        icon: entry.icon ?? <Settings className="h-4 w-4" aria-hidden="true" />,
        run: entry.run,
      });
    }

    for (const snippet of snippets) {
      items.push({
        id: `snippet:${snippet.id}`,
        section: "Prompts rápidos",
        label: `/${snippet.command} · ${snippet.title}`,
        detail: snippet.category || (snippet.pinned ? "Fixado" : "Inserir modelo"),
        keywords: `/${snippet.command} ${snippet.command} ${snippet.title} ${snippet.category} ${snippet.body} trecho de prompt`,
        icon: <Terminal className="h-4 w-4" aria-hidden="true" />,
        run: () => {
          if (onUsePrompt) {
            if (hasClipboardSnippetVar(snippet.body)) {
              void resolveSnippetTemplate(snippet.body).then(({ text }) => onUsePrompt(text));
            } else {
              onUsePrompt(expandSnippetTemplate(snippet.body).text);
            }
          } else {
            onOpenSettings("prompts");
          }
          onClose();
        },
      });
    }

    items.push({
      id: "action:new-side",
      section: "Ações rápidas",
      label: "Nova conversa paralela",
      detail: "Cmd/Ctrl+Shift+O · Abrir uma conversa de tópico independente",
      keywords: "novo chat paralelo new side chat",
      icon: <Plus className="h-4 w-4" aria-hidden="true" />,
      shortcut: newSideShortcut,
      run: () => {
        onClose();
        onNewSideChat();
      },
    });
    if (onPruneEmptyChats) {
      items.push({
        id: "action:prune-empty",
        section: "Ações rápidas",
        label: "Limpar conversas paralelas vazias",
        detail: emptySideChatCount > 0 ? `É possível limpar ${emptySideChatCount} chats laterais vazios sem mensagens` : "Limpar com um clique conversas paralelas sem mensagens",
        keywords: "limpar chats paralelos vazios prune empty chats",
        icon: <Trash2 className="h-4 w-4" aria-hidden="true" />,
        run: () => {
          onClose();
          onPruneEmptyChats();
        },
      });
    }
    if (canExport) {
      items.push(
        {
          id: "action:export",
          section: "Ações rápidas",
          label: "Exportar conversa atual",
          detail: `${activeChatTitle || "Conversa atual"} · Markdown`,
          keywords: "exportar conversa export markdown md compartilhar",
          icon: <Download className="h-4 w-4" aria-hidden="true" />,
          run: () => {
            onClose();
            onExportChat();
          },
        },
        {
          id: "action:export-html",
          section: "Ações rápidas",
          label: "Exportar página offline (.html)",
          detail: `${activeChatTitle || "Conversa atual"} · HTML offline de arquivo único`,
          keywords: "exportar página offline export html report compartilhar",
          icon: <Download className="h-4 w-4" aria-hidden="true" />,
          run: () => {
            onClose();
            onExportChat("html");
          },
        },
        {
          id: "action:export-json",
          section: "Ações rápidas",
          label: "Exportar dados estruturados (.json)",
          detail: `${activeChatTitle || "Conversa atual"} · JSON`,
          keywords: "Exportar conversa export json dados backup",
          icon: <Download className="h-4 w-4" aria-hidden="true" />,
          run: () => {
            onClose();
            onExportChat("json");
          },
        },
      );
    }
    items.push({
      id: "action:theme",
      section: "Ações rápidas",
      label: isDark ? "Mudar para tema claro" : "Mudar para tema escuro",
      detail: isDark ? "Atual: aparência escura" : "Atual: aparência clara",
      keywords: "Tema escuro claro theme dark light aparência",
      icon: isDark ? <Sun className="h-4 w-4" aria-hidden="true" /> : <Moon className="h-4 w-4" aria-hidden="true" />,
      run: () => {
        if (onToggleTheme) {
          onToggleTheme();
        } else {
          setThemeMode(isDark ? "light" : "dark");
        }
        onClose();
      },
    });

    return items;
  }, [
    activeChatTitle,
    canExport,
    emptySideChatCount,
    helpers,
    isDark,
    onClose,
    onExportChat,
    onNewSideChat,
    onOpenAppearance,
    onOpenBookmarks,
    onOpenKnowledge,
    onOpenMemory,
    onOpenSettings,
    onPruneEmptyChats,
    onSelectHelper,
    onSelectSideChat,
    onSelectTab,
    onToggleTheme,
    onUsePrompt,
    newSideShortcut,
    sideChats,
    snippets,
  ]);

  const visibleItems = useMemo<PaletteItem[]>(() => {
    if (!trimmed) return baseItems;
    const lowered = trimmed.toLowerCase();
    const matchedCommands = baseItems.filter(
      (item) =>
        item.label.toLowerCase().includes(lowered) ||
        (item.detail ?? "").toLowerCase().includes(lowered) ||
        item.keywords.toLowerCase().includes(lowered),
    );
    const searchItems: PaletteItem[] = hits.map((hit, idx) => ({
      id: `hit:${hit.chat_id}:${hit.turn_id ?? idx}:${hit.at_ms}`,
      section: "Correspondências no histórico de chat",
      label: hit.title || hit.chat_title || "Conversa",
      detail: formatHitDate(hit.at_ms),
      keywords: "",
      icon: <Sparkles className="h-4 w-4" aria-hidden="true" />,
      hit,
      run: () => {
        onClose();
        onJumpToHit(hit);
      },
    }));
    return [...searchItems, ...matchedCommands];
  }, [baseItems, hits, onClose, onJumpToHit, trimmed]);

  useEffect(() => {
    setActiveIndex(0);
  }, [trimmed, scope, hits.length]);

  useEffect(() => {
    const activeEl = panelRef.current?.querySelector<HTMLElement>(`[data-palette-index="${activeIndex}"]`);
    activeEl?.scrollIntoView?.({ block: "nearest" });
  }, [activeIndex]);

  const groupedSections = useMemo(() => {
    const map = new Map<string, Array<{ item: PaletteItem; index: number }>>();
    visibleItems.forEach((item, index) => {
      const bucket = map.get(item.section);
      if (bucket) bucket.push({ item, index });
      else map.set(item.section, [{ item, index }]);
    });
    return Array.from(map.entries());
  }, [visibleItems]);

  const handleKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (visibleItems.length > 0) setActiveIndex((prev) => (prev + 1) % visibleItems.length);
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      if (visibleItems.length > 0) setActiveIndex((prev) => (prev - 1 + visibleItems.length) % visibleItems.length);
      return;
    }
    if (event.key === "Enter" && !event.nativeEvent.isComposing) {
      const picked = visibleItems[activeIndex];
      if (picked) {
        event.preventDefault();
        picked.run();
      }
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/40 px-3 pt-[10vh] backdrop-blur-[3px]"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label={"Painel de comandos global"}
        onKeyDown={handleKeyDown}
        data-testid="command-palette-panel"
        className="c-glass-panel c-rise flex max-h-[76vh] w-full max-w-xl flex-col overflow-hidden rounded-[24px] border backdrop-blur-2xl"
        style={{
          borderColor: "var(--c-border)",
          background: "var(--c-sheen), color-mix(in srgb, var(--c-surface) 82%, transparent)",
          boxShadow: "inset 0 1px 0 var(--c-rim), 0 24px 64px -12px rgb(0 0 0 / 0.35), 0 4px 16px rgb(0 0 0 / 0.08)",
        }}
      >
        <div className="flex items-center gap-2.5 border-b px-4 py-3.5" style={{ borderColor: "var(--c-hairline)" }}>
          <Search className="c-muted h-[18px] w-[18px] shrink-0" aria-hidden="true" />
          <input
            ref={inputRef}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={"Pesquisar todas as conversas, mudar de página ou executar comandos…"}
            aria-label={"Pesquisar conversas ou inserir comandos"}
            className="min-w-0 flex-1 bg-transparent text-[16px] outline-none placeholder:text-[color:var(--c-text-muted)] sm:text-[15.5px]"
          />
          {query && (
            <button
              type="button"
              onClick={() => setQuery("")}
              aria-label={"Limpar pesquisa"}
              className="c-pressable grid h-7 w-7 place-items-center rounded-full"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          )}
          <span
            className="hidden shrink-0 items-center gap-1 sm:inline-flex"
            data-testid="command-palette-shortcut"
            title={`${newSideShortcut}Abrir novo chat lateral a qualquer momento`}
          >
            <Keycap>{newSideShortcut}</Keycap>
            <span className="c-muted text-[11px]">Nova conversa paralela</span>
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 border-b px-4 py-2" style={{ borderColor: "var(--c-hairline)" }}>
          {SCOPE_OPTIONS.map((option) => {
            const selected = scope === option.id;
            return (
              <button
                key={option.id}
                type="button"
                aria-pressed={selected}
                onClick={() => setScope(option.id)}
                className={`min-h-7 rounded-full px-2.5 py-1 text-[12px] font-medium transition-colors ${
                  selected ? "c-primary" : "c-pressable c-muted hover:text-om-fg"
                }`}
                style={selected ? undefined : { background: "var(--c-fill)" }}
              >
                {option.label}
              </button>
            );
          })}
          {searching && <span className="c-muted ml-auto text-[12px]">Pesquisando…</span>}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-2 py-2" role="listbox" aria-label={"Comandos e resultados da pesquisa"}>
          {searchError && <p className="c-muted px-3 py-2 text-[12.5px]">{searchError}</p>}
          {groupedSections.length === 0 ? (
            <p className="c-muted py-10 text-center text-[13.5px]">
              {searching ? "Procurando nos registros…" : "Nenhuma conversa ou comando correspondente"}
            </p>
          ) : (
            groupedSections.map(([section, entries]) => (
              <div key={section} className="mb-2 last:mb-0">
                <p className="c-muted px-3 pb-1 pt-1.5 text-[11px] font-semibold uppercase tracking-[0.06em]">{section}</p>
                <div className="flex flex-col gap-0.5">
                  {entries.map(({ item, index }) => {
                    const active = index === activeIndex;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        role="option"
                        aria-selected={active}
                        data-palette-index={index}
                        onMouseEnter={() => setActiveIndex(index)}
                        onClick={item.run}
                        className="relative flex w-full items-start gap-3 rounded-[14px] px-3 py-2 text-left transition-colors duration-100 motion-reduce:transition-none"
                        style={
                          active
                            ? {
                                background: "color-mix(in srgb, var(--c-primary) 12%, transparent)",
                                boxShadow: "inset 0 0 0 0.5px color-mix(in srgb, var(--c-primary) 22%, transparent)",
                              }
                            : undefined
                        }
                      >
                        <span
                          className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-[9px]"
                          style={
                            active
                              ? { background: "color-mix(in srgb, var(--c-primary) 16%, transparent)", color: "var(--c-primary)" }
                              : { background: "var(--c-fill)", color: "var(--c-text-muted)" }
                          }
                        >
                          {item.icon}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="flex items-center justify-between gap-2 text-[14px] font-medium">
                            <span className="truncate">{item.label}</span>
                            {item.detail && <span className="c-muted shrink-0 text-[11.5px] font-normal">{item.detail}</span>}
                          </span>
                          {item.hit && (
                            <span className="c-muted mt-0.5 line-clamp-2 block text-[12.5px] leading-snug">
                              {item.hit.role === "user" ? "Eu:" : item.hit.helper ? "Assistente:" : "Parceiro:"}
                              {renderMatchedSnippet(item.hit.snippet || item.hit.text, item.hit.matches, trimmed)}
                            </span>
                          )}
                        </span>
                        {item.shortcut && (
                          <Keycap className="mt-1 hidden shrink-0 sm:inline-flex">{item.shortcut}</Keycap>
                        )}
                        {active && <CornerDownLeft className="c-muted mt-1.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>

        <div
          data-testid="command-palette-hints"
          aria-hidden="true"
          className="c-muted hidden shrink-0 items-center gap-3 border-t px-4 py-2 text-[11px] sm:flex"
          style={{ borderColor: "var(--c-hairline)", background: "color-mix(in srgb, var(--c-fill) 45%, transparent)" }}
        >
          <span className="inline-flex items-center gap-1">
            <Keycap>↑</Keycap>
            <Keycap>↓</Keycap>
            Mover
          </span>
          <span aria-hidden="true">·</span>
          <span className="inline-flex items-center gap-1">
            <Keycap>↵</Keycap>
            Executar
          </span>
          <span aria-hidden="true">·</span>
          <span className="inline-flex items-center gap-1">
            <Keycap>Esc</Keycap>
            Fechar
          </span>
          <span className="ml-auto inline-flex items-center gap-1">
            <Keycap>{isApple ? "⌘K" : "Ctrl K"}</Keycap>
            Abrir painel
          </span>
        </div>
      </div>
    </div>
  );
}
