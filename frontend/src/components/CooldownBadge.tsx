import React from "react";
import { LockOpen, RotateCcw, ShieldAlert, Timer } from "lucide-react";
import type { CooldownMode } from "../types";
import { formatShortTime } from "../utils/format";

interface Props {
  isLocked: boolean;
  cooldownMode: CooldownMode;
  cooldownMinutes: number;
  lastTriggeredAt: string | null;
  onUnlock: () => void;
}

export const CooldownBadge: React.FC<Props> = ({
  isLocked,
  cooldownMode,
  cooldownMinutes,
  lastTriggeredAt,
  onUnlock,
}) => {
  if (isLocked) {
    return (
      <div className="flex items-center gap-1.5">
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-amber-500/15 text-amber-600 dark:text-amber-300 border border-amber-500/30">
          <ShieldAlert className="w-3 h-3" />
          已锁定
        </span>
        <button
          type="button"
          onClick={onUnlock}
          title="一键重置解锁恢复推送"
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-slate-200/80 hover:bg-sky-500 hover:text-white dark:bg-slate-800 dark:hover:bg-sky-600 transition-colors"
        >
          <LockOpen className="w-3 h-3" />
          重置
        </button>
      </div>
    );
  }

  return (
    <div className="text-xs text-slate-500 dark:text-slate-400 space-y-1">
      <div className="inline-flex items-center gap-1">
        <Timer className="w-3 h-3 opacity-75" />
        {cooldownMode === "lock_once" ? "触发一次后锁定" : `冷却 ${cooldownMinutes} 分钟`}
      </div>
      {lastTriggeredAt && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] opacity-80">上次 {formatShortTime(lastTriggeredAt)}</span>
          <button
            type="button"
            onClick={onUnlock}
            title="立即清空本次冷却时间，允许下次巡检重新触发推送"
            className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium bg-amber-500/15 text-amber-600 dark:text-amber-300 hover:bg-amber-500 hover:text-white border border-amber-500/30 transition-colors"
          >
            <RotateCcw className="w-2.5 h-2.5" />
            重置冷却
          </button>
        </div>
      )}
    </div>
  );
};
