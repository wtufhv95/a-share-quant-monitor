export type CooldownMode = "lock_once" | "cooldown";
export type DirectionType = "above" | "below";
export type TimeframeType = "1d" | "60m" | "15m";
export type ChannelKeyType = "etf_premium" | "price_alert" | "rsi_signal";

export interface DashboardSummary {
  server_time: string;
  is_trading_session: boolean;
  trading_session_label: string;
  ignore_trading_hours: boolean;
  etf_count: number;
  price_count: number;
  rsi_count: number;
  locked_count: number;
  push_success_24h: number;
  push_failed_24h: number;
  last_heartbeat_at: string | null;
  last_heartbeat_msg: string | null;
}

export interface SymbolLookup {
  code: string;
  symbol: string;
  name: string;
  price: number;
  prev_close: number;
  change_pct: number;
  is_etf: boolean;
  is_qdii_hint: boolean;
  iopv: number | null;
  iopv_source: string | null;
  ma120: number | null;
  ma_trigger_price: number | null;
  kline_source: string | null;
}

export interface EtfMonitor {
  id: number;
  code: string;
  symbol: string;
  name: string;
  is_qdii: boolean;
  enabled: boolean;
  high_premium_threshold: number | null;
  low_premium_threshold: number | null;
  manual_iopv: number | null;
  manual_iopv_updated_at: string | null;
  cooldown_mode: CooldownMode;
  cooldown_minutes: number;
  is_locked: boolean;
  last_triggered_at: string | null;
  last_price: number | null;
  last_change_pct: number | null;
  last_iopv: number | null;
  last_iopv_source: string | null;
  last_premium_rate: number | null;
  last_status: string;
  last_error: string | null;
  last_updated_at: string | null;
  created_at: string;
}

export interface PriceMonitor {
  id: number;
  code: string;
  symbol: string;
  name: string;
  ma_period: number;
  ma_ratio_threshold: number;
  target_price: number;
  direction: DirectionType;
  enabled: boolean;
  cooldown_mode: CooldownMode;
  cooldown_minutes: number;
  is_locked: boolean;
  last_triggered_at: string | null;
  last_price: number | null;
  last_change_pct: number | null;
  last_ma120: number | null;
  last_trigger_price: number | null;
  last_ma_diff_pct: number | null;
  last_kline_source: string | null;
  last_status: string;
  last_error: string | null;
  last_updated_at: string | null;
  created_at: string;
}

export interface RsiMonitor {
  id: number;
  code: string;
  symbol: string;
  name: string;
  timeframe: TimeframeType;
  oversold_threshold: number | null;
  overbought_threshold: number | null;
  synced_from_ma120: boolean;
  enabled: boolean;
  cooldown_mode: CooldownMode;
  cooldown_minutes: number;
  is_locked: boolean;
  last_triggered_at: string | null;
  last_price: number | null;
  last_change_pct: number | null;
  last_rsi6: number | null;
  last_kline_source: string | null;
  last_status: string;
  last_error: string | null;
  last_updated_at: string | null;
  created_at: string;
}

export interface SystemSettings {
  magicpush_url: string;
  etf_poll_interval_sec: number;
  price_poll_interval_sec: number;
  rsi_poll_interval_sec: number;
  ignore_trading_hours: boolean;
  jisilu_cookie: string;
  updated_at: string;
}

export interface PushChannel {
  id: number;
  channel_key: ChannelKeyType;
  name: string;
  token: string;
  enabled: boolean;
  last_test_status: string | null;
  last_test_at: string | null;
  updated_at: string;
}

export interface PushLog {
  id: number;
  channel_key: string;
  monitor_type: string;
  monitor_id: number | null;
  symbol: string | null;
  title: string;
  content: string;
  status: string;
  http_status: number | null;
  response_body: string | null;
  error_message: string | null;
  duration_ms: number | null;
  created_at: string;
}

export interface RunLog {
  id: number;
  job_type: string;
  level: string;
  symbol: string | null;
  source: string | null;
  message: string;
  duration_ms: number | null;
  created_at: string;
}
