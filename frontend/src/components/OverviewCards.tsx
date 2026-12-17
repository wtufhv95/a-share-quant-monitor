import React from "react";
import { Activity, BellRing, Clock, Layers } from "lucide-react";
import type { DashboardSummary } from "../types";
import { formatShortTime } from "../utils/format";

interface Props {
  summary: DashboardSummary | null;
}

export const OverviewCards: React.FC<Props> = ({ summary }) => {
  const totalMonitors = summary ? summary.etf_count + summary.price_count + summary.rsi_count : 0;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium text-slate-500 dark:text-slate-400">A股交易时段</span>
          <Clock className="w-4 h-4 text-sky-500" />
        </div>
        <div className="mt-2 flex items-center gap-2">
          <span
            className={`inline-block w-2.5 h-2.5 rounded-full ${
              summary?.is_trading_session
                ? "bg-emerald-500 animate-pulse"
                : summary?.ignore_trading_hours
                  ? "bg-amber-500 animate-pulse"
                  : "bg-slate-400"
            }`}
          />
          <span className="text-base font-semibold tracking-tight">
            {summary?.trading_session_label || "加载中..."}
          </span>
        </div>
        <div className="mt-1.5 text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
          北京时间 {summary?.server_time || "-"}
          {summary?.ignore_trading_hours && (
            <span className="ml-2 px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-600 dark:text-amber-300 font-sans">
              强制轮询开启
            </span>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium text-slate-500 dark:text-slate-400">活跃监控标的</span>
          <Layers className="w-4 h-4 text-indigo-500" />
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold font-mono tabular-nums">{totalMonitors}</span>
          {summary && summary.locked_count > 0 && (
            <span className="text-xs px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-600 dark:text-amber-300">
              {summary.locked_count} 项已锁定
            </span>
          )}
        </div>
        <div className="mt-1.5 text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
          ETF {summary?.etf_count ?? 0} · MA120 {summary?.price_count ?? 0} · RSI {summary?.rsi_count ?? 0}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium text-slate-500 dark:text-slate-400">24h MagicPush 推送</span>
          <BellRing className="w-4 h-4 text-emerald-500" />
        </div>
        <div className="mt-2 flex items-baseline gap-3 font-mono tabular-nums">
          <span className="text-2xl font-bold text-emerald-600 dark:text-emerald-400">
            {summary?.push_success_24h ?? 0}
          </span>
          <span className="text-xs text-slate-400">成功</span>
          <span
            className={`text-lg font-semibold ${
              (summary?.push_failed_24h ?? 0) > 0
                ? "text-rose-600 dark:text-rose-400"
                : "text-slate-400"
            }`}
          >
            {summary?.push_failed_24h ?? 0}
          </span>
          <span className="text-xs text-slate-400">失败</span>
        </div>
        <div className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">三路独立通道防 400 清洗</div>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium text-slate-500 dark:text-slate-400">最近调度心跳</span>
          <Activity className="w-4 h-4 text-rose-500" />
        </div>
        <div className="mt-2 text-sm font-mono tabular-nums font-semibold">
          {summary?.last_heartbeat_at ? formatShortTime(summary.last_heartbeat_at) : "等待首轮心跳"}
        </div>
        <div
          className="mt-1.5 text-xs text-slate-500 dark:text-slate-400 truncate"
          title={summary?.last_heartbeat_msg || ""}
        >
          {summary?.last_heartbeat_msg || "尚无运行记录"}
        </div>
      </div>
    </div>
  );
};
