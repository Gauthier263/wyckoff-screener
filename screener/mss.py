"""mss.py — MSS (cassure de structure) 15m et 1h dans les zones d'entrée (26/12/2026).

Miroir du suivi fait par `tradingview/wyckoff_alertes.pine` (mêmes règles, mêmes seuils) : le script
Pine alerte, ce module sert à **vérifier** une alerte reçue et à rejouer la règle sur l'historique.

Suivi d'une zone, dans un sens (short = la zone est touchée par le bas), sur les bougies closes :
- **attente** : rien tant que le cours n'a pas touché la zone ;
- **cherche** : l'extrême du balayage est suivi ; niveau du MSS = dernier pivot opposé (``SWING``
  bougies de part et d'autre) connu avant cet extrême ; clôture au-delà de ce niveau → **MSS** ;
- **fait** : MSS signalé ; un nouvel extrême relance la recherche (le premier MSS était faux), un écart
  de plus de ``REARM_ATR`` ATR 4h remet la zone en attente ;
- **perdue** : clôture à plus de ``LOST_ATR`` ATR 4h au-delà de la zone ; suivi repris quand le cours
  reclôture du bon côté.

Étages : 15m = « prépare-toi », 1h = confirmation. Mesuré le 26/12 (`research/mss_15m_1h.md`) : ni l'un
ni l'autre n'a d'avantage seul ; c'est du timing (A8), jamais un signal d'entrée ni un niveau de stop.

`python -m screener.mss --notes analyses/btc_4h/2026-12-23_2100.json --since "23/12 21:00"`
"""
from __future__ import annotations

import argparse
import json
from collections import deque
from dataclasses import dataclass, field

import pandas as pd

SWING = 2            # bougies de part et d'autre d'un pivot
LOST_ATR = 0.5       # clôture au-delà de la zone, en ATR 4h : zone perdue
REARM_ATR = 1.0      # écart à la zone, en ATR 4h, qui remet le suivi en attente
VOL_MA = 20
STATES = {0: "attente du contact", 1: "cherche le MSS", 2: "MSS fait", 3: "zone perdue"}


@dataclass
class ZoneTracker:
    """Suivi d'une zone [lo, hi] dans un sens, sur une unité de temps."""
    name: str
    lo: float
    hi: float
    side: str
    state: int = 0
    ext: float = float("nan")
    ref: float = float("nan")

    def step(self, h: float, l: float, c: float, atr: float, ph: float, pl: float) -> bool:
        """Une bougie close ; `ph` / `pl` = derniers pivots connus avant elle. Vrai si MSS."""
        short = self.side == "short"
        lost = c > self.hi + LOST_ATR * atr if short else c < self.lo - LOST_ATR * atr
        if self.state == 3 and (c < self.lo if short else c > self.hi):
            self.state = 0
            return False
        if self.state == 2 and (h < self.lo - REARM_ATR * atr if short else l > self.hi + REARM_ATR * atr):
            self.state = 0
            return False
        if self.state == 0 and h >= self.lo and l <= self.hi:
            self.state, self.ext = 1, float("nan")
        if self.state in (1, 2):
            if lost:
                self.state = 3
            elif self.ext != self.ext or (h > self.ext if short else l < self.ext):
                self.state, self.ext, self.ref = 1, (h if short else l), (pl if short else ph)
            elif self.state == 1 and (c < self.ref if short else c > self.ref):
                self.state = 2
                return True
        return False


@dataclass
class _Pivots:
    h: deque = field(default_factory=lambda: deque(maxlen=2 * SWING + 1))
    l: deque = field(default_factory=lambda: deque(maxlen=2 * SWING + 1))
    ph: float = float("nan")
    pl: float = float("nan")

    def push(self, h: float, l: float) -> None:
        self.h.append(h)
        self.l.append(l)
        if len(self.h) == 2 * SWING + 1:
            if self.h[SWING] == max(self.h):
                self.ph = self.h[SWING]
            if self.l[SWING] == min(self.l):
                self.pl = self.l[SWING]


def scan(df: pd.DataFrame, zones: list[dict], atr4h: pd.Series, start=None) -> tuple[list[dict], list[ZoneTracker]]:
    """MSS de chaque zone sur les bougies **closes** `df` (15m ou 1h, index = ouverture UTC).
    `zones` : {"name", "lo", "hi", "side"}. `atr4h` : ATR des bougies 4h (index = ouverture) ; seule
    l'ATR de la bougie 4h précédente est lue. Les bougies d'avant `start` n'alimentent que les pivots."""
    trk = [ZoneTracker(z["name"], float(z["lo"]), float(z["hi"]), z["side"]) for z in zones]
    piv, vol, out = _Pivots(), deque(maxlen=VOL_MA), []
    dur = df.index[1] - df.index[0]
    prev = atr4h.shift(1)
    a_bar = prev.reindex(df.index.floor("4h")).to_numpy()
    for (ts, b), a in zip(df.iterrows(), a_bar):
        if start is None or ts >= start:
            for z in trk:
                if z.step(b.high, b.low, b.close, a, piv.ph, piv.pl):
                    vr = b.volume / (sum(vol) / len(vol)) if len(vol) == VOL_MA and sum(vol) else float("nan")
                    out.append(dict(name=z.name, side=z.side, ts=ts + dur, close=float(b.close),
                                    level=z.ref, extreme=z.ext, vol_ratio=vr))
        piv.push(b.high, b.low)
        vol.append(b.volume)
    return out, trk


def zones_of(notes: dict) -> list[dict]:
    """Zones d'entrée des notes d'une analyse (celles du code d'alertes)."""
    return [dict(name=s["id"], lo=min(s["zone"]), hi=max(s["zone"]), side=s["side"])
            for s in (notes.get("entries") or {}).get("setups", []) if s.get("zone") and s.get("side")]


def main() -> None:
    from . import clock
    from .data import fetch_ohlcv, get_exchange
    from .features import atr
    ap = argparse.ArgumentParser(description="MSS 15m / 1h dans les zones d'entrée d'une analyse")
    ap.add_argument("--notes", required=True)
    ap.add_argument("--symbol", default="BTC/USDT")
    ap.add_argument("--since", required=True, help="heure de Paris du plan, « JJ/MM HH:MM »")
    a = ap.parse_args()
    zs = zones_of(json.load(open(a.notes, encoding="utf-8")))
    ex, now = get_exchange("binance"), pd.Timestamp.now(tz="UTC")
    start = clock.parse(a.since, now.year)
    h4 = atr(fetch_ohlcv(ex, a.symbol, "4h", limit=200, use_cache=False))
    for tf, dur in (("15m", "15min"), ("1h", "1h")):
        df = fetch_ohlcv(ex, a.symbol, tf, limit=1000, use_cache=False)
        df = df[df.index + pd.Timedelta(dur) <= now]
        hits, trk = scan(df, zs, h4, start)
        print(f"\n== MSS {tf}")
        for m in hits:
            print(f"{m['name']} {m['side']} | {clock.fmt(m['ts'])} | clôture {m['close']:.0f} au-delà de "
                  f"{m['level']:.0f} | extrême {m['extreme']:.0f} | vol ×{m['vol_ratio']:.2f}")
        for z in trk:
            print(f"   {z.name} {z.lo:.0f}-{z.hi:.0f} : {STATES[z.state]}"
                  + (f" (extrême {z.ext:.0f}, MSS au-delà de {z.ref:.0f})" if z.state == 1 else ""))


if __name__ == "__main__":
    main()
