import React, { useEffect, useState } from "react";
import { Check, Eye, EyeOff, Save, Send, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import type { PushChannel, PushLog, SystemSettings } from "../types";
import { formatDateTime } from "../utils/format";

interface Props {
  onSettingsSaved: () => Promise<void>;
}

export const SettingsTab: React.FC<Props> = ({ onSettingsSaved }) => {
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [channels, setChannels] = useState<PushChannel[]>([]);
  const [magicpushUrl, setMagicpushUrl] = useState("");
  const [etfSec, setEtfSec] = useState("60");
  const [priceSec, setPriceSec] = useState("60");
  const [rsiSec, setRsiSec] = useState("120");
  const [ignoreHours, setIgnoreHours] = useState(false);
  const [jisiluCookie, setJisiluCookie] = useState("");

  const [channelTokens, setChannelTokens] = useState<Record<string, string>>({});
  const [showTokens, setShowTokens] = useState<Record<string, boolean>>({});
  const [testResults, setTestResults] = useState<Record<string, PushLog>>({});
  const [testingKey, setTestingKey] = useState<string | null>(null);
  const [savingSettings, setSavingSettings] = useState(false);
  const [savingChannel, setSavingChannel] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    const res = await api.getSettings();
    setSettings(res.settings);
    setChannels(res.channels);
    setMagicpushUrl(res.settings.magicpush_url);
    setEtfSec(String(res.settings.etf_poll_interval_sec));
    setPriceSec(String(res.settings.price_poll_interval_sec));
    setRsiSec(String(res.settings.rsi_poll_interval_sec));
    setIgnoreHours(res.settings.ignore_trading_hours);
    setJisiluCookie(res.settings.jisilu_cookie || "");
    const tokMap: Record<string, string> = {};
    res.channels.forEach((ch) => {
      tokMap[ch.channel_key] = ch.token;
    });
    setChannelTokens(tokMap);
  };

  useEffect(() => {
    load().catch((e) => setError(e instanceof Error ? e.message : "加载设置失败"));
  }, []);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setToast(null);
    setSavingSettings(true);
    try {
      await api.updateSettings({
        magicpush_url: magicpushUrl.trim(),
        etf_poll_interval_sec: Number(etfSec) || 60,
        price_poll_interval_sec: Number(priceSec) || 60,
        rsi_poll_interval_sec: Number(rsiSec) || 120,
        ignore_trading_hours: ignoreHours,
        jisilu_cookie: jisiluCookie.trim(),
      });
      setToast("系统参数与调度频率已保存并热生效");
      await load();
      await onSettingsSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setSavingSettings(false);
    }
  };

  const handleSaveChannel = async (ch: PushChannel, newEnabled?: boolean) => {
    setError(null);
    setToast(null);
    setSavingChannel(ch.channel_key);
    try {
      await api.updateChannel(ch.channel_key, {
        token: channelTokens[ch.channel_key] ?? ch.token,
        enabled: newEnabled !== undefined ? newEnabled : ch.enabled,
      });
      setToast(`已更新通道「${ch.name}」配置`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "更新通道失败");
    } finally {
      setSavingChannel(null);
    }
  };

  const handleTestChannel = async (ch: PushChannel) => {
    setError(null);
    setToast(null);
    setTestingKey(ch.channel_key);
    try {
      // Save current token input before testing so user doesn't have to click save first
      await api.updateChannel(ch.channel_key, {
        token: channelTokens[ch.channel_key] ?? ch.token,
      });
      const log = await api.testChannel(ch.channel_key);
      setTestResults((prev) => ({ ...prev, [ch.channel_key]: log }));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "测试推送失败");
    } finally {
      setTestingKey(null);
    }
  };

  return (
    <div className="space-y-6">
      {toast && (
        <div className="px-4 py-2.5 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-600 dark:text-emerald-300 text-sm flex items-center gap-2">
          <Check className="w-4 h-4" />
          {toast}
        </div>
      )}
      {error && (
        <div className="px-4 py-2.5 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-600 dark:text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* Global Settings */}
      <form
        onSubmit={handleSaveSettings}
        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-5 shadow-sm space-y-4"
      >
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-base font-semibold">调度策略与全局接口设置</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              配置 MagicPush 接口地址、各指标轮询频率与交易时段策略（默认周一至周五 09:15-11:30 / 13:00-15:00）
            </p>
          </div>
          {settings && (
            <span className="text-xs text-slate-400 font-mono">
              上次保存: {formatDateTime(settings.updated_at)}
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">
              全局 MagicPush API 地址
            </label>
            <input
              type="url"
              required
              value={magicpushUrl}
              onChange={(e) => setMagicpushUrl(e.target.value)}
              placeholder="https://magic.98332566.xyz/api/push"
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono focus:outline-none focus:ring-2 focus:ring-sky-500"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">
              ETF 溢价轮询间隔（秒，最小 10s）
            </label>
            <input
              type="number"
              min={10}
              max={3600}
              value={etfSec}
              onChange={(e) => setEtfSec(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">
              MA120 股价轮询间隔（秒，最小 10s）
            </label>
            <input
              type="number"
              min={10}
              max={3600}
              value={priceSec}
              onChange={(e) => setPriceSec(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">
              RSI(6) K 线轮询间隔（秒，建议 60~180s）
            </label>
            <input
              type="number"
              min={15}
              max={3600}
              value={rsiSec}
              onChange={(e) => setRsiSec(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
            />
          </div>

          <div className="flex items-center pt-5">
            <label className="inline-flex items-center gap-2.5 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={ignoreHours}
                onChange={(e) => setIgnoreHours(e.target.checked)}
                className="w-4 h-4 rounded border-slate-300 text-amber-500"
              />
              <div>
                <div className="text-sm font-medium">忽略交易时间（强制运行 / 测试模式）</div>
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  开启后在休市或周末也将按间隔持续轮询
                </div>
              </div>
            </label>
          </div>

          <div className="md:col-span-2">
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">
              集思录 Cookie（可选，仅用于解锁全量 QDII 实时估算列表；未填时自动使用多级实时 IOPV 容灾）
            </label>
            <input
              type="password"
              value={jisiluCookie}
              onChange={(e) => setJisiluCookie(e.target.value)}
              placeholder="可选：kbzw__Session=...; ..."
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
            />
          </div>
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={savingSettings}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 text-white text-sm font-medium transition-colors disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            {savingSettings ? "保存中..." : "保存全局配置"}
          </button>
        </div>
      </form>

      {/* Three Independent MagicPush Channels */}
      <div className="space-y-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-sky-500" />
          <div>
            <h3 className="text-base font-semibold">MagicPush 三通道独立配置</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              严格遵循 Bearer Token + {"type: text"} + 纯文本清洗防 HTTP 400 规范，可按模块独立启用与测试
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {channels.map((ch) => {
            const testLog = testResults[ch.channel_key];
            const showTok = !!showTokens[ch.channel_key];

            return (
              <div
                key={ch.channel_key}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90 p-4 shadow-sm flex flex-col justify-between space-y-3"
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="font-semibold text-sm">{ch.name}</div>
                      <div className="text-xs text-slate-500 font-mono">{ch.channel_key}</div>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleSaveChannel(ch, !ch.enabled)}
                      className={`px-2.5 py-1 rounded-full text-xs font-medium ${
                        ch.enabled
                          ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border border-emerald-500/30"
                          : "bg-slate-200 dark:bg-slate-800 text-slate-500"
                      }`}
                    >
                      {ch.enabled ? "已启用" : "已禁用"}
                    </button>
                  </div>

                  <div>
                    <label className="block text-xs text-slate-500 mb-1">Bearer Token</label>
                    <div className="flex gap-1.5">
                      <input
                        type={showTok ? "text" : "password"}
                        value={channelTokens[ch.channel_key] ?? ""}
                        onChange={(e) =>
                          setChannelTokens((prev) => ({ ...prev, [ch.channel_key]: e.target.value }))
                        }
                        placeholder="粘贴通道专属 Token"
                        className="flex-1 px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 font-mono"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          setShowTokens((prev) => ({ ...prev, [ch.channel_key]: !showTok }))
                        }
                        className="px-2 rounded-lg border border-slate-300 dark:border-slate-700 text-slate-500"
                      >
                        {showTok ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  </div>
                </div>

                <div className="space-y-2 pt-1">
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={savingChannel === ch.channel_key}
                      onClick={() => handleSaveChannel(ch)}
                      className="flex-1 inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium"
                    >
                      <Save className="w-3.5 h-3.5" />
                      保存 Token
                    </button>
                    <button
                      type="button"
                      disabled={testingKey === ch.channel_key}
                      onClick={() => handleTestChannel(ch)}
                      className="flex-1 inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium disabled:opacity-50"
                    >
                      <Send className="w-3.5 h-3.5" />
                      {testingKey === ch.channel_key ? "发送中..." : "测试推送"}
                    </button>
                  </div>

                  {ch.last_test_status && (
                    <div className="text-[11px] text-slate-500 flex items-center justify-between font-mono">
                      <span>
                        最近测试:{" "}
                        <strong
                          className={
                            ch.last_test_status === "success" ? "text-emerald-500" : "text-rose-500"
                          }
                        >
                          {ch.last_test_status === "success" ? "成功" : "失败"}
                        </strong>
                      </span>
                      <span>{formatDateTime(ch.last_test_at)}</span>
                    </div>
                  )}

                  {testLog && testLog.status !== "success" && (
                    <div className="text-[11px] text-rose-500 bg-rose-500/10 rounded p-2 break-all">
                      {testLog.error_message || testLog.response_body}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
