import { useId, useMemo, useState } from "react";
import { AlertCircle, Maximize2, ZoomIn, ZoomOut } from "lucide-react";

import { sanitizeSvgMarkup } from "@/companion/fileKinds";
import { useThemeValue } from "@/hooks/useTheme";
import { renderMermaidToSvg } from "@/lib/mermaid-svg";
import { cn } from "@/lib/utils";

export const MERMAID_MIN_ZOOM = 0.5;
export const MERMAID_MAX_ZOOM = 2.5;
export const MERMAID_ZOOM_STEP = 0.25;

function clampMermaidZoom(value: number): number {
  return Math.max(MERMAID_MIN_ZOOM, Math.min(MERMAID_MAX_ZOOM, Math.round(value * 100) / 100));
}

export interface MermaidDiagramProps {
  code: string;
  /** Show zoom / fit-to-window toolbar controls. */
  interactive?: boolean;
  className?: string;
}

/**
 * Lazy-loaded, zero-bloat offline Mermaid SVG diagram renderer with dark/light theme support,
 * defense-in-depth SVG sanitization, and interactive zoom / fit-to-window controls.
 */
export default function MermaidDiagram({ code, interactive = true, className }: MermaidDiagramProps) {
  const isDark = useThemeValue() === "dark";
  const rawId = useId();
  const safeDomId = useMemo(() => `jhow-mmd-${rawId.replace(/[^a-zA-Z0-9_-]/g, "")}`, [rawId]);
  const [zoom, setZoom] = useState(1);
  const [fitMode, setFitMode] = useState(true);

  const rendered = useMemo<{ svg: string | null; error: string | null }>(() => {
    try {
      const { svg } = renderMermaidToSvg(code, { dark: isDark, id: safeDomId });
      const clean = sanitizeSvgMarkup(svg);
      if (!clean) return { svg: null, error: "Não foi possível gerar uma saída vetorial de gráfico válida" };
      return { svg: clean, error: null };
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : String(err);
      return { svg: null, error: message || "Não foi possível interpretar o diagrama Mermaid" };
    }
  }, [code, isDark, safeDomId]);

  const zoomOut = () => {
    setFitMode(false);
    setZoom((z) => clampMermaidZoom(z - MERMAID_ZOOM_STEP));
  };
  const zoomIn = () => {
    setFitMode(false);
    setZoom((z) => clampMermaidZoom(z + MERMAID_ZOOM_STEP));
  };
  const fitWindow = () => {
    setFitMode(true);
    setZoom(1);
  };

  return (
    <div
      data-testid="mermaid-diagram"
      className={cn(
        "flex flex-col overflow-hidden rounded-2xl border border-border/60",
        isDark ? "bg-[#1a1512]" : "bg-white/95",
        className,
      )}
    >
      {interactive && (
        <div
          role="toolbar"
          aria-label={"Zoom do gráfico"}
          className="flex items-center justify-between gap-2 border-b border-border/50 px-3 py-1.5 text-xs"
        >
          <span className="font-medium text-muted-foreground">Gráfico Mermaid em tempo real</span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={zoomOut}
              disabled={!rendered.svg || zoom <= MERMAID_MIN_ZOOM}
              aria-label={"Reduzir gráfico"}
              title={"Reduzir"}
              className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-40"
            >
              <ZoomOut className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <span className="min-w-[44px] text-center text-[11.5px] tabular-nums text-muted-foreground">
              {fitMode ? "Ajustar" : `${Math.round(zoom * 100)}%`}
            </span>
            <button
              type="button"
              onClick={zoomIn}
              disabled={!rendered.svg || zoom >= MERMAID_MAX_ZOOM}
              aria-label={"Ampliar gráfico"}
              title={"Ampliar"}
              className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-40"
            >
              <ZoomIn className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              onClick={fitWindow}
              disabled={!rendered.svg}
              aria-label={"Ajustar à janela"}
              title={"Ajustar à janela"}
              className="inline-flex h-7 items-center gap-1 rounded-lg px-2 text-[11.5px] font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-40"
            >
              <Maximize2 className="h-3 w-3" aria-hidden="true" />
              Ajustar à janela
            </button>
          </div>
        </div>
      )}

      <div className="relative min-h-[160px] flex-1 overflow-auto p-4">
        {rendered.error ? (
          <div className="flex flex-col gap-2 rounded-xl border border-destructive/30 bg-destructive/5 p-3 text-xs" role="alert">
            <div className="flex items-center gap-1.5 font-medium text-destructive">
              <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Falha ao renderizar o gráfico:{rendered.error}</span>
            </div>
            <pre className="m-0 max-h-40 overflow-auto whitespace-pre-wrap rounded-lg bg-muted/40 p-2 font-mono text-[11.5px] text-foreground/80">
              {code}
            </pre>
          </div>
        ) : rendered.svg ? (
          <div
            data-testid="mermaid-svg-stage"
            data-zoom={zoom}
            data-fit={fitMode ? "true" : "false"}
            className={cn(
              "flex min-h-[140px] w-full items-center justify-center",
              fitMode && "[&_svg]:h-auto [&_svg]:max-w-full",
            )}
          >
            <div
              style={fitMode ? undefined : { transform: `scale(${zoom})`, transformOrigin: "top center" }}
              dangerouslySetInnerHTML={{ __html: rendered.svg }}
            />
          </div>
        ) : null}
      </div>
    </div>
  );
}
