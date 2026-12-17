import type {
  DashboardSummary,
  EtfMonitor,
  PriceMonitor,
  PushChannel,
  PushLog,
  RsiMonitor,
  RunLog,
  SymbolLookup,
  SystemSettings,
} from "../types";

const TOKEN_KEY = "aqm_access_token";

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearStoredToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

let onUnauthorizedHandler: (() => void) | null = null;
export function setUnauthorizedHandler(fn: () => void): void {
  onUnauthorizedHandler = fn;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const resp = await fetch(path, { ...options, headers });
  if (resp.status === 401) {
    clearStoredToken();
    if (onUnauthorizedHandler && !path.includes("/api/auth/login")) {
      onUnauthorizedHandler();
    }
    const errBody = await resp.json().catch(() => ({}));
    throw new Error(errBody.detail || "未登录或登录已过期");
  }

  if (!resp.ok) {
    const errBody = await resp.json().catch(() => ({}));
    throw new Error(errBody.detail || `请求失败 (${resp.status})`);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  login: (password: string) =>
    request<{ access_token: string; expires_hours: number }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ password }),
    }),
  verifyAuth: () => request<{ valid: boolean }>("/api/auth/verify"),
  getSummary: () => request<DashboardSummary>("/api/dashboard/summary"),
  refreshAll: () => request<{ ok: boolean; results: Record<string, unknown> }>("/api/dashboard/refresh-all", { method: "POST" }),
  lookupSymbol: (code: string, opts?: { withMa120?: boolean; ratio?: number }) => {
    const qs = new URLSearchParams({ code });
    if (opts?.withMa120) qs.set("with_ma120", "true");
    if (opts?.ratio !== undefined) qs.set("ratio", String(opts.ratio));
    return request<SymbolLookup>(`/api/symbol/lookup?${qs.toString()}`);
  },

  listEtf: () => request<EtfMonitor[]>("/api/etf"),
  createEtf: (body: Record<string, unknown>) =>
    request<EtfMonitor>("/api/etf", { method: "POST", body: JSON.stringify(body) }),
  updateEtf: (id: number, body: Record<string, unknown>) =>
    request<EtfMonitor>(`/api/etf/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  resetEtfLock: (id: number) => request<EtfMonitor>(`/api/etf/${id}/reset-lock`, { method: "POST" }),
  resetAllEtfLocks: () => request<{ ok: boolean; reset: number }>("/api/etf/reset-all", { method: "POST" }),
  refreshEtf: () => request<{ ok: boolean }>("/api/etf/refresh", { method: "POST" }),
  deleteEtf: (id: number) => request<{ ok: boolean }>(`/api/etf/${id}`, { method: "DELETE" }),

  listPrice: () => request<PriceMonitor[]>("/api/price"),
  createPrice: (body: Record<string, unknown>) =>
    request<PriceMonitor>("/api/price", { method: "POST", body: JSON.stringify(body) }),
  updatePrice: (id: number, body: Record<string, unknown>) =>
    request<PriceMonitor>(`/api/price/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  resetPriceLock: (id: number) => request<PriceMonitor>(`/api/price/${id}/reset-lock`, { method: "POST" }),
  resetAllPriceLocks: () => request<{ ok: boolean; reset: number }>("/api/price/reset-all", { method: "POST" }),
  refreshPrice: () => request<{ ok: boolean }>("/api/price/refresh", { method: "POST" }),
  deletePrice: (id: number) => request<{ ok: boolean }>(`/api/price/${id}`, { method: "DELETE" }),

  listRsi: () => request<RsiMonitor[]>("/api/rsi"),
  createRsi: (body: Record<string, unknown>) =>
    request<RsiMonitor>("/api/rsi", { method: "POST", body: JSON.stringify(body) }),
  updateRsi: (id: number, body: Record<string, unknown>) =>
    request<RsiMonitor>(`/api/rsi/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  resetRsiLock: (id: number) => request<RsiMonitor>(`/api/rsi/${id}/reset-lock`, { method: "POST" }),
  resetAllRsiLocks: () => request<{ ok: boolean; reset: number }>("/api/rsi/reset-all", { method: "POST" }),
  syncRsiFromMa120: () => request<{ ok: boolean; added: number }>("/api/rsi/sync-from-ma120", { method: "POST" }),
  refreshRsi: () => request<{ ok: boolean }>("/api/rsi/refresh", { method: "POST" }),
  deleteRsi: (id: number) => request<{ ok: boolean }>(`/api/rsi/${id}`, { method: "DELETE" }),

  getSettings: () => request<{ settings: SystemSettings; channels: PushChannel[] }>("/api/settings"),
  updateSettings: (body: Record<string, unknown>) =>
    request<SystemSettings>("/api/settings", { method: "PUT", body: JSON.stringify(body) }),
  updateChannel: (channelKey: string, body: Record<string, unknown>) =>
    request<PushChannel>(`/api/settings/channels/${channelKey}`, { method: "PUT", body: JSON.stringify(body) }),
  testChannel: (channelKey: string) =>
    request<PushLog>(`/api/settings/channels/${channelKey}/test`, { method: "POST" }),

  listRunLogs: (params?: { limit?: number; job_type?: string; level?: string }) => {
    const qs = new URLSearchParams();
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.job_type) qs.set("job_type", params.job_type);
    if (params?.level) qs.set("level", params.level);
    return request<RunLog[]>(`/api/logs/runs?${qs.toString()}`);
  },
  listPushLogs: (params?: { limit?: number; channel_key?: string; status?: string }) => {
    const qs = new URLSearchParams();
    if (params?.limit) qs.set("limit", String(params.limit));
    if (params?.channel_key) qs.set("channel_key", params.channel_key);
    if (params?.status) qs.set("status", params.status);
    return request<PushLog[]>(`/api/logs/pushes?${qs.toString()}`);
  },
};
