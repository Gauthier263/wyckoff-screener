"""Zones de confluence pour placer une entrée et un stop (demande de Gauthier, 17/12/2026).

Le schéma Wyckoff et les tierces fixent les **scénarios** ; une entrée exacte se place là où
plusieurs raisons indépendantes tombent au même prix. Ce module rassemble ces raisons, chacune
dans une **famille**, et compte les familles distinctes qui se recouvrent :

==========  ==============================================================================
famille     détecteur
==========  ==============================================================================
wyckoff     niveaux fournis par l'analyste (borne, zone cassée, LPSY, SC…)
ob          order block : dernière bougie opposée avant un déplacement ≥ 2 ATR en 3 bougies,
            non invalidé (aucune clôture au-delà de son extrémité opposée)
fvg         fair value gap à 3 bougies non comblé ; son milieu (consequent encroachment)
fib         retracements 0,5 / 0,618 / 0,705 / 0,786 d'une jambe ; OTE = 0,618–0,786
ema         EMA 50 en 4h, 1D et 1W ; jamais l'EMA 50 8h (Gauthier, 23/12)
liq         pools de liquidité : sommets / creux égaux (stops au-delà), extrêmes récents
vp          volume profile de la plage : POC, VAH, VAL (zone de valeur à 70 %)
vwap        VWAP ancré sur le climax
==========  ==============================================================================

**Rien de tout cela n'est mesuré** à ce jour (17/12) : les études publiques trouvées ne montrent
pas d'avantage pour un order block ou un FVG pris seul face à un rectangle au hasard, et la thèse
« la confluence fait le retournement » reste à tester (étude prévue, même protocole que
`screener/htf/rules_study.py`). Le score est donc un **décompte transparent**, pas une
probabilité : chaque zone liste ses raisons.

**Cœurs par scénario** (Gauthier, 21/12) — logique en deux temps, qui remplace le score global où
Wyckoff n'était qu'une famille parmi d'autres :

1. **le schéma trace la zone** (:class:`SchemaZone`) : chaque sous-scénario dit où son rebond doit
   s'arrêter (LPSY léger : sous la borne cassée, :func:`zone_retest` ; LPSY profond : retracement
   de la dernière jambe, sous le dernier sommet, :func:`zone_retracement`), et son trajet donne la
   fenêtre de temps (:func:`path_window`, l'horloge) ;
2. **la confluence resserre la zone de l'intérieur** (:func:`schema_core`) : order blocks, FVG,
   Fibonacci, liquidité et POC, en 1h et en 4h (`SCHEMA_FAMILIES`, `SCHEMA_TFS`), ne comptent que
   s'ils tombent dans la zone du schéma ; ils la resserrent et y placent l'ordre. Une confluence
   hors de la zone est ignorée, quel que soit son score. Les cœurs dépendent donc des scénarios
   (constructeur : `screener/scenario_cores.py`). :func:`zones` reste pour l'étude du 17/12.

Placement retenu par Gauthier (17/12) :
- **déclencheur** : balayage de la liquidité de la zone, puis cassure de structure (MSS) en
  15m / 1h, entrée sur le retour dans le FVG ou l'order block de cette TF basse
  (:func:`mss_after_sweep`) ;
- **stop** : au-delà de l'extrême le plus lointain de la confluence (order block, Fibonacci
  0,786, pool de liquidité) + 0,5 ATR de l'unité de structure (:func:`stop_beyond`).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from screener.features import atr as _atr

FIB_DEEP = (0.75, 0.786)    # retracement profond : défaut (Gauthier, 19/12)
FIB_SHALLOW = (0.5, 0.618)  # retracement faible : seulement sur hypothèse de signal fort (ex. LPS après SOS)
FIB_STUDY = (0.5, 0.618, 0.705, 0.786)   # réglage de l'étude du 17/12 (research/confluence.md)
EMA_PERIODS = {"4h": 50, "1d": 50, "1w": 50}   # EMA retenues dans les cœurs (Gauthier, 19/12)
OB_TFS = ("4h",)            # bearish / bullish order blocks retenus dans les cœurs : 4h seulement (19/12)
OB_DISPLACEMENT_ATR = 2.0   # déplacement minimal après la bougie d'order block…
OB_WITHIN = 3               # … en 3 bougies au plus
OB_BOS_ATR = 1.0            # règle ICT (19/12) : déplacement d'au moins 1 ATR depuis la clôture de la
OB_BOS_SWING = 2            # bougie, qui clôture au-delà du dernier pivot (2 bougies de chaque côté)
EQUAL_TOL_ATR = 0.15        # sommets / creux « égaux » à 0,15 ATR près
POINT_TOL_ATR = 0.1         # épaisseur d'un niveau-ligne (Fibonacci, EMA, POC), ATR de structure
GRID_STEP_ATR = 0.02        # pas de la grille de score
STOP_MARGIN_ATR = 0.5       # marge du stop au-delà de l'extrême de la confluence
VALUE_AREA = 0.70           # zone de valeur du volume profile
SCHEMA_FAMILIES = ("ob", "fvg", "fib", "liq", "vp")   # familles admises dans la zone du schéma (21/12)
SCHEMA_TFS = ("1h", "4h", "8h", "12h")   # order blocks, FVG, liquidité dans la zone : 1h, 4h et l'unité de structure (29/12)


@dataclass
class Level:
    family: str
    lo: float
    hi: float
    label: str
    meta: dict = field(default_factory=dict)    # de quoi retracer le niveau (bougie, jambe…)

    @property
    def mid(self) -> float:
        return (self.lo + self.hi) / 2


@dataclass
class Zone:
    lo: float
    hi: float
    levels: list[Level] = field(default_factory=list)

    @property
    def families(self) -> list[str]:
        return sorted({lv.family for lv in self.levels})

    @property
    def score(self) -> int:
        return len(self.families)

    @property
    def mid(self) -> float:
        return (self.lo + self.hi) / 2

    def reasons(self) -> list[str]:
        return [f"{lv.family} : {lv.label}" for lv in sorted(self.levels, key=lambda l: l.mid)]


def _band(a: float, b: float) -> tuple[float, float]:
    return (min(a, b), max(a, b))


# --------------------------------------------------------------------------- #
# Détecteurs (purs, index quelconque)
# --------------------------------------------------------------------------- #
def fair_value_gaps(df: pd.DataFrame, lookback: int | None = None, tf: str = "",
                    partial: bool = True) -> list[Level]:
    """FVG à 3 bougies non comblés à la dernière barre. Haussier : low(3) > high(1) ; baissier :
    high(3) < low(1). Comblé = une barre ultérieure traverse tout le gap.

    ``partial`` (Gauthier, 25/12) : un gap **retracé en partie** ne garde que sa partie intacte (haussier :
    du bas du gap au plus bas atteint depuis ; baissier : miroir). ``meta["gap"]`` = bornes d'origine,
    ``meta["cut"]`` / ``meta["t_cut"]`` = prix et barre du comblement partiel. ``partial=False`` : le gap
    garde ses bornes d'origine tant qu'il n'est pas traversé (règle de l'étude du 17/12).

    Renvoie aussi le milieu d'origine (consequent encroachment) comme niveau fin, tant que le prix ne
    l'a pas touché."""
    d = df if lookback is None else df.iloc[-lookback:]
    out: list[Level] = []
    for i in range(2, len(d)):
        h1, l1 = d["high"].iloc[i - 2], d["low"].iloc[i - 2]
        h3, l3 = d["high"].iloc[i], d["low"].iloc[i]
        after = d.iloc[i + 1:]
        up = l3 > h1
        if up:
            lo, hi, kind = h1, l3, "haussier"
        elif h3 < l1:
            lo, hi, kind = h3, l1, "baissier"
        else:
            continue
        # prix le plus profond atteint dans le gap depuis sa formation
        reach = None
        if len(after):
            reach = float(after["low"].min() if up else after["high"].max())
        if reach is not None and (reach <= lo if up else reach >= hi):
            continue
        when = d.index[i - 1]
        tag = f"FVG {kind} {tf} {when:%d/%m %Hh}".replace("  ", " ")
        meta = {"t": d.index[i - 1], "t0": d.index[i - 2], "t1": d.index[i], "tf": tf,
                "gap": (float(lo), float(hi))}
        ce = (lo + hi) / 2
        a, b = float(lo), float(hi)
        if partial and reach is not None and (reach < hi if up else reach > lo):
            a, b = (a, reach) if up else (reach, b)
            meta.update(cut=reach, t_cut=after["low"].idxmin() if up else after["high"].idxmax())
        out.append(Level("fvg", a, b, tag, meta))
        if a < ce < b:                                  # milieu déjà touché : il ne sert plus de repère
            out.append(Level("fvg", ce, ce, f"{tag}, milieu (CE)", dict(meta, band=(float(lo), float(hi)))))
    return out


def order_blocks(df: pd.DataFrame, lookback: int | None = None, tf: str = "",
                 disp_atr: float = OB_DISPLACEMENT_ATR, within: int = OB_WITHIN,
                 bos: bool = True, bos_atr: float = OB_BOS_ATR,
                 swing: int = OB_BOS_SWING) -> list[Level]:
    """Order blocks non invalidés. Zone = le **corps** de la bougie (ouverture–clôture, sans les
    mèches ; Gauthier, 20/12). Invalidé dès qu'une clôture ultérieure dépasse le côté lointain du
    corps (haut du corps d'un bearish, bas du corps d'un bullish).

    Bearish order block : bougie haussière suivie, en ``within`` bougies, d'un déplacement
    baissier ; bullish : miroir. Deux façons de valider le déplacement :
    - **ampleur** : une clôture à au moins ``disp_atr`` ATR au-delà de la bougie (sous son low,
      au-dessus de son high) ;
    - **cassure de structure** (``bos``, règle ICT, Gauthier 19/12) : une clôture à au moins
      ``bos_atr`` ATR de la clôture de la bougie **et** au-delà du dernier pivot (``swing``
      bougies de chaque côté) formé avant elle et situé au-delà d'elle : creux sous son low pour un
      bearish, sommet au-dessus de son high pour un bullish (sinon la « cassure » est acquise d'avance).
    ``meta["why"]`` dit laquelle (« déplacement 2,3 ATR » / « cassure du sommet 46 880 »)."""
    a = _atr(df)
    d = df if lookback is None else df.iloc[-lookback:]
    a = a.reindex(d.index)
    ph = _pivots(d["high"], swing, True) if bos else pd.Series(dtype=float)
    pl = _pivots(d["low"], swing, False) if bos else pd.Series(dtype=float)
    pos = {ts: k for k, ts in enumerate(d.index)}
    fmt = lambda v: f"{v:,.0f}".replace(",", " ")

    def last_pivot(piv, i):
        prior = [v for ts, v in piv.items() if pos[ts] <= i - swing]
        return prior[-1] if prior else None

    out: list[Level] = []
    for i in range(len(d) - 1):
        c = d.iloc[i]
        nxt = d.iloc[i + 1:i + 1 + within]
        atr_i = a.iloc[i]
        if not atr_i == atr_i or atr_i <= 0 or nxt.empty:
            continue
        after = d.iloc[i + 1:]
        why = None
        if c["close"] > c["open"]:
            lo_c = nxt["close"].min()
            if c["low"] - lo_c >= disp_atr * atr_i:
                why = f"déplacement {(c['low'] - lo_c) / atr_i:.1f} ATR".replace(".", ",")
            elif bos and c["close"] - lo_c >= bos_atr * atr_i:
                p = last_pivot(pl, i)
                if p is not None and p < c["low"] and lo_c < p:
                    why = f"cassure du creux {fmt(p)}"
            b_lo, b_hi = sorted((float(c["open"]), float(c["close"])))
            if why and not (after["close"] > b_hi).any():
                out.append(Level("ob", b_lo, b_hi,
                                 f"bearish order block {tf} {d.index[i]:%d/%m %Hh}",
                                 {"t": d.index[i], "tf": tf, "why": why}))
        elif c["close"] < c["open"]:
            hi_c = nxt["close"].max()
            if hi_c - c["high"] >= disp_atr * atr_i:
                why = f"déplacement {(hi_c - c['high']) / atr_i:.1f} ATR".replace(".", ",")
            elif bos and hi_c - c["close"] >= bos_atr * atr_i:
                p = last_pivot(ph, i)
                if p is not None and p > c["high"] and hi_c > p:
                    why = f"cassure du sommet {fmt(p)}"
            b_lo, b_hi = sorted((float(c["open"]), float(c["close"])))
            if why and not (after["close"] < b_lo).any():
                out.append(Level("ob", b_lo, b_hi,
                                 f"bullish order block {tf} {d.index[i]:%d/%m %Hh}",
                                 {"t": d.index[i], "tf": tf, "why": why}))
    return out


def fib_levels(start: float, end: float, name: str, ratios=None, mode: str = "deep",
               t_start=None, t_end=None, band=None) -> list[Level]:
    """Retracements d'une jambe ``start`` → ``end`` (ex. AR 48 767 → creux 42 507 : niveaux de
    retour vers le haut) et la bande entre le plus petit et le plus grand ratio.

    ``mode`` (Gauthier, 19/12) : « deep » (défaut) = retracement profond 0,75 et 0,786, là où un
    retour profond se place (LPSY, test, back-up d'une structure qui hésite) ; « shallow » = 0,5 et
    0,618, seulement sur l'hypothèse d'un signal fort (LPS après un SOS, LPSY après un SOW franc),
    où le retour reste faible. ``ratios`` force une liste (étude du 17/12 : ``FIB_STUDY``, avec la
    bande OTE 0,618–0,786 via ``band``)."""
    ratios = tuple(ratios or (FIB_SHALLOW if mode == "shallow" else FIB_DEEP))
    b0, b1 = band or (min(ratios), max(ratios))
    kind = "faible" if mode == "shallow" else "profond"
    fmt = lambda r: f"{r:g}".replace(".", ",")
    leg = {"leg": (t_start, float(start), t_end, float(end)), "ratios": ratios, "band": (b0, b1)}
    out = [Level("fib", end + (start - end) * r, end + (start - end) * r,
                 f"Fibonacci {fmt(r)} de {name}", dict(leg, ratio=r)) for r in ratios]
    lo, hi = _band(end + (start - end) * b0, end + (start - end) * b1)
    out.append(Level("fib", lo, hi, f"retracement {kind} {fmt(b0)}–{fmt(b1)} de {name}",
                     dict(leg, ratio=None)))
    return out


def ema_levels(frames: dict[str, pd.DataFrame], periods=None) -> list[Level]:
    """EMA des unités données. Par défaut (Gauthier, 19/12) : la seule EMA 50, en 4h, 1D et 1W
    (`EMA_PERIODS`) ; les autres unités de ``frames`` sont ignorées. ``periods`` force une liste
    pour toutes les unités (étude du 17/12 : 20 et 50)."""
    out = []
    for tf, df in frames.items():
        if periods is None and tf not in EMA_PERIODS:
            continue
        ps = periods if periods is not None else (EMA_PERIODS[tf],)
        for p in ps:
            if len(df) < p:
                continue
            e = df["close"].ewm(span=p, adjust=False).mean()
            v = float(e.iloc[-1])
            out.append(Level("ema", v, v, f"EMA {p} {tf}", {"curve": e, "tf": tf, "period": p}))
    return out


def _pivots(s: pd.Series, k: int, high: bool) -> pd.Series:
    w = s.rolling(2 * k + 1, center=True)
    ext = w.max() if high else w.min()
    return s[(s == ext)]


def liquidity_pools(df: pd.DataFrame, lookback: int = 168, swing: int = 3,
                    tol_atr: float = EQUAL_TOL_ATR, tf: str = "") -> list[Level]:
    """Sommets / creux égaux non balayés (au moins deux pivots à ``tol_atr`` ATR près, aucune
    clôture au-delà depuis) : les stops reposent juste au-delà. La bande va du plus bas au plus
    haut des pivots du groupe."""
    d = df.iloc[-lookback:]
    a = float(_atr(df).iloc[-1])
    tol = tol_atr * a
    out: list[Level] = []
    for high in (True, False):
        piv = _pivots(d["high" if high else "low"], swing, high)
        vals = sorted(piv.items(), key=lambda kv: kv[1])
        groups: list[list] = []
        for ts, v in vals:
            if groups and v - groups[-1][-1][1] <= tol:
                groups[-1].append((ts, v))
            else:
                groups.append([(ts, v)])
        for g in groups:
            if len(g) < 2:
                continue
            lo, hi = min(v for _, v in g), max(v for _, v in g)
            last_ts = max(ts for ts, _ in g)
            after = d[d.index > last_ts]
            swept = (after["close"] > hi).any() if high else (after["close"] < lo).any()
            if swept:
                continue
            side = "sommets égaux" if high else "creux égaux"
            prices = " / ".join(f"{v:,.0f}".replace(",", " ") for _, v in sorted(g))
            out.append(Level("liq", lo, hi, f"{side} {tf} ({prices}) : stops au-delà",
                             {"ts": [ts for ts, _ in sorted(g)], "tf": tf}))
    return out


def volume_profile(df: pd.DataFrame, bins: int = 60,
                   value_area: float = VALUE_AREA, name: str = "") -> list[Level]:
    """POC, VAH et VAL sur ``df`` (volume de chaque bougie réparti uniformément entre son low et
    son high). Zone de valeur = les tranches les plus chargées autour du POC jusqu'à 70 %."""
    lo, hi = float(df["low"].min()), float(df["high"].max())
    if hi <= lo:
        return []
    edges = np.linspace(lo, hi, bins + 1)
    vol = np.zeros(bins)
    for l, h, v in zip(df["low"].to_numpy(), df["high"].to_numpy(), df["volume"].to_numpy()):
        i0 = max(int(np.searchsorted(edges, l, "right")) - 1, 0)
        i1 = min(int(np.searchsorted(edges, h, "left")), bins)
        n = max(i1 - i0, 1)
        vol[i0:i0 + n] += v / n
    poc = int(vol.argmax())
    sel, tot = {poc}, vol[poc]
    a, b = poc - 1, poc + 1
    while tot < value_area * vol.sum() and (a >= 0 or b < bins):
        va = vol[a] if a >= 0 else -1
        vb = vol[b] if b < bins else -1
        if va >= vb:
            sel.add(a); tot += va; a -= 1
        else:
            sel.add(b); tot += vb; b += 1
    mid = (edges[:-1] + edges[1:]) / 2
    vah, val = edges[max(sel) + 1], edges[min(sel)]
    sfx = f" {name}" if name else ""
    meta = {"from": df.index[0], "to": df.index[-1], "poc": (float(edges[poc]), float(edges[poc + 1])),
            "vah": float(vah), "val": float(val)}
    return [Level("vp", edges[poc], edges[poc + 1], f"POC{sfx}", meta),
            Level("vp", vah, vah, f"VAH{sfx}", meta), Level("vp", val, val, f"VAL{sfx}", meta)]


def anchored_vwap(df: pd.DataFrame, anchor, name: str = "") -> list[Level]:
    """VWAP ancré sur ``anchor`` (horodatage de l'index), prix typique (H+L+C)/3."""
    t = pd.Timestamp(anchor)
    if df.index.tz is not None and t.tzinfo is None:
        t = t.tz_localize(df.index.tz)
    d = df[df.index >= t]
    if d.empty:
        return []
    tp = (d["high"] + d["low"] + d["close"]) / 3
    curve = (tp * d["volume"]).cumsum() / d["volume"].cumsum()
    v = float(curve.iloc[-1])
    return [Level("vwap", v, v, f"VWAP ancré {name}".strip(), {"curve": curve, "anchor": d.index[0]})]


# --------------------------------------------------------------------------- #
# Regroupement
# --------------------------------------------------------------------------- #
def score_profile(levels: list[Level], atr: float, lo: float, hi: float,
                  tol: float = POINT_TOL_ATR, step: float = GRID_STEP_ATR):
    """Score par prix : nombre de familles distinctes dont la bande (élargie de ``tol`` ATR,
    pour qu'une ligne — Fibonacci, EMA, POC — ait une épaisseur) couvre ce prix."""
    grid = np.arange(lo, hi + step * atr, step * atr)
    t = tol * atr
    fams = sorted({l.family for l in levels})
    cover = {f: np.zeros(len(grid), bool) for f in fams}
    for l in levels:
        cover[l.family] |= (grid >= l.lo - t) & (grid <= l.hi + t)
    score = np.sum([cover[f] for f in fams], axis=0) if fams else np.zeros(len(grid), int)
    return grid, score


def zones(levels: list[Level], atr: float, lo: float, hi: float, min_score: int = 3,
          tol: float = POINT_TOL_ATR, step: float = GRID_STEP_ATR) -> list[Zone]:
    """Cœurs de confluence : plages de prix contiguës où le score atteint un maximum local
    d'au moins ``min_score`` familles. La zone garde les niveaux qui la recoupent. Un cœur est
    étroit par construction (là où les raisons se superposent vraiment) ; un order block ou une
    OTE larges ne l'étirent pas."""
    lv = [l for l in levels if l.hi >= lo and l.lo <= hi]
    grid, sc = score_profile(lv, atr, lo, hi, tol, step)
    t = tol * atr
    out: list[Zone] = []
    i, n = 0, len(grid)
    while i < n:
        j = i
        while j + 1 < n and sc[j + 1] == sc[i]:
            j += 1
        left = sc[i - 1] if i > 0 else -1
        right = sc[j + 1] if j + 1 < n else -1
        if sc[i] >= min_score and sc[i] > left and sc[i] > right:
            zlo, zhi = float(grid[i]), float(grid[j])
            mem = [l for l in lv if l.hi + t >= zlo and l.lo - t <= zhi]
            out.append(Zone(zlo, zhi, mem))
        i = j + 1
    return out


# --------------------------------------------------------------------------- #
# Cœurs par scénario (Gauthier, 21/12) : le schéma trace la zone, la confluence la resserre
# --------------------------------------------------------------------------- #
@dataclass
class SchemaZone:
    """Zone d'arrêt d'un sous-scénario, tracée par le schéma Wyckoff : plage de prix, fenêtre de
    temps (décalages en bougies après la bougie du plan, `t0`–`t1`), nature (« borne cassée »,
    « retracement »…) et raison."""
    scenario: str
    lo: float
    hi: float
    kind: str = ""
    why: str = ""
    t0: int | None = None
    t1: int | None = None

    @property
    def mid(self) -> float:
        return (self.lo + self.hi) / 2


def zone_retest(scenario: str, lo: float, hi: float, why: str = "",
                kind: str = "borne cassée") -> SchemaZone:
    """Rebond léger (LPSY / LPS léger) : retour sous (ou sur) la borne cassée, entre ses deux
    bornes ``lo``–``hi`` (ex. zone cassée CP–T3)."""
    a, b = _band(lo, hi)
    return SchemaZone(scenario, a, b, kind, why)


def zone_retracement(scenario: str, leg_from: float, leg_to: float, cap: float | None = None,
                     ratios=(0.618, 0.786), why: str = "", kind: str = "retracement") -> SchemaZone:
    """Rebond profond : retracement ``ratios`` de la dernière jambe ``leg_from`` → ``leg_to``
    (sommet → creux pour un LPSY, creux → sommet pour un LPS), borné par le dernier extrême
    ``cap`` (le rebond doit rester sous le dernier sommet / au-dessus du dernier creux)."""
    a, b = _band(*(leg_to + (leg_from - leg_to) * r for r in ratios))
    if cap is not None:
        if leg_from > leg_to:          # LPSY : sous le dernier sommet
            b = min(b, cap)
        else:                          # LPS : au-dessus du dernier creux
            a = max(a, cap)
    return SchemaZone(scenario, a, b, kind, why)


def path_window(points, start: float, lo: float, hi: float, pad: int = 1) -> tuple[int, int] | None:
    """Fenêtre de temps du schéma (l'horloge) : bougies où le trajet du scénario (points
    [décalage, prix], interpolés bougie par bougie depuis ``start`` au décalage 0) est dans la zone
    ``lo``–``hi`` (première visite), ± ``pad`` bougie. Trajet qui n'y entre pas : la bougie où il
    en passe le plus près, ± ``pad``. None sans trajet."""
    pts = sorted([(0.0, float(start))] + [(float(p[0]), float(p[1])) for p in (points or [])])
    if len(pts) < 2:
        return None
    ks = np.arange(0, int(round(pts[-1][0])) + 1)
    vals = np.interp(ks, [p[0] for p in pts], [p[1] for p in pts])
    inside = (vals >= lo) & (vals <= hi)
    if inside[1:].any():
        i = 1 + int(np.argmax(inside[1:]))
        j = i
        while j + 1 < len(ks) and inside[j + 1]:
            j += 1
    else:
        gap = np.where(vals > hi, vals - hi, lo - vals)
        i = j = 1 + int(np.argmin(gap[1:]))
    return max(1, int(ks[i]) - pad), int(ks[j]) + pad


@dataclass
class SchemaCore:
    """Cœur d'un scénario : la zone du schéma, la plage resserrée par les confluences qui tombent
    dedans (`lo`–`hi`), leurs familles (score : toutes présentes au même prix), le prix de l'ordre, et
    les confluences voisines ignorées parce qu'hors de la zone."""
    zone: SchemaZone
    lo: float
    hi: float
    levels: list[Level] = field(default_factory=list)
    ignored: list[Level] = field(default_factory=list)

    @property
    def families(self) -> list[str]:
        return sorted({lv.family for lv in self.levels})

    @property
    def score(self) -> int:
        return len(self.families)

    @property
    def order(self) -> float:
        return (self.lo + self.hi) / 2


def schema_core(zone: SchemaZone, levels: list[Level], atr: float,
                families=SCHEMA_FAMILIES, tol: float = POINT_TOL_ATR,
                step: float = GRID_STEP_ATR, near: float = 0.25) -> SchemaCore:
    """Resserre la zone du schéma avec les confluences qui tombent dedans (Gauthier, 21/12).

    Seules comptent les familles ``families`` (order block, FVG, Fibonacci, liquidité, POC) dont
    la plage recoupe la zone ; chacune est coupée aux bornes de la zone. Une ligne (Fibonacci, POC)
    prend une épaisseur de ``tol`` ATR ; une plage (order block, FVG, pool) n'est pas élargie,
    pour qu'une confluence voisine ne compte pas sans toucher la zone. Le cœur est la plage
    contiguë où le plus de familles **distinctes** se superposent **au même prix** (25/12 : la plage
    s'arrête où l'ensemble des familles change ; à égalité, la plus proche du milieu de la zone — le
    nombre de lignes ne départage plus : une jambe de Fibonacci en donne deux ou trois, un FVG deux) ;
    ``levels`` = une ligne par source (:func:`one_per_source`) ; l'ordre se place en son milieu. Sans
    aucune confluence dans la zone, le cœur est la zone entière. ``ignored`` : les confluences des
    mêmes familles à moins de ``near`` ATR hors de la zone, écartées quel que soit leur score."""
    fams = set(families)
    cand = [l for l in levels if l.family in fams]
    inside = [l for l in cand if l.hi >= zone.lo and l.lo <= zone.hi]
    ids = {id(l) for l in inside}
    ignored = [l for l in cand if id(l) not in ids
               and min(abs(l.lo - zone.hi), abs(l.hi - zone.lo), abs(l.lo - zone.lo), abs(l.hi - zone.hi)) <= near * atr]
    t = tol * atr
    is_point = lambda l: (l.hi - l.lo) < step * atr
    clip = lambda l: (max(l.lo - (t if is_point(l) else 0), zone.lo), min(l.hi + (t if is_point(l) else 0), zone.hi))
    if not inside or zone.hi <= zone.lo:
        return SchemaCore(zone, zone.lo, zone.hi, inside, ignored)
    # recouvrements exacts : entre deux bornes consécutives, l'ensemble des familles ne change pas
    cuts = sorted({zone.lo, zone.hi, *(v for l in inside for v in clip(l))})
    runs: list[tuple] = []
    for a, b in zip(cuts, cuts[1:]):
        fam = frozenset(l.family for l in inside if clip(l)[0] <= a and clip(l)[1] >= b)
        if runs and runs[-1][2] == fam:
            runs[-1] = (runs[-1][0], b, fam)
        else:
            runs.append((a, b, fam))
    best = max(len(r[2]) for r in runs)
    if best == 0:                       # une confluence touche seulement le bord de la zone
        return SchemaCore(zone, zone.lo, zone.hi, [], ignored)
    lo, hi, fam = min((r for r in runs if len(r[2]) == best), key=lambda r: abs((r[0] + r[1]) / 2 - zone.mid))
    kept = one_per_source([l for l in inside if l.family in fam and clip(l)[1] > lo and clip(l)[0] < hi])
    src = {_source(l) for l in kept}
    return SchemaCore(zone, float(lo), float(hi), kept, [l for l in ignored if _source(l) not in src])


def _source(l: Level):
    if l.family == "fib" and l.meta.get("leg"):
        return ("fib", l.meta["leg"])
    if l.family == "fvg" and l.meta.get("t") is not None:
        return ("fvg", l.meta.get("tf"), l.meta["t"])
    return (l.family, l.label, l.lo, l.hi)


def one_per_source(levels: list[Level]) -> list[Level]:
    """Une ligne par source (Gauthier, 25/12 : « tu comptes deux fois Fibonacci ? ») : les ratios et la
    bande d'une même jambe de Fibonacci sont la même confluence (la bande reste) ; le milieu d'un FVG
    aussi (le FVG reste)."""
    best: dict = {}
    for l in levels:
        k = _source(l)
        if k not in best or l.hi - l.lo > best[k].hi - best[k].lo:
            best[k] = l
    return list(best.values())


def stop_beyond(zone: Zone, side: str, atr: float, margin: float = STOP_MARGIN_ATR,
                pools: list[Level] | None = None, max_width: float = 1.0) -> float:
    """Stop au-delà de l'extrême le plus lointain de la zone (order block, OTE, pool de
    liquidité recoupé) et de tout pool de liquidité situé à moins d'une marge au-delà, plus
    ``margin`` ATR de structure. ``side`` = short (stop au-dessus) / long. Une bande plus large
    que ``max_width`` ATR (OTE d'une grande jambe, order block géant) ne fixe pas l'extrême : ce
    n'est plus un prix précis (repli sur toutes les bandes si aucune n'est assez étroite)."""
    lv = [l for l in zone.levels if l.hi - l.lo <= max_width * atr] or zone.levels
    if side == "short":
        ext = max(l.hi for l in lv)
        for p in pools or []:
            if ext < p.lo <= ext + margin * atr:
                ext = max(ext, p.hi)
        return ext + margin * atr
    ext = min(l.lo for l in lv)
    for p in pools or []:
        if ext - margin * atr <= p.hi < ext:
            ext = min(ext, p.lo)
    return ext - margin * atr


def mss_after_sweep(ltf: pd.DataFrame, level: float, side: str, swing: int = 2):
    """Déclencheur en TF basse : balayage de ``level`` puis cassure de structure.

    short : une barre dépasse ``level`` (balayage des stops au-dessus), puis une clôture passe
    sous le dernier creux de pivot formé avant le sommet du balayage → MSS. long : miroir.
    Renvoie {sweep_ts, extreme, mss_ts, mss_level} ou None si la séquence n'est pas complète."""
    hi_col, lo_col = ("high", "low") if side == "short" else ("low", "high")
    beyond = ltf[ltf[hi_col] > level] if side == "short" else ltf[ltf[hi_col] < level]
    if beyond.empty:
        return None
    t0 = beyond.index[0]
    post = ltf[ltf.index >= t0]
    ext_ts = post[hi_col].idxmax() if side == "short" else post[hi_col].idxmin()
    before = ltf[ltf.index < ext_ts]
    piv = _pivots(before[lo_col], swing, high=(side == "long"))
    if piv.empty:
        return None
    ref = float(piv.iloc[-1])
    after = ltf[ltf.index > ext_ts]
    hit = after[after["close"] < ref] if side == "short" else after[after["close"] > ref]
    if hit.empty:
        return None
    return {"sweep_ts": t0, "extreme": float(ltf.loc[ext_ts, hi_col]),
            "mss_ts": hit.index[0], "mss_level": ref}


def table(zs: list[Zone], price: float) -> str:
    """Rendu texte (une zone par bloc, raisons triées par prix)."""
    def n(x):
        return f"{x:,.0f}".replace(",", " ")
    out = []
    for z in sorted(zs, key=lambda z: -z.mid):
        where = "au-dessus" if z.mid > price else "en dessous"
        out.append(f"{n(z.lo)}–{n(z.hi)} ({where}) score {z.score} : {', '.join(z.families)}")
        out += [f"   · {r}" for r in z.reasons()]
    return "\n".join(out)
