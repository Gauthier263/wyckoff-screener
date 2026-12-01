"""
oi_scan.py — Lecture calibrée de l'état de l'Open Interest : « y a-t-il une séquence de
build chargée en ce moment, de quel côté, et qu'est-ce que ça implique statistiquement ? »

Ce que ce module fait, et ce qu'il ne fait pas
-----------------------------------------------
Il **ne propose aucune stratégie**. Le backtest (`screener.oi_backtest`) a été mené sur 6 ans
de BTC perp — ~70 configurations, 4 timeframes, contrôles sans OI, découpe IS/OOS, marche en
avant, bootstrap — puis un **test final pré-spécifié** : 10 plis positifs sur 20, soit
exactement le hasard. Il n'y a pas d'edge mécanique à vendre et ce module n'en vend pas.

Ce qui est en revanche **mesuré, et qui survit à la correction d'indépendance** (observations
espacées de l'horizon, intervalles de Wilson — cf. `research/oi_build.md`) :

* **L'étroitesse de la zone domine.** P(échappée ≥ 1 largeur de zone sur l'horizon) va de
  **58-61 %** (quintile le plus serré) à **8-18 %** (le plus large), IC disjoints.
* **L'état de l'OI qualifie.** À étroitesse égale, build vs repli : **+5.8 pts ± 5.3 à 1 h**
  (z = +2.16) et **+9.3 pts ± 8.6 à 4 h** (z = +2.12), avec le bon signe dans **5 buckets
  sur 5** sur les deux timeframes. L'OI **en repli** est le signal le plus net, et il est
  négatif : pas de carburant, mouvements petits.
* **La position de la clôture dans la zone donne le sens.** Le camp qui contrôle gagne
  **67.7 % [62.2-72.7]** (clôture haute) et **60.2 % [54.1-65.9]** (clôture basse) ; au milieu
  de la zone, **54.0 % [49.0-58.9]** = lancer de pièce. **7 années sur 7** au-dessus de 50 %.

Ce qui a été testé et **écarté** : le funding comme indicateur contrarien (l'effet disparaît
en observations indépendantes), et le positionnement des **top traders** vs la foule
(`tt_pos_ls`, `crowd_acc_ls` : 53 / 52 / 53 % par tercile — le proxy « smart money » gratuit
de Binance ne porte rien). Les deux restent affichés comme **contexte factuel**, jamais comme
prédiction.

Les tables de référence sont recalculées depuis l'historique (`calibrate`) et affichées avec
leur **n indépendant** (= n / horizon) et leur IC de Wilson : aucune boîte noire, et aucun
taux présenté avec un n gonflé par le chevauchement.

Données : archive publique `data.binance.vision` (OI en **coin**, retard ~1 jour) complétée
par la **queue live** Coinalyze (prix perp, OI coin, funding). Le funding de Coinalyze est en
**pourcent** et celui de l'archive en **fraction** : la conversion est faite ici.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .clock import fmt as clock_fmt, label as clock_tz
from .oi_build import BuildParams, add_oi_features, wilson

# Minutes par timeframe — sert à savoir si la dernière barre est encore EN COURS (partielle).
_TF_MIN = {"1h": 60, "2h": 120, "4h": 240, "8h": 480, "12h": 720, "1d": 1440}
_TF_MIN_FINE = {"15m": 15, "30m": 30, "1h": 60, "2h": 120, "4h": 240, "6h": 360, "12h": 720}
# TF que Coinalyze ne sert pas (vérifié : `8hour` → 400) → intervalle fin qui la divise.
_FINE_FOR = {"8h": "4h"}

ZONE_LABELS = ["très serrée", "serrée", "moyenne", "large", "très large"]
POS_LABELS = ["basse", "milieu", "haute"]

# Presets par timeframe : longueur de séquence (~1.5-2 jours de barres), ATR lent, fenêtre du
# percentile de funding, et horizon de lecture = 2·n (l'échelle des mesures de référence).
PRESETS: dict[str, dict] = {
    "1h":  dict(n=12, atr_slow=100, fund_p_win=720, h=24),
    "2h":  dict(n=12, atr_slow=100, fund_p_win=360, h=24),
    "4h":  dict(n=12, atr_slow=100, fund_p_win=360, h=24),
    "8h":  dict(n=9,  atr_slow=60,  fund_p_win=180, h=18),
    "12h": dict(n=7,  atr_slow=60,  fund_p_win=120, h=14),
    "1d":  dict(n=5,  atr_slow=50,  fund_p_win=90,  h=10),
}


def params_for(timeframe: str) -> tuple[BuildParams, int]:
    """Paramètres de build et horizon de lecture pour un timeframe."""
    pr = PRESETS.get(timeframe, PRESETS["1h"])
    return (BuildParams(n=pr["n"], atr_slow=pr["atr_slow"], fund_p_win=pr["fund_p_win"]),
            int(pr["h"]))


def last_closed(feat: pd.DataFrame, timeframe: str,
                now: pd.Timestamp | None = None) -> int:
    """Indice de la dernière barre **clôturée** (−1 ou −2).

    Une barre en cours est partielle : son volume, le corps de sa bougie d'OI et la position
    de sa « clôture » dans la zone sont tous faux (ex. ×0.07 de volume relatif à une minute
    d'une barre de 8 h). Toute lecture VSA se fait sur barres closes.
    """
    now = now or pd.Timestamp.now(tz="UTC")
    dur = pd.Timedelta(minutes=_TF_MIN.get(timeframe, 60))
    return -1 if (feat.index[-1] + dur) <= now else -2


# --------------------------------------------------------------------------- #
# Données : historique d'archive + queue live
# --------------------------------------------------------------------------- #
def live_frame(symbol: str = "BTC/USDT", timeframe: str = "1h",
               start: str | None = None, verbose: bool = False) -> pd.DataFrame:
    """Historique d'archive (jusqu'à J−1) **complété par la queue live** Coinalyze.

    L'archive Binance a ~1 jour de retard ; sans la queue, l'état « actuel » daterait d'hier.
    Si Coinalyze est indisponible (pas de clé), on renvoie l'archive seule — et l'horodatage
    de la lecture le montre.
    """
    from .oi_history import build_dataset, _TF_FREQ
    from .data import (_COINALYZE_INTERVAL, _coinalyze_history, fetch_coinalyze_oi,
                       fetch_funding_rate)

    df = build_dataset(symbol, timeframe, start=start or "2020-09-01", verbose=verbose)

    # Coinalyze ne sert pas toutes les TF → intervalle fin qui la divise, puis resample.
    # `data.py` renvoie None sur un TF non servi (plus de repli muet sur 15 min), donc sans
    # ce détour la queue serait simplement absente au lieu d'être silencieusement fausse.
    fine = timeframe if timeframe in _COINALYZE_INTERVAL else _FINE_FOR.get(timeframe)
    if fine is None:
        return df
    mult = max(1, round(_TF_MIN.get(timeframe, 60) / _TF_MIN_FINE.get(fine, 60)))
    tail_n = 72 * mult
    h = _coinalyze_history("ohlcv-history", symbol, fine, tail_n)
    if not h:
        return df
    t = pd.DataFrame({
        "open": [float(x["o"]) for x in h], "high": [float(x["h"]) for x in h],
        "low": [float(x["l"]) for x in h], "close": [float(x["c"]) for x in h],
        "volume": [float(x["v"]) for x in h],
        "taker_buy": [float(x["bv"]) for x in h],
        "trades": [float(x.get("tx", np.nan)) for x in h],
    }, index=pd.to_datetime([int(x["t"]) for x in h], unit="s", utc=True))
    t["delta_perp"] = 2.0 * t["taker_buy"] - t["volume"]

    oi = fetch_coinalyze_oi(symbol, fine, tail_n, ohlc=True)        # coin, pas USD
    if oi is not None and len(oi):
        t = t.join(oi.rename(columns={"open": "oi_open", "high": "oi_high",
                                      "low": "oi_low", "close": "oi"}))
    fr = fetch_funding_rate(symbol, fine, tail_n)
    if fr is not None and len(fr):
        t = t.join((fr / 100.0).rename("funding"))   # Coinalyze en %, archive en fraction

    if mult > 1:                                     # agrégation sur la grille demandée
        agg = {"open": "first", "high": "max", "low": "min", "close": "last",
               "volume": "sum", "taker_buy": "sum", "trades": "sum", "delta_perp": "sum",
               "oi_open": "first", "oi_high": "max", "oi_low": "min", "oi": "last",
               "funding": "last"}
        t = (t.resample(_TF_FREQ.get(timeframe, "1h"))
              .agg({k: v for k, v in agg.items() if k in t}).dropna(subset=["close"]))
    t["quote_volume"] = t["volume"] * t["close"]
    t["oi_usd"] = t["oi"] * t["close"] if "oi" in t else np.nan

    t = t[t.index > df.index.max()]
    if not len(t):
        return df
    out = pd.concat([df, t.reindex(columns=df.columns)]).sort_index()
    return out[~out.index.duplicated(keep="last")]


# --------------------------------------------------------------------------- #
# Calibration
# --------------------------------------------------------------------------- #
@dataclass
class Calibration:
    """Tables de fréquences observées servant de référence à la lecture.

    Chaque taux porte son **n indépendant** (= n chevauchant / horizon) et son IC de Wilson :
    deux observations espacées d'une barre partagent `h − 1` barres de futur sur `h`, donc le
    n brut vaut ~h fois le n réel. Sans cette colonne, les tables mentiraient par omission.
    """
    timeframe: str
    h: int
    n_bars: int
    span: tuple
    tight_edges: list
    energy: pd.DataFrame         # étroitesse × état de l'OI → P(échappée ≥ 1 zone)
    direction: pd.DataFrame      # régime de zone × position → P(le camp qui contrôle gagne)


def _outcomes(feat: pd.DataFrame, h: int) -> pd.DataFrame:
    """Échappée au-delà de la zone sur les `h` barres suivantes, en largeurs de zone."""
    d = feat
    fh = d["high"].shift(-1).rolling(h, min_periods=1).max().shift(-(h - 1))
    fl = d["low"].shift(-1).rolling(h, min_periods=1).min().shift(-(h - 1))
    out = pd.DataFrame(index=d.index)
    out["esc_up"] = (fh - d["z_hi"]) / d["z_h"]
    out["esc_dn"] = (d["z_lo"] - fl) / d["z_h"]
    out["esc"] = out[["esc_up", "esc_dn"]].max(axis=1)
    out["up_wins"] = (out["esc_up"] > out["esc_dn"]).astype(float)
    side = np.where(d["pos"] >= 0.5, 1, -1)
    out["esc_side"] = np.where(side > 0, out["esc_up"], out["esc_dn"])
    out["adv_side"] = np.where(side > 0, out["esc_dn"], out["esc_up"])
    out["side_wins"] = np.where(side > 0, out["up_wins"], 1 - out["up_wins"])
    return out


def oi_state(feat: pd.DataFrame, p: BuildParams) -> pd.Series:
    """État de l'OI sur la fenêtre : `build` / `neutre` / `repli`."""
    build, up = feat["build"], feat["up_frac"]
    s = pd.Series("neutre", index=feat.index, dtype=object)
    s[(build >= p.build_min) & (up >= p.up_min)] = "build"
    s[build <= -p.build_min] = "repli"
    s[build.isna()] = "inconnu"
    return s


def _rate(s: pd.Series, h: int) -> dict:
    """Taux, n chevauchant, n indépendant et IC de Wilson calculé sur le n indépendant."""
    n = len(s)
    k = float(s.sum())
    ni = max(1, int(round(n / h)))
    lo, hi = wilson(int(round((k / n) * ni)), ni) if n else (np.nan, np.nan)
    return {"n": n, "n indép.": ni, "taux %": round(100 * k / n, 0) if n else np.nan,
            "IC95": f"[{100*lo:.0f}-{100*hi:.0f}]" if n else ""}


def calibrate(feat: pd.DataFrame, p: BuildParams, h: int, timeframe: str) -> Calibration:
    """Construit les tables de référence depuis l'historique fourni."""
    d = feat.join(_outcomes(feat, h)).dropna(subset=["tight", "z_h", "esc", "pos"]).copy()
    edges = list(np.round(d["tight"].quantile([.2, .4, .6, .8]).values, 2))
    d["bucket"] = pd.cut(d["tight"], [-np.inf] + edges + [np.inf], labels=ZONE_LABELS)
    d["st"] = oi_state(d, p)

    rows = []
    for b in ZONE_LABELS:
        for st in ("build", "neutre", "repli"):
            s = d[(d["bucket"] == b) & (d["st"] == st)]
            if not len(s):
                continue
            rows.append({"zone": b, "OI": st, **_rate(s["esc"] >= 1, h),
                         "esc médiane": round(float(s["esc"].median()), 2),
                         "esc p90": round(float(s["esc"].quantile(.9)), 2)})
    energy = pd.DataFrame(rows).rename(columns={"taux %": "P(esc≥1 zone) %"})

    # La direction se lit **par régime** : sur l'ensemble des barres, une zone large en
    # tendance donne ~77 % « des deux côtés » parce que l'excursion adverse y est négative
    # (le prix ne revient jamais à la borne opposée). C'est de la continuation triviale, pas
    # une information sur la résolution d'un coil.
    d["pb"] = pd.cut(d["pos"], [-np.inf, 1 / 3, 2 / 3, np.inf], labels=POS_LABELS)
    d["zb"] = np.where(d["tight"] <= edges[1], "serrée", "large")
    rows = []
    for z in ("serrée", "large"):
        for a in POS_LABELS:
            s = d[(d["zb"] == z) & (d["pb"] == a)]
            if len(s) < h:
                continue
            rows.append({"zone": z, "clôture": a, **_rate(s["side_wins"], h),
                         "esc médiane": round(float(s["esc_side"].median()), 2),
                         "adverse médiane": round(float(s["adv_side"].median()), 2)})
    direction = pd.DataFrame(rows).rename(columns={"taux %": "P(camp qui contrôle gagne) %"})

    return Calibration(timeframe=timeframe, h=h, n_bars=len(d),
                       span=(d.index[0], d.index[-1]), tight_edges=edges,
                       energy=energy, direction=direction)


# --------------------------------------------------------------------------- #
# Lecture d'un état
# --------------------------------------------------------------------------- #
@dataclass
class State:
    ts: pd.Timestamp
    close: float
    z_lo: float
    z_hi: float
    z_h_pct: float
    tight: float
    zone_label: str
    zone_regime: str
    build: float
    up_frac: float
    giveback: float
    oi_state: str
    pos: float
    pos_bucket: str
    side: int
    fund: float
    fund_p: float
    rvol: float
    agg: float
    tt_pos_ls: float = float("nan")
    crowd_acc_ls: float = float("nan")
    ref_energy: dict = field(default_factory=dict)
    ref_dir: dict = field(default_factory=dict)


def read_state(feat: pd.DataFrame, cal: Calibration, p: BuildParams, i: int = -1) -> State:
    """Lecture de la barre `i` (par défaut la dernière) confrontée aux tables de référence."""
    r = feat.iloc[i]
    lab = (ZONE_LABELS[int(np.searchsorted(cal.tight_edges, r["tight"], side="right"))]
           if np.isfinite(r["tight"]) else "inconnue")
    regime = ("serrée" if (np.isfinite(r["tight"]) and r["tight"] <= cal.tight_edges[1])
              else "large")
    st = str(oi_state(feat.iloc[[i]], p).iloc[0])
    pb = "basse" if r["pos"] <= 1 / 3 else ("haute" if r["pos"] > 2 / 3 else "milieu")
    e = cal.energy[(cal.energy["zone"] == lab) & (cal.energy["OI"] == st)]
    dsel = cal.direction[(cal.direction["zone"] == regime) & (cal.direction["clôture"] == pb)]

    def g(col):
        v = r.get(col, np.nan)
        return float(v) if np.isfinite(v) else float("nan")

    return State(
        ts=feat.index[i], close=float(r["close"]), z_lo=float(r["z_lo"]), z_hi=float(r["z_hi"]),
        z_h_pct=float(100 * r["z_h"] / r["close"]), tight=float(r["tight"]),
        zone_label=lab, zone_regime=regime, build=float(r["build"]),
        up_frac=float(r["up_frac"]), giveback=g("giveback"), oi_state=st,
        pos=float(r["pos"]), pos_bucket=pb, side=1 if r["pos"] >= 0.5 else -1,
        fund=g("funding"), fund_p=g("fund_p"), rvol=g("rvol"), agg=g("agg"),
        tt_pos_ls=g("tt_pos_ls"), crowd_acc_ls=g("crowd_acc_ls"),
        ref_energy=({} if e.empty else e.iloc[0].to_dict()),
        ref_dir=({} if dsel.empty else dsel.iloc[0].to_dict()),
    )


def _n(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def format_state(s: State, cal: Calibration, p: BuildParams) -> str:
    """Rendu tabulaire strict. Chaque prix est **accompagné de ce qui en fait un niveau**."""
    sens = "haussier" if s.side > 0 else "baissier"
    L = [f"BTC perp — lecture OI {cal.timeframe}, barre du "
         f"{clock_fmt(s.ts)} {clock_tz(s.ts)} (heure de Paris)", "", "ÉTAT"]
    rows = [
        ("clôture", _n(s.close)),
        (f"zone des {p.n} dernières barres",
         f"{_n(s.z_lo)} – {_n(s.z_hi)}  (hauteur {s.z_h_pct:.2f} % du prix = l'unité de risque)"),
        ("étroitesse de la zone",
         f"{s.tight:.2f} × ATR lent → zone {s.zone_label} (régime {s.zone_regime})"),
        ("séquence d'OI (coin)",
         f"ΔOI {100*s.build:+.2f} % sur {p.n} barres, {100*s.up_frac:.0f} % de bougies "
         f"d'OI haussières → {s.oi_state}"),
        ("flux d'OI rendu", "n/d" if not np.isfinite(s.giveback) else
         f"{100*s.giveback:.0f} % " + ("(empilement tenu)" if s.giveback < .4 else
                                       "(churn : ouvertures et fermetures se compensent)")),
        ("clôture dans la zone",
         f"{100*s.pos:.0f} % (bucket « {s.pos_bucket} ») → "
         + (f"le camp {sens} contrôle" if s.pos_bucket != "milieu" else
            "aucun camp ne contrôle : position médiane, résolution ≈ lancer de pièce")),
        ("volume relatif", "n/d" if not np.isfinite(s.rvol) else
         f"×{s.rvol:.2f} " + ("(activité réelle)" if s.rvol >= .8 else
                              "(activité faible : dérive d'OI peu signifiante)")),
        ("agressivité nette (perp)", "n/d" if not np.isfinite(s.agg) else
         f"{100*s.agg:+.1f} % du volume "
         + ("(construction passive, aux limites)" if abs(s.agg) < .05 else "(construction agressive)")),
    ]
    w = max(len(a) for a, _ in rows)
    L += [f"  {a:<{w}}  {b}" for a, b in rows]

    L += ["", "CONTEXTE NON PRÉDICTIF (mesuré sans effet étayé — affiché, pas interprété)"]
    L.append(f"  funding                       "
             + ("n/d" if not np.isfinite(s.fund) else
                f"{100*s.fund:+.4f} % (percentile {100*s.fund_p:.0f} sur {p.fund_p_win} barres)"))
    L.append(f"  positions L/S top traders     "
             + ("n/d" if not np.isfinite(s.tt_pos_ls) else f"{s.tt_pos_ls:.2f}"))
    L.append(f"  comptes L/S tous confondus    "
             + ("n/d" if not np.isfinite(s.crowd_acc_ls) else f"{s.crowd_acc_ls:.2f}"))

    L += ["", f"LECTURE CALIBRÉE — horizon {cal.h} barres, historique {cal.span[0].date()} → "
              f"{cal.span[1].date()} ({cal.n_bars} barres)"]
    if s.ref_energy:
        e = s.ref_energy
        L.append(f"  énergie    zone {s.zone_label} + OI {s.oi_state} "
                 f"(n indép. {int(e['n indép.'])}) : P(échappée ≥ 1 largeur de zone) = "
                 f"{e['P(esc≥1 zone) %']:.0f} % IC95 {e['IC95']}, "
                 f"échappée médiane {e['esc médiane']:.2f} zone, p90 {e['esc p90']:.2f}")
    else:
        L.append("  énergie    pas assez d'observations historiques dans ce bucket")
    if s.ref_dir:
        dd = s.ref_dir
        L.append(f"  direction  zone {dd['zone']} + clôture {dd['clôture']} "
                 f"(n indép. {int(dd['n indép.'])}) : le camp qui contrôle gagne dans "
                 f"{dd['P(camp qui contrôle gagne) %']:.0f} % des cas IC95 {dd['IC95']}, "
                 f"échappée médiane {dd['esc médiane']:.2f} zone contre une adverse de "
                 f"{dd['adverse médiane']:.2f}")
    else:
        L.append("  direction  pas assez d'observations historiques dans ce bucket")

    zh = s.z_hi - s.z_lo
    L += ["", "NIVEAUX (justifiés)",
          f"  {_n(s.z_hi)}  (borne haute de la zone de build des {p.n} dernières barres — "
          f"sa cassure en clôture ouvre l'échappée haussière)",
          f"  {_n(s.z_lo)}  (borne basse de la même zone — stop naturel d'une lecture "
          f"haussière, et déclencheur baissier)",
          f"  {_n((s.z_hi + s.z_lo) / 2)}  (milieu de zone ≈ prix moyen des positions ouvertes "
          f"pendant la build : le niveau que le camp majoritaire doit défendre)",
          f"  {_n(s.z_hi + zh)}  (une largeur de zone au-dessus = l'échappée médiane mesurée, "
          f"résolution haussière)",
          f"  {_n(s.z_lo - zh)}  (une largeur de zone en dessous = la même mesure, "
          f"résolution baissière)", ""]

    if s.oi_state == "repli":
        L.append("  Avertissement : l'OI se vide sur la fenêtre. C'est le signal d'OI le plus net "
                 "mesuré, et il est NÉGATIF (build vs repli : +5.8 pts ± 5.3 à 1 h, bon signe "
                 "dans 5 buckets sur 5) — pas de carburant chargé, mouvements plus petits.")
    if s.pos_bucket == "milieu":
        L.append("  Avertissement : clôture au milieu de la zone — le camp qui contrôle gagne alors "
                 "54.0 % [49.0-58.9] des cas, ce qui ne bat pas 50 %. Pas de lecture directionnelle.")
    if np.isfinite(s.rvol) and s.rvol < 0.8:
        L.append("  Avertissement : volume sous sa médiane — une dérive d'OI à volume anémique "
                 "(week-end, fêtes) n'est pas une campagne.")
    if np.isfinite(s.giveback) and s.giveback >= 0.4:
        L.append("  Avertissement : une grande part du flux d'OI de la fenêtre a été rendue "
                 "(ouvertures et fermetures se compensent) — empilement non tenu.")
    return "\n".join(L)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(
        description="Lecture calibrée des séquences de build d'Open Interest (BTC perp).")
    ap.add_argument("--symbol", default="BTC/USDT")
    # H8 par défaut (choix de Gauthier) : c'est l'échelle où l'effet de l'état de l'OI est le
    # plus fort (+9.3 pts ± 8.6 à 4-8 h contre +5.8 ± 5.3 à 1 h), où les frais deviennent
    # négligeables devant la hauteur de zone, et qui correspond à l'échelle d'un markup
    # (zone de 9 barres = 3 jours). Les barres s'alignent sur les périodes de funding.
    ap.add_argument("--timeframe", default="8h", choices=list(PRESETS))
    ap.add_argument("--history", type=int, default=0,
                    help="affiche aussi l'état des N dernières barres")
    ap.add_argument("--calibrate", action="store_true",
                    help="affiche les tables de référence et sort")
    ap.add_argument("--offline", action="store_true",
                    help="archive seule, sans la queue live Coinalyze")
    ap.add_argument("--start", default="2020-09-01")
    ap.add_argument("--include-current", action="store_true",
                    help="inclure la barre en cours (partielle : volume et OI faussés)")
    a = ap.parse_args()

    bp, h = params_for(a.timeframe)
    if a.offline:
        from .oi_history import build_dataset
        raw = build_dataset(a.symbol, a.timeframe, start=a.start, verbose=False)
    else:
        raw = live_frame(a.symbol, a.timeframe, start=a.start)
    feat = add_oi_features(raw, bp)
    cal = calibrate(feat, bp, h, a.timeframe)

    if a.calibrate:
        print(f"Calibration {a.timeframe} — {cal.n_bars} barres, "
              f"{cal.span[0].date()} → {cal.span[1].date()}, horizon {cal.h} barres.")
        print("bornes d'étroitesse (quintiles de hauteur de zone / ATR lent) : "
              + ", ".join(f"{float(e):.2f}" for e in cal.tight_edges))
        print("« n indép. » = n / horizon : deux observations voisines partagent "
              f"{cal.h - 1} barres de futur sur {cal.h}, l'IC se calcule donc sur le n réel.\n")
        print("ÉNERGIE — étroitesse de la zone × état de l'OI")
        print(cal.energy.to_string(index=False))
        print("\nDIRECTION — régime de zone × position de la clôture dans la zone")
        print(cal.direction.to_string(index=False))
        return

    i0 = -1 if a.include_current else last_closed(feat, a.timeframe)
    if i0 == -2:
        dur = pd.Timedelta(minutes=_TF_MIN.get(a.timeframe, 60))
        done = (pd.Timestamp.now(tz="UTC") - feat.index[-1]) / dur
        print(f"[barre {clock_fmt(feat.index[-1])} {clock_tz(feat.index[-1])} encore EN COURS "
              f"({100*done:.0f} % écoulée) — exclue ; --include-current pour la forcer]\n")
    print(format_state(read_state(feat, cal, bp, i=i0), cal, bp))

    if a.history:
        print(f"\nDERNIÈRES {a.history} BARRES CLÔTURÉES")
        rows = []
        for k in range(i0 - a.history + 1, i0 + 1):
            s = read_state(feat, cal, bp, i=k)
            rows.append({"barre": f"{clock_fmt(s.ts)} {clock_tz(s.ts)}",
                         "clôture": round(s.close), "zone": s.zone_label,
                         "ΔOI%": round(100 * s.build, 2), "OI": s.oi_state,
                         "pos%": round(100 * s.pos), "bucket": s.pos_bucket,
                         "rvol": round(s.rvol, 2) if np.isfinite(s.rvol) else None,
                         "P(esc≥1)": s.ref_energy.get("P(esc≥1 zone) %", np.nan)})
        print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
