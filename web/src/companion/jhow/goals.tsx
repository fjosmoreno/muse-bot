/*
 * Ported from nanoJhow (vendor/nanojhow-web/web/src/goals.tsx, GPL-3.0-or-later): the life
 * areas, the cadence spec ("weekly mon 09:00") and its words, the due-date line — in Chinese.
 */
import { Briefcase, Compass, GraduationCap, Heart, HeartHandshake, House, Palette, PiggyBank, Tag, Users } from "lucide-react";
import type { ReactNode } from "react";

import type { GoalCategory } from "../companion-api";

/** The name of a scheduled job that asks about a goal: the goal shows it, task lists leave it out. */
export const GOAL_CHECKIN_PREFIX = "Acompanhamento de metas:";

/** Life areas. Colors are Tailwind classes so the badge and the picker agree. */
export const CATEGORIES: Array<{ id: GoalCategory; label: string; icon: (p: { size: number }) => ReactNode; tone: string }> = [
  { id: "health", label: "Saúde", icon: (p) => <Heart {...p} />, tone: "bg-rose-500/10 text-rose-600 dark:text-rose-300" },
  { id: "finance", label: "Finanças", icon: (p) => <PiggyBank {...p} />, tone: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-300" },
  { id: "career", label: "Carreira", icon: (p) => <Briefcase {...p} />, tone: "bg-sky-500/10 text-sky-600 dark:text-sky-300" },
  { id: "learning", label: "Estudos", icon: (p) => <GraduationCap {...p} />, tone: "bg-violet-500/10 text-violet-600 dark:text-violet-300" },
  { id: "relationships", label: "Relacionamentos", icon: (p) => <HeartHandshake {...p} />, tone: "bg-pink-500/10 text-pink-600 dark:text-pink-300" },
  { id: "family", label: "Família", icon: (p) => <Users {...p} />, tone: "bg-amber-500/10 text-amber-600 dark:text-amber-300" },
  { id: "home", label: "Casa", icon: (p) => <House {...p} />, tone: "bg-orange-500/10 text-orange-600 dark:text-orange-300" },
  { id: "travel", label: "Deslocamento", icon: (p) => <Compass {...p} />, tone: "bg-cyan-500/10 text-cyan-600 dark:text-cyan-300" },
  { id: "creative", label: "Criação", icon: (p) => <Palette {...p} />, tone: "bg-fuchsia-500/10 text-fuchsia-600 dark:text-fuchsia-300" },
  { id: "other", label: "Outros", icon: (p) => <Tag {...p} />, tone: "bg-om-surface-2 text-om-muted" },
];

export function categoryOf(id: GoalCategory | null | undefined) {
  return CATEGORIES.find((c) => c.id === id) ?? null;
}

export const CADENCES = [
  { id: "", label: "Não lembrar" },
  { id: "daily", label: "Todos os dias" },
  { id: "weekdays", label: "Dias úteis" },
  { id: "weekly", label: "Toda semana" },
  { id: "monthly", label: "Todo mês" },
];
export const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const WEEKDAY_NAMES: Record<string, string> = { mon: "Segunda-feira", tue: "Terça-feira", wed: "Quarta-feira", thu: "Quinta-feira", fri: "Sexta-feira", sat: "Sábado", sun: "Domingo" };

/** "weekly mon 09:00" → parts, and back. */
export function splitCadence(spec: string | null | undefined): { cadence: string; anchor: string; time: string } {
  const m = /^(daily|weekdays|weekly|monthly)(?:\s+(\S+?))?(?:\s+(\d{1,2}:\d{2}))?$/.exec((spec ?? "").trim());
  if (!m) return { cadence: "", anchor: "", time: "09:00" };
  let anchor = m[2] ?? "";
  let time = m[3] ?? "09:00";
  if (anchor && /^\d{1,2}:\d{2}$/.test(anchor)) {
    time = anchor;
    anchor = "";
  }
  return { cadence: m[1], anchor, time: time.padStart(5, "0") };
}

export function joinCadence(cadence: string, anchor: string, time: string): string {
  if (!cadence) return "";
  return [cadence, anchor, time].filter(Boolean).join(" ");
}

export function weekdayName(short: string): string {
  return WEEKDAY_NAMES[short] ?? short;
}

/** "每天 08:00", "工作日 07:30", "每周一 09:00", "每月 1 日 09:00". */
export function describeCadence(spec: string | null | undefined): string {
  const { cadence, anchor, time } = splitCadence(spec);
  switch (cadence) {
    case "daily":
      return `Todos os dias ${time}`;
    case "weekdays":
      return `Dia útil ${time}`;
    case "weekly":
      return `A cada ${weekdayName(anchor || "mon")} ${time}`;
    case "monthly":
      return `Todo mês, dia ${anchor || 1}, ${time}`;
    default:
      return "";
  }
}

/** "今天到期", "还有 5 天", "12月31日前", "已过期 2 天". */
export function dueLabel(due: string | null | undefined): string {
  if (!due) return "";
  const d = new Date(`${due}T00:00:00`);
  const days = Math.round((d.getTime() - new Date().setHours(0, 0, 0, 0)) / 86_400_000);
  if (days < 0) return `Expirou há ${-days} dias`;
  if (days === 0) return "Vence hoje";
  if (days === 1) return "Vence amanhã";
  if (days <= 14) return `Faltam ${days} dias`;
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

const CRON_DAYS: Record<string, string> = { "0": "Domingo", "1": "Segunda-feira", "2": "Terça-feira", "3": "Quarta-feira", "4": "Quinta-feira", "5": "Sexta-feira", "6": "Sábado", "7": "Domingo" };

/** A scheduled job's cron line in words: "每天 08:00", "工作日 07:30", "每天 9/12/15 点", or the raw line. */
export function cronLabel(expr: string): string {
  const parts = expr.trim().split(/\s+/);
  if (parts.length !== 5) return `Agendado · ${expr}`;
  const [minute, hour, dom, month, dow] = parts;
  if (month !== "*" || !/^\d+$/.test(minute)) return `Agendado · ${expr}`;
  const at = /^\d+$/.test(hour)
    ? `${hour.padStart(2, "0")}:${minute.padStart(2, "0")}`
    : /^\d+(,\d+)+$/.test(hour)
      ? `${hour.split(",").join("/")} hora${minute === "0" ? "" : ` ${minute} minuto`}`
      : null;
  if (!at) return `Agendado · ${expr}`;
  if (dom === "*" && dow === "*") return `Todos os dias ${at}`;
  if (dom === "*" && dow === "1-5") return `Dia útil ${at}`;
  if (dom === "*" && CRON_DAYS[dow]) return `A cada ${CRON_DAYS[dow]} ${at}`;
  if (/^\d+$/.test(dom) && dow === "*") return `Todo mês, dia ${dom}, ${at}`;
  return `Agendado · ${expr}`;
}
