import React, { useState } from "react";
import { AlertTriangle, Check, Edit3, Plus, RefreshCw, RotateCcw, Search, Trash2, Wrench } from "lucide-react";
import { api } from "../api/client";
import type { CooldownMode, EtfMonitor, SymbolLookup } from "../types";
import {
  formatNumber,
  formatShortTime,
  formatSignedPct,
  iopvSourceLabel,
  pctColorClass,
} from "../utils/format";
import { CooldownBadge } from "./CooldownBadge";

interface Props {
  items: EtfMonitor[];
  onRefreshData: () => Promise<void>;
}

export const EtfMonitorTab: React.FC<Props> = ({ items, onRefreshData }) => {
  const [code, setCode] = useState("");
  const [lookup, setLookup] = useState<SymbolLookup | null>(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [isQdii, setIsQdii] = useState(false);
  const [highThreshold, setHighThreshold] = useState("5.0");
  const [lowThreshold, setLowThreshold] = useState("");
  const [manualIopv, setManualIopv] = useState("");
  const [cooldownMode, setCooldownMode] = useState<CooldownMode>("cooldown");
  const [cooldownMinutes, setCooldownMinutes] = useState("60");
  const [submitting, setSubmitting] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [editingItem, setEditingItem] = useState<EtfMonitor | null>(null);
  const [editHigh, setEditHigh] = useState("");
  const [editLow, setEditLow] = useState("");
  const [editManualIopv, setEditManualIopv] = useState("");
  const [editCooldownMode, setEditCooldownMode] = useState<CooldownMode>("cooldown");
  const [editCooldownMin, setEditCooldownMin] = useState("60");

  const handleLookup = async (rawCode: string) => {
    const clean = rawCode.trim();
    if (!clean) return;
    setLookupLoading(true);
    setError(null);
    try {
      const res = await api.lookupSymbol(clean);
      setLookup(res);
      setIsQdii(res.is_qdii_hint);
    } catch (e) {
      setLookup(null);
      setError(e instanceof Error ? e.message : "查询失败");
    } finally {
      setLookupLoading(false);
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.createEtf({
        code: code.trim(),
        is_qdii: isQdii,
        high_premium_threshold: highThreshold.trim() ? Number(highThreshold) : null,
        low_premium_threshold: lowThreshold.trim() ? Number(lowThreshold) : null,
        manual_iopv: manualIopv.trim() ? Number(manualIopv) : null,
        cooldown_mode: cooldownMode,
        cooldown_minutes: Number(cooldownMinutes) || 60,
      });
      setCode("");
      setLookup(null);
      setManualIopv("");
      await onRefreshData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "添加失败");
    } finally {
      setSubmitting(false);
    }
  };

  const openEdit = (item: EtfMonitor) => {
    setEditingItem(item);
    setEditHigh(item.high_premium_threshold !== null ? String(item.high_premium_threshold) : "");
    setEditLow(item.low_premium_threshold !== null ? String(item.low_premium_threshold) : "");
    setEditManualIopv(item.manual_iopv !== null ? String(item.manual_iopv) : "");
    setEditCooldownMode(item.cooldown_mode);
    setEditCooldownMin(String(item.cooldown_minutes));
  };

  const handleSaveEdit = async () => {
    if (!editingItem) return;
    setError(null);
    try {
      await api.updateEtf(editingItem.id, {
        high_premium_threshold: editHigh.trim() ? Number(editHigh) : null,
        low_premium_threshold: editLow.trim() ? Number(editLow) : null,
        manual_iopv: editManualIopv.trim() ? Number(editManualIopv) : null,
        clear_manual_iopv: !editManualIopv.trim(),
        cooldown_mode: editCooldownMode,
        cooldown_minutes: Number(editCooldownMin) || 60,
      });
      setEditingItem(null);
      await onRefreshData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "更新失败");
    }
  };

  const handleRefreshModule = async () => {
    setRefreshing(true);
    try {
      await api.refreshEtf();
      await onRefreshData();
    } finally {
      setRefreshing(false);
    }
  };

  const activeCooldownCount = items.filter((x) => x.is_locked || x.last_triggered_at).length;

  return (
    <div className="space-y-4">
      {/* Add ETF Form */}
      <form
        onSubmit={handleAdd}
        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-4 shadow-sm space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold">新增 ETF 实时溢价率监控</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              公式: (最新价 - 实时IOPV) / 实时IOPV * 100 · 支持跨境 QDII (如 513500、159941) 及人工兜底净值
            </p>
          </div>
          <div className="flex items-center gap-2">
            {activeCooldownCount > 0 && (
              <button
                type="button"
                onClick={async () => {
                  await api.resetAllEtfLocks();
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
              立即刷新 ETF
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5 items-end">
          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">ETF 代码</label>
            <div className="flex gap-1">
              <input
                type="text"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                onBlur={() => code.trim().length >= 6 && handleLookup(code)}
                placeholder="如 513500"
                required
                className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
              />
              <button
                type="button"
                onClick={() => handleLookup(code)}
                disabled={lookupLoading || !code.trim()}
                title="自动查询名称与实时IOPV"
                className="px-2.5 py-1.5 rounded-lg bg-slate-200 dark:bg-slate-800 hover:bg-slate-300 dark:hover:bg-slate-700 text-xs"
              >
                <Search className={`w-3.5 h-3.5 ${lookupLoading ? "animate-pulse" : ""}`} />
              </button>
            </div>
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">溢价上限 &ge; (%)</label>
            <input
              type="number"
              step="0.01"
              value={highThreshold}
              onChange={(e) => setHighThreshold(e.target.value)}
              placeholder="如 5.0"
              className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">溢价下限 &le; (%)</label>
            <input
              type="number"
              step="0.01"
              value={lowThreshold}
              onChange={(e) => setLowThreshold(e.target.value)}
              placeholder="如 2.0 (可选)"
              className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">人工兜底 IOPV (可选)</label>
            <input
              type="number"
              step="0.0001"
              value={manualIopv}
              onChange={(e) => setManualIopv(e.target.value)}
              placeholder="外部拦截时启用"
              className="w-full px-2.5 py-1.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
            />
          </div>

          <div>
            <label className="block text-xs text-slate-500 dark:text-slate-400 mb-1">防打扰冷却策略</label>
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

          <div className="flex items-center gap-2">
            <label className="inline-flex items-center gap-1.5 text-xs cursor-pointer select-none">
              <input
                type="checkbox"
                checked={isQdii}
                onChange={(e) => setIsQdii(e.target.checked)}
                className="rounded border-slate-300 text-sky-500"
              />
              QDII
            </label>
            <button
              type="submit"
              disabled={submitting}
              className="flex-1 inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium transition-colors disabled:opacity-50"
            >
              <Plus className="w-4 h-4" />
              添加
            </button>
          </div>
        </div>

        {lookup && (
          <div className="text-xs px-3 py-2 rounded-lg bg-sky-500/10 border border-sky-500/20 flex flex-wrap gap-x-4 gap-y-1 font-mono">
            <span className="font-sans font-medium text-sky-600 dark:text-sky-300">
              {lookup.name} ({lookup.symbol})
            </span>
            <span>现价: {formatNumber(lookup.price, 3)}</span>
            <span className={pctColorClass(lookup.change_pct)}>{formatSignedPct(lookup.change_pct)}</span>
            {lookup.iopv && (
              <span>
                实时IOPV: {formatNumber(lookup.iopv, 4)} ({lookup.iopv_source}) · 预估溢价率{" "}
                {formatSignedPct(((lookup.price - lookup.iopv) / lookup.iopv) * 100)}
              </span>
            )}
          </div>
        )}
        {error && <div className="text-xs text-rose-500 font-medium">{error}</div>}
      </form>

      {/* ETF Table */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-100/80 dark:bg-slate-800/70 text-xs text-slate-600 dark:text-slate-300 uppercase">
              <tr>
                <th className="px-4 py-3">ETF 标的</th>
                <th className="px-4 py-3 text-right">最新价 / 涨跌</th>
                <th className="px-4 py-3 text-right">实时 IOPV & 来源</th>
                <th className="px-4 py-3 text-right">实时溢价率</th>
                <th className="px-4 py-3">预警阈值</th>
                <th className="px-4 py-3">人工兜底 IOPV</th>
                <th className="px-4 py-3">冷却状态</th>
                <th className="px-4 py-3 text-right">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-400">
                    暂无 ETF 监控标的，可在上方输入 513500、159941 等代码添加
                  </td>
                </tr>
              ) : (
                items.map((item) => {
                  const srcMeta = iopvSourceLabel(item.last_iopv_source);
                  const overHigh =
                    item.last_premium_rate !== null &&
                    item.high_premium_threshold !== null &&
                    item.last_premium_rate >= item.high_premium_threshold;
                  const underLow =
                    item.last_premium_rate !== null &&
                    item.low_premium_threshold !== null &&
                    item.last_premium_rate <= item.low_premium_threshold;

                  return (
                    <tr
                      key={item.id}
                      className={`hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors ${
                        !item.enabled ? "opacity-50" : ""
                      }`}
                    >
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-1.5 font-medium">
                          <span>{item.name}</span>
                          {item.is_qdii && (
                            <span className="px-1.5 py-0.5 text-[10px] rounded bg-purple-500/15 text-purple-600 dark:text-purple-300 border border-purple-500/30">
                              QDII
                            </span>
                          )}
                        </div>
                        <div className="text-xs text-slate-500 font-mono">
                          {item.symbol} · 更新 {formatShortTime(item.last_updated_at)}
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
                        <div className="font-medium">{formatNumber(item.last_iopv, 4)}</div>
                        <span
                          className={`inline-block mt-0.5 px-1.5 py-0.5 text-[10px] font-sans rounded border ${srcMeta.tone}`}
                        >
                          {srcMeta.label}
                        </span>
                      </td>

                      <td className="px-4 py-3 text-right font-mono tabular-nums">
                        <span
                          className={`inline-block px-2 py-0.5 rounded font-semibold ${
                            overHigh
                              ? "bg-rose-500/15 text-rose-600 dark:text-rose-400"
                              : underLow
                                ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                                : ""
                          }`}
                        >
                          {formatSignedPct(item.last_premium_rate)}
                        </span>
                      </td>

                      <td className="px-4 py-3 text-xs font-mono tabular-nums">
                        {item.high_premium_threshold !== null && (
                          <div className="text-rose-500">&ge; +{item.high_premium_threshold}%</div>
                        )}
                        {item.low_premium_threshold !== null && (
                          <div className="text-emerald-500">&le; {item.low_premium_threshold}%</div>
                        )}
                        {item.high_premium_threshold === null && item.low_premium_threshold === null && (
                          <span className="text-slate-400 font-sans">仅看盘</span>
                        )}
                      </td>

                      <td className="px-4 py-3 text-xs font-mono tabular-nums">
                        {item.manual_iopv ? (
                          <div>
                            <div className="text-amber-600 dark:text-amber-300 font-semibold">
                              {formatNumber(item.manual_iopv, 4)}
                            </div>
                            <div className="text-[10px] text-slate-400 font-sans">
                              {formatShortTime(item.manual_iopv_updated_at)}
                            </div>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => openEdit(item)}
                            className="text-slate-400 hover:text-sky-500 font-sans inline-flex items-center gap-1"
                          >
                            <Wrench className="w-3 h-3" /> 录入兜底
                          </button>
                        )}
                      </td>

                      <td className="px-4 py-3">
                        <CooldownBadge
                          isLocked={item.is_locked}
                          cooldownMode={item.cooldown_mode}
                          cooldownMinutes={item.cooldown_minutes}
                          lastTriggeredAt={item.last_triggered_at}
                          onUnlock={async () => {
                            await api.resetEtfLock(item.id);
                            await onRefreshData();
                          }}
                        />
                      </td>

                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={async () => {
                              await api.updateEtf(item.id, { enabled: !item.enabled });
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
                            title="编辑规则与兜底IOPV"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await api.deleteEtf(item.id);
                              await onRefreshData();
                            }}
                            className="p-1.5 rounded hover:bg-rose-500/15 text-rose-500"
                            title="删除"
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

      {/* Edit Modal */}
      {editingItem && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 space-y-4 shadow-xl">
            <h4 className="font-semibold text-base">
              编辑 ETF 监控 · {editingItem.name} ({editingItem.code})
            </h4>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-500 mb-1">溢价上限 &ge; (%)</label>
                <input
                  type="number"
                  step="0.01"
                  value={editHigh}
                  onChange={(e) => setEditHigh(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-500 mb-1">溢价下限 &le; (%)</label>
                <input
                  type="number"
                  step="0.01"
                  value={editLow}
                  onChange={(e) => setEditLow(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono text-sm"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs text-slate-500 mb-1">
                人工兜底 / 校准 IOPV（留空即清除兜底值）
              </label>
              <input
                type="number"
                step="0.0001"
                value={editManualIopv}
                onChange={(e) => setEditManualIopv(e.target.value)}
                placeholder="例如 2.2100"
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
                onClick={() => setEditingItem(null)}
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
