export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "-";
  return value.replace("T", " ").slice(0, 19);
}

export function formatShortTime(value: string | null | undefined): string {
  if (!value) return "-";
  return value.replace("T", " ").slice(11, 19);
}

export function formatNumber(val: number | null | undefined, digits = 3): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "-";
  return val.toFixed(digits);
}

export function formatSignedPct(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "-";
  const sign = val > 0 ? "+" : "";
  return `${sign}${val.toFixed(digits)}%`;
}

export function pctColorClass(val: number | null | undefined): string {
  if (val === null || val === undefined || val === 0) return "text-slate-500 dark:text-slate-400";
  return val > 0 ? "text-rose-600 dark:text-rose-400" : "text-emerald-600 dark:text-emerald-400";
}

export function iopvSourceLabel(src: string | null | undefined): { label: string; tone: string } {
  switch (src) {
    case "jisilu":
      return { label: "集思录", tone: "bg-sky-500/15 text-sky-600 dark:text-sky-300 border-sky-500/30" };
    case "eastmoney":
      return { label: "东财", tone: "bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 border-indigo-500/30" };
    case "sina_iopv":
      return { label: "新浪IOPV", tone: "bg-cyan-500/15 text-cyan-600 dark:text-cyan-300 border-cyan-500/30" };
    case "tencent_iopv":
      return { label: "腾讯IOPV", tone: "bg-teal-500/15 text-teal-600 dark:text-teal-300 border-teal-500/30" };
    case "manual_fallback":
      return { label: "人工兜底", tone: "bg-amber-500/15 text-amber-600 dark:text-amber-300 border-amber-500/30" };
    default:
      return { label: src || "待抓取", tone: "bg-slate-500/15 text-slate-500 dark:text-slate-400 border-slate-500/30" };
  }
}
