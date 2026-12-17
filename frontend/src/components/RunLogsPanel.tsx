import React, { useEffect, useState } from "react";
import { Pause, Play, RefreshCw, Terminal } from "lucide-react";
import { api } from "../api/client";
import type { RunLog } from "../types";
import { formatDateTime } from "../utils/format";

interface Props {
  compact?: boolean;
}

export const RunLogsPanel: React.FC<Props> = ({ compact = false }) => {
  const [logs, setLogs] = useState<RunLog[]>([]);
  const [autoPoll, setAutoPoll] = useState(true);
  const [jobType, setJobType] = useState("");
  const [level, setLevel] = useState("");

  const fetchLogs = async () => {
    try {
      const data = await api.listRunLogs({
        limit: compact ? 25 : 150,
        job_type: jobType || undefined,
        level: level || undefined,
      });
      setLogs(data);
    } catch {
      // Handled silently on background polling
    }
  };

  useEffect(() => {
    fetchLogs();
  }, [jobType, level, compact]);

  useEffect(() => {
    if (!autoPoll) return;
    const timer = setInterval(fetchLogs, 4000);
    return () => clearInterval(timer);
  }, [autoPoll, jobType, level, compact]);

  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 shadow-sm overflow-hidden">
      <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Terminal className="w-4 h-4 text-sky-500" />
          <span className="text-sm font-semibold">
            {compact ? "实时心跳与运行日志（每4秒自动刷新）" : "完整系统心跳与抓取日志"}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!compact && (
            <>
              <select
                value={jobType}
                onChange={(e) => setJobType(e.target.value)}
                className="px-2.5 py-1 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              >
                <option value="">全部任务</option>
                <option value="etf">ETF 溢价</option>
                <option value="price">MA120 监控</option>
                <option value="rsi">RSI(6)</option>
                <option value="scheduler">调度器</option>
              </select>
              <select
                value={level}
                onChange={(e) => setLevel(e.target.value)}
                className="px-2.5 py-1 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              >
                <option value="">全部级别</option>
                <option value="INFO">INFO</option>
                <option value="WARN">WARN</option>
                <option value="ERROR">ERROR</option>
              </select>
            </>
          )}

          <button
            type="button"
            onClick={() => setAutoPoll((v) => !v)}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium border ${
              autoPoll
                ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-600 dark:text-emerald-300"
                : "border-slate-300 dark:border-slate-700 text-slate-500"
            }`}
          >
            {autoPoll ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
            {autoPoll ? "轮询中" : "已暂停"}
          </button>

          <button
            type="button"
            onClick={fetchLogs}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <RefreshCw className="w-3 h-3" />
            刷新
          </button>
        </div>
      </div>

      <div
        className={`overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/70 font-mono text-xs ${
          compact ? "max-h-56" : "max-h-[560px]"
        }`}
      >
        {logs.length === 0 ? (
          <div className="px-4 py-8 text-center text-slate-400 font-sans">暂无运行日志</div>
        ) : (
          logs.map((log) => (
            <div
              key={log.id}
              className="px-4 py-2 flex flex-col sm:flex-row sm:items-center gap-1 sm:gap-3 hover:bg-slate-50 dark:hover:bg-slate-800/30"
            >
              <span className="text-slate-400 shrink-0 tabular-nums">
                {formatDateTime(log.created_at)}
              </span>
              <span
                className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-semibold w-fit shrink-0 ${
                  log.level === "ERROR"
                    ? "bg-rose-500/15 text-rose-500"
                    : log.level === "WARN"
                      ? "bg-amber-500/15 text-amber-500"
                      : "bg-sky-500/15 text-sky-500"
                }`}
              >
                {log.level}
              </span>
              <span className="text-indigo-500 dark:text-indigo-300 shrink-0 uppercase">
                [{log.job_type}]
              </span>
              <span className="flex-1 text-slate-700 dark:text-slate-200 font-sans break-all">
                {log.message}
              </span>
              {log.duration_ms !== null && (
                <span className="text-slate-400 shrink-0 tabular-nums">{log.duration_ms}ms</span>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
};
