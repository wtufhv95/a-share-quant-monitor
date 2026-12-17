import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "../api/client";
import type { PushLog } from "../types";
import { formatDateTime } from "../utils/format";

export const PushHistoryTab: React.FC = () => {
  const [logs, setLogs] = useState<PushLog[]>([]);
  const [channelFilter, setChannelFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const data = await api.listPushLogs({
        limit: 150,
        channel_key: channelFilter || undefined,
        status: statusFilter || undefined,
      });
      setLogs(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [channelFilter, statusFilter]);

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={channelFilter}
            onChange={(e) => setChannelFilter(e.target.value)}
            className="px-3 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
          >
            <option value="">全部推送通道</option>
            <option value="etf_premium">通道1: ETF 溢价预警</option>
            <option value="price_alert">通道2: MA120 股价预警</option>
            <option value="rsi_signal">通道3: RSI(6) 信号预警</option>
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-3 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
          >
            <option value="">全部发送状态</option>
            <option value="success">发送成功</option>
            <option value="failed">发送失败</option>
          </select>
        </div>

        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          刷新记录
        </button>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-100/80 dark:bg-slate-800/70 text-xs text-slate-600 dark:text-slate-300 uppercase">
              <tr>
                <th className="px-4 py-3">发送时间</th>
                <th className="px-4 py-3">通道 / 类型</th>
                <th className="px-4 py-3">标题与内容</th>
                <th className="px-4 py-3">结果</th>
                <th className="px-4 py-3 text-right">耗时</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-10 text-center text-slate-400">
                    暂无 MagicPush 推送历史记录
                  </td>
                </tr>
              ) : (
                logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 align-top">
                    <td className="px-4 py-3 text-xs font-mono whitespace-nowrap text-slate-500">
                      {formatDateTime(log.created_at)}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <div className="font-mono font-medium">{log.channel_key}</div>
                      <div className="text-slate-500">{log.symbol || log.monitor_type}</div>
                    </td>
                    <td className="px-4 py-3 max-w-md">
                      <div className="font-medium text-xs mb-1">{log.title}</div>
                      <pre className="text-[11px] text-slate-500 dark:text-slate-400 whitespace-pre-wrap font-sans leading-relaxed">
                        {log.content}
                      </pre>
                      {log.error_message && (
                        <div className="mt-1 text-[11px] text-rose-500 break-all">
                          错误: {log.error_message}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs whitespace-nowrap">
                      <span
                        className={`inline-block px-2 py-0.5 rounded font-medium ${
                          log.status === "success"
                            ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300"
                            : "bg-rose-500/15 text-rose-600 dark:text-rose-300"
                        }`}
                      >
                        {log.status === "success" ? "成功" : "失败"}
                        {log.http_status ? ` (${log.http_status})` : ""}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right text-xs font-mono tabular-nums text-slate-500">
                      {log.duration_ms !== null ? `${log.duration_ms}ms` : "-"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
