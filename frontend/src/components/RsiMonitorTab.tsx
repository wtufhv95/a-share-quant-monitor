import React, { useState } from "react";
import { AlertTriangle, Check, Edit3, Link2, Plus, RefreshCw, RotateCcw, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { CooldownMode, RsiMonitor, TimeframeType } from "../types";
import { formatNumber, formatShortTime, formatSignedPct, pctColorClass } from "../utils/format";
import { CooldownBadge } from "./CooldownBadge";

interface Props {
  items: RsiMonitor[];
  onRefreshData: () => Promise<void>;
}

const TF_LABEL: Record<TimeframeType, string> = {
  "1d": "日线 1D",
  "60m": "60分钟",
  "15m": "15分钟",
};

export const RsiMonitorTab: React.FC<Props> = ({ items, onRefreshData }) => {
  const [code, setCode] = useState("");
  const [timeframe, setTimeframe] = useState<TimeframeType>("1d");
  const [oversold, setOversold] = useState("20");
  const [overbought, setOverbought] = useState("80");
  const [cooldownMode, setCooldownMode] = useState<CooldownMode>("cooldown");
  const [cooldownMinutes, setCooldownMinutes] = useState("60");
  const [submitting, setSubmitting] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [syncNotice, setSyncNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [editing, setEditing] = useState<RsiMonitor | null>(null);
  const [editTf, setEditTf] = useState<TimeframeType>("1d");
  const [editOversold, setEditOversold] = useState("");
  const [editOverbought, setEditOverbought] = useState("");
  const [editCooldownMode, setEditCooldownMode] = useState<CooldownMode>("cooldown");
  const [editCooldownMin, setEditCooldownMin] = useState("60");

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.createRsi({
        code: code.trim(),
        timeframe,
        oversold_threshold: oversold.trim() ? Number(oversold) : null,
        overbought_threshold: overbought.trim() ? Number(overbought) : null,
        cooldown_mode: cooldownMode,
        cooldown_minutes: Number(cooldownMinutes) || 60,
      });
      setCode("");
      await onRefreshData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "添加失败");
    } finally {
      setSubmitting(false);
    }
  };

  const openEdit = (item: RsiMonitor) => {
    setEditing(item);
    setEditTf(item.timeframe);
    setEditOversold(item.oversold_threshold !== null ? String(item.oversold_threshold) : "");
    setEditOverbought(item.overbought_threshold !== null ? String(item.overbought_threshold) : "");
    setEditCooldownMode(item.cooldown_mode);
    setEditCooldownMin(String(item.cooldown_minutes));
  };

  const handleSaveEdit = async () => {
    if (!editing) return;
    setError(null);
    try {
      await api.updateRsi(editing.id, {
        timeframe: editTf,
        oversold_threshold: editOversold.trim() ? Number(editOversold) : null,
        overbought_threshold: editOverbought.trim() ? Number(editOverbought) : null,
        cooldown_mode: editCooldownMode,
        cooldown_minutes: Number(editCooldownMin) || 60,
      });
      setEditing(null);
      await onRefreshData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "修改失败");
    }
  };

  const handleRefreshModule = async () => {
    setRefreshing(true);
    try {
      await api.refreshRsi();
      await onRefreshData();
    } finally {
      setRefreshing(false);
    }
  };

  const handleSyncFromMa120 = async () => {
    setSyncing(true);
    setSyncNotice(null);
    setError(null);
    try {
      const res = await api.syncRsiFromMa120();
      setSyncNotice(res.added > 0 ? `已从 MA120 监控同步新增 ${res.added} 只标的` : "当前已与 MA120 监控股票池完全同步");
      await onRefreshData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "同步失败");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleAdd}
        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-4 shadow-sm space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold">股票 RSI(6) 实时技术指标监控</h3>
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-sky-500/15 text-sky-600 dark:text-sky-300 border border-sky-500/30">
                <Link2 className="w-3 h-3" />
                已自动复用 MA120 监控股票池
              </span>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              在「MA120 监控」增删股票将自动同步至本列表（默认日线 1d，超卖&le;20 / 超买&ge;80）；也可在此补充 60m/15m 周期或独立修改规则
            </p>
          </div>
          <div className="flex items-center gap-2">
            {items.some((x) => x.is_locked || x.last_triggered_at) && (
              <button
                type="button"
                onClick={async () => {
                  await api.resetAllRsiLocks();
                  await onRefreshData();
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-amber-500/15 text-amber-600 dark:text-amber-300 border border-amber-500/30 hover:bg-amber-500/25 transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                重置全部冷却 ({items.filter((x) => x.is_locked || x.last_triggered_at).length})
              </button>
            )}
            <button
              type="button"
              onClick={handleSyncFromMa120}
              disabled={syncing}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-sky-500/15 text-sky-600 dark:text-sky-300 border border-sky-500/30 hover:bg-sky-500/25 transition-colors disabled:opacity-50"
            >
              <Link2 className={`w-3.5 h-3.5 ${syncing ? "animate-pulse" : ""}`} />
              从 MA120 同步
            </button>
            <button
              type="button"
              onClick={handleRefreshModule}
              disabled={refreshing}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin" : ""}`} />
              立即刷新 RSI(6)
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5 items-end">
          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">股票代码</label>
            <input
              type="text"
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="如 600519"
              required
              className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">K线周期</label>
            <select
              value={timeframe}
              onChange={(e) => setTimeframe(e.target.value as TimeframeType)}
              className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
            >
              <option value="1d">日线 (1d)</option>
              <option value="60m">60 分钟 (60m)</option>
              <option value="15m">15 分钟 (15m)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">超卖阈值 &le;</label>
            <input
              type="number"
              step="0.5"
              value={oversold}
              onChange={(e) => setOversold(e.target.value)}
              placeholder="如 20 (可留空)"
              className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">超买阈值 &ge;</label>
            <input
              type="number"
              step="0.5"
              value={overbought}
              onChange={(e) => setOverbought(e.target.value)}
              placeholder="如 80 (可留空)"
              className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">冷却策略</label>
            <div className="flex gap-1">
              <select
                value={cooldownMode}
                onChange={(e) => setCooldownMode(e.target.value as CooldownMode)}
                className="flex-1 px-2 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              >
                <option value="cooldown">冷却N分钟</option>
                <option value="lock_once">触发一次锁定</option>
              </select>
              {cooldownMode === "cooldown" && (
                <input
                  type="number"
                  min={1}
                  value={cooldownMinutes}
                  onChange={(e) => setCooldownMinutes(e.target.value)}
                  className="w-16 px-2 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                />
              )}
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center justify-center gap-1 px-4 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium transition-colors disabled:opacity-50"
          >
            <Plus className="w-4 h-4" />
            添加监控
          </button>
        </div>
        {syncNotice && <div className="text-xs text-emerald-500 font-medium">{syncNotice}</div>}
        {error && <div className="text-xs text-rose-500 font-medium">{error}</div>}
      </form>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-100/80 dark:bg-slate-800/70 text-xs text-slate-600 dark:text-slate-300 uppercase">
              <tr>
                <th className="px-4 py-3">股票标的</th>
                <th className="px-4 py-3">周期</th>
                <th className="px-4 py-3 text-right">最新价 / 涨跌</th>
                <th className="px-4 py-3">实时 RSI(6)</th>
                <th className="px-4 py-3">超卖 / 超买阈值</th>
                <th className="px-4 py-3">冷却状态</th>
                <th className="px-4 py-3 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                    暂无 RSI(6) 监控标的
                  </td>
                </tr>
              ) : (
                items.map((item) => {
                  const rsi = item.last_rsi6;
                  const isOversold =
                    rsi !== null && item.oversold_threshold !== null && rsi <= item.oversold_threshold;
                  const isOverbought =
                    rsi !== null && item.overbought_threshold !== null && rsi >= item.overbought_threshold;

                  return (
                    <tr
                      key={item.id}
                      className={`hover:bg-slate-50/70 dark:hover:bg-slate-800/40 ${
                        !item.enabled ? "opacity-50" : ""
                      }`}
                    >
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-1.5 font-medium">
                          <span>{item.name}</span>
                          {item.synced_from_ma120 && (
                            <span className="px-1.5 py-0.5 text-[10px] rounded bg-sky-500/15 text-sky-600 dark:text-sky-300 border border-sky-500/30">
                              复用MA120
                            </span>
                          )}
                        </div>
                        <div className="text-xs text-slate-500 font-mono">
                          {item.symbol} · {formatShortTime(item.last_updated_at)}
                        </div>
                        {item.last_status === "error" && item.last_error && (
                          <div className="text-[11px] text-rose-500 flex items-center gap-1 mt-0.5">
                            <AlertTriangle className="w-3 h-3 shrink-0" />
                            <span className="truncate max-w-[180px]" title={item.last_error}>
                              {item.last_error}
                            </span>
                          </div>
                        )}
                      </td>

                      <td className="px-4 py-3">
                        <span className="px-2 py-0.5 rounded text-xs font-medium bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 border border-indigo-500/30">
                          {TF_LABEL[item.timeframe]}
                        </span>
                      </td>

                      <td className="px-4 py-3 text-right font-mono tabular-nums">
                        <div className="font-semibold">{formatNumber(item.last_price, 2)}</div>
                        <div className={`text-xs ${pctColorClass(item.last_change_pct)}`}>
                          {formatSignedPct(item.last_change_pct)}
                        </div>
                      </td>

                      <td className="px-4 py-3 min-w-[160px]">
                        <div className="flex items-center justify-between font-mono tabular-nums mb-1">
                          <span
                            className={`text-base font-bold ${
                              isOverbought
                                ? "text-rose-500"
                                : isOversold
                                  ? "text-emerald-500"
                                  : ""
                            }`}
                          >
                            {rsi !== null ? rsi.toFixed(2) : "-"}
                          </span>
                          <span className="text-[10px] text-slate-400 font-sans">
                            {item.last_kline_source === "tencent_kline"
                              ? "腾讯K线"
                              : item.last_kline_source === "eastmoney_kline"
                                ? "东财K线"
                                : ""}
                          </span>
                        </div>
                        <div className="w-full h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                          <div
                            className={`h-full transition-all ${
                              isOverbought
                                ? "bg-rose-500"
                                : isOversold
                                  ? "bg-emerald-500"
                                  : "bg-sky-500"
                            }`}
                            style={{ width: `${Math.max(0, Math.min(100, rsi ?? 0))}%` }}
                          />
                        </div>
                      </td>

                      <td className="px-4 py-3 text-xs font-mono tabular-nums">
                        {item.oversold_threshold !== null && (
                          <div className="text-emerald-500">超卖 &le; {item.oversold_threshold}</div>
                        )}
                        {item.overbought_threshold !== null && (
                          <div className="text-rose-500">超买 &ge; {item.overbought_threshold}</div>
                        )}
                      </td>

                      <td className="px-4 py-3">
                        <CooldownBadge
                          isLocked={item.is_locked}
                          cooldownMode={item.cooldown_mode}
                          cooldownMinutes={item.cooldown_minutes}
                          lastTriggeredAt={item.last_triggered_at}
                          onUnlock={async () => {
                            await api.resetRsiLock(item.id);
                            await onRefreshData();
                          }}
                        />
                      </td>

                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={async () => {
                              await api.updateRsi(item.id, { enabled: !item.enabled });
                              await onRefreshData();
                            }}
                            className={`px-2 py-1 rounded text-xs font-medium ${
                              item.enabled
                                ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300"
                                : "bg-slate-200 dark:bg-slate-800 text-slate-500"
                            }`}
                          >
                            {item.enabled ? "运行" : "暂停"}
                          </button>
                          <button
                            type="button"
                            onClick={() => openEdit(item)}
                            className="p-1.5 rounded hover:bg-slate-200 dark:hover:bg-slate-800 text-slate-500"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await api.deleteRsi(item.id);
                              await onRefreshData();
                            }}
                            className="p-1.5 rounded hover:bg-rose-500/15 text-rose-500"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {editing && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 space-y-4 shadow-xl">
            <h4 className="font-semibold text-base">
              编辑 RSI(6) 监控 · {editing.name} ({editing.code})
            </h4>
            <div>
              <label className="block text-xs text-slate-500 mb-1">K 线周期</label>
              <select
                value={editTf}
                onChange={(e) => setEditTf(e.target.value as TimeframeType)}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm"
              >
                <option value="1d">日线 (1d)</option>
                <option value="60m">60 分钟 (60m)</option>
                <option value="15m">15 分钟 (15m)</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-500 mb-1">超卖阈值 &le;</label>
                <input
                  type="number"
                  step="0.5"
                  value={editOversold}
                  onChange={(e) => setEditOversold(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-500 mb-1">超买阈值 &ge;</label>
                <input
                  type="number"
                  step="0.5"
                  value={editOverbought}
                  onChange={(e) => setEditOverbought(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm"
                />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-500 mb-1">冷却模式</label>
                <select
                  value={editCooldownMode}
                  onChange={(e) => setEditCooldownMode(e.target.value as CooldownMode)}
                  className="w-full px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 text-sm"
                >
                  <option value="cooldown">冷却 N 分钟</option>
                  <option value="lock_once">触发一次后锁定</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-500 mb-1">冷却分钟数</label>
                <input
                  type="number"
                  min={1}
                  disabled={editCooldownMode !== "cooldown"}
                  value={editCooldownMin}
                  onChange={(e) => setEditCooldownMin(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm disabled:opacity-40"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="px-4 py-1.5 rounded-lg text-sm border border-slate-300 dark:border-slate-700"
              >
                取消
              </button>
              <button
                type="button"
                onClick={handleSaveEdit}
                className="inline-flex items-center gap-1 px-4 py-1.5 rounded-lg text-sm bg-sky-600 hover:bg-sky-500 text-white font-medium"
              >
                <Check className="w-4 h-4" /> 保存修改
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
