"""Distribution locale sous une résistance (Gauthier, 27/12) : référence Python des alertes « plage locale ».

Quand le cours touche une zone de résistance (ex. zone UT), une distribution plus petite s'y forme souvent.
`LocalDistribution` lit les bougies closes d'une unité basse, une par une, sans jamais regarder plus loin :

    contact de la zone → BC (climax, volume) → AR (repli : la plage a ses deux bornes) →
    UTAD (excès au-dessus du haut, puis clôture revenue dessous) → LPSY (rebond plus bas, rejeté)
    ou, sans UTAD : cassure de l'AR (SOW) → LPSY sur le premier rebond.

Le script Pine (`tradingview/wyckoff_alertes.pine`) porte la même machine : modifier les deux ensemble.
Mesure et limites : `research/local_distribution.md`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

CLIMAX_VOL = 2.0       # × la moyenne des 20 bougies d'avant
CLIMAX_SPREAD = 1.3    # × ATR(14) de l'unité basse
AR_ATR = 2.5           # repli minimum depuis le haut, en ATR(14) 1h : la plage se mesure en 1h…
MIN_BARS = 8           # … et les signaux se lisent en 15m : 2 h au moins entre le haut et l'excès
OUT_BARS = 8           # 2 h de clôtures au-dessus du haut = acceptées, la plage est à refaire
MAX_BARS = 480         # 5 jours après le contact : retour à l'attente
SOW_K = 0.5            # cassure de l'AR : clôture sous l'AR moins ce nombre d'ATR
LPSY_RET = 0.382       # part de la jambe que le rebond doit reprendre
DRY_VOL = 0.85


@dataclass
class LocalDistribution:
    lo: float
    hi: float
    ar_atr: float = AR_ATR
    min_bars: int = MIN_BARS
    out_bars: int = OUT_BARS
    max_bars: int = MAX_BARS
    state: int = 0                 # 0 attente du contact, 1 haut en formation, 2 plage, 3 UTAD, 4 SOW, 5 LPSY donné
    top: float = 0.0
    n: int = 0
    n_top: int = 0
    n0: int = 0
    ar: float = 0.0
    ext: float = 0.0
    out: int = 0
    low: float = 0.0
    reb: float = 0.0
    reb_low: float = 0.0
    reb_vr: float = 0.0
    bc_vr: float = 0.0
    bc_said: bool = False
    utad: bool = False
    ext_vr: float = 0.0            # qualité de l'excès : volume le plus fort, OI d'avant, dernier OI
    oi0: float | None = None
    oi: float | None = None
    events: list = field(default_factory=list)

    def _emit(self, name, **k):
        self.events.append(dict(name=name, n=self.n, **k))
        return self.events[-1]

    def _restart(self, h):
        """Haut dépassé pour de bon : la plage locale est à refaire, au-dessus."""
        self.state, self.top, self.n_top = 1, h, self.n
        self.ext, self.out, self.utad, self.bc_vr, self.bc_said = 0.0, 0, False, 0.0, False

    def _leg(self, l):
        self.low, self.reb, self.reb_low, self.reb_vr = l, 0.0, 0.0, 0.0

    def update(self, h, l, c, vr, spread, atr, atr_rng=None, oi=None) -> dict | None:
        """Une bougie close (`spread` = haut − bas, `atr` = ATR(14) de la bougie d'avant, `atr_rng` =
        ATR qui mesure la hauteur de la plage, si elle se lit dans une unité plus haute ; `oi` = OI en coin à la clôture).
        L'UTAD porte la qualité de l'excès (`over` en ATR de la plage, `vr` le plus fort, `oi_chg` en %) : information, sans filtre."""
        atr_rng = atr_rng or atr
        oi_prev, self.oi = self.oi, (oi if oi is not None else self.oi)
        self.n += 1
        if self.state and self.n - self.n0 > self.max_bars:
            self.state = 0
        if self.state == 0:
            if h < self.lo:
                return None
            self._restart(h)
            self.n0 = self.n
        elif self.state == 5:
            return None
        if self.state == 1:
            if h >= self.top:
                self.top, self.n_top = h, self.n
            if h >= self.top and vr >= CLIMAX_VOL and spread >= CLIMAX_SPREAD * atr:
                self.bc_vr = vr
                if not self.bc_said:
                    self.bc_said = True
                    return self._emit("BC", top=h, vr=vr)
            if self.n > self.n_top and self.top - l >= self.ar_atr * atr_rng:
                self.state, self.ar = 2, l
                return self._emit("PLAGE", top=self.top, ar=l, vr=self.bc_vr)
            return None
        if self.state == 2:
            if h > self.top or self.ext:
                self.ext_vr = max(self.ext_vr, vr) if self.ext else vr
                if not self.ext:
                    self.oi0 = oi_prev
                self.ext = max(self.ext, h)
                if c < self.top:
                    if self.n - self.n_top >= self.min_bars:
                        self.state, self.utad, self.out = 3, True, 0
                        self._leg(l)
                        return self._emit("UTAD", top=self.top, ext=self.ext, ar=self.ar, over=(self.ext - self.top) / atr_rng,
                                          vr=self.ext_vr, oi_chg=(self.oi - self.oi0) / self.oi0 * 100 if self.oi0 and oi is not None else None)
                    self.top, self.n_top, self.ext, self.out = self.ext, self.n, 0.0, 0
                else:
                    self.out += 1
                    if self.out >= self.out_bars:
                        self._restart(self.ext)
                return None
            if c < self.ar - SOW_K * atr_rng:
                self.state, self.ext = 4, self.top
                self._leg(l)
                return self._emit("SOW", top=self.top, ar=self.ar)
            self.ar = min(self.ar, l)
            return None
        # 3 (UTAD) ou 4 (SOW) : premier rebond plus bas que l'extrême, puis clôture sous le bas de sa bougie du haut
        if h > self.ext:
            self.out = self.out + 1 if c > self.ext else 0
            if c > self.ext:
                self._restart(h)
            else:
                self.ext = h
                self._leg(l)
            return None
        if self.reb and c < self.reb_low and self.reb >= self.low + LPSY_RET * (self.ext - self.low):
            self.state = 5
            return self._emit("LPSY", reb=self.reb, ext=self.ext, vr=self.reb_vr, utad=self.utad)
        if l < self.low:
            self._leg(l)
        elif h > self.reb:
            self.reb, self.reb_low, self.reb_vr = h, l, vr
        return None
