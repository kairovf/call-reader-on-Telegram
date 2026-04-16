"""
strategy/signal_parser.py — Parses Telegram signal messages into structured dicts.
Supports common crypto call formats.
"""
import re
from typing import Dict, List, Optional

from core.logger import logger


def _normalize(value: str) -> float:
    """Convert comma-decimal or period-decimal strings to float."""
    return float(value.replace(",", ".").strip())


def parse_signal(text: str) -> Optional[Dict]:
    """
    Parse a Telegram signal into a structured dict.

    Expected fields:
      symbol, entry_low, entry_high, stop, targets, side

    Returns None if parsing fails.
    """
    try:
        result: Dict = {"side": "BUY", "targets": []}

        # ── Symbol ────────────────────────────────────────
        pair_match = re.search(r"#(\w+)\s*/\s*(\w+)", text)
        if pair_match:
            result["symbol"] = pair_match.group(1).upper() + pair_match.group(2).upper()
        else:
            # Try: #BTCUSDT directly
            sym_match = re.search(r"#(\w+USDT)", text, re.IGNORECASE)
            if sym_match:
                result["symbol"] = sym_match.group(1).upper()
            else:
                logger.warning("SignalParser: no symbol found")
                return None

        # ── Side ──────────────────────────────────────────
        if re.search(r"\bSHORT\b", text, re.IGNORECASE):
            result["side"] = "SELL"

        # ── Entry range ───────────────────────────────────
        entry_match = re.search(
            r"[Ee]ntrada[:\s]*([0-9.,]+)\s*[-–]\s*([0-9.,]+)", text
        )
        if not entry_match:
            entry_match = re.search(
                r"[Ee]ntry[:\s]*([0-9.,]+)\s*[-–]\s*([0-9.,]+)", text
            )
        if entry_match:
            val1 = _normalize(entry_match.group(1))
            val2 = _normalize(entry_match.group(2))
            result["entry_low"] = min(val1, val2)
            result["entry_high"] = max(val1, val2)
        else:
            logger.warning("SignalParser: no entry range found")
            return None

        # ── Stop loss ─────────────────────────────────────
        stop_match = re.search(
            r"[Ss]top\s*[Ll]oss[:\s]*([0-9.,]+)", text
        )
        if stop_match:
            result["stop"] = _normalize(stop_match.group(1))
        else:
            logger.warning("SignalParser: no stop loss found")
            return None

        # ── Targets ───────────────────────────────────────
        target_section = re.search(
            r"[Tt]arget[s]?[:\s]*([\s\S]+?)(?:[Ss]top|$)", text
        )
        if target_section:
            targets = re.findall(r"([0-9]+[.,][0-9]+)", target_section.group(1))
            result["targets"] = [_normalize(t) for t in targets]

        if not result["targets"]:
            # Fallback: grab all decimal numbers after "TP" or "Take"
            tp_matches = re.findall(r"(?:TP|[Tt]ake\s*[Pp]rofit)\s*\d*[:\s]*([0-9.,]+)", text)
            result["targets"] = [_normalize(t) for t in tp_matches]

        logger.info(
            f"SignalParser: {result['symbol']} {result['side']} "
            f"entry=[{result['entry_low']}, {result['entry_high']}] "
            f"stop={result['stop']} targets={result['targets']}"
        )
        return result

    except Exception as exc:
        logger.error(f"SignalParser: parsing error → {exc}")
        return None
