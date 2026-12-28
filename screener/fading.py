"""Essoufflement volume + OI : 3 bougies où le volume retombe pendant que l'OI monte de moins en moins vite.

Même règle que `tradingview/essoufflement_vol_oi.pine` : modifier les deux ensemble. Calé sur BTC perp 2h.
"""
from __future__ import annotations

import pandas as pd

# rvol_start : RVOL min de la 1re bougie ; rvol_end : RVOL max de la 3e ; tol_vol : hausse de volume tolérée
# d'une bougie à la suivante ; tol_oi : idem pour le ΔOI (points de %) ; oi_min : ΔOI min de la 3e (%).
PRESETS = {
    "strict": dict(rvol_start=1.2, rvol_end=1.1, tol_vol=0.0, tol_oi=0.05, oi_min=-0.2),
    "normal": dict(rvol_start=1.0, rvol_end=1.2, tol_vol=0.2, tol_oi=0.2, oi_min=-0.5),
    "large": dict(rvol_start=0.8, rvol_end=1.2, tol_vol=0.25, tol_oi=0.3, oi_min=-1.0),
}


def fading(volume: pd.Series, oi: pd.Series, preset: str = "normal", length: int = 20) -> pd.Series:
    """Vrai sur la **3e** bougie du motif. `oi` : OI en coin à la clôture, même index que `volume`."""
    p = PRESETS[preset]
    rvol = volume / volume.rolling(length).mean()
    d = 100 * oi.pct_change(fill_method=None)
    v1, v2, d1, d2 = volume.shift(2), volume.shift(1), d.shift(2), d.shift(1)
    vol_ok = ((rvol.shift(2) >= p["rvol_start"]) & (rvol <= p["rvol_end"]) & (volume < v1)
              & (v2 <= v1 * (1 + p["tol_vol"])) & (volume <= v2 * (1 + p["tol_vol"])))
    oi_ok = ((d1 > 0) & (d2 <= d1 + p["tol_oi"]) & (d <= d2 + p["tol_oi"]) & (d < d1)
             & (d + d1 + d2 > 0) & (d >= p["oi_min"]))
    return vol_ok & oi_ok
