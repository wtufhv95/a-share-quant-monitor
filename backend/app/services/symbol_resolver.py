from __future__ import annotations

import re

SH_PREFIXES = ("50", "51", "56", "58", "60", "68")
SZ_PREFIXES = ("00", "12", "15", "16", "18", "30")
BJ_PREFIXES = ("43", "83", "87", "88", "92")

QDII_KEYWORDS = (
    "纳指",
    "纳斯达克",
    "标普",
    "道琼斯",
    "恒生",
    "港股",
    "QDII",
    "美国",
    "日经",
    "德国",
    "法国",
    "沙特",
    "亚太",
    "东南亚",
    "中概",
    "海外",
    "教育",
    "香港",
)


def normalize_code_and_symbol(raw: str) -> tuple[str, str]:
    """Normalize user code input (e.g., 600519, sh600519, 159941.SZ) into (code, symbol)."""
    text = raw.strip().lower()
    if not text:
        raise ValueError("证券代码不能为空")

    # Match prefixes like sh600519 or suffixes like 600519.sh
    prefix_match = re.fullmatch(r"(sh|sz|bj)(\d{6})", text)
    if prefix_match:
        market, code = prefix_match.groups()
        return code, f"{market}{code}"

    suffix_match = re.fullmatch(r"(\d{6})\.(sh|sz|bj)", text)
    if suffix_match:
        code, market = suffix_match.groups()
        return code, f"{market}{code}"

    digit_match = re.fullmatch(r"(\d{6})", text)
    if not digit_match:
        raise ValueError("请输入 6 位有效股票/ETF 代码（支持附带 sh/sz/bj 前缀）")

    code = digit_match.group(1)
    if code.startswith(SH_PREFIXES):
        return code, f"sh{code}"
    if code.startswith(SZ_PREFIXES):
        return code, f"sz{code}"
    if code.startswith(BJ_PREFIXES):
        return code, f"bj{code}"
    raise ValueError(f"无法根据代码规则自动识别市场前缀: {code}，请显式输入 sh/sz/bj 前缀")


def is_etf_code(code: str, name: str = "") -> bool:
    """Detect whether a 6-digit code represents an exchange-traded fund."""
    upper_name = name.upper()
    return code.startswith(("51", "56", "58", "15", "16")) or "ETF" in upper_name or "LOF" in upper_name


def is_qdii_hint(code: str, name: str = "") -> bool:
    """Heuristically identify cross-border QDII ETFs."""
    if code.startswith(("513", "520")):
        return True
    upper_name = name.upper()
    return any(kw.upper() in upper_name for kw in QDII_KEYWORDS)
