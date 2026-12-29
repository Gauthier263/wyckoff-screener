"""Choix de l'unité de temps d'une analyse et contrôle des unités voisines (Gauthier, 29/12/2026).

L'unité de structure n'est plus supposée : à chaque nouvelle analyse, la règle A8
(:func:`screener.guard.structure_tf` : plage ≥ 5 ATR, 20 à 80 bougies, au plus près de 50) choisit
parmi 1h, 2h, 4h, 6h, 8h, 12h et 1D. Les unités voisines sont **relues** ensuite par le détecteur
(`window.detect_window_structure`) et les désaccords **affichés** (`[[unites]]`), jamais lissés.

Garde-fou contre le choix de complaisance : l'unité est fixée par la **mesure**, avant toute
lecture ; un schéma plus net sur une autre unité est un désaccord à écrire, pas une raison de
changer. L'unité choisie reste celle du plan jusqu'à la mise à niveau suivante.

- :func:`frames_from` : bougies 1h et 4h → toutes les unités, alignées sur minuit UTC ;
- :func:`check_units` : une ligne par unité (bougies, hauteur en ATR, lecture du détecteur, rôle) ;
- :func:`local_unit` : même mesure pour la structure locale (elle a sa propre unité).
"""
from __future__ import annotations

import pandas as pd

from screener.features import add_features
from screener.guard import BARS_RANGE, MIN_HEIGHT_ATR, StructureTF, structure_tf
from screener.window import detect_window_structure

UNITS = ("1h", "2h", "4h", "6h", "8h", "12h", "1D")
LOOKBACKS = (15, 20, 25, 30, 40, 50, 60)
MIN_WARMUP = 14                 # bougies avant la fenêtre : ATR et moyenne de volume établis
_AGG = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}


def resample(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    """Bougies ``df`` regroupées à l'unité ``tf`` (alignées sur minuit UTC, comme les plateformes)."""
    cols = {k: v for k, v in _AGG.items() if k in df.columns}
    return df.resample(tf).agg(cols).dropna(subset=["close"])


def frames_from(h1: "pd.DataFrame | None", h4: pd.DataFrame, units=UNITS) -> dict[str, pd.DataFrame]:
    """Une table de bougies par unité. 1h et 2h viennent de ``h1`` (omises sans lui), le reste de ``h4``."""
    out = {}
    for tf in units:
        if tf in ("1h", "2h"):
            if h1 is not None and len(h1):
                out[tf] = h1 if tf == "1h" else resample(h1, tf)
        else:
            out[tf] = h4 if tf == "4h" else resample(h4, tf)
    return out


def scan(df: pd.DataFrame, lookbacks=LOOKBACKS) -> dict[str, list[int]]:
    """Fenêtres sur lesquelles le détecteur lit chaque schéma : {"distribution": [25, 30], …}."""
    f = df if "vol_ratio" in df.columns else add_features(df)
    out: dict[str, list[int]] = {}
    for lb in lookbacks:
        if len(f) < lb + MIN_WARMUP:
            continue
        b = detect_window_structure(f, lb).bias
        if b in ("accumulation", "distribution"):
            out.setdefault(b, []).append(lb)
    return out


def _role(bars: int, height_atr: float, chosen: bool) -> str:
    if chosen:
        return "structure"
    if bars < BARS_RANGE[0]:
        return "trop peu de bougies"
    if bars > BARS_RANGE[1]:
        return "trop de bougies"
    return "possible" if height_atr >= MIN_HEIGHT_ATR else "plage trop basse"


def check_units(frames: dict[str, pd.DataFrame], start, end=None, trigger: str = "4h",
                lookbacks=LOOKBACKS) -> tuple[StructureTF, list[dict]]:
    """Unité de structure de la plage qui commence à ``start``, puis une ligne par unité.

    Chaque ligne : ``tf``, ``bars``, ``height_atr``, ``atr``, ``role`` (« structure »,
    « déclencheur », « possible », « trop de bougies »…), ``scan`` (lecture du détecteur par
    fenêtre) et ``mixed`` (les deux schémas lus à la même unité)."""
    st = structure_tf(frames, start, end)
    rows = []
    for s in st.table:
        df = frames[s.tf] if end is None else frames[s.tf].loc[:pd.Timestamp(end)]
        r = scan(df, lookbacks)
        role = _role(s.bars, s.height_atr, s.tf == st.tf)
        if s.tf == trigger and s.tf != st.tf:
            role = "déclencheur"
        rows.append(dict(tf=s.tf, bars=s.bars, height_atr=round(s.height_atr, 1), atr=round(s.atr),
                         role=role, scan=r, mixed=len(r) > 1))
    return st, rows


def disagreement(rows: list[dict], frame: str) -> list[str]:
    """Unités où le détecteur lit le schéma **opposé** au cadre ``frame``, à écrire dans la Synthèse."""
    opp = "accumulation" if frame == "distribution" else "distribution"
    return [r["tf"] for r in rows if opp in r["scan"]]


def local_unit(frames: dict[str, pd.DataFrame], start, end=None) -> StructureTF:
    """Unité d'une structure **locale** (plus jeune que la plage) : même règle, son propre début."""
    return structure_tf(frames, start, end)
