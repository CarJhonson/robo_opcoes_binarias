from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from .config import load_config
from .logging_conf import configure_logging
from .mend_publisher import (
    _normalize_symbol,
    _panel_api_key,
    _post_signal,
    _prepare_searchable_text,
)

logger = logging.getLogger("robo.mend_card_monitor")

_MEND_RESULT_PAIR_RE = re.compile(
    r"\b([A-Z]{6,7})\b\s*[-–·]\s*(COMPRA|VENDA|CALL|PUT)\b",
    re.IGNORECASE,
)

_MEND_INVALID_SYMBOL_TOKENS = frozenset(
    {
        "SINAL",
        "ENTRADA",
        "ENTRA",
        "CONFIANCA",
        "PRECISAO",
        "PROTECAO",
        "PROTEGE",
        "FECHAR",
        "COMPRA",
        "VENDA",
        "PERDER",
        "GANHAR",
        "VENCER",
        "PERDEU",
        "RESULTADO",
        "RESULTADOS",
        "LIMPAR",
        "AGUARDE",
        "MINUTO",
        "MINUTOS",
        "SEGUNDO",
        "SEGUNDOS",
        "CORRETORA",
        "ESTRATEGIA",
        "MONITOR",
    }
)

# Aliases do DOM MEND -> simbolo da corretora (Puma: acoes/crypto curtas sem /USD).
_MEND_SYMBOL_ALIASES = {
    # AAV / AAVE
    "AAVEUSD": "AAV",
    "AAVE/USD": "AAV",
    "AAVE": "AAV",
    "AAVUSD": "AAV",
    "AAV/USD": "AAV",
    "AAV": "AAV",
    # Amazon e demais acoes: enviar so o ticker (AMZN), nunca AMZNUSD / AMZN/USD.
    "AMAZON": "AMZN",
    "AMZN": "AMZN",
    "AMZNUSD": "AMZN",
    "AMZN/USD": "AMZN",
    "AAPL": "AAPL",
    "AAPLUSD": "AAPL",
    "AAPL/USD": "AAPL",
    "TSLA": "TSLA",
    "TSLAUSD": "TSLA",
    "TSLA/USD": "TSLA",
    "MSFT": "MSFT",
    "MSFTUSD": "MSFT",
    "MSFT/USD": "MSFT",
    "META": "META",
    "METAUSD": "META",
    "META/USD": "META",
    "NVDA": "NVDA",
    "NVDAUSD": "NVDA",
    "NVDA/USD": "NVDA",
    "GOOG": "GOOG",
    "GOOGUSD": "GOOG",
    "GOOG/USD": "GOOG",
    "GOOGL": "GOOGL",
    "GOOGLUSD": "GOOGL",
    "GOOGL/USD": "GOOGL",
    "NFLX": "NFLX",
    "NFLXUSD": "NFLX",
    "NFLX/USD": "NFLX",
    "AMD": "AMD",
    "AMDUSD": "AMD",
    "AMD/USD": "AMD",
    "BABA": "BABA",
    "BABAUSD": "BABA",
    "BABA/USD": "BABA",
    "INTC": "INTC",
    "INTCUSD": "INTC",
    "INTC/USD": "INTC",
    "BA": "BA",
    "BAUSD": "BA",
    "BA/USD": "BA",
    "DIS": "DIS",
    "DISUSD": "DIS",
    "DIS/USD": "DIS",
    "COIN": "COIN",
    "COINUSD": "COIN",
    "COIN/USD": "COIN",
    "UBER": "UBER",
    "UBERUSD": "UBER",
    "UBER/USD": "UBER",
    "PYPL": "PYPL",
    "PYPLUSD": "PYPL",
    "PYPL/USD": "PYPL",
    "ORCL": "ORCL",
    "ORCLUSD": "ORCL",
    "ORCL/USD": "ORCL",
    "IBM": "IBM",
    "IBMUSD": "IBM",
    "IBM/USD": "IBM",
    "NIO": "NIO",
    "NIOUSD": "NIO",
    "NIO/USD": "NIO",
    "PLTR": "PLTR",
    "PLTRUSD": "PLTR",
    "PLTR/USD": "PLTR",
}

# Tickers curtos (acoes) que o card MEND mostra sem sufixo USD.
_MEND_STOCK_TICKERS = frozenset(
    {
        "AMZN",
        "AAPL",
        "TSLA",
        "MSFT",
        "META",
        "NVDA",
        "GOOG",
        "GOOGL",
        "NFLX",
        "AMD",
        "BABA",
        "INTC",
        "BA",
        "DIS",
        "COIN",
        "UBER",
        "PYPL",
        "ORCL",
        "IBM",
        "NIO",
        "PLTR",
        "SPY",
        "QQQ",
        "AAV",
    }
)

_MEND_SYMBOL_MARKERS = (
    "USD",
    "USDT",
    "EUR",
    "GBP",
    "JPY",
    "CHF",
    "CAD",
    "AUD",
    "NZD",
    "BTC",
    "ETH",
    "SOL",
    "XAU",
    "XAG",
    "US500",
    "USTEC",
    "LINK",
    "AMZN",
    "AAPL",
    "TSLA",
    "MSFT",
    "AAVE",
    "AAV",
    "META",
    "NVDA",
    "GOOG",
    "NFLX",
    "AMD",
)


def _line_looks_like_gale_or_noise(line: str) -> bool:
    searchable = _prepare_searchable_text(line)
    if not searchable:
        return True
    noise_parts = (
        "PERDER",
        "PROTECAO",
        " PROTECAO",
        "GALE",
        "FAZER ",
        "FACA ",
        "SE PER",
        "SEPER",
        "CONFIA",
        "PRECISAO",
        "COUNTDOWN",
        "ENTRA EM",
    )
    return any(part in searchable for part in noise_parts)


def _is_valid_mend_symbol(token: str) -> bool:
    sym = _normalize_symbol(token)
    if not sym or sym in _MEND_INVALID_SYMBOL_TOKENS:
        return False
    # Acoes/tickers curtos do card MEND (ex.: AMZN, AAPL).
    if sym in _MEND_STOCK_TICKERS or sym in _MEND_SYMBOL_ALIASES:
        return True
    if 2 <= len(sym) <= 5 and sym.isalpha() and sym in _MEND_SYMBOL_MARKERS:
        return True
    if len(sym) < 6 or len(sym) > 14:
        return False
    if any(ch.isdigit() for ch in sym):
        return True
    return any(marker in sym for marker in _MEND_SYMBOL_MARKERS)


def _map_mend_trade_symbol(symbol: str) -> str:
    """Converte simbolos do DOM MEND para o nome usado na corretora/sinal.

    Acoes na Puma: enviar so o ticker (AMZN), nunca AMZN/USD nem AMZNUSD.
    """
    raw = str(symbol or "").strip().upper().replace(" ", "")
    if not raw:
        return ""
    compact = _normalize_symbol(raw)
    mapped = _MEND_SYMBOL_ALIASES.get(compact) or _MEND_SYMBOL_ALIASES.get(raw)
    if mapped:
        return str(mapped)

    # AMZN/USD ou AMZNUSD -> AMZN (e demais acoes conhecidas).
    slash_base = raw.split("/", 1)[0].strip() if "/" in raw else ""
    if slash_base and (slash_base in _MEND_STOCK_TICKERS or slash_base in _MEND_SYMBOL_ALIASES):
        return str(_MEND_SYMBOL_ALIASES.get(slash_base) or slash_base)

    if compact.endswith("USD") and len(compact) > 3:
        base = compact[:-3]
        if base in _MEND_STOCK_TICKERS or base in _MEND_SYMBOL_ALIASES:
            return str(_MEND_SYMBOL_ALIASES.get(base) or base)

    if compact in _MEND_STOCK_TICKERS:
        return compact
    return raw


def _symbols_match(a: str, b: str) -> bool:
    left = _normalize_symbol(_map_mend_trade_symbol(a))
    right = _normalize_symbol(_map_mend_trade_symbol(b))
    return bool(left) and left == right

_MEND_DOM_INSTALL_JS = r"""
() => {
  if (window.__mendCardMonitorInstalled) {
    return { ok: true, already: true };
  }
  window.__mendCardMonitorInstalled = true;
  window.__mendCardMonitorCache = window.__mendCardMonitorCache || { result: null };

  const extractResultFromCard = (card) => {
    if (!card) return null;
    const classes = (card.className || '').toLowerCase().split(/\s+/).filter(Boolean);
    let result = '';
    if (classes.includes('win')) result = 'win';
    else if (classes.includes('loss')) result = 'loss';
    else if (classes.includes('draw') || classes.includes('empate')) result = 'draw';
    const text = (card.innerText || card.textContent || '').trim();
    const upper = text.toUpperCase();
    if (!result) {
      if (/\bWIN\b/.test(upper)) result = 'win';
      else if (/\bLOSS\b/.test(upper)) result = 'loss';
      else if (/\bEMPATE\b/.test(upper) || /\bDRAW\b/.test(upper)) result = 'draw';
    }
    if (!result) return null;
    const subEl = card.querySelector('.rc-sub');
    const subText = subEl ? (subEl.innerText || subEl.textContent || '').trim() : '';
    const galeBlob = `${subText}\n${text}`;
    const galeUpper = galeBlob.toUpperCase();
    let winOnGale = false;
    let galeLevel = 0;
    if (result === 'win') {
      winOnGale = /NO\s+GALE|NA\s+PROTECAO|NA\s+PROTEÇÃO/.test(galeUpper)
        || (/GALE/.test(galeUpper) && /🛡/.test(galeBlob));
      if (winOnGale) {
        const levelMatch = galeUpper.match(/(?:NO\s+GALE|GALE)\s*(\d+)/);
        galeLevel = levelMatch ? Math.max(1, parseInt(levelMatch[1], 10) || 1) : 1;
      }
    }
    return {
      card_class: card.className || '',
      result,
      card_text: text,
      sub_text: subText,
      win_on_gale: winOnGale,
      gale_level: galeLevel,
      captured_at: Date.now(),
    };
  };

  const captureResultCard = (card) => {
    const data = extractResultFromCard(card);
    if (!data) return;
    window.__mendCardMonitorCache.result = data;
  };

  const scanResultCards = () => {
    const selectors = ['#result-card', '.res-card', '[class*="res-card"]'];
    for (const sel of selectors) {
      document.querySelectorAll(sel).forEach((card) => captureResultCard(card));
    }
  };

  scanResultCards();
  const observer = new MutationObserver(() => scanResultCards());
  observer.observe(document.documentElement, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ['class', 'style', 'hidden'],
  });
  return { ok: true, already: false };
}
"""

_MEND_DOM_CLEAR_RESULT_CACHE_JS = r"""
() => {
  if (window.__mendCardMonitorCache) {
    window.__mendCardMonitorCache.result = null;
  }
  return true;
}
"""

_MEND_DOM_SNAPSHOT_JS = r"""
() => {
  const pickSignalCard = () => {
    const card = document.querySelector('#big-alert');
    if (!card) return null;
    const style = window.getComputedStyle(card);
    if (style.display === 'none' || style.visibility === 'hidden') return null;
    const rect = card.getBoundingClientRect();
    if (!rect || rect.width < 10 || rect.height < 10) return null;
    const pick = (sel) => {
      const el = card.querySelector(sel);
      return el ? (el.innerText || el.textContent || '').trim() : '';
    };
    const symbolCandidates = [...card.querySelectorAll('.ba-sym')]
      .map((el) => (el.innerText || el.textContent || '').trim())
      .filter(Boolean);
    const invalidSymbols = new Set([
      'SINAL', 'ENTRADA', 'CONFIANCA', 'PRECISAO', 'PROTECAO', 'PERDER',
      'COMPRA', 'VENDA', 'FECHAR', 'GANHAR', 'VENCER', 'RESULTADO',
    ]);
    const stockTickers = new Set([
      'AMZN', 'AAPL', 'TSLA', 'MSFT', 'META', 'NVDA', 'GOOG', 'GOOGL',
      'NFLX', 'AMD', 'BABA', 'INTC', 'BA', 'DIS', 'COIN', 'UBER',
      'PYPL', 'ORCL', 'IBM', 'NIO', 'PLTR', 'SPY', 'QQQ', 'AAVE', 'AAV',
    ]);
    const hasSymbolShape = (clean) => {
      if (!clean || invalidSymbols.has(clean)) return false;
      if (stockTickers.has(clean)) return true;
      if (clean.length < 6 || clean.length > 14) return false;
      return /USD|USDT|EUR|GBP|JPY|CHF|CAD|AUD|NZD|BTC|ETH|XAU|XAG|US500|USTEC|LINK|\d/.test(clean);
    };
    const pickSymbol = () => {
      for (const text of symbolCandidates) {
        const clean = text.replace(/[^A-Za-z0-9]/g, '').toUpperCase();
        if (hasSymbolShape(clean)) return clean;
      }
      for (const text of symbolCandidates) {
        const clean = text.replace(/[^A-Za-z0-9]/g, '').toUpperCase();
        if (stockTickers.has(clean)) return clean;
        if (clean.length >= 6 && clean.length <= 14 && !invalidSymbols.has(clean) && !/sinal/i.test(text)) {
          return clean;
        }
      }
      return '';
    };
    return {
      card_class: card.className || '',
      symbol: pickSymbol(),
      symbol_candidates: symbolCandidates,
      direction_text: pick('.ba-dir'),
      entry: pick('.ba-entry'),
      countdown: pick('#ba-countdown'),
      precision: pick('.ba-prec'),
      gale: pick('.ba-gale'),
      card_text: (card.innerText || card.textContent || '').trim(),
    };
  };

  const extractResultFromCard = (card) => {
    if (!card) return null;
    const classes = (card.className || '').toLowerCase().split(/\s+/).filter(Boolean);
    let result = '';
    if (classes.includes('win')) result = 'win';
    else if (classes.includes('loss')) result = 'loss';
    else if (classes.includes('draw') || classes.includes('empate')) result = 'draw';
    const text = (card.innerText || card.textContent || '').trim();
    const upper = text.toUpperCase();
    if (!result) {
      if (/\bWIN\b/.test(upper)) result = 'win';
      else if (/\bLOSS\b/.test(upper)) result = 'loss';
      else if (/\bEMPATE\b/.test(upper) || /\bDRAW\b/.test(upper)) result = 'draw';
    }
    if (!result) return null;
    const subEl = card.querySelector('.rc-sub');
    const subText = subEl ? (subEl.innerText || subEl.textContent || '').trim() : '';
    const galeBlob = `${subText}\n${text}`;
    const galeUpper = galeBlob.toUpperCase();
    let winOnGale = false;
    let galeLevel = 0;
    if (result === 'win') {
      winOnGale = /NO\s+GALE|NA\s+PROTECAO|NA\s+PROTEÇÃO/.test(galeUpper)
        || (/GALE/.test(galeUpper) && /🛡/.test(galeBlob));
      if (winOnGale) {
        const levelMatch = galeUpper.match(/(?:NO\s+GALE|GALE)\s*(\d+)/);
        galeLevel = levelMatch ? Math.max(1, parseInt(levelMatch[1], 10) || 1) : 1;
      }
    }
    return {
      card_class: card.className || '',
      result,
      card_text: text,
      sub_text: subText,
      win_on_gale: winOnGale,
      gale_level: galeLevel,
      captured_at: Date.now(),
    };
  };

  const isVisibleEnough = (card) => {
    const style = window.getComputedStyle(card);
    if (style.display === 'none' || style.visibility === 'hidden') return false;
    const rect = card.getBoundingClientRect();
    return !!(rect && rect.width >= 5 && rect.height >= 5);
  };

  const pickResultCard = () => {
    window.__mendCardMonitorCache = window.__mendCardMonitorCache || { result: null };
    const selectors = ['#result-card', '.res-card', '[class*="res-card"]'];
    let best = null;
    for (const sel of selectors) {
      const cards = document.querySelectorAll(sel);
      for (const card of cards) {
        const data = extractResultFromCard(card);
        if (!data) continue;
        if (isVisibleEnough(card)) {
          window.__mendCardMonitorCache.result = data;
          return { ...data, from_cache: false };
        }
        if (!best) best = data;
      }
    }
    if (best) {
      window.__mendCardMonitorCache.result = best;
      return { ...best, from_cache: false };
    }
    const cache = window.__mendCardMonitorCache.result;
    if (cache && cache.result) {
      const ageMs = Date.now() - Number(cache.captured_at || 0);
      if (ageMs >= 0 && ageMs < 300000) {
        return {
          card_class: cache.card_class || '',
          result: cache.result,
          card_text: cache.card_text || '',
          captured_at: cache.captured_at,
          from_cache: true,
          cache_age_ms: ageMs,
        };
      }
    }
    return null;
  };

  return {
    signal: pickSignalCard(),
    result: pickResultCard(),
  };
}
"""

_MEND_WEB_ENTRY_RE = re.compile(
    r"ENTRADA\s*(?:AS|A)?\s*(?P<h>\d{1,2})\s*:\s*(?P<m>\d{2})",
    re.IGNORECASE,
)
_MEND_WEB_GALE_RE = re.compile(
    r"(?:PROTECAO|GALE|PROTECAO\s*\(GALE\)).*?(?:AS|A)?\s*(?P<h>\d{1,2})\s*:\s*(?P<m>\d{2})",
    re.IGNORECASE,
)
_MEND_WEB_GALE_COUNT_RE = re.compile(
    r"(?:FAZER|FACA)\s*(?P<count>\d+)\s*(?:PROTECAO|PROTECOES|GALE)",
    re.IGNORECASE,
)
_MEND_WEB_CONF_RE = re.compile(r"CONFIANCA\s*(?P<v>\d{1,3})", re.IGNORECASE)
_MEND_WEB_PREC_RE = re.compile(r"PRECISAO\s*(?P<v>\d{1,3}(?:[.,]\d+)?)", re.IGNORECASE)
_MEND_WEB_COUNTDOWN_RE = re.compile(
    r"ENTRA\s*EM\s*(?P<m>\d{1,2})\s*:\s*(?P<s>\d{2})",
    re.IGNORECASE,
)
_MEND_RESULT_GALE_LEVEL_RE = re.compile(
    r"(?:NO\s+GALE|GALE)\s*(?P<level>\d+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MendWebCard:
    symbol: str
    direction: str
    entry_time: str
    gale_time: str | None = None
    gale_count: int = 0
    confidence: int | None = None
    precision: int | None = None
    countdown_text: str = ""
    card_side: str = ""
    raw_text: str = ""

    def card_key(self) -> str:
        return f"{self.symbol}|{self.direction}|{self.entry_time}"

    def to_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "direction": self.direction,
            "entry_time": self.entry_time,
            "gale_time": self.gale_time,
            "gale_count": int(self.gale_count),
            "confidence": self.confidence,
            "precision": self.precision,
            "countdown_text": self.countdown_text,
            "card_side": self.card_side,
            "raw_text": self.raw_text,
        }


@dataclass(frozen=True)
class MendWebResult:
    symbol: str
    direction: str
    result: str
    card_side: str = ""
    raw_text: str = ""
    win_on_gale: bool = False
    gale_level: int = 0

    def result_key(self, signal_key: str = "") -> str:
        base = str(signal_key or "").strip() or f"{self.symbol}|{self.direction}"
        return f"{base}|{self.result}"

    def pair_key(self) -> str:
        return f"{self.symbol}|{self.direction.lower()}"

    def to_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "direction": self.direction,
            "result": self.result,
            "card_side": self.card_side,
            "raw_text": self.raw_text,
            "win_on_gale": bool(self.win_on_gale),
            "gale_level": int(self.gale_level),
        }


@dataclass(frozen=True)
class MendSignalContext:
    symbol: str
    direction: str
    entry_time: str
    signal_key: str
    timeframe: str
    signal_ts: float

    def pair_key(self) -> str:
        return f"{self.symbol}|{self.direction.lower()}"


@dataclass
class PendingExecuteEntry:
    signal_key: str
    signal_ctx: MendSignalContext
    card: MendWebCard
    execute_at: float
    armed_at: float
    execute_published: bool = False


@dataclass(frozen=True)
class AwaitingResultEntry:
    signal_ctx: MendSignalContext
    execute_ts: float
    result_deadline_ts: float
    stake_used: float = 0.0


@dataclass
class MendRecoverySettings:
    enabled: bool = False
    base_stake: float = 2.0
    payout_rate: float = 0.85
    target_profit: float = 0.0
    max_stake: float = 500.0
    round_step: float = 0.01


@dataclass
class MendRecoveryState:
    loss_to_recover: float = 0.0
    last_stake: float = 0.0
    last_result: str = ""
    ops_count: int = 0

    def to_dict(self) -> dict[str, object]:
        return {
            "loss_to_recover": float(self.loss_to_recover),
            "last_stake": float(self.last_stake),
            "last_result": str(self.last_result or ""),
            "ops_count": int(self.ops_count),
        }

    @classmethod
    def from_dict(cls, raw: object) -> "MendRecoveryState":
        if not isinstance(raw, dict):
            return cls()
        return cls(
            loss_to_recover=float(raw.get("loss_to_recover") or 0.0),
            last_stake=float(raw.get("last_stake") or 0.0),
            last_result=str(raw.get("last_result") or ""),
            ops_count=max(0, int(raw.get("ops_count") or 0)),
        )


def _round_mend_stake(value: float, step: float = 0.01) -> float:
    safe_step = max(0.01, float(step or 0.01))
    rounded = round(float(value) / safe_step) * safe_step
    return round(max(safe_step, rounded), 2)


def resolve_mend_recovery_settings(cfg) -> MendRecoverySettings:
    gui = getattr(cfg, "gui", None)
    payout_cfg = float(getattr(cfg, "payout", 0.85) or 0.85)
    payout_raw = float(getattr(gui, "mend_recovery_payout_rate", 0.0) or 0.0) if gui is not None else 0.0
    payout = payout_raw if payout_raw > 0 else payout_cfg
    payout = max(0.01, min(0.99, float(payout)))
    base = max(0.01, float(getattr(gui, "mend_recovery_base_stake", 2.0) or 2.0)) if gui else 2.0
    target = max(0.0, float(getattr(gui, "mend_recovery_target_profit", 0.0) or 0.0)) if gui else 0.0
    if target <= 0:
        target = _round_mend_stake(base * payout)
    return MendRecoverySettings(
        enabled=bool(getattr(gui, "mend_recovery_enabled", False)) if gui is not None else False,
        base_stake=float(base),
        payout_rate=float(payout),
        target_profit=float(target),
        max_stake=max(base, float(getattr(gui, "mend_recovery_max_stake", 500.0) or 500.0)) if gui else 500.0,
        round_step=max(0.01, float(getattr(gui, "mend_recovery_round_step", 0.01) or 0.01)) if gui else 0.01,
    )


def calc_mend_recovery_stake(
    settings: MendRecoverySettings,
    loss_to_recover: float,
) -> tuple[float, float, float, str]:
    """
    Calcula lote para cobrir prejuízo acumulado + lucro alvo configurável.

    Retorna (stake, tp_profit_esperado, target_profit_usado, descricao).
    Fórmula: stake * payout >= loss_to_recover + target_profit
    """
    payout = max(0.01, min(0.99, float(settings.payout_rate)))
    base = max(0.01, float(settings.base_stake))
    target = max(0.0, float(settings.target_profit))
    loss = max(0.0, float(loss_to_recover))

    if not settings.enabled or loss <= 0:
        stake = _round_mend_stake(base, settings.round_step)
        stake = min(stake, float(settings.max_stake))
        tp_profit = _round_mend_stake(stake * payout)
        desc = f"MEND recovery: mão base $ {stake:.2f} (TP ~$ {tp_profit:.2f})"
        return stake, tp_profit, target, desc

    required = loss + target
    stake = required / payout
    stake = max(base, stake)
    stake = min(stake, float(settings.max_stake))
    stake = _round_mend_stake(stake, settings.round_step)
    tp_profit = _round_mend_stake(stake * payout)
    desc = (
        f"MEND recovery: prejuízo $ {loss:.2f} + alvo $ {target:.2f} "
        f"=> lote $ {stake:.2f} (TP ~$ {tp_profit:.2f} @ {payout * 100:.0f}%)"
    )
    return stake, tp_profit, target, desc


def apply_mend_recovery_result(
    state: MendRecoveryState,
    *,
    result: str,
    stake_used: float,
) -> MendRecoveryState:
    res = str(result or "").strip().lower()
    stake = max(0.0, float(stake_used))
    if res == "win":
        return MendRecoveryState(
            loss_to_recover=0.0,
            last_stake=stake,
            last_result="win",
            ops_count=int(state.ops_count) + 1,
        )
    if res == "loss":
        return MendRecoveryState(
            loss_to_recover=_round_mend_stake(float(state.loss_to_recover) + stake),
            last_stake=stake,
            last_result="loss",
            ops_count=int(state.ops_count) + 1,
        )
    return MendRecoveryState(
        loss_to_recover=float(state.loss_to_recover),
        last_stake=stake,
        last_result=res or "draw",
        ops_count=int(state.ops_count) + 1,
    )


def _attach_mend_recovery_to_payload(
    payload: dict[str, object],
    *,
    stake: float,
    loss_to_recover: float,
    target_profit: float,
    tp_profit: float,
    description: str,
    recovery_enabled: bool,
) -> None:
    payload["stake"] = float(stake)
    payload["stake_value"] = float(stake)
    payload["mend_recovery_enabled"] = bool(recovery_enabled)
    payload["mend_recovery_loss"] = float(loss_to_recover)
    payload["mend_recovery_target_profit"] = float(target_profit)
    payload["mend_recovery_tp_profit"] = float(tp_profit)
    payload["mend_recovery_description"] = str(description or "")


@dataclass(frozen=True)
class MendDomSnapshot:
    card: MendWebCard | None
    result: MendWebResult | None


def _result_from_card_class(card_class: str) -> str:
    classes = {part.strip().lower() for part in str(card_class or "").split() if part.strip()}
    if "win" in classes:
        return "win"
    if "loss" in classes:
        return "loss"
    if "draw" in classes or "empate" in classes:
        return "draw"
    return ""


def _direction_from_text(value: str) -> str:
    text = _prepare_searchable_text(value)
    if "COMPRA" in text or " CALL " in f" {text} ":
        return "call"
    if "VENDA" in text or " PUT " in f" {text} ":
        return "put"
    return ""


def _direction_from_card_class(card_class: str) -> str:
    classes = {part.strip().lower() for part in str(card_class or "").split() if part.strip()}
    if "call" in classes:
        return "call"
    if "put" in classes:
        return "put"
    return ""


def _parse_result_gale_info(
    *,
    searchable: str,
    raw_text: str,
    sub_text: str = "",
    result: str,
    dom_win_on_gale: bool = False,
    dom_gale_level: int = 0,
) -> tuple[bool, int]:
    if str(result or "").strip().lower() != "win":
        return False, 0
    if bool(dom_win_on_gale):
        level = int(dom_gale_level or 0)
        return True, max(1, level)

    combined = _prepare_searchable_text(
        "\n".join(part for part in (sub_text, searchable, raw_text) if str(part or "").strip())
    )
    raw_blob = "\n".join(part for part in (sub_text, raw_text) if str(part or "").strip())
    win_on_gale = bool(
        re.search(r"NO\s+GALE", combined, re.IGNORECASE)
        or re.search(r"NA\s+PROTECAO", combined, re.IGNORECASE)
        or ("GALE" in combined and "🛡" in raw_blob)
    )
    if not win_on_gale:
        return False, 0

    level = 1
    level_match = _MEND_RESULT_GALE_LEVEL_RE.search(combined)
    if level_match is not None:
        try:
            level = max(1, int(level_match.group("level")))
        except (TypeError, ValueError):
            level = 1
    return True, level


def _parse_confidence_precision(searchable: str) -> tuple[int | None, int | None]:
    confidence = None
    precision = None
    conf_match = _MEND_WEB_CONF_RE.search(searchable)
    if conf_match is not None:
        confidence = int(conf_match.group("v"))
    prec_match = _MEND_WEB_PREC_RE.search(searchable)
    if prec_match is not None:
        try:
            precision = int(float(str(prec_match.group("v")).replace(",", ".")))
        except Exception:
            precision = None
    return confidence, precision


def _parse_countdown_seconds(text: str) -> int | None:
    searchable = _prepare_searchable_text(str(text or ""))
    match = _MEND_WEB_COUNTDOWN_RE.search(searchable)
    if match is None:
        return None
    try:
        return int(match.group("m")) * 60 + int(match.group("s"))
    except Exception:
        return None


def _entry_epoch_today(entry_time: str, now_ts: float) -> float:
    parts = str(entry_time or "").strip().split(":")
    if len(parts) < 2:
        return float(now_ts)
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except Exception:
        return float(now_ts)
    now_dt = datetime.datetime.fromtimestamp(float(now_ts))
    target = now_dt.replace(hour=hour, minute=minute, second=0, microsecond=0)
    delta = target.timestamp() - float(now_ts)
    if delta < -300.0:
        target += datetime.timedelta(days=1)
    elif delta < 0.0:
        return float(now_ts)
    return float(target.timestamp())


def resolve_execute_at(
    *,
    entry_time: str,
    countdown_text: str,
    now_ts: float,
    advance_seconds: float = 0.0,
) -> float:
    countdown_seconds = _parse_countdown_seconds(countdown_text)
    if countdown_seconds is not None and countdown_seconds >= 0:
        target = float(now_ts) + float(countdown_seconds)
    else:
        target = _entry_epoch_today(entry_time, now_ts)
    advance = max(0.0, float(advance_seconds or 0.0))
    return float(target) - advance


def _timeframe_to_seconds(value: str) -> int:
    text = str(value or "").strip().upper()
    if not text:
        return 60
    match = re.fullmatch(r"M(?P<m>\d+)", text)
    if match is not None:
        return max(60, int(match.group("m")) * 60)
    match = re.fullmatch(r"H(?P<h>\d+)", text)
    if match is not None:
        return max(60, int(match.group("h")) * 3600)
    return 60


def _result_wait_seconds(timeframe: str) -> float:
    tf_seconds = float(_timeframe_to_seconds(timeframe))
    return max(180.0, tf_seconds + 180.0)


def _signal_hash_suffix(seed: str) -> str:
    return hashlib.sha1(seed.encode("utf-8", errors="ignore")).hexdigest()[:8]


def build_mend_signal_key(card: MendWebCard, *, timeframe: str, signal_ts: float) -> str:
    symbol = _normalize_symbol(card.symbol).lower()
    direction = str(card.direction or "").strip().lower()
    timeframe_norm = str(timeframe or "M1").strip().upper().lower()
    ts_int = int(float(signal_ts))
    seed = "|".join(
        [
            symbol,
            direction,
            timeframe_norm,
            str(ts_int),
            str(card.entry_time or "").strip(),
            str(card.gale_time or "").strip(),
            str(card.raw_text or "").strip(),
        ]
    )
    return f"mend_{symbol}_{direction}_{timeframe_norm}_{ts_int}_{_signal_hash_suffix(seed)}"


def _pick_symbol_from_dom(data: dict[str, object]) -> str:
    direct = _normalize_symbol(str(data.get("symbol") or ""))
    if _is_valid_mend_symbol(direct):
        return direct

    candidates = data.get("symbol_candidates")
    if isinstance(candidates, list):
        # Prioriza tickers curtos/acoes e pares longos; ignora ruido tipo "SINAL".
        ranked: list[str] = []
        for item in candidates:
            token = _normalize_symbol(str(item or ""))
            if not token or token in _MEND_INVALID_SYMBOL_TOKENS:
                continue
            if "SINAL" in token:
                continue
            ranked.append(token)
        for token in ranked:
            if token in _MEND_STOCK_TICKERS or token in _MEND_SYMBOL_ALIASES:
                return token
        for token in ranked:
            if _is_valid_mend_symbol(token):
                return token

    card_text = str(data.get("card_text") or data.get("raw_text") or "")
    for line in card_text.splitlines():
        if _line_looks_like_gale_or_noise(line):
            continue
        searchable = _prepare_searchable_text(line)
        for match in re.finditer(r"\b([A-Z]{2,5})\b", searchable):
            token = _normalize_symbol(match.group(1))
            if token in _MEND_STOCK_TICKERS or token in _MEND_SYMBOL_ALIASES:
                return token
        for match in re.finditer(r"\b([A-Z0-9]{6,14})\b", searchable):
            token = _normalize_symbol(match.group(1))
            if _is_valid_mend_symbol(token):
                return token
    return ""


def parse_mend_web_card_dom(data: dict[str, object]) -> MendWebCard | None:
    symbol = _pick_symbol_from_dom(data)
    card_class = str(data.get("card_class") or "")
    direction = _direction_from_card_class(card_class) or _direction_from_text(str(data.get("direction_text") or ""))

    entry_raw = str(data.get("entry") or "").strip()
    gale_raw = str(data.get("gale") or "").strip()
    precision_raw = str(data.get("precision") or "").strip()
    searchable = _prepare_searchable_text("\n".join(part for part in (entry_raw, gale_raw, precision_raw) if part))

    entry_match = _MEND_WEB_ENTRY_RE.search(searchable)
    if entry_match is None or not direction or not _is_valid_mend_symbol(symbol):
        return None

    entry_time = f"{int(entry_match.group('h')):02d}:{entry_match.group('m')}"
    gale_match = _MEND_WEB_GALE_RE.search(searchable)
    gale_time = None
    if gale_match is not None:
        gale_time = f"{int(gale_match.group('h')):02d}:{gale_match.group('m')}"

    gale_count = 0
    gale_count_match = _MEND_WEB_GALE_COUNT_RE.search(searchable)
    if gale_count_match is not None:
        try:
            gale_count = max(0, int(gale_count_match.group("count")))
        except Exception:
            gale_count = 0

    confidence, precision = _parse_confidence_precision(searchable)
    countdown_text = str(data.get("countdown") or "").strip()
    symbol = _map_mend_trade_symbol(symbol)
    raw_parts = [
        symbol,
        str(data.get("direction_text") or "").strip(),
        entry_raw,
        countdown_text,
        precision_raw,
        gale_raw,
    ]
    raw_text = str(data.get("card_text") or "").strip() or "\n".join(part for part in raw_parts if part)

    return MendWebCard(
        symbol=symbol,
        direction=direction,
        entry_time=entry_time,
        gale_time=gale_time,
        gale_count=gale_count,
        confidence=confidence,
        precision=precision,
        countdown_text=countdown_text,
        card_side=_direction_from_card_class(card_class),
        raw_text=raw_text,
    )


def parse_mend_web_result_dom(data: dict[str, object]) -> MendWebResult | None:
    card_class = str(data.get("card_class") or "")
    result = _result_from_card_class(card_class) or str(data.get("result") or "").strip().lower()
    raw_text = str(data.get("card_text") or "").strip()
    searchable = _prepare_searchable_text(raw_text)
    if result not in {"win", "loss", "draw"}:
        if " WIN " in f" {searchable} ":
            result = "win"
        elif " LOSS " in f" {searchable} ":
            result = "loss"
        elif " EMPATE " in f" {searchable} " or " DRAW " in f" {searchable} ":
            result = "draw"
    if result not in {"win", "loss", "draw"}:
        return None

    symbol = ""
    direction = ""
    pair_match = _MEND_RESULT_PAIR_RE.search(searchable)
    if pair_match is not None:
        symbol = _normalize_symbol(pair_match.group(1))
        direction = _direction_from_text(pair_match.group(2))
    if len(symbol) < 2 or not direction:
        for line in raw_text.splitlines():
            line_text = str(line or "").strip()
            if not line_text:
                continue
            line_search = _prepare_searchable_text(line_text)
            if not _is_valid_mend_symbol(symbol):
                for sym_match in re.finditer(r"\b([A-Z]{2,5}|[A-Z0-9]{6,14})\b", line_search):
                    token = _normalize_symbol(sym_match.group(1))
                    if _is_valid_mend_symbol(token):
                        symbol = token
                        break
            dir_value = _direction_from_text(line_text)
            if dir_value and not direction:
                direction = dir_value
    if not _is_valid_mend_symbol(symbol) or not direction:
        return None

    symbol = _map_mend_trade_symbol(symbol)

    sub_text = str(data.get("sub_text") or "").strip()
    win_on_gale, gale_level = _parse_result_gale_info(
        searchable=searchable,
        raw_text=raw_text,
        sub_text=sub_text,
        result=result,
        dom_win_on_gale=bool(data.get("win_on_gale")),
        dom_gale_level=int(data.get("gale_level") or 0),
    )

    return MendWebResult(
        symbol=symbol,
        direction=direction,
        result=result,
        card_side=result,
        raw_text=raw_text,
        win_on_gale=win_on_gale,
        gale_level=gale_level,
    )


def _resolve_signal_ctx_for_result(
    trade_result: MendWebResult,
    *,
    pending_signals: dict[str, MendSignalContext],
    awaiting_result: dict[str, AwaitingResultEntry],
) -> MendSignalContext | None:
    pair_key = trade_result.pair_key()
    direct = pending_signals.get(pair_key)
    if direct is not None:
        return direct

    matches = [entry.signal_ctx for entry in awaiting_result.values() if entry.signal_ctx.pair_key() == pair_key]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return max(matches, key=lambda ctx: float(ctx.signal_ts))

    symbol_matches = [
        entry.signal_ctx
        for entry in awaiting_result.values()
        if _symbols_match(entry.signal_ctx.symbol, trade_result.symbol)
    ]
    if len(symbol_matches) == 1:
        return symbol_matches[0]
    if len(symbol_matches) > 1:
        return max(symbol_matches, key=lambda ctx: float(ctx.signal_ts))

    if len(awaiting_result) == 1:
        only_ctx = next(iter(awaiting_result.values())).signal_ctx
        if _symbols_match(only_ctx.symbol, trade_result.symbol):
            return only_ctx
    return None


class MendDomScraper:
    """Raspagem do card #big-alert via Playwright + Chrome DevTools Protocol."""

    def __init__(self, *, cdp_url: str, site_url_match: str) -> None:
        self._cdp_url = str(cdp_url or "http://127.0.0.1:9222").strip() or "http://127.0.0.1:9222"
        self._site_url_match = str(site_url_match or "").strip().lower()
        self._playwright = None
        self._browser = None
        self._last_error = ""
        self._last_debug = ""
        self._hooked_pages: set[int] = set()

    def _ensure_page_hooks(self, page) -> None:
        page_id = int(id(page))
        if page_id in self._hooked_pages:
            return
        try:
            page.evaluate(_MEND_DOM_INSTALL_JS)
            self._hooked_pages.add(page_id)
        except Exception:
            pass

    def clear_result_cache(self) -> None:
        if not self.connect():
            return
        try:
            browser = self._browser
            if browser is None:
                return
            for context in browser.contexts:
                for page in context.pages:
                    page_url = str(page.url or "").lower()
                    if self._site_url_match and self._site_url_match not in page_url:
                        continue
                    try:
                        page.evaluate(_MEND_DOM_CLEAR_RESULT_CACHE_JS)
                    except Exception:
                        pass
        except Exception:
            pass

    @property
    def last_debug(self) -> str:
        return str(self._last_debug or "")

    @property
    def last_error(self) -> str:
        return str(self._last_error or "")

    def connect(self) -> bool:
        try:
            from playwright.sync_api import sync_playwright
        except Exception as e:
            self._last_error = f"playwright nao instalado: {e}"
            return False

        if self._browser is not None:
            return True

        try:
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.connect_over_cdp(self._cdp_url)
            self._last_error = ""
            return True
        except Exception as e:
            self._last_error = str(e)
            self.close()
            return False

    def read_snapshot(self) -> MendDomSnapshot:
        if not self.connect():
            return MendDomSnapshot(card=None, result=None)

        try:
            browser = self._browser
            if browser is None:
                return MendDomSnapshot(card=None, result=None)
            for context in browser.contexts:
                for page in context.pages:
                    page_url = str(page.url or "").lower()
                    if self._site_url_match and self._site_url_match not in page_url:
                        continue
                    self._ensure_page_hooks(page)
                    raw = page.evaluate(_MEND_DOM_SNAPSHOT_JS)
                    if not isinstance(raw, dict):
                        continue
                    card_data = raw.get("signal")
                    result_data = raw.get("result")
                    card = (
                        parse_mend_web_card_dom(card_data)
                        if isinstance(card_data, dict)
                        else None
                    )
                    result = (
                        parse_mend_web_result_dom(result_data)
                        if isinstance(result_data, dict)
                        else None
                    )
                    if card is not None:
                        self._last_debug = ""
                    elif isinstance(card_data, dict):
                        self._last_debug = json.dumps(card_data, ensure_ascii=True)[:500]
                    elif result is None:
                        self._last_debug = "card #big-alert nao visivel no momento"
                    return MendDomSnapshot(card=card, result=result)
            self._last_debug = "pagina mendindicador.com nao encontrada"
            return MendDomSnapshot(card=None, result=None)
        except Exception as e:
            self._last_error = str(e)
            self.close()
            return MendDomSnapshot(card=None, result=None)

    def read_card(self) -> MendWebCard | None:
        return self.read_snapshot().card

    def close(self) -> None:
        try:
            if self._browser is not None:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._playwright is not None:
                self._playwright.stop()
        except Exception:
            pass
        self._browser = None
        self._playwright = None


def read_mend_card_dom(
    *,
    cdp_url: str = "http://127.0.0.1:9222",
    site_url_match: str = "mendindicador.com",
    scraper: MendDomScraper | None = None,
) -> MendWebCard | None:
    owns_scraper = scraper is None
    active = scraper or MendDomScraper(cdp_url=cdp_url, site_url_match=site_url_match)
    try:
        return active.read_card()
    finally:
        if owns_scraper:
            active.close()


def build_panel_signal_from_card(
    card: MendWebCard,
    *,
    timeframe: str,
    source_name: str,
    action: str = "execute",
    signal_key: str | None = None,
    stake: float | None = None,
    recovery_meta: dict[str, object] | None = None,
) -> dict[str, object]:
    action_value = str(action or "execute").strip().lower()
    if action_value not in {"arm", "execute"}:
        action_value = "execute"
    mend_stage = "armed" if action_value == "arm" else "confirmed"
    now_ts = float(time.time())
    trade_symbol = _map_mend_trade_symbol(card.symbol)
    payload: dict[str, object] = {
        "symbol": trade_symbol,
        "direction": card.direction,
        "timeframe": str(timeframe or "M1").strip().upper(),
        "action": action_value,
        "event": "signal",
        "timestamp": now_ts,
        "ts": now_ts,
        "source_name": source_name,
        "fonte": source_name,
        "signal_source": source_name,
        "source": "mend-card-monitor",
        "origin": "mend-card-monitor/web-dom",
        "mode": "mend",
        "mend_stage": mend_stage,
        "raw_alert": card.raw_text,
        "entry_time": card.entry_time,
        "signal_key": str(signal_key or "").strip() or card.card_key(),
    }
    if card.countdown_text:
        payload["countdown_text"] = card.countdown_text
    if card.gale_time:
        payload["gale_time"] = card.gale_time
    if card.gale_count > 0:
        payload["gale_count"] = int(card.gale_count)
    if card.confidence is not None:
        payload["confidence_percent"] = int(card.confidence)
    if card.precision is not None:
        payload["precision_percent"] = int(card.precision)
    if stake is not None and float(stake) > 0:
        meta = dict(recovery_meta or {})
        _attach_mend_recovery_to_payload(
            payload,
            stake=float(stake),
            loss_to_recover=float(meta.get("loss_to_recover") or 0.0),
            target_profit=float(meta.get("target_profit") or 0.0),
            tp_profit=float(meta.get("tp_profit") or 0.0),
            description=str(meta.get("description") or ""),
            recovery_enabled=bool(meta.get("enabled", False)),
        )
    return payload


def build_panel_result_label(
    *,
    result: str,
    win_on_gale: bool = False,
    gale_level: int = 0,
) -> str:
    base = str(result or "").strip().lower()
    if base == "draw":
        return "DRAW"
    if base == "empate":
        return "DRAW"
    if base == "win":
        if win_on_gale:
            level = max(1, int(gale_level or 1))
            return f"WIN (Gale {level})"
        return "WIN"
    if base == "loss":
        return "LOSS"
    return str(result or "").strip().upper()


def build_panel_result_payload(
    *,
    result: MendWebResult,
    signal_ctx: MendSignalContext,
    source_name: str,
    stake_used: float | None = None,
    recovery_state: MendRecoveryState | None = None,
) -> dict[str, object]:
    now_ts = float(time.time())
    stake_num = max(0.0, float(stake_used or 0.0))
    payout_guess = 0.85
    profit_estimate = 0.0
    if result.result == "win":
        profit_estimate = _round_mend_stake(stake_num * payout_guess) if stake_num > 0 else 1.0
    elif result.result == "loss":
        profit_estimate = -stake_num if stake_num > 0 else -1.0
    win_on_gale = bool(result.win_on_gale) and result.result == "win"
    gale_level = int(result.gale_level or 0) if win_on_gale else 0
    gale_step = gale_level if win_on_gale else 0
    result_stage = "gale" if win_on_gale else "entry"
    result_label = build_panel_result_label(
        result=result.result,
        win_on_gale=win_on_gale,
        gale_level=gale_level,
    )
    payload: dict[str, object] = {
        "symbol": _map_mend_trade_symbol(result.symbol),
        "direction": result.direction,
        "timeframe": str(signal_ctx.timeframe or "M1").strip().upper(),
        "timestamp": float(signal_ctx.signal_ts),
        "ts": float(signal_ctx.signal_ts),
        "event": "signal_result",
        "signal_key": str(signal_ctx.signal_key),
        "result": str(result.result),
        "effective_result": str(result.result),
        "profit_estimate": float(profit_estimate),
        "close_price": 0.0,
        "resolved_ts": now_ts,
        "result_source": "mend-web-dom",
        "effective_result_source": "mend-web-dom",
        "source_name": source_name,
        "fonte": source_name,
        "signal_source": source_name,
        "source": "mend-card-monitor",
        "origin": "mend-card-monitor/web-dom",
        "mode": "mend",
        "raw_alert": result.raw_text,
        "entry_time": signal_ctx.entry_time,
        "result_label": result_label,
        "win_on_gale": win_on_gale,
        "is_gale": win_on_gale,
        "result_stage": result_stage,
        "gale_level": gale_level,
        "gale_step": gale_step,
    }
    if win_on_gale:
        payload["status"] = f"fechado / win (gale {gale_step})"
    else:
        payload["status"] = f"fechado / {str(result.result).strip().lower()}"
    if stake_num > 0:
        payload["stake_used"] = float(stake_num)
        payload["stake"] = float(stake_num)
    if recovery_state is not None:
        payload["mend_recovery_loss_after"] = float(recovery_state.loss_to_recover)
        payload["mend_recovery_last_result"] = str(recovery_state.last_result or "")
    return payload


def _publish_card_signal(
    *,
    payload: dict[str, object],
    base_url: str,
    publish_path: str,
    robot_id: str,
    api_key: str,
    publish_event_type: str,
    dry_run: bool,
    timeout_seconds: float,
    log_label: str,
) -> tuple[bool, int | None, str]:
    status_code, response_body = _post_signal(
        base_url=base_url,
        publish_path=publish_path,
        robot_id=robot_id,
        api_key=api_key,
        publish_event_type=publish_event_type,
        signal=payload,
        dry_run=bool(dry_run),
        timeout_seconds=timeout_seconds,
    )
    code = int(status_code) if status_code is not None else 0
    if code and 200 <= code < 300:
        return True, status_code, str(response_body or "")
    if status_code is None and bool(dry_run):
        return True, None, str(response_body or "")
    if code == 401:
        logger.error(
            "Painel rejeitou API key (HTTP 401) ao publicar %s. Preencha 'API key painel' na UI e clique Salvar.",
            log_label,
        )
    else:
        logger.error(
            "Falha ao publicar %s no painel: HTTP %s %s",
            log_label,
            status_code,
            str(response_body or "")[:300],
        )
    return False, status_code, str(response_body or "")


def _prune_pending_execute(
    pending_execute: dict[str, PendingExecuteEntry],
    *,
    now: float,
    max_age_seconds: float,
) -> None:
    for signal_key in list(pending_execute.keys()):
        entry = pending_execute[signal_key]
        if entry.execute_published:
            pending_execute.pop(signal_key, None)
            continue
        if float(now) - float(entry.execute_at) > float(max_age_seconds):
            logger.warning("MEND execute expirado sem publicar: %s entrada=%s", signal_key, entry.card.entry_time)
            pending_execute.pop(signal_key, None)


def _prune_awaiting_result(
    awaiting_result: dict[str, AwaitingResultEntry],
    *,
    now: float,
) -> None:
    for signal_key in list(awaiting_result.keys()):
        entry = awaiting_result[signal_key]
        if float(now) > float(entry.result_deadline_ts):
            logger.warning("MEND resultado nao recebido a tempo: %s", signal_key)
            awaiting_result.pop(signal_key, None)


def _card_key_from_ctx(signal_ctx: MendSignalContext) -> str:
    return f"{signal_ctx.symbol}|{signal_ctx.direction.lower()}|{signal_ctx.entry_time}"


class MendCardMonitorStateStore:
    """Persiste cards ja publicados e estado de recuperacao de loss."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        self._cards: dict[str, dict[str, object]] = {}
        self._recovery = MendRecoveryState()
        self.load()

    def load(self) -> None:
        if not self._path.is_file():
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except Exception:
            logger.warning("MEND state: falha ao ler %s; iniciando vazio.", self._path)
            return
        cards = raw.get("cards") if isinstance(raw, dict) else None
        if isinstance(cards, dict):
            self._cards = {str(k): dict(v) for k, v in cards.items() if isinstance(v, dict)}
        self._recovery = MendRecoveryState.from_dict(raw.get("recovery") if isinstance(raw, dict) else None)

    def save(self) -> None:
        payload = {
            "version": 2,
            "cards": self._cards,
            "recovery": self._recovery.to_dict(),
        }
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            logger.exception("MEND state: falha ao salvar %s", self._path)

    def get_recovery(self) -> MendRecoveryState:
        return MendRecoveryState.from_dict(self._recovery.to_dict())

    def set_recovery(self, state: MendRecoveryState) -> None:
        self._recovery = MendRecoveryState.from_dict(state.to_dict())
        self.save()

    def prune(self, *, now: float, max_age_seconds: float) -> None:
        keep_seconds = max(600.0, float(max_age_seconds) * 3.0)
        changed = False
        for card_key in list(self._cards.keys()):
            rec = self._cards.get(card_key)
            if not isinstance(rec, dict):
                self._cards.pop(card_key, None)
                changed = True
                continue
            if bool(rec.get("result_published")):
                updated_at = float(rec.get("result_at") or rec.get("execute_ts") or rec.get("armed_at") or 0.0)
            else:
                updated_at = float(rec.get("armed_at") or 0.0)
            if updated_at > 0.0 and (float(now) - updated_at) > keep_seconds:
                self._cards.pop(card_key, None)
                changed = True
        if changed:
            self.save()

    def get(self, card_key: str) -> dict[str, object] | None:
        rec = self._cards.get(str(card_key or "").strip())
        return dict(rec) if isinstance(rec, dict) else None

    def is_armed(self, card_key: str) -> bool:
        rec = self.get(card_key)
        return bool(rec and rec.get("armed"))

    def is_executed(self, card_key: str) -> bool:
        rec = self.get(card_key)
        return bool(rec and rec.get("execute_published"))

    def is_result_published(self, card_key: str) -> bool:
        rec = self.get(card_key)
        return bool(rec and rec.get("result_published"))

    def mark_armed(
        self,
        card_key: str,
        *,
        signal_key: str,
        signal_ctx: MendSignalContext,
        armed_at: float,
    ) -> None:
        self._cards[str(card_key)] = {
            "card_key": str(card_key),
            "signal_key": str(signal_key),
            "symbol": str(signal_ctx.symbol),
            "direction": str(signal_ctx.direction),
            "entry_time": str(signal_ctx.entry_time),
            "timeframe": str(signal_ctx.timeframe),
            "signal_ts": float(signal_ctx.signal_ts),
            "armed_at": float(armed_at),
            "armed": True,
            "execute_published": False,
            "execute_ts": 0.0,
            "result_published": False,
            "result_dedupe_key": "",
            "result_at": 0.0,
        }
        self.save()

    def mark_executed(self, card_key: str, *, execute_ts: float) -> None:
        rec = self._cards.get(str(card_key))
        if not isinstance(rec, dict):
            return
        rec["execute_published"] = True
        rec["execute_ts"] = float(execute_ts)
        self.save()

    def mark_result(self, card_key: str, *, result_dedupe_key: str, result_at: float) -> None:
        rec = self._cards.get(str(card_key))
        if not isinstance(rec, dict):
            rec = {"card_key": str(card_key), "armed": True}
            self._cards[str(card_key)] = rec
        rec["result_published"] = True
        rec["result_dedupe_key"] = str(result_dedupe_key or "")
        rec["result_at"] = float(result_at)
        self.save()

    def bootstrap_sets(self) -> tuple[set[str], set[str]]:
        armed: set[str] = set()
        executed: set[str] = set()
        for card_key, rec in self._cards.items():
            if not isinstance(rec, dict):
                continue
            if rec.get("armed"):
                armed.add(card_key)
            if rec.get("execute_published"):
                executed.add(card_key)
        return armed, executed


def _restore_runtime_state_for_card(
    *,
    card_key: str,
    card: MendWebCard,
    state_store: MendCardMonitorStateStore,
    pending_execute: dict[str, PendingExecuteEntry],
    awaiting_result: dict[str, AwaitingResultEntry],
    pending_signals: dict[str, MendSignalContext],
    executed_keys: set[str],
    timeframe: str,
    now: float,
    execute_advance_seconds: float = 0.0,
) -> None:
    rec = state_store.get(card_key)
    if not isinstance(rec, dict) or not rec.get("armed"):
        return
    signal_ctx = MendSignalContext(
        symbol=str(rec.get("symbol") or card.symbol),
        direction=str(rec.get("direction") or card.direction),
        entry_time=str(rec.get("entry_time") or card.entry_time),
        signal_key=str(rec.get("signal_key") or ""),
        timeframe=str(rec.get("timeframe") or timeframe),
        signal_ts=float(rec.get("signal_ts") or now),
    )
    if not str(signal_ctx.signal_key or "").strip():
        return
    pending_signals[signal_ctx.pair_key()] = signal_ctx
    if state_store.is_result_published(card_key):
        return
    if state_store.is_executed(card_key):
        executed_keys.add(card_key)
        if signal_ctx.signal_key not in awaiting_result:
            execute_ts = float(rec.get("execute_ts") or now)
            awaiting_result[signal_ctx.signal_key] = AwaitingResultEntry(
                signal_ctx=signal_ctx,
                execute_ts=execute_ts,
                result_deadline_ts=execute_ts + _result_wait_seconds(signal_ctx.timeframe),
            )
        return
    if card_key not in pending_execute:
        pending_execute[card_key] = PendingExecuteEntry(
            signal_key=signal_ctx.signal_key,
            signal_ctx=signal_ctx,
            card=card,
            execute_at=resolve_execute_at(
                entry_time=card.entry_time,
                countdown_text=card.countdown_text,
                now_ts=now,
                advance_seconds=execute_advance_seconds,
            ),
            armed_at=float(rec.get("armed_at") or now),
            execute_published=False,
        )


def run_mend_card_monitor(
    *,
    config_path: str = "config.toml",
    log_level: str = "INFO",
    poll_interval: float = 0.50,
    signal_max_age_seconds: float = 120.0,
    default_timeframe: str = "M1",
    source_name: str = "mend-web",
    cdp_url: str = "http://127.0.0.1:9222",
    site_url_match: str = "mendindicador.com",
    execute_advance_seconds: float | Callable[[], float] = 0.0,
    dry_run: bool = False,
    api_key_override: str | None = None,
    state_path: str | None = None,
    on_signal: Callable[[dict[str, object], MendWebCard], None] | None = None,
    on_result: Callable[[dict[str, object], MendWebResult], None] | None = None,
    stop_requested: Callable[[], bool] | None = None,
    log_handler: logging.Handler | None = None,
) -> int:
    configure_logging(str(log_level))
    if log_handler is not None:
        logger.addHandler(log_handler)
    cfg = load_config(str(config_path))
    gui = cfg.gui
    panel = cfg.api.panel

    if not bool(getattr(panel, "enabled", False)):
        raise RuntimeError("api.panel.enabled=false no config.toml")

    base_url = str(getattr(panel, "base_url", "") or "").strip().rstrip("/")
    if not base_url:
        raise RuntimeError("api.panel.base_url não configurado")

    robot_id = str(getattr(panel, "robot_id", "default") or "default").strip()
    api_key_env = str(getattr(panel, "api_key_env", "ROBO_PANEL_API_KEY") or "ROBO_PANEL_API_KEY").strip()
    api_key = str(api_key_override or "").strip() or _panel_api_key(api_key_env, robot_id)
    publish_path = str(getattr(panel, "signals_path", "/api/robot/signals") or "/api/robot/signals").strip()
    publish_event_type = "signal.received"
    timeout_seconds = float(getattr(panel, "timeout_seconds", 1.5) or 1.5)

    poll_value = float(poll_interval or getattr(gui, "mend_card_poll_seconds", 0.5) or 0.5)
    max_age_value = float(
        signal_max_age_seconds or getattr(gui, "mend_card_signal_max_age_seconds", 120.0) or 120.0
    )
    timeframe_value = str(
        default_timeframe or getattr(gui, "mend_card_default_timeframe", "M1") or "M1"
    ).strip().upper()
    source_value = str(source_name or getattr(gui, "mend_card_source_name", "mend-web") or "mend-web").strip()
    cdp_value = str(cdp_url or getattr(gui, "mend_card_cdp_url", "http://127.0.0.1:9222") or "http://127.0.0.1:9222").strip()
    site_match_value = str(
        site_url_match or getattr(gui, "mend_card_site_url_match", "mendindicador.com") or "mendindicador.com"
    ).strip()
    default_advance = float(getattr(gui, "mend_card_execute_advance_seconds", 0.0) or 0.0)

    def _current_execute_advance() -> float:
        try:
            if callable(execute_advance_seconds):
                return max(0.0, float(execute_advance_seconds() or 0.0))
            if execute_advance_seconds is not None:
                return max(0.0, float(execute_advance_seconds or 0.0))
        except Exception:
            pass
        return max(0.0, default_advance)

    logger.info(
        "MEND card monitor (DOM): cdp=%s site=%s painel=%s dry_run=%s antecedencia_execute=%.0fs",
        cdp_value,
        site_match_value,
        base_url,
        str(bool(dry_run)).lower(),
        _current_execute_advance(),
    )
    if not bool(dry_run) and not str(api_key or "").strip():
        logger.warning(
            "API key do painel vazia. Preencha o campo 'API key painel' na UI ou defina a variavel %s.",
            api_key_env,
        )

    scraper = MendDomScraper(cdp_url=cdp_value, site_url_match=site_match_value)
    state_file = Path(state_path) if str(state_path or "").strip() else Path(str(config_path)).resolve().parent / "mend_card_monitor_state.json"
    state_store = MendCardMonitorStateStore(state_file)
    state_store.prune(now=time.time(), max_age_seconds=max_age_value)
    recovery_settings = resolve_mend_recovery_settings(cfg)
    recovery_state = state_store.get_recovery()
    if recovery_settings.enabled:
        logger.info(
            "MEND recovery ATIVO: base=$ %.2f payout=%.0f%% alvo=$ %.2f prejuizo=$ %.2f",
            recovery_settings.base_stake,
            recovery_settings.payout_rate * 100.0,
            recovery_settings.target_profit,
            recovery_state.loss_to_recover,
        )

    def _plan_recovery_stake() -> tuple[float, dict[str, object]]:
        stake, tp_profit, target_profit, desc = calc_mend_recovery_stake(
            recovery_settings,
            recovery_state.loss_to_recover,
        )
        meta: dict[str, object] = {
            "enabled": bool(recovery_settings.enabled),
            "loss_to_recover": float(recovery_state.loss_to_recover),
            "target_profit": float(target_profit),
            "tp_profit": float(tp_profit),
            "description": str(desc),
        }
        return float(stake), meta

    last_detected_key = ""
    last_connection_log_at = 0.0
    last_wait_log_at = 0.0
    pending_signals: dict[str, MendSignalContext] = {}
    pending_execute: dict[str, PendingExecuteEntry] = {}
    armed_keys, executed_keys = state_store.bootstrap_sets()
    persisted_armed_keys = set(armed_keys)
    awaiting_result: dict[str, AwaitingResultEntry] = {}
    last_published_result_key = ""
    last_result_wait_log_at = 0.0
    logged_skip_keys: set[str] = set()
    if armed_keys:
        logger.info(
            "MEND state: %d card(s) ja publicado(s) carregado(s) de %s",
            len(armed_keys),
            state_file,
        )

    try:
        while True:
            if stop_requested is not None and bool(stop_requested()):
                break

            snapshot = scraper.read_snapshot()
            card = snapshot.card
            trade_result = snapshot.result
            now = time.time()

            if card is None and trade_result is None:
                if scraper.last_error:
                    if (now - last_connection_log_at) >= 15.0:
                        logger.warning("DOM Mend: %s", scraper.last_error)
                        last_connection_log_at = now
                elif awaiting_result and (now - last_result_wait_log_at) >= 15.0:
                    waiting_keys = ", ".join(sorted(awaiting_result.keys()))
                    logger.info("DOM Mend aguardando resultado de: %s", waiting_keys or "-")
                    last_result_wait_log_at = now
                elif (now - last_wait_log_at) >= 30.0:
                    debug = str(scraper.last_debug or "").strip()
                    if debug and debug != "card #big-alert nao visivel no momento":
                        logger.info("DOM Mend aguardando card valido. Ultimo DOM: %s", debug)
                    else:
                        logger.info("DOM Mend aguardando card #big-alert ou resultado...")
                    last_wait_log_at = now

            if card is not None:
                card_key = card.card_key()
                advance_seconds = _current_execute_advance()
                execute_at = resolve_execute_at(
                    entry_time=card.entry_time,
                    countdown_text=card.countdown_text,
                    now_ts=now,
                    advance_seconds=advance_seconds,
                )
                _restore_runtime_state_for_card(
                    card_key=card_key,
                    card=card,
                    state_store=state_store,
                    pending_execute=pending_execute,
                    awaiting_result=awaiting_result,
                    pending_signals=pending_signals,
                    executed_keys=executed_keys,
                    timeframe=timeframe_value,
                    now=now,
                    execute_advance_seconds=advance_seconds,
                )
                if card_key != last_detected_key:
                    last_detected_key = card_key
                    logger.info(
                        "MEND card detectado: %s %s entrada=%s countdown=%s gale=%s",
                        card.symbol,
                        card.direction.upper(),
                        card.entry_time,
                        card.countdown_text or "-",
                        card.gale_time or "-",
                    )

                if card_key not in armed_keys:
                    signal_ts = float(now)
                    signal_key = build_mend_signal_key(card, timeframe=timeframe_value, signal_ts=signal_ts)
                    planned_stake, recovery_meta = _plan_recovery_stake()
                    arm_payload = build_panel_signal_from_card(
                        card,
                        timeframe=timeframe_value,
                        source_name=source_value,
                        action="arm",
                        signal_key=signal_key,
                        stake=planned_stake,
                        recovery_meta=recovery_meta,
                    )
                    signal_ctx = MendSignalContext(
                        symbol=card.symbol,
                        direction=card.direction,
                        entry_time=card.entry_time,
                        signal_key=signal_key,
                        timeframe=timeframe_value,
                        signal_ts=float(arm_payload.get("ts") or signal_ts),
                    )
                    if on_signal is not None:
                        try:
                            on_signal(dict(arm_payload), card)
                        except Exception:
                            logger.exception("Falha no callback on_signal (ARM)")
                    ok, status_code, _ = _publish_card_signal(
                        payload=arm_payload,
                        base_url=base_url,
                        publish_path=publish_path,
                        robot_id=robot_id,
                        api_key=api_key,
                        publish_event_type=publish_event_type,
                        dry_run=bool(dry_run),
                        timeout_seconds=timeout_seconds,
                        log_label="ARM",
                    )
                    if ok:
                        pending_signals[signal_ctx.pair_key()] = signal_ctx
                        pending_execute[card_key] = PendingExecuteEntry(
                            signal_key=signal_key,
                            signal_ctx=signal_ctx,
                            card=card,
                            execute_at=execute_at,
                            armed_at=now,
                        )
                        armed_keys.add(card_key)
                        state_store.mark_armed(
                            card_key,
                            signal_key=signal_key,
                            signal_ctx=signal_ctx,
                            armed_at=now,
                        )
                        logger.info(
                            "MEND card ARM -> painel: %s %s entrada=%s execute_em=%.0fs antecedencia=%.0fs http=%s",
                            card.symbol,
                            card.direction.upper(),
                            card.entry_time,
                            max(0.0, execute_at - now),
                            advance_seconds,
                            status_code,
                        )
                        if recovery_settings.enabled:
                            logger.info("MEND recovery (ARM): %s", recovery_meta.get("description"))
                        if status_code is None and bool(dry_run):
                            logger.info("Payload ARM: %s", json.dumps(arm_payload, ensure_ascii=False))
                else:
                    if card_key in persisted_armed_keys and card_key not in logged_skip_keys:
                        logged_skip_keys.add(card_key)
                        logger.info(
                            "MEND card ARM ignorado (ja enviado): %s %s entrada=%s",
                            card.symbol,
                            card.direction.upper(),
                            card.entry_time,
                        )
                    entry = pending_execute.get(card_key)
                    if entry is not None and not entry.execute_published:
                        entry.card = card
                        entry.execute_at = resolve_execute_at(
                            entry_time=card.entry_time,
                            countdown_text=card.countdown_text,
                            now_ts=now,
                            advance_seconds=advance_seconds,
                        )
                        pending_signals[entry.signal_ctx.pair_key()] = entry.signal_ctx

            for card_key, entry in list(pending_execute.items()):
                if entry.execute_published or card_key in executed_keys:
                    continue
                if now < float(entry.execute_at):
                    continue
                execute_card = entry.card
                planned_stake, recovery_meta = _plan_recovery_stake()
                execute_payload = build_panel_signal_from_card(
                    execute_card,
                    timeframe=timeframe_value,
                    source_name=source_value,
                    action="execute",
                    signal_key=entry.signal_ctx.signal_key,
                    stake=planned_stake,
                    recovery_meta=recovery_meta,
                )
                execute_payload["signal_ts_arm"] = float(entry.signal_ctx.signal_ts)
                if on_signal is not None:
                    try:
                        on_signal(dict(execute_payload), execute_card)
                    except Exception:
                        logger.exception("Falha no callback on_signal (EXECUTE)")
                ok, status_code, _ = _publish_card_signal(
                    payload=execute_payload,
                    base_url=base_url,
                    publish_path=publish_path,
                    robot_id=robot_id,
                    api_key=api_key,
                    publish_event_type=publish_event_type,
                    dry_run=bool(dry_run),
                    timeout_seconds=timeout_seconds,
                    log_label="EXECUTE",
                )
                if ok:
                    entry.execute_published = True
                    executed_keys.add(card_key)
                    execute_ts = float(execute_payload.get("ts") or now)
                    state_store.mark_executed(card_key, execute_ts=execute_ts)
                    execute_ctx = replace(entry.signal_ctx, signal_ts=execute_ts)
                    pending_signals[execute_ctx.pair_key()] = execute_ctx
                    awaiting_result[entry.signal_ctx.signal_key] = AwaitingResultEntry(
                        signal_ctx=execute_ctx,
                        execute_ts=float(execute_payload.get("ts") or now),
                        result_deadline_ts=float(execute_payload.get("ts") or now) + _result_wait_seconds(execute_ctx.timeframe),
                        stake_used=float(planned_stake),
                    )
                    scraper.clear_result_cache()
                    logger.info(
                        "MEND card EXECUTE -> painel: %s %s entrada=%s http=%s",
                        execute_card.symbol,
                        execute_card.direction.upper(),
                        execute_card.entry_time,
                        status_code,
                    )
                    if recovery_settings.enabled:
                        logger.info("MEND recovery (EXECUTE): %s", recovery_meta.get("description"))
                    if status_code is None and bool(dry_run):
                        logger.info("Payload EXECUTE: %s", json.dumps(execute_payload, ensure_ascii=False))

            _prune_pending_execute(pending_execute, now=now, max_age_seconds=max_age_value)
            _prune_awaiting_result(awaiting_result, now=now)

            if trade_result is not None:
                signal_ctx = _resolve_signal_ctx_for_result(
                    trade_result,
                    pending_signals=pending_signals,
                    awaiting_result=awaiting_result,
                )
                if signal_ctx is None:
                    logger.warning(
                        "Resultado Mend sem sinal associado: %s %s %s",
                        trade_result.symbol,
                        trade_result.direction.upper(),
                        trade_result.result.upper(),
                    )
                else:
                    stake_used = 0.0
                    await_entry = awaiting_result.get(signal_ctx.signal_key)
                    if await_entry is not None:
                        stake_used = float(await_entry.stake_used or 0.0)
                    if stake_used <= 0 and recovery_state.last_stake > 0:
                        stake_used = float(recovery_state.last_stake)

                    if recovery_settings.enabled and stake_used > 0:
                        recovery_state = apply_mend_recovery_result(
                            recovery_state,
                            result=trade_result.result,
                            stake_used=stake_used,
                        )
                        state_store.set_recovery(recovery_state)
                        logger.info(
                            "MEND recovery: %s stake=$ %.2f | prejuizo a recuperar=$ %.2f",
                            trade_result.result.upper(),
                            stake_used,
                            recovery_state.loss_to_recover,
                        )

                    result_payload = build_panel_result_payload(
                        result=trade_result,
                        signal_ctx=signal_ctx,
                        source_name=source_value,
                        stake_used=stake_used if stake_used > 0 else None,
                        recovery_state=recovery_state if recovery_settings.enabled else None,
                    )
                    result_dedupe_key = trade_result.result_key(signal_ctx.signal_key)
                    result_card_key = _card_key_from_ctx(signal_ctx)
                    already_published = (
                        result_dedupe_key == last_published_result_key
                        or state_store.is_result_published(result_card_key)
                    )
                    if not already_published:
                        logger.info(
                            "MEND resultado detectado: %s %s %s%s signal_key=%s",
                            trade_result.symbol,
                            trade_result.direction.upper(),
                            trade_result.result.upper(),
                            " [GALE]" if trade_result.win_on_gale else "",
                            signal_ctx.signal_key,
                        )
                        if on_result is not None:
                            try:
                                on_result(dict(result_payload), trade_result)
                            except Exception:
                                logger.exception("Falha no callback on_result")
                        status_code, response_body = _post_signal(
                            base_url=base_url,
                            publish_path=publish_path,
                            robot_id=robot_id,
                            api_key=api_key,
                            publish_event_type="signal.result",
                            signal=result_payload,
                            dry_run=bool(dry_run),
                            timeout_seconds=timeout_seconds,
                        )
                        code = int(status_code) if status_code is not None else 0
                        if code and 200 <= code < 300:
                            last_published_result_key = result_dedupe_key
                            state_store.mark_result(
                                result_card_key,
                                result_dedupe_key=result_dedupe_key,
                                result_at=now,
                            )
                            awaiting_result.pop(signal_ctx.signal_key, None)
                            scraper.clear_result_cache()
                            logger.info(
                                "MEND resultado -> painel: %s %s %s%s http=%s",
                                trade_result.symbol,
                                trade_result.direction.upper(),
                                trade_result.result.upper(),
                                " [GALE]" if trade_result.win_on_gale else "",
                                status_code,
                            )
                        elif code == 401:
                            logger.error(
                                "Painel rejeitou API key no resultado (HTTP 401). Verifique 'API key painel'."
                            )
                        elif status_code is None and bool(dry_run):
                            last_published_result_key = result_dedupe_key
                            state_store.mark_result(
                                result_card_key,
                                result_dedupe_key=result_dedupe_key,
                                result_at=now,
                            )
                            awaiting_result.pop(signal_ctx.signal_key, None)
                            scraper.clear_result_cache()
                            logger.info(
                                "DRY RUN resultado: %s %s %s",
                                trade_result.symbol,
                                trade_result.direction.upper(),
                                trade_result.result.upper(),
                            )
                            logger.info("Payload resultado: %s", json.dumps(result_payload, ensure_ascii=False))
                        else:
                            logger.error(
                                "Falha ao publicar resultado no painel: HTTP %s %s",
                                status_code,
                                str(response_body or "")[:300],
                            )

            if awaiting_result:
                sleep_seconds = min(max(0.05, poll_value), 0.12)
            else:
                sleep_seconds = max(0.10, poll_value)
            time.sleep(sleep_seconds)
    finally:
        scraper.close()
        if log_handler is not None:
            try:
                logger.removeHandler(log_handler)
            except Exception:
                pass
    return 0


def test_mend_card_capture(
    *,
    config_path: str = "config.toml",
    cdp_url: str = "http://127.0.0.1:9222",
    site_url_match: str = "mendindicador.com",
) -> dict[str, object]:
    cfg = load_config(str(config_path))
    gui = cfg.gui
    cdp_value = str(cdp_url or getattr(gui, "mend_card_cdp_url", "http://127.0.0.1:9222") or "http://127.0.0.1:9222").strip()
    site_value = str(
        site_url_match or getattr(gui, "mend_card_site_url_match", "mendindicador.com") or "mendindicador.com"
    ).strip()
    scraper = MendDomScraper(cdp_url=cdp_value, site_url_match=site_value)
    try:
        snapshot = scraper.read_snapshot()
        card = snapshot.card
        result = snapshot.result
        dom_payload = None
        if scraper.last_debug and scraper.last_debug != "card #big-alert nao visivel no momento":
            try:
                dom_payload = json.loads(scraper.last_debug)
            except Exception:
                dom_payload = {"raw_debug": scraper.last_debug}
        return {
            "mode": "dom",
            "cdp_url": cdp_value,
            "site_url_match": site_value,
            "dom": card.to_dict() if card is not None else dom_payload,
            "parsed": card.to_dict() if card is not None else None,
            "result_dom": result.to_dict() if result is not None else None,
            "error": scraper.last_error,
        }
    finally:
        scraper.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mend-card-monitor")
    parser.add_argument("--config", type=str, default="config.toml")
    parser.add_argument("--log-level", type=str, default="INFO")
    parser.add_argument("--cdp-url", type=str, default=None, help="URL do Chrome DevTools Protocol")
    parser.add_argument("--poll-interval", type=float, default=0.5)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--test-once", action="store_true", help="Faz uma leitura DOM de teste e imprime o resultado")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if bool(args.test_once):
        result = test_mend_card_capture(
            config_path=str(args.config),
            cdp_url=str(args.cdp_url) if args.cdp_url else "http://127.0.0.1:9222",
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    return int(
        run_mend_card_monitor(
            config_path=str(args.config),
            log_level=str(args.log_level),
            cdp_url=str(args.cdp_url) if args.cdp_url else "http://127.0.0.1:9222",
            poll_interval=float(args.poll_interval),
            dry_run=bool(args.dry_run),
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
