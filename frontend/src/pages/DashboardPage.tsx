import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  History,
  LogOut,
  Moon,
  RefreshCw,
  Settings,
  Sun,
  Terminal,
  TrendingUp,
} from "lucide-react";
import { api, clearStoredToken } from "../api/client";
import { EtfMonitorTab } from "../components/EtfMonitorTab";
import { OverviewCards } from "../components/OverviewCards";
import { PriceMonitorTab } from "../components/PriceMonitorTab";
import { PushHistoryTab } from "../components/PushHistoryTab";
import { RsiMonitorTab } from "../components/RsiMonitorTab";
import { RunLogsPanel } from "../components/RunLogsPanel";
import { SettingsTab } from "../components/SettingsTab";
import type { DashboardSummary, EtfMonitor, PriceMonitor, RsiMonitor } from "../types";

type TabKey = "etf" | "price" | "rsi" | "pushes" | "logs" | "settings";

interface Props {
  dark: boolean;
  onToggleTheme: () => void;
  onLogout: () => void;
}

export const DashboardPage: React.FC<Props> = ({ dark, onToggleTheme, onLogout }) => {
  const [activeTab, setActiveTab] = useState<TabKey>("etf");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [etfItems, setEtfItems] = useState<EtfMonitor[]>([]);
  const [priceItems, setPriceItems] = useState<PriceMonitor[]>([]);
  const [rsiItems, setRsiItems] = useState<RsiMonitor[]>([]);
  const [refreshingAll, setRefreshingAll] = useState(false);

  const loadAll = useCallback(async () => {
    const [sum, etfs, prices, rsis] = await Promise.all([
      api.getSummary(),
      api.listEtf(),
      api.listPrice(),
      api.listRsi(),
    ]);
    setSummary(sum);
    setEtfItems(etfs);
    setPriceItems(prices);
    setRsiItems(rsis);
  }, []);

  useEffect(() => {
    loadAll().catch(() => {});
    const timer = setInterval(() => {
      loadAll().catch(() => {});
    }, 10000);
    return () => clearInterval(timer);
  }, [loadAll]);

  const handleRefreshAll = async () => {
    setRefreshingAll(true);
    try {
      await api.refreshAll();
      await loadAll();
    } finally {
      setRefreshingAll(false);
    }
  };

  const tabs: { key: TabKey; label: string; icon: React.ReactNode; badge?: number }[] = [
    { key: "etf", label: "ETF 溢价监控", icon: <BarChart3 className="w-4 h-4" />, badge: etfItems.length },
    { key: "price", label: "MA120 监控", icon: <TrendingUp className="w-4 h-4" />, badge: priceItems.length },
    { key: "rsi", label: "RSI(6) 信号", icon: <Activity className="w-4 h-4" />, badge: rsiItems.length },
    { key: "pushes", label: "推送历史", icon: <History className="w-4 h-4" /> },
    { key: "logs", label: "运行日志", icon: <Terminal className="w-4 h-4" /> },
    { key: "settings", label: "系统与通道设置", icon: <Settings className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 flex flex-col">
      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-200 dark:border-slate-800 bg-white/85 dark:bg-slate-900/85 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-sky-600 text-white flex items-center justify-center shadow-md shadow-sky-600/20">
              <Bell className="w-5 h-5" />
            </div>
            <div>
              <div className="font-bold text-sm sm:text-base tracking-tight">A-Share Quant Monitor</div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 hidden sm:block">
                ETF 实时溢价 · MA120 跌破监控 · Wilder RSI(6) · MagicPush 三路分级预警
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleRefreshAll}
              disabled={refreshingAll}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-xs font-medium shadow-sm transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshingAll ? "animate-spin" : ""}`} />
              立即全量刷新
            </button>

            <button
              type="button"
              onClick={onToggleTheme}
              title="切换深色/浅色模式"
              className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              {dark ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-slate-600" />}
            </button>

            <button
              type="button"
              onClick={() => {
                clearStoredToken();
                onLogout();
              }}
              title="退出登录"
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-rose-500/10 hover:text-rose-500 text-xs"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">退出</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-5 space-y-5">
        <OverviewCards summary={summary} />

        {/* Navigation Tabs */}
        <div className="flex overflow-x-auto gap-1.5 pb-1 border-b border-slate-200 dark:border-slate-800">
          {tabs.map((tab) => {
            const active = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setActiveTab(tab.key)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-t-lg text-xs sm:text-sm font-medium whitespace-nowrap transition-colors border-b-2 ${
                  active
                    ? "border-sky-500 text-sky-600 dark:text-sky-400 bg-sky-500/5"
                    : "border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200"
                }`}
              >
                {tab.icon}
                <span>{tab.label}</span>
                {tab.badge !== undefined && (
                  <span className="px-1.5 py-0.2 rounded-full text-[11px] font-mono bg-slate-200/80 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                    {tab.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Active View */}
        <section>
          {activeTab === "etf" && <EtfMonitorTab items={etfItems} onRefreshData={loadAll} />}
          {activeTab === "price" && <PriceMonitorTab items={priceItems} onRefreshData={loadAll} />}
          {activeTab === "rsi" && <RsiMonitorTab items={rsiItems} onRefreshData={loadAll} />}
          {activeTab === "pushes" && <PushHistoryTab />}
          {activeTab === "logs" && <RunLogsPanel />}
          {activeTab === "settings" && <SettingsTab onSettingsSaved={loadAll} />}
        </section>

        {/* Bottom Docked Heartbeat Panel when on monitor tabs */}
        {(activeTab === "etf" || activeTab === "price" || activeTab === "rsi") && (
          <RunLogsPanel compact />
        )}
      </main>
    </div>
  );
};
