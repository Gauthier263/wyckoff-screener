"""
oi_build.py — Détection des **séquences de construction d'Open Interest** (« builds »)
qui chargent l'énergie d'un mouvement, et de leur résolution.

Raisonnement (ce que dit, et ne dit pas, un OI croissant)
---------------------------------------------------------
L'OI ne monte que si un acheteur **et** un vendeur ouvrent tous les deux : ΔOI > 0 = **du
risque net nouveau**, et strictement rien sur la direction. Ce qui le rend exploitable :

1. **Chaque position à levier est un ordre au marché futur** (TP, stop ou liquidation). Un
   OI qui se construit dans une **zone de prix étroite** empile les positions à un prix
   moyen connu — donc leurs liquidations aussi. La build charge le carburant ; la direction
   est décidée par le camp dont le carburant s'allume.
2. **L'OI dépensé n'est plus de l'énergie.** Un OI qui monte *pendant* un mouvement est
   déjà converti en prix. Mesuré sur 6 ans de BTC perp, une build d'OI **sans** compression
   du prix ne prédit rien (×1.02 sur l'amplitude à venir, contre ×1.00-1.09 pour toutes les
   variantes naïves essayées) ; c'est la **compression de la zone** qui porte l'essentiel de
   l'effet — P(échappée ≥ 1 largeur de zone) va de 61 % [51-70] à 8 % [5-12] du quintile le
   plus serré au plus large — et la build d'OI qui le **qualifie**.
3. **Ce qui n'est pas de l'intention** : l'OI en USD (conflate positions et prix → on lit le
   COIN), la dérive d'OI à volume anémique (week-end, fêtes), le *basis trade* delta-neutre
   (croissance lente, indifférente au prix), et la croissance séculaire de l'OI (35 k BTC en
   2021 → ~95 k en 2026) qui interdit tout seuil absolu en BTC → tout est en **%** et
   normalisé par une **distribution glissante**.
4. **L'usage le plus fiable de l'OI est négatif.** Mesuré en observations indépendantes et
   stratifié par étroitesse de zone, l'écart build − repli sur P(échappée ≥ 1 largeur de
   zone) vaut **+5.8 pts ± 5.3 à 1 h** (z = +2.16) et **+9.3 pts ± 8.6 à 4 h** (z = +2.12),
   avec le bon signe dans **5 buckets sur 5** sur les deux timeframes — et c'est le **repli**
   qui décroche le plus (jusqu'à 8 % [5-12] contre 15 % [10-23] en zone très large).
   « Pas de carburant » est un signal plus solide que « beaucoup de carburant ».

Vocabulaire : une **zone** est la plage [plus-bas, plus-haut] des `n` dernières barres ;
sa **hauteur** sert d'unité de risque (un trade entré à la cassure avec stop de l'autre côté
risque ≈ 1 hauteur de zone). L'**échappée** se mesure donc en largeurs de zone.

Toutes les features sont **causales** (fenêtres glissantes, aucun quantile plein échantillon)
et le module est pur : testable hors-ligne sans réseau.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Intervalle de confiance à 95 % d'une proportion (Wilson) — pur.

    Un taux sans son intervalle n'est pas un résultat : 61 % sur 35 observations et 61 % sur
    2 249 s'affichent pareil et ne valent pas la même chose. (`htf/rules_study.py` et
    `htf/wick_study.py` portent chacun leur propre copie de cette fonction, antérieure.)
    """
    if n <= 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    marge = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - marge), min(1.0, centre + marge))


# --------------------------------------------------------------------------- #
# Paramètres
# --------------------------------------------------------------------------- #
@dataclass
class BuildParams:
    """Critères de détection d'une build d'OI « qui a du sens »."""
    n: int = 12                   # longueur de la séquence de build (barres)
    # — la zone : compression du prix pendant la build (le discriminant dominant)
    tight_max: float = 2.0        # hauteur de zone / ATR lent — seuil stationnaire (cf. docstring)
    atr_fast: int = 14
    atr_slow: int = 100
    # — la build d'OI elle-même
    build_min: float = 0.010      # ΔOI% minimal sur la fenêtre (en coin)
    build_z_min: float = 0.0      # ... et/ou en σ de sa propre distribution glissante
    build_z_win: int = 720        # fenêtre de normalisation du ΔOI (régime-robuste)
    up_min: float = 0.55          # part de bougies d'OI haussières (persistance)
    giveback_max: float = 1.0     # part max du flux d'OI rendue (0.4 = build « tenue »)
    oi_high_lb: int = 0           # >0 : exiger un OI proche de son plus-haut sur `oi_high_lb` barres
    oi_high_frac: float = 0.99
    # — qualifieurs : activité réelle, encombrement, agressivité
    rvol_min: float = 0.0         # volume / médiane glissante (filtre week-end / fêtes)
    rvol_win: int = 168
    fund_abs_max: float = 1e9     # |funding| moyen max sur la fenêtre (non encombré)
    agg_abs_max: float = 1e9      # |agressivité nette| max (build passive = limites)
    agg_abs_min: float = 0.0      # ... ou au contraire exiger de l'agression
    fund_p_win: int = 720         # fenêtre du percentile glissant de funding (encombrement)
    # — direction
    mode: str = "bias"            # "bias" (sens du camp qui contrôle) | "break" (sens de la cassure)
    pos_edge: float = 0.0         # marge autour de 0.5 sur la position dans la zone (0.1 = zone morte)
    # Veto d'encombrement, **désactivé par défaut (1.1 / −0.1) et volontairement**. Le funding
    # paraissait contrarien sur observations chevauchantes (tercile bas 60 % contre 48 % pour le
    # tercile haut, « 7 années sur 7 »), mais l'effet NE SURVIT PAS à la correction
    # d'indépendance : à un pas égal à l'horizon il reste 156 observations réelles à 1 h, et les
    # taux deviennent 62 % [50-72] / 48 % [35-62] / 49 % [33-64] — non monotone, IC qui se
    # recouvrent. Le paramètre reste offert, mais rien ne l'étaye (cf. `research/oi_build.md`).
    fund_veto_hi: float = 1.1     # pas de long si percentile de funding ≥ ce seuil
    fund_veto_lo: float = -0.1    # pas de short si percentile de funding ≤ ce seuil


@dataclass
class Build:
    """Une séquence de build détectée, armée à la barre `i`."""
    i: int
    ts: pd.Timestamp
    z_lo: float
    z_hi: float
    z_h: float
    tight: float
    build: float                  # ΔOI% sur la fenêtre
    build_z: float
    up_frac: float
    giveback: float
    bias: int                     # +1 haussier, −1 baissier, 0 indécis
    rvol: float
    funding: float
    agg: float
    smart_gap: float = float("nan")
    why: str = ""


# --------------------------------------------------------------------------- #
# Features
# --------------------------------------------------------------------------- #
def _true_range(df: pd.DataFrame) -> pd.Series:
    pc = df["close"].shift(1)
    return pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(),
                      (df["low"] - pc).abs()], axis=1).max(axis=1)


def add_oi_features(df: pd.DataFrame, p: BuildParams | None = None) -> pd.DataFrame:
    """Enrichit un DataFrame [open, high, low, close, volume, oi, ...] des features de build.

    Colonnes attendues en entrée : OHLCV + `oi` (**en coin**). Facultatives et utilisées si
    présentes : `oi_open` (corps de la bougie d'OI), `delta_perp`, `funding`, `tt_pos_ls`,
    `crowd_acc_ls`. Colonnes ajoutées :

    ``atr`` ``atr_slow`` — volatilité rapide / lente.
    ``z_lo`` ``z_hi`` ``z_h`` ``tight`` — la zone des `n` dernières barres et son étroitesse.
    ``pos`` — position de la clôture dans la zone (0 = bas, 1 = haut).
    ``drift`` — déplacement net du prix sur la fenêtre, en ATR.
    ``oi_body`` — corps de la bougie d'OI (> 0 = bougie d'OI haussière).
    ``build`` ``build_z`` ``up_frac`` ``giveback`` — la séquence d'OI : ampleur, ampleur
    normalisée, persistance, et part du flux rendue (0 = empilement monotone, 1 = churn).
    ``oi_hh`` — OI rapporté à son plus-haut glissant (1 = au plus-haut = carburant maximal).
    ``rvol`` ``agg`` ``fund_avg`` ``smart_gap`` — qualifieurs.
    ``fund_p`` — percentile glissant du funding (0 = le plus bas de la fenêtre) : mesure
    l'**encombrement** du côté long, et non une intention. Contrarien (mesuré).
    """
    p = p or BuildParams()
    out = df.copy()
    n = p.n

    tr = _true_range(out)
    out["atr"] = tr.rolling(p.atr_fast, min_periods=p.atr_fast).mean()
    out["atr_slow"] = out["atr"].rolling(p.atr_slow, min_periods=p.atr_slow // 2).mean()

    out["z_hi"] = out["high"].rolling(n).max()
    out["z_lo"] = out["low"].rolling(n).min()
    out["z_h"] = (out["z_hi"] - out["z_lo"]).replace(0, np.nan)
    out["tight"] = out["z_h"] / out["atr_slow"].replace(0, np.nan)
    out["pos"] = (out["close"] - out["z_lo"]) / out["z_h"]
    out["drift"] = (out["close"] - out["close"].shift(n)) / out["atr"].replace(0, np.nan)

    oi = out["oi"]
    out["oi_body"] = ((oi - out["oi_open"]) / out["oi_open"]) if "oi_open" in out else oi.diff() / oi.shift(1)
    out["build"] = oi / oi.shift(n) - 1
    mu = out["build"].rolling(p.build_z_win, min_periods=p.build_z_win // 4).mean()
    sd = out["build"].rolling(p.build_z_win, min_periods=p.build_z_win // 4).std()
    out["build_z"] = (out["build"] - mu) / sd.replace(0, np.nan)
    out["up_frac"] = (out["oi_body"] > 0).rolling(n).mean()
    # « build tenue » : part du flux d'OI de la fenêtre qui a été RENDUE (bougies d'OI
    # baissières) rapportée au flux brut. 0 = empilement monotone (positions gardées) ;
    # ~1 = churn (autant ouvert que fermé) → ce n'est pas une campagne, c'est du bruit.
    oi_ret = oi.pct_change()
    flow_up = oi_ret.clip(lower=0).rolling(n).sum()
    flow_dn = (-oi_ret.clip(upper=0)).rolling(n).sum()
    out["giveback"] = (flow_dn / (flow_up + flow_dn).replace(0, np.nan)).clip(0, 1)
    # toujours calculé (lookback par défaut 20·n) : un paramètre ne doit pas décider de
    # l'existence d'une colonne, sinon un backtest qui réutilise des features ment en silence.
    hh_lb = p.oi_high_lb if p.oi_high_lb else 20 * n
    out["oi_hh"] = oi / oi.rolling(hh_lb, min_periods=max(2, n)).max().replace(0, np.nan)

    out["rvol"] = out["volume"] / out["volume"].rolling(
        p.rvol_win, min_periods=max(12, p.rvol_win // 8)).median().replace(0, np.nan)
    if "delta_perp" in out:
        out["agg"] = (out["delta_perp"].rolling(n).sum()
                      / out["volume"].rolling(n).sum().replace(0, np.nan))
    else:
        out["agg"] = np.nan
    out["fund_avg"] = out["funding"].rolling(n).mean() if "funding" in out else np.nan
    if "funding" in out:
        w = p.fund_p_win
        out["fund_p"] = out["funding"].rolling(w, min_periods=w // 4).apply(
            lambda a: float((a[-1] > a[:-1]).mean()), raw=True)
    else:
        out["fund_p"] = np.nan
    if "tt_pos_ls" in out and "crowd_acc_ls" in out:
        out["smart_gap"] = ((out["tt_pos_ls"] / out["tt_pos_ls"].shift(n) - 1)
                            - (out["crowd_acc_ls"] / out["crowd_acc_ls"].shift(n) - 1))
    else:
        out["smart_gap"] = np.nan
    return out


# --------------------------------------------------------------------------- #
# Détection
# --------------------------------------------------------------------------- #
def armed_mask(feat: pd.DataFrame, p: BuildParams) -> pd.Series:
    """Masque booléen : la build est *armée* à cette barre (tous les critères réunis)."""
    m = (feat["tight"] <= p.tight_max)
    m &= (feat["build"] >= p.build_min)
    m &= (feat["up_frac"] >= p.up_min)
    if p.build_z_min > -90:
        m &= (feat["build_z"] >= p.build_z_min)
    if p.giveback_max < 10:
        m &= (feat["giveback"].isna() | (feat["giveback"] <= p.giveback_max))
    if p.oi_high_lb:
        m &= (feat["oi_hh"] >= p.oi_high_frac)
    if p.rvol_min > 0:
        m &= (feat["rvol"] >= p.rvol_min)
    if p.fund_abs_max < 1e8:
        m &= (feat["fund_avg"].abs() <= p.fund_abs_max)
    if p.agg_abs_max < 1e8:
        m &= (feat["agg"].abs() <= p.agg_abs_max)
    if p.agg_abs_min > 0:
        m &= (feat["agg"].abs() >= p.agg_abs_min)
    return m.fillna(False)


def bias_of(feat: pd.DataFrame, p: BuildParams) -> pd.Series:
    """Camp qui contrôle le prix pendant la build (+1 / −1 / 0).

    Mesuré sur 6 ans de BTC perp :
      * la **position de la clôture dans la zone** est le meilleur discriminant simple du
        sens de résolution. En zone serrée et en observations indépendantes, le camp qui
        contrôle gagne **67.7 % [62.2-72.7]** des cas quand la clôture est haute et
        **60.2 % [54.1-65.9]** quand elle est basse ; au **milieu de la zone, 54.0 %
        [49.0-58.9]**, ce qui ne bat pas 50 % (d'où `pos_edge`). L'effet est au-dessus de
        50 % **7 années sur 7** à 1 h (n indép. 2 249) et 5 sur 5 à 4 h ;
      * le **positionnement** des top traders (`tt_pos_ls`) et de la foule (`crowd_acc_ls`)
        ne discrimine **rien** (53 / 52 / 53 % par tercile), build ou pas — le proxy
        « smart money » gratuit de Binance n'est pas exploitable ici ;
      * le **funding** ne discrimine pas de façon étayée : l'effet contrarien visible sur
        observations chevauchantes disparaît dès qu'on échantillonne au pas de l'horizon. Le
        veto existe (`fund_veto_hi` / `fund_veto_lo`) mais est **désactivé par défaut**.
    """
    hi = 0.5 + p.pos_edge
    lo = 0.5 - p.pos_edge
    b = pd.Series(np.where(feat["pos"] >= hi, 1, np.where(feat["pos"] <= lo, -1, 0)),
                  index=feat.index)
    # veto d'encombrement : on ne suit pas le camp qui paie déjà cher pour être là.
    if "fund_p" in feat and (p.fund_veto_hi <= 1.0 or p.fund_veto_lo >= 0.0):
        fp = feat["fund_p"]
        b = b.mask((b > 0) & (fp >= p.fund_veto_hi), 0)
        b = b.mask((b < 0) & (fp <= p.fund_veto_lo), 0)
        b = b.mask(fp.isna() & ((p.fund_veto_hi <= 1.0) | (p.fund_veto_lo >= 0.0)), 0)
    return b


def detect_builds(feat: pd.DataFrame, p: BuildParams | None = None,
                  min_gap: int | None = None) -> list[Build]:
    """Builds armées, dédupliquées : une seule par séquence (on garde la première, puis on
    saute `min_gap` barres — défaut `n` — pour ne pas compter 12 fois le même empilement)."""
    p = p or BuildParams()
    gap = p.n if min_gap is None else min_gap
    m = armed_mask(feat, p)
    b = bias_of(feat, p)
    out: list[Build] = []
    last = -10**9
    idx = np.flatnonzero(m.values)
    for i in idx:
        if i - last < gap:
            continue
        last = i
        r = feat.iloc[i]
        bias = int(b.iloc[i])
        if p.mode == "bias" and bias == 0:
            continue
        out.append(Build(
            i=int(i), ts=feat.index[i], z_lo=float(r["z_lo"]), z_hi=float(r["z_hi"]),
            z_h=float(r["z_h"]), tight=float(r["tight"]), build=float(r["build"]),
            build_z=float(r["build_z"]) if np.isfinite(r["build_z"]) else float("nan"),
            up_frac=float(r["up_frac"]), giveback=float(r["giveback"]) if np.isfinite(r["giveback"]) else float("nan"),
            bias=bias, rvol=float(r["rvol"]) if np.isfinite(r["rvol"]) else float("nan"),
            funding=float(r["fund_avg"]) if np.isfinite(r["fund_avg"]) else float("nan"),
            agg=float(r["agg"]) if np.isfinite(r["agg"]) else float("nan"),
            smart_gap=float(r["smart_gap"]) if np.isfinite(r["smart_gap"]) else float("nan"),
            why=(f"ΔOI {100*float(r['build']):+.2f}% sur {p.n} barres, "
                 f"{100*float(r['up_frac']):.0f}% de bougies d'OI haussières ; "
                 f"zone {float(r['tight']):.2f}× ATR lent ; "
                 f"clôture à {100*float(r['pos']):.0f}% de la zone"),
        ))
    return out
