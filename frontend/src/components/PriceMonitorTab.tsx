import React, { useState } from "react";
import { AlertTriangle, Check, Edit3, Plus, RefreshCw, RotateCcw, Search, Trash2, TrendingDown } from "lucide-react";
import { api } from "../api/client";
import type { CooldownMode, PriceMonitor, SymbolLookup } from "../types";
import { formatNumber, formatShortTime, formatSignedPct, pctColorClass } from "../utils/format";
import { CooldownBadge } from "./CooldownBadge";

interface Props {
  items: PriceMonitor[];
  onRefreshData: () => Promise<void>;
}

export const PriceMonitorTab: React.FC<Props> = ({ items, onRefreshData }) => {
  const [code, setCode] = useState("");
  const [lookup, setLookup] = useState<SymbolLookup | null>(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [ratioThreshold, setRatioThreshold] = useState("0.88");
  const [cooldownMode, setCooldownMode] = useState<CooldownMode>("cooldown");
  const [cooldownMinutes, setCooldownMinutes] = useState("60");
  const [submitting, setSubmitting] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [editing, setEditing] = useState<PriceMonitor | null>(null);
  const [editRatio, setEditRatio] = useState("0.88");
  const [editCooldownMode, setEditCooldownMode] = useState<CooldownMode>("cooldown");
  const [editCooldownMin, setEditCooldownMin] = useState("60");

  const handleLookup = async (rawCode: string) => {
    const clean = rawCode.trim();
    if (!clean) return;
    setLookupLoading(true);
    setError(null);
    try {
      const ratio = Number(ratioThreshold) || 0.88;
      const res = await api.lookupSymbol(clean, { withMa120: true, ratio });
      setLookup(res);
    } catch (e) {
      setLookup(null);
      setError(e instanceof Error ? e.message : "代码查询失败");
    } finally {
      setLookupLoading(false);
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.createPrice({
        code: code.trim(),
        ma_period: 120,
        ma_ratio_threshold: Number(ratioThreshold) || 0.88,
        cooldown_mode: cooldownMode,
        cooldown_minutes: Number(cooldownMinutes) || 60,
      });
      setCode("");
      setLookup(null);
      await onRefreshData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "添加失败");
    } finally {
      setSubmitting(false);
    }
  };

  const openEdit = (item: PriceMonitor) => {
    setEditing(item);
    setEditRatio(String(item.ma_ratio_threshold ?? 0.88));
    setEditCooldownMode(item.cooldown_mode);
    setEditCooldownMin(String(item.cooldown_minutes));
  };

  const handleSaveEdit = async () => {
    if (!editing) return;
    setError(null);
    try {
      await api.updatePrice(editing.id, {
        ma_ratio_threshold: Number(editRatio) || 0.88,
        cooldown_mode: editCooldownMode,
        cooldown_minutes: Number(editCooldownMin) || 60,
      });
      setEditing(null);
      await onRefreshData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "更新失败");
    }
  };

  const handleRefreshModule = async () => {
    setRefreshing(true);
    try {
      await api.refreshPrice();
      await onRefreshData();
    } finally {
      setRefreshing(false);
    }
  };

  const activeCooldownCount = items.filter((x) => x.is_locked || x.last_triggered_at).length;

  return (
    <div className="space-y-4">
      <form
        onSubmit={handleAdd}
        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-4 shadow-sm space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold">新增股价 MA120 跌破监控</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              盘中实时拼接当前价格计算日线 MA120 · 跌破 0.88 × MA120 时推送预警，增删标的自动复用同步至 RSI(6) 监控
            </p>
          </div>
          <div className="flex items-center gap-2">
            {activeCooldownCount > 0 && (
              <button
                type="button"
                onClick={async () => {
                  await api.resetAllPriceLocks();
                  await onRefreshData();
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-amber-500/15 text-amber-600 dark:text-amber-300 border border-amber-500/30 hover:bg-amber-500/25 transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                重置全部冷却 ({activeCooldownCount})
              </button>
            )}
            <button
              type="button"
              onClick={handleRefreshModule}
              disabled={refreshing}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin" : ""}`} />
              立即刷新 MA120
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 items-end">
          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">股票 / ETF 代码</label>
            <div className="flex gap-1">
              <input
                type="text"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                onBlur={() => code.trim().length >= 6 && handleLookup(code)}
                placeholder="如 600519 或 513500"
                required
                className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
              />
              <button
                type="button"
                onClick={() => handleLookup(code)}
                disabled={lookupLoading || !code.trim()}
                title="查询实时价与 MA120"
                className="px-2.5 py-1.5 rounded-lg bg-slate-200 dark:bg-slate-800 hover:bg-slate-300 dark:hover:bg-slate-700 text-xs"
              >
                <Search className={`w-3.5 h-3.5 ${lookupLoading ? "animate-pulse" : ""}`} />
              </button>
            </div>
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">
              触发比例 (默认 0.88 × MA120)
            </label>
            <input
              type="number"
              step="0.01"
              min="0.1"
              max="2.0"
              value={ratioThreshold}
              onChange={(e) => setRatioThreshold(e.target.value)}
              className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">自定义推送冷却时间</label>
            <div className="flex gap-1">
              <select
                value={cooldownMode}
                onChange={(e) => setCooldownMode(e.target.value as CooldownMode)}
                className="flex-1 px-2 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950"
              >
                <option value="cooldown">冷却 N 分钟</option>
                <option value="lock_once">触发一次锁定</option>
              </select>
              {cooldownMode === "cooldown" && (
                <input
                  type="number"
                  min={1}
                  value={cooldownMinutes}
                  onChange={(e) => setCooldownMinutes(e.target.value)}
                  title="自定义冷却分钟数"
                  className="w-20 px-2 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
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

        {lookup && (
          <div className="text-xs px-3 py-2 rounded-lg bg-sky-500/10 border border-sky-500/20 flex flex-wrap gap-x-4 gap-y-1 font-mono">
            <span className="font-sans font-medium text-sky-600 dark:text-sky-300">
              {lookup.name} ({lookup.symbol})
            </span>
            <span>最新价: {formatNumber(lookup.price, 3)}</span>
            <span className={pctColorClass(lookup.change_pct)}>{formatSignedPct(lookup.change_pct)}</span>
            {lookup.ma120 && (
              <>
                <span>MA120: {formatNumber(lookup.ma120, 3)}</span>
                <span className="text-emerald-600 dark:text-emerald-400">
                  触发线({ratioThreshold || "0.88"}×MA120):{" "}
                  {formatNumber(lookup.ma120 * (Number(ratioThreshold) || 0.88), 3)}
                </span>
              </>
            )}
          </div>
        )}
        {error && <div className="text-xs text-rose-500 font-medium">{error}</div>}
      </form>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-100/80 dark:bg-slate-800/70 text-xs text-slate-600 dark:text-slate-300 uppercase">
              <tr>
                <th className="px-4 py-3">标的</th>
                <th className="px-4 py-3 text-right">最新价 / 涨跌</th>
                <th className="px-4 py-3 text-right">日线 MA120</th>
                <th className="px-4 py-3 text-right">跌破触发线</th>
                <th className="px-4 py-3 text-right">相对 MA120 偏离</th>
                <th className="px-4 py-3">冷却状态</th>
                <th className="px-4 py-3 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                    暂无 MA120 监控标的，可在上方输入 6 位代码添加
                  </td>
                </tr>
              ) : (
                items.map((item) => {
                  const ratioNow =
                    item.last_price && item.last_ma120 && item.last_ma120 > 0
                      ? item.last_price / item.last_ma120
                      : null;
                  const triggeredNow =
                    item.last_price !== null &&
                    item.last_trigger_price !== null &&
                    item.last_price <= item.last_trigger_price;

                  return (
                    <tr
                      key={item.id}
                      className={`hover:bg-slate-50/70 dark:hover:bg-slate-800/40 ${
                        !item.enabled ? "opacity-50" : ""
                      }`}
                    >
                      <td className="px-4 py-3">
                        <div className="font-medium">{item.name}</div>
                        <div className="text-xs text-slate-500 font-mono">
                          {item.symbol} · {formatShortTime(item.last_updated_at)}
                        </div>
                        {item.last_status === "error" && item.last_error && (
                          <div className="mt-0.5 text-[11px] text-rose-500 flex items-center gap-1">
                            <AlertTriangle className="w-3 h-3 shrink-0" />
                            <span className="truncate max-w-[200px]" title={item.last_error}>
                              {item.last_error}
                            </span>
                          </div>
                        )}
                      </td>

                      <td className="px-4 py-3 text-right font-mono tabular-nums">
                        <div className="font-semibold">{formatNumber(item.last_price, 3)}</div>
                        <div className={`text-xs ${pctColorClass(item.last_change_pct)}`}>
                          {formatSignedPct(item.last_change_pct)}
                        </div>
                      </td>

                      <td className="px-4 py-3 text-right font-mono tabular-nums">
                        <div className="font-medium">{formatNumber(item.last_ma120, 3)}</div>
                        <div className="text-[10px] text-slate-400 font-sans">
                          {item.last_kline_source === "tencent_kline"
                            ? "腾讯日线"
                            : item.last_kline_source === "eastmoney_kline"
                              ? "东财日线"
                              : "MA120"}
                        </div>
                      </td>

                      <td className="px-4 py-3 text-right font-mono tabular-nums">
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium ${
                            triggeredNow
                              ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                              : "bg-slate-200/70 dark:bg-slate-800 text-slate-700 dark:text-slate-300"
                          }`}
                        >
                          <TrendingDown className="w-3 h-3" />
                          &le; {formatNumber(item.last_trigger_price, 3)}
                        </span>
                        <div className="text-[10px] text-slate-400 mt-0.5">
                          {(item.ma_ratio_threshold ?? 0.88).toFixed(2)} × MA{item.ma_period ?? 120}
                        </div>
                      </td>

                      <td className="px-4 py-3 text-right font-mono tabular-nums">
                        <div className={`font-semibold ${pctColorClass(item.last_ma_diff_pct)}`}>
                          {formatSignedPct(item.last_ma_diff_pct)}
                        </div>
                        <div className="text-[11px] text-slate-400">
                          {ratioNow !== null ? `比值 ${ratioNow.toFixed(3)}x` : "-"}
                        </div>
                      </td>

                      <td className="px-4 py-3">
                        <CooldownBadge
                          isLocked={item.is_locked}
                          cooldownMode={item.cooldown_mode}
                          cooldownMinutes={item.cooldown_minutes}
                          lastTriggeredAt={item.last_triggered_at}
                          onUnlock={async () => {
                            await api.resetPriceLock(item.id);
                            await onRefreshData();
                          }}
                        />
                      </td>

                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={async () => {
                              await api.updatePrice(item.id, { enabled: !item.enabled });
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
                            title="编辑比例与冷却时间"
                            className="p-1.5 rounded hover:bg-slate-200 dark:hover:bg-slate-800 text-slate-500"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await api.deletePrice(item.id);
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
              编辑 MA120 监控 · {editing.name} ({editing.code})
            </h4>
            <div>
              <label className="block text-xs text-slate-500 mb-1">
                触发比例（默认 0.88，即跌破 0.88 × MA120 时推送）
              </label>
              <input
                type="number"
                step="0.01"
                min="0.1"
                max="2.0"
                value={editRatio}
                onChange={(e) => setEditRatio(e.target.value)}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm"
              />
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
                <label className="block text-xs text-slate-500 mb-1">自定义冷却分钟数</label>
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
