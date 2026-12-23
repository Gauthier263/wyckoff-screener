"""Zoom d'entrée en TF basse (1h / 30m) sous un plan 4h (Gauthier, 21/12).

Le plan 4h (notes archivées dans ``analyses/btc_4h/…``) décide : direction, familles, bandes clés,
cœurs, zones d'entrée, invalidations. Le zoom ne les rediscute pas : il les **hérite**. Il décide
seulement deux choses :

1. **quel sous-scénario 4h est en train de se jouer** (D1 / D2 / D3…), en confrontant à la
   signature 1h attendue de chacun ce que font le volume, l'OI coin et les deltas spot / perp du
   rebond en cours (`rebound_stats`, `arbitrate`) ; les parts sont recalculées **dans la famille
   choisie seulement** (le total de la famille reste celui du plan 4h) ;
2. **où et quand entrer** : le **schéma Wyckoff trace la zone** du rebond de chaque sous-scénario
   (`ice_zone` : retour sous la borne cassée ; `retrace_zone` : retracement de la dernière jambe),
   et la **confluence la resserre de l'intérieur** (`zone_confluence` : seules comptent les
   confluences qui tombent dans la zone du schéma, Gauthier 21/12). Chaque entrée a deux stops
   (`two_stops`) : le stop structurel (unité de structure, A8, défaut) et une variante TF basse,
   chacun avec son garde-fou. Les entrées sont classées par probabilité de réussite et nommées
   Z1, Z2… (`rank_entries`).

Tout est heuristique et transparent : chaque multiplicateur de l'arbitrage est écrit dans le
tableau rendu. Les probabilités sont des appréciations, non mesurées.

CLI : ``python -m screener.zoom --master analyses/btc_4h/2026-12-21_0730.json --spec zoom.json
--out page.html`` (``--ohlcv`` / ``--until`` pour un rejeu).
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import clock
from .confluence import Level, zones as conf_zones
from .guard import StructureTF, check_trade

# --------------------------------------------------------------------------- #
# Réglages (heuristiques, ajustables)
# --------------------------------------------------------------------------- #
LR = 1.3                 # multiplicateur d'un critère de signature rempli (1 / LR s'il est contredit)
CLOCK_LR = 2.0           # horloge dépassée sans que la zone soit atteinte : ÷ 2
TF_MIN = {"15m": 15, "30m": 30, "1h": 60, "2h": 120, "4h": 240, "8h": 480}
ZONE_MIN_SCORE = 2       # familles de confluence (en plus du schéma) pour former un cœur dans la zone
STOP_MARGIN = 0.5        # stop au-delà de l'invalidation, en ATR (structure ou TF basse)
SHORT_STOCK_PCT = 1.0    # stock de shorts d'initiative non liquidés (en % de l'OI) au-delà duquel un LPSY
                         # plus haut a du carburant (heuristique du 22/12, non mesurée)
HORIZON = 72             # horizon des trajets du zoom, en bougies TF basse (3 jours en 1h)


# --------------------------------------------------------------------------- #
# Héritage du plan 4h
# --------------------------------------------------------------------------- #
def load_master(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def family_of(sid: str, families: dict) -> str:
    """Famille d'un scénario (« D1 » → « D ») : première lettre si la famille existe."""
    f = str(sid)[:1]
    return f if f in (families or {}) else str(sid)


def master_probs(master: dict) -> dict[str, float]:
    """Probabilités totales des scénarios du plan 4h (en %), **telles que réévaluées au dernier
    suivi** (`prob` de chaque scénario) : le zoom part de l'état le plus récent du plan. `plan.probs`
    (probabilités du plan figé, qui ne servent qu'à garder le code d'alertes du plan) n'est lu qu'à
    défaut de `prob`. Correction du 22/12 : la version du 21/12 lisait `plan.probs` en premier, donc
    un zoom posé après un suivi repartait des probabilités du matin."""
    plan = (master.get("plan") or {}).get("probs") or {}
    out = {}
    for sc in (master.get("forecast") or {}).get("scenarios", []):
        sid = str(sc["id"])
        v = sc.get("prob") if sc.get("prob") not in (None, "") else plan.get(sid)
        out[sid] = _pct(v)
    return out


def _pct(v) -> float:
    import re
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(v if v is not None else ""))
    return float(m.group(0).replace(",", ".")) if m else 0.0


def project_points(points: list, ratio: int, shift: int = 0, horizon: float | None = HORIZON) -> list:
    """Trajet 4h → TF basse : décalage × ``ratio`` (4h → 1h : ×4), moins ``shift`` bougies déjà
    écoulées depuis la bougie du plan ; points passés retirés, et ceux au-delà de ``horizon``
    (le zoom regarde les prochaines heures, pas la Phase E du plan)."""
    out = []
    for p in points:
        k = float(p[0]) * ratio - shift
        if k > 0 and (horizon is None or k <= horizon):
            out.append([round(k, 2), p[1], *(p[2:] or [""])])
    return out


def trim_stale(points: list, price: float, tol: float) -> list:
    """Trajet hérité devenu périmé : retire les premiers points à plus de ``tol`` (ATR de structure)
    du cours actuel, jusqu'au premier qui en est proche (22/12 : le trajet B du plan de 7h30 partait
    de 46 700 alors que le cours était à 44 827). Un trajet entièrement loin du cours est vidé."""
    for k, p in enumerate(points):
        if abs(float(p[1]) - price) <= tol:
            return points[k:]
    return []


def inherit(master: dict, ratio: int, shift: int = 0, keep_levels: set[str] | None = None,
            horizon: float | None = HORIZON) -> dict:
    """Ce que le zoom reprend tel quel du plan 4h : bandes clés, cœurs (marqués « 4h »), niveaux
    majeurs (et ceux demandés), trajets des autres familles projetés en TF basse, invalidations
    (`alerts.rules`), structure (A8)."""
    lv = [dict(l) for l in master.get("levels", [])
          if l.get("rank") == "major" or (keep_levels and l["id"] in keep_levels)]
    cores = []
    for c in master.get("cores", []):
        c = copy.deepcopy(c)
        c["note"] = ("Cœur du plan 4h. " + c.get("note", "")).strip()
        cores.append(c)
    scen = []
    for sc in (master.get("forecast") or {}).get("scenarios", []):
        s = copy.deepcopy(sc)
        s["points"] = project_points(sc.get("points", []), ratio, shift, horizon)
        scen.append(s)
    al = master.get("alerts") or {}
    return dict(levels=lv, cores=cores, scenarios=scen, bands=copy.deepcopy(al.get("bands", [])),
                rules=copy.deepcopy(al.get("rules", [])), families=(master.get("forecast") or {}).get("families", {}),
                probs=master_probs(master), setups=copy.deepcopy((master.get("entries") or {}).get("setups", [])))


# --------------------------------------------------------------------------- #
# Zones du schéma Wyckoff
# --------------------------------------------------------------------------- #
@dataclass
class WyckoffZone:
    lo: float
    hi: float
    why: str
    role: str = "LPSY"


def ice_zone(lo: float, hi: float, name: str, role: str = "LPSY") -> WyckoffZone:
    """Retour par en dessous dans une borne cassée (« sous la glace ») : la bande entière. Un LPSY
    court vient y caler ; le miroir (LPS au-dessus d'une borne reprise) a la même zone."""
    return WyckoffZone(float(min(lo, hi)), float(max(lo, hi)),
                       f"{role} sous la glace : retour dans {name} cassé, par en dessous", role)


def retrace_zone(leg_start: float, leg_end: float, ratios=(0.5, 0.618), name: str = "",
                 cap: float | None = None, role: str = "LPSY") -> WyckoffZone:
    """Retracement ``ratios`` de la jambe ``leg_start`` → ``leg_end`` (baissière : rebond vers le
    haut). ``cap`` = sommet que le rebond ne doit pas dépasser (dernier sommet plus bas)."""
    a, b = (leg_end + (leg_start - leg_end) * r for r in ratios)
    lo, hi = min(a, b), max(a, b)
    if cap is not None:
        hi = min(hi, cap) if leg_start > leg_end else hi
        lo = max(lo, cap) if leg_start < leg_end else lo
    r = " – ".join(f"{x:g}".replace(".", ",") for x in ratios)
    return WyckoffZone(lo, hi, f"{role} : retracement {r} de {name}", role)


def zone_confluence(levels: list[Level], zone: WyckoffZone, atr: float,
                    min_score: int = ZONE_MIN_SCORE, side: str | None = None,
                    price: float | None = None) -> dict:
    """Confluence **dans la zone du schéma** (le schéma d'abord, Gauthier 21/12). Les niveaux qui
    ne recoupent pas la zone sont ignorés, quel que soit leur score. Avec ``side`` et ``price`` :
    seuls les cœurs que le rebond doit encore atteindre comptent (au-dessus du cours pour un short
    sur rebond, en dessous pour un long). Le cœur retenu a le plus haut score ; à égalité, le plus
    loin dans le sens du rebond (short : le plus haut, meilleur prix et retour sous la glace ;
    long : le plus bas). Renvoie {core: Zone | None, all: [Zone], inside: [Level], outside: int} ;
    sans cœur, l'entrée se place sur le schéma seul."""
    inside = [l for l in levels if l.hi >= zone.lo and l.lo <= zone.hi]
    out = len(levels) - len(inside)
    zs = conf_zones(inside, atr, zone.lo, zone.hi, min_score=min_score) if inside else []
    if side and price is not None:
        zs = [z for z in zs if (z.hi > price if side == "short" else z.lo < price)]
    sgn = 1 if side == "short" else -1 if side == "long" else 0
    mid = (zone.lo + zone.hi) / 2
    core = max(zs, key=lambda z: (z.score, sgn * z.mid if sgn else -abs(z.mid - mid))) if zs else None
    return dict(core=core, all=zs, inside=inside, outside=out)


def core_note(zone: WyckoffZone, cz: dict) -> dict | None:
    """Cœur de la zone au format des notes (`cores`), la zone Wyckoff en tête de ses items."""
    core = cz["core"]
    if core is None:
        return None
    items = [dict(family="wyckoff", label=zone.why, lo=round(zone.lo), hi=round(zone.hi), draw={"kind": "line"})]
    for l in sorted(core.levels, key=lambda l: l.mid):
        items.append(dict(family=l.family, label=l.label, lo=round(l.lo), hi=round(l.hi),
                          draw=_draw(l)))
    return dict(lo=round(core.lo), hi=round(core.hi), score=core.score + 1, items=items,
                note=f"Zone du schéma {round(zone.lo)}–{round(zone.hi)} ({zone.why}) ; "
                     f"le cœur la resserre ({core.score} famille{'s' if core.score > 1 else ''} de confluence en plus du schéma).")


def _draw(l: Level) -> dict:
    m = l.meta or {}
    sec = lambda t: int(pd.Timestamp(t).timestamp()) if t is not None else None
    if l.family in ("ob", "fvg") and m.get("t") is not None:
        d = {"kind": "box", "t": sec(m.get("t0") or m["t"]), "tf": m.get("tf", "")}
        if m.get("t1") is not None:
            d["t1"] = sec(m["t1"])
        return d
    if l.family == "fib" and m.get("leg"):
        ts, ps, te, pe = m["leg"]
        return {"kind": "fib", "leg": [sec(ts), ps, sec(te), pe], "ratio": m.get("ratio")}
    if l.family == "liq" and m.get("ts"):
        return {"kind": "liq", "ts": [sec(t) for t in m["ts"]]}
    return {"kind": "line"}


# --------------------------------------------------------------------------- #
# Signature du rebond en cours (volume → OI → deltas)
# --------------------------------------------------------------------------- #
def rebound_stats(df: pd.DataFrame, start, oi: pd.Series | None = None,
                  pdelta: pd.Series | None = None, sdelta: pd.Series | None = None,
                  leg_high: float | None = None) -> dict:
    """Mesures du mouvement depuis ``start`` (creux du rebond, UTC) à la dernière bougie de ``df``
    (avec ``add_features``) : bougies, hauteur, retracement de la jambe (si ``leg_high``), volume
    moyen et sa pente (dernière − première bougie), CLV moyenne, ΔOI coin %, deltas perp et spot
    cumulés. Ordre de lecture imposé : volume, puis OI, puis deltas."""
    w = df[df.index >= pd.Timestamp(start)]
    if w.empty:
        raise ValueError("aucune bougie après le début du rebond")
    lo, hi = float(w["low"].min()), float(w["high"].max())
    vr = w["vol_ratio"].astype(float)
    out = dict(bars=len(w), low=lo, high=hi, last=float(w["close"].iloc[-1]),
               vol_mean=float(vr.mean()), vol_slope=float(vr.iloc[-1] - vr.iloc[0]),
               clv_mean=float(w["clv"].astype(float).mean()),
               atr=float(df["atr"].iloc[-1]))
    out["retrace"] = (hi - lo) / (leg_high - lo) if leg_high and leg_high > lo else None

    def _sum(s):
        if s is None:
            return None
        s = s.reindex(w.index)
        return float(s.sum()) if s.notna().any() else None

    out["pdelta"], out["sdelta"] = _sum(pdelta), _sum(sdelta)
    if oi is not None:
        o = oi.reindex(df.index).ffill()
        before = o[o.index < w.index[0]]
        base = float(before.iloc[-1]) if len(before) else float(o.loc[w.index[0]])
        end = float(o.loc[w.index[-1]])
        out["oi_pct"] = (end / base - 1) * 100 if base else None
    else:
        out["oi_pct"] = None
    return out


def short_stock(oi: pd.Series, pdelta: pd.Series, short_liq: pd.Series | None, start, end=None) -> dict:
    """Stock de shorts d'initiative ouverts pendant la jambe baissière et pas encore liquidés
    (22/12, leçon du rejeu de 20h) : somme des hausses d'OI coin sur les bougies à delta perp
    négatif (grille delta perp × OI : − / OI↑ = shorts d'initiative), moins les shorts liquidés
    sur la même fenêtre, rapportée à l'OI d'avant la jambe. C'est le carburant d'un rebond plus haut
    (des shorts qui sortent ou sont liquidés) : un LPSY profond en a besoin, une cassure directe
    s'en passe. Approximation : une hausse d'OI à delta négatif peut aussi venir de longs passifs."""
    start = pd.Timestamp(start)
    d = oi.diff()
    w = oi.index >= start
    if end is not None:
        w &= oi.index <= pd.Timestamp(end)
    pdl = pdelta.reindex(oi.index)
    opened = float(d[w & (pdl < 0) & (d > 0)].sum())
    sl = float(short_liq.reindex(oi.index)[w].sum()) if short_liq is not None else 0.0
    before = oi[oi.index < start]
    base = float(before.iloc[-1]) if len(before) else float(oi[w].iloc[0])
    return dict(opened=opened, short_liq=sl, stock=opened - sl, pct=(opened - sl) / base * 100 if base else 0.0)


def who_acts(st: dict) -> str:
    """Grille delta perp × OI (CLAUDE.md) sur le rebond."""
    d, o = st.get("pdelta"), st.get("oi_pct")
    if d is None or o is None:
        return "indéterminé (delta perp ou OI manquant)"
    if d > 0 and o > 0:
        return "longs neufs agressifs (delta perp +, OI en hausse)"
    if d > 0 and o <= 0:
        return "des shorts sortent au marché (delta perp +, OI en baisse)"
    if d <= 0 and o > 0:
        return "shorts d'initiative (delta perp −, OI en hausse)"
    return "des longs sortent (delta perp −, OI en baisse)"


# --------------------------------------------------------------------------- #
# Arbitrage entre sous-scénarios
# --------------------------------------------------------------------------- #
@dataclass
class Check:
    name: str
    key: str          # clé de rebound_stats (« oi_pct », « vol_mean »…) ou « clock »
    op: str           # « > », « < », « between », « reached », « not_reached »
    value: object = None
    note: str = ""


@dataclass
class SubScenario:
    id: str
    parent: str                   # scénario du plan 4h qu'il décline
    label: str
    share: float                  # part du parent avant lecture (0–1)
    checks: list[Check] = field(default_factory=list)
    zone: WyckoffZone | None = None
    window: tuple[int, int] | None = None     # horloge : bougies TF basse où le rebond doit culminer
    points: list = field(default_factory=list)
    skips: str | None = None      # maillon du schéma que ce sous-scénario suppose déjà fait (ex. « LPSY »
                                  # pour une cassure directe) : interdit en tête tant qu'il n'est pas validé


# Prochain maillon du schéma (Gauthier, 22/12 : le schéma d'abord, à chaque étape). Dernier maillon acquis
# → (maillon attendu, zone classique, sens de la clôture qui le valide). Repère pour le texte et les tests.
NEXT_LINK = {
    "SC": ("AR", "rebond réflexe qui fixe la borne haute", None),
    "AR (accumulation)": ("ST", "retour vers la zone du SC, sur volume en baisse", "up"),
    "SPRING": ("TEST", "creux plus haut au-dessus du spring, volume sec", "up"),
    "SOS": ("LPS / BUEC", "retour sur le creek cassé, par au-dessus, volume sec", "up"),
    "BC": ("AR", "réaction qui fixe la borne basse", None),
    "AR (distribution)": ("ST", "retour vers la zone du BC, lower high, volume en baisse", "down"),
    "UTAD": ("SOW", "cassure large et volumique vers le bas de la plage", "down"),
    "SOW": ("LPSY", "retour sous le support cassé, par en dessous, volume sec", "down"),
}
TEST_LINKS = {"ST", "TEST", "LPS", "BUEC", "LPS / BUEC", "LPSY"}


def link_validated(bar, link: str, side: str, th=None) -> tuple[bool, str]:
    """Le maillon ``link`` est-il rempli par la bougie ``bar`` (ligne d'``add_features``) ? Critères du
    mémo théorie, lus dans `Thresholds` : un **test** (ST, test du spring, LPS / BUEC, LPSY) demande un
    volume sec (vol× ≤ ``test_vol``) et une clôture dans le sens du schéma (``side`` « down » : CLV ≤
    ``reclaim_clv`` ; « up » : CLV ≥ ``reclaim_clv``) ; un **signe** (SOS, SOW) un volume ≥ ``sos_vol``, un
    spread ≥ ``wide_spread_atr`` et la même clôture. Renvoie (validé, raison chiffrée)."""
    from .events import Thresholds
    th = th or Thresholds()
    vr, clv, sp = float(bar["vol_ratio"]), float(bar["clv"]), float(bar.get("spread_atr", 0.0))
    close_ok = clv <= th.reclaim_clv if side == "down" else clv >= th.reclaim_clv
    cl = f"CLV {clv:.2f} ({'dans le sens' if close_ok else 'à contresens'}, seuil {th.reclaim_clv:g})"
    if link.upper() in {l.upper() for l in TEST_LINKS}:
        dry = vr <= th.test_vol
        why = f"volume ×{vr:.2f} ({'sec' if dry else 'pas sec'}, seuil ×{th.test_vol:g}), {cl}"
        return dry and close_ok, why.replace(".", ",")
    strong = vr >= th.sos_vol and sp >= th.wide_spread_atr
    why = (f"volume ×{vr:.2f} (seuil ×{th.sos_vol:g}), spread {sp:.2f} ATR (seuil {th.wide_spread_atr:g}), {cl}")
    return strong and close_ok, why.replace(".", ",")


def _eval(c: Check, st: dict, zone: WyckoffZone | None, window) -> tuple[str, str]:
    """(statut « ok » / « ko » / « ? », valeur observée en texte)."""
    if c.key == "clock":
        if not window:
            return "?", "pas d'horloge"
        reached = zone is not None and st["high"] >= zone.lo
        n = st["bars"]
        if reached:
            return "ok", f"zone atteinte en {n} bougie{'s' if n > 1 else ''}"
        if n > window[1]:
            return "ko", f"{n} bougies, zone non atteinte (fenêtre {window[0]}–{window[1]})"
        return "?", f"{n} bougie{'s' if n > 1 else ''} sur {window[1]} : trop tôt"
    v = st.get(c.key)
    if v is None:
        return "?", "donnée manquante"
    txt = (f"{v:+.2f}" if c.key in ("oi_pct", "vol_slope") else f"{v:.2f}" if abs(v) < 10
           else f"{v:,.0f}".replace(",", " ")).replace(".", ",")        # décimales à la française
    if c.op == ">":
        return ("ok" if v > c.value else "ko"), txt
    if c.op == "<":
        return ("ok" if v < c.value else "ko"), txt
    if c.op == "between":
        a, b = c.value
        return ("ok" if a <= v <= b else "ko"), txt
    if c.op == "reached":              # prix atteint (sommet du rebond ≥ valeur)
        return ("ok" if st["high"] >= c.value else "?"), f"sommet {st['high']:,.0f}".replace(",", " ")
    if c.op == "not_reached":          # le rebond reste sous la valeur (une clôture au-delà invalide)
        return ("ok" if st["high"] < c.value else "ko"), f"sommet {st['high']:,.0f}".replace(",", " ")
    raise ValueError(f"opérateur inconnu : {c.op}")


def arbitrate(subs: list[SubScenario], st: dict, parent_probs: dict[str, float],
              lr: float = LR, clock_lr: float = CLOCK_LR, pending: set[str] | None = None) -> list[dict]:
    """Parts des sous-scénarios après lecture du rebond. Prior = probabilité du parent (plan 4h) ×
    part ; chaque critère rempli × ``lr``, contredit ÷ ``lr`` (horloge dépassée ÷ ``clock_lr``),
    inconnu × 1 ; puis renormalisation **dans la famille** : le total de la famille reste celui
    du plan 4h (retour vers le plan limité aux parts, Gauthier 21/12).

    **Pas d'étape sautée en tête** (Gauthier, 22/12) : ``pending`` = maillons du schéma attendus et non
    validés (`link_validated`). Un sous-scénario qui en suppose un déjà fait (``skips``) ne peut pas être le
    plus probable de sa famille : sa part est ramenée un point sous la meilleure part des autres, l'excédent
    rendu aux autres au prorata. Le reste du calcul ne change pas."""
    rows = []
    for s in subs:
        prior = parent_probs.get(s.parent, 0.0) * s.share
        mult, det = 1.0, []
        for c in s.checks:
            status, obs = _eval(c, st, s.zone, s.window)
            f = (1 / clock_lr if c.key == "clock" else 1 / lr) if status == "ko" else (lr if status == "ok" else 1.0)
            mult *= f
            det.append(dict(name=c.name, obs=obs, status=status, factor=f, note=c.note))
        rows.append(dict(id=s.id, parent=s.parent, label=s.label, prior=prior, mult=mult,
                         raw=prior * mult, checks=det,
                         skips=s.skips if (s.skips and pending and s.skips in pending) else None))
    fams: dict[str, list[dict]] = {}
    for r in rows:
        fams.setdefault(r["parent"][:1], []).append(r)
    for f, rs in fams.items():
        total_prior = sum(r["prior"] for r in rs)
        total_raw = sum(r["raw"] for r in rs)
        for r in rs:
            r["post"] = r["raw"] / total_raw * total_prior if total_raw else r["prior"]
        for r in [r for r in rs if r["skips"]]:     # pas d'étape sautée en tête
            others = [o for o in rs if not o["skips"]]
            if not others:
                continue
            top = max(others, key=lambda o: o["post"])
            if r["post"] > top["post"] - 1.0:
                # plafond c tel qu'après redistribution de l'excédent au prorata, r finisse un point sous la
                # meilleure part : c = (t + r·t/S − 1) / (1 + t/S), t = part de tête, S = somme des autres
                so = sum(o["post"] for o in others) or 1
                k = top["post"] / so
                c = max((top["post"] + r["post"] * k - 1.0) / (1 + k), 0.0)
                excess, r["post"] = r["post"] - c, c
                for o in others:
                    o["post"] += excess * o["post"] / so
                r["capped"] = True
        # arrondi au point entier qui garde le total de la famille (plus fort reste) : le tableau,
        # la légende et les fiches d'entrée lisent les mêmes nombres
        target = round(total_prior)
        fl = {id(r): math.floor(r["post"]) for r in rs}
        rest = sorted(rs, key=lambda r: -(r["post"] - math.floor(r["post"])))
        for r in rest[:max(0, target - sum(fl.values()))]:
            fl[id(r)] += 1
        for r in [r for r in rs if r.get("capped")]:     # l'arrondi ne doit pas le remettre à égalité
            top = max((o for o in rs if not o["skips"]), key=lambda o: fl[id(o)])
            while fl[id(r)] >= fl[id(top)] and fl[id(r)] > 0:
                fl[id(r)] -= 1
                fl[id(top)] += 1
        for r in rs:
            r["post_r"] = fl[id(r)]
            r["share_fam"] = r["post_r"] / target if target else 0.0
    return rows


def arbitrage_html(rows: list[dict], fam_label: str = "") -> str:
    """Tableau de l'arbitrage : par sous-scénario, chaque critère (observé, statut, facteur), puis
    la part avant / après dans la famille."""
    e = html.escape
    mark = {"ok": "rempli", "ko": "contredit", "?": "inconnu"}
    cls = {"ok": "v-ok", "ko": "v-no", "?": "v-pend"}
    o = ['<table class="suivi"><tr><th>Sous-scénario</th><th>Critère de signature</th><th>Observé</th><th>Lecture</th></tr>']
    for r in rows:
        tot_p = sum(x["prior"] for x in rows if x["parent"][:1] == r["parent"][:1]) or 1
        cap = f' ; suppose fait le {e(r["skips"])} non validé : pas en tête' if r.get("capped") else ""
        head = (f'<tr class="sfam"><td><b>{e(r["id"])}</b> · {e(r["label"])}</td><td colspan="3">'
                f'part de {e(r["parent"][:1])} : {r["prior"] / tot_p * 100:.0f} % → <b>{r["share_fam"] * 100:.0f} %</b> '
                f'(total {r["prior"]:.0f} → <b>{r["post_r"]} %</b>, facteur × {r["mult"]:.2f}{cap})</td></tr>'.replace(".", ","))
        o.append(head)
        for c in r["checks"]:
            f = c["factor"]
            ftxt = "× 1" if f == 1 else (f"× {f:.2f}" if f > 1 else f"÷ {1 / f:.2f}")
            o.append(f'<tr><td></td><td>{e(c["name"])}</td><td>{e(c["obs"])}</td>'
                     f'<td class="{cls[c["status"]]}">{mark[c["status"]]}, {ftxt.replace(".", ",")}</td></tr>')
    o.append("</table>")
    return "".join(o)


# --------------------------------------------------------------------------- #
# Entrées : deux stops, garde-fou, classement
# --------------------------------------------------------------------------- #
def _round_out(x: float, side: str, step: int = 10) -> float:
    return math.ceil(x / step) * step if side == "short" else math.floor(x / step) * step


def two_stops(side: str, invalidation: float, struct_atr: float, ltf_extreme: float,
              ltf_atr: float, margin: float = STOP_MARGIN) -> dict:
    """Stop structurel (au-delà de l'invalidation de la zone + 0,5 ATR de structure, A8) et
    variante TF basse (au-delà de l'extrême 1h du rebond + 0,5 ATR 1h), arrondis vers l'extérieur."""
    sgn = 1 if side == "short" else -1
    s4 = _round_out(invalidation + sgn * margin * struct_atr, side)
    s1 = _round_out(ltf_extreme + sgn * margin * ltf_atr, side)
    return dict(struct=s4, ltf=s1)


def guard_line(side: str, entry: float, stop: float, target: float, when, struct: StructureTF,
               invalidation: float, level_span: float, frame: str = "bear",
               attempts: int | None = 0, mirror: str | None = None, extreme_24h: float | None = None) -> dict:
    g = check_trade(side=side, entry=entry, stop=stop, target=target, when=when, struct=struct,
                    frame_bias=frame, invalidation=invalidation, level_span=level_span,
                    recent_extreme=extreme_24h, attempts_before=attempts, mirror_plan=mirror)
    bad = [p for p in g.points if p.status != "ok"]
    r = abs(target - entry) / abs(stop - entry)
    return dict(verdict=g.verdict.upper(), score=f"{sum(p.status == 'ok' for p in g.points)}/9",
                r=r, ko=[f"{p.key} ({p.detail})" for p in bad])


def rank_entries(notes: dict, prefix: str = "Z") -> dict:
    """Classe les entrées par probabilité de réussite (déclenchement × réussite, lue sur les trajets
    « auto ») et les renomme Z1, Z2… (zoom : numérotation par probabilité, Gauthier 21/12). Les
    références {ancien ID} du texte et des onglets suivent. Renvoie de nouvelles notes."""
    from .interactive import entry_stats, resolve_auto, scenario_probs
    last = float((notes.get("plan") or {}).get("price") or 0) or None
    res = resolve_auto(notes, last) if last else notes
    probs = scenario_probs(res.get("forecast"))
    setups = res["entries"]["setups"]
    scored = []
    for st in setups:
        x = entry_stats(st, probs)
        p = (x["trig"] * x["win"]) if x else 0.0
        scored.append((p, x["ev"] if x else 0.0, st))
    scored.sort(key=lambda q: (-q[0], -q[1]))
    # rattrapage (plan B) hors classement, à part et en dernier (Gauthier, 22/12) : il attend la cassure,
    # sa probabilité de réussite le mettrait en tête sans qu'il soit l'entrée de la zone
    zone = [q for q in scored if not q[2].get("rattrapage")]
    back = [q for q in scored if q[2].get("rattrapage")]
    scored = zone + back
    ren = {st["id"]: f"{prefix}{k + 1}" for k, (_, _, st) in enumerate(zone)}
    ren.update({st["id"]: f"R{k + 1}" for k, (_, _, st) in enumerate(back)})
    orig = {st["id"]: st for st in notes["entries"]["setups"]}
    new = []
    for p, ev, st in scored:
        s = copy.deepcopy(orig[st["id"]])
        s["was"] = st["id"]
        s["id"] = ren[st["id"]]
        s["p_success"] = round(p, 1)
        for k in ("body", "entry_why", "stop_why", "target_why", "cut"):
            if isinstance(s.get(k), str):
                s[k] = _rename(s[k], ren)
        new.append(s)
    out = copy.deepcopy(notes)
    out["entries"]["setups"] = new
    out["text"] = _rename(out.get("text", ""), ren)
    for z in (out.get("alerts") or {}).get("zones", []) or []:
        if z.get("id") in ren:
            z["id"] = ren[z["id"]]
    return out


def _rename(s: str, ren: dict) -> str:
    import re
    return re.sub(r"\{(#?)([A-Za-z0-9]+)\}", lambda m: "{" + m.group(1) + ren.get(m.group(2), m.group(2)) + "}", s)


# --------------------------------------------------------------------------- #
# Assemblage des notes de la page
# --------------------------------------------------------------------------- #
def local_guard(df: pd.DataFrame, side: str, oi: pd.Series | None = None, min_links: int = 3) -> dict:
    """**Balayage automatique** (relecture à rebours, règle du 19/12, lancée par le zoom depuis le 23/12) :
    `window.scan_local` sur les bougies du zoom, dans la grammaire **opposée** au sens du trade (un short
    cherche une accumulation locale, un long une distribution). Si la structure opposée est
    **confirmée** (au moins deux petites fenêtres la lisent à cette clôture et à la précédente) et
    qu'elle compte au moins ``min_links`` maillons, les entrées sont **suspendues** et une mise à niveau
    du plan 4h est proposée. ``df`` = bougies telles qu'à l'heure du zoom (avec ``add_features``).
    Leçon du rejeu du 22/12 18h : les shorts proposés auraient tous été stoppés par le SOS de 21h."""
    from .window import LOCAL_MIN_AGREE, LOCAL_SMALL, event_price, scan_local
    frame = "distribution" if side == "short" else "accumulation"
    o = oi.reindex(df.index).ffill() if oi is not None else None
    scan = scan_local(df, frame=frame, oi=o)

    def alive(w) -> bool:
        """Structure opposée encore en vie : son plancher (accumulation : le plus bas de ses événements,
        SC / spring / ST) n'a pas été enfoncé ensuite dans la fenêtre (miroir pour une distribution).
        Rejeu du 21/12 7h30 : l'accumulation lue avait son plancher percé par le creux de 5h (45 391),
        elle ne comptait plus."""
        if w.bias != scan.opposite or not w.events:
            return False
        px = [event_price(e) for e in w.events]
        tol = 5e-4 * px[0]
        return w.low >= min(px) - tol if scan.opposite == "accumulation" else w.high <= max(px) + tol

    def n_alive(rows):
        return sum(1 for lb, w in rows if lb <= LOCAL_SMALL and alive(w))

    now, before = n_alive(scan.rows), n_alive(scan.prev)
    status = ("confirmée" if before >= LOCAL_MIN_AGREE else "naissante") if now >= LOCAL_MIN_AGREE else ""
    best = max((w for lb, w in scan.rows if alive(w)), key=lambda w: len(w.events), default=None)
    links = [(e.name, e.ts, event_price(e)) for e in (best.events if best else [])]
    broken = sum(1 for lb, w in scan.rows if lb <= LOCAL_SMALL and w.bias == scan.opposite and not alive(w))
    small = sum(1 for lb, _ in scan.rows if lb <= LOCAL_SMALL)
    if status:
        summary = (f"Structure locale en {scan.opposite} {status}, plancher intact : {now} petites fenêtres sur {small} "
                   f"la lisent{' à cette clôture et à la précédente' if status == 'confirmée' else ' à cette clôture'}.")
    elif broken:
        summary = (f"Pas de structure locale opposée en vie : {broken} petite{'s' * (broken > 1)} fenêtre{'s' * (broken > 1)} "
                   f"li{'sent' if broken > 1 else 't'} une {scan.opposite} dont le plancher a été enfoncé depuis.")
    else:
        summary = scan.summary()
    suspend = status == "confirmée" and len(links) >= min_links
    return dict(frame=frame, opposite=scan.opposite, status=status, summary=summary, links=links, suspend=suspend)


def apply_local_guard(notes: dict, df: pd.DataFrame, oi: pd.Series | None = None) -> dict:
    """Applique `local_guard` aux notes du zoom : bougies coupées à l'heure du zoom (`plan`), tableau du
    balayage dans la page (`[[local]]`, ajouté en tête de la section 3 s'il manque), verdict écrit, et
    entrées marquées ``suspended`` quand la structure opposée est confirmée. Renvoie de nouvelles notes."""
    from . import clock
    from .interactive import plan_frame
    setups = (notes.get("entries") or {}).get("setups", [])
    sides = [s.get("side") for s in setups]
    side = notes.get("side") or (max(set(sides), key=sides.count) if sides else "short")
    d = plan_frame(df, notes.get("plan"))
    g = local_guard(d, side, oi)
    out = copy.deepcopy(notes)
    out["local_scan"] = {"frame": g["frame"]}
    out["local_guard"] = {k: v for k, v in g.items() if k != "links"} | {
        "links": [f"{n} {clock.fmt(t)} ({p:,.0f})".replace(",", " ") for n, t, p in g["links"]]}
    if g["suspend"]:
        msg = (f"suspendue : {g['opposite']} locale confirmée au balayage automatique "
               f"({len(g['links'])} maillons) ; mise à niveau 4h proposée")
        for st in out["entries"]["setups"]:
            st["suspended"] = True
            st["why_red"] = "; ".join(x for x in (msg, st.get("why_red", "")) if x)
    text = out.get("text", "")
    if "[[local]]" not in text:
        verdict = (f"- **Balayage automatique** : {g['summary']} "
                   + ("**Entrées suspendues, mise à niveau 4h proposée.**" if g["suspend"] else "Entrées maintenues."))
        block = f"### Relecture à rebours (balayage automatique)\n[[local]]\n{verdict}\n\n"
        i = text.find("\n### ", 1)
        out["text"] = (text[:i + 1] + block + text[i + 1:]) if i >= 0 else block + text
    return out


def build_zoom_notes(master: dict, spec: dict) -> dict:
    """Notes de la page de zoom : héritage du plan 4h (`inherit`) + contenu du zoom (`spec` :
    événements, niveaux, sous-scénarios et leurs trajets, entrées, texte, blocs HTML déjà
    calculés). Les scénarios des autres familles restent ceux du plan, projetés en TF basse."""
    ratio = TF_MIN.get(master.get("tf", "4h"), 240) // TF_MIN[spec.get("tf", "1h")]
    hz = float(spec.get("horizon", HORIZON))
    inh = inherit(master, ratio, int(spec.get("shift", 0)), set(spec.get("keep_levels", [])), hz)
    lv_ids = {l["id"] for l in inh["levels"]}
    levels = inh["levels"] + [l for l in spec.get("levels", []) if l["id"] not in lv_ids]
    subs = {s["id"]: s for s in spec.get("scenarios", [])}
    parents = {s.get("parent") for s in spec.get("scenarios", [])}
    scen = [dict(s, points=[p for p in s.get("points", []) if float(p[0]) <= hz]) for s in spec.get("scenarios", [])]
    price = (spec.get("plan") or {}).get("price")
    tol = (spec.get("entries") or {}).get("atr")
    for s in inh["scenarios"]:
        if s["id"] in parents or s["id"] in subs:
            continue
        if price is not None and tol:
            s = dict(s, points=trim_stale(s["points"], float(price), float(tol)))
        if s["points"]:
            scen.append(s)
    fams = dict(inh["families"])
    fams.update(spec.get("families", {}))
    notes = {k: v for k, v in spec.items() if k not in ("scenarios", "levels", "setups", "families",
                                                           "keep_levels", "shift", "cores", "bands_extra")}
    notes["levels"] = levels
    notes["cores"] = inh["cores"] + spec.get("cores", [])
    for k, c in enumerate(notes["cores"]):
        c["id"] = f"C{k + 1}"
    fc = dict(spec.get("forecast", {}))
    fc["scenarios"] = scen
    fc["families"] = fams
    notes["forecast"] = fc
    en = dict(spec.get("entries", {}))
    en["setups"] = spec.get("setups", [])
    notes["entries"] = en
    al = dict(spec.get("alerts", {}))
    al["bands"] = inh["bands"] + spec.get("bands_extra", [])
    al.setdefault("rules", inh["rules"])
    notes["alerts"] = al
    return rank_entries(notes) if en["setups"] else notes


def main(argv: list[str] | None = None) -> None:
    from . import data as data_mod
    from .features import add_features
    from .interactive import build_interactive_html

    p = argparse.ArgumentParser(description="Zoom d'entrée 1h / 30m sous un plan 4h")
    p.add_argument("--master", required=True, help="notes archivées du plan 4h (analyses/…/AAAA-MM-JJ_HHMM.json)")
    p.add_argument("--spec", required=True, help="contenu du zoom (JSON)")
    p.add_argument("--symbol", default="BTC/USDT")
    p.add_argument("--limit", type=int, default=300)
    p.add_argument("--ohlcv", help="bougies TF basse enregistrées (parquet)")
    p.add_argument("--out", required=True)
    p.add_argument("--notes-out", help="écrire aussi les notes assemblées (archive)")
    a = p.parse_args(argv)
    master, spec = load_master(a.master), load_master(a.spec)
    tf = spec.get("tf", "1h")
    notes = build_zoom_notes(master, spec)
    ex = data_mod.get_exchange("binance")
    raw = (pd.read_parquet(a.ohlcv) if a.ohlcv else data_mod.fetch_ohlcv(ex, a.symbol, tf, a.limit, use_cache=False))
    df = add_features(raw[["open", "high", "low", "close", "volume"]])
    oi = data_mod.fetch_open_interest_ohlc(a.symbol, tf, a.limit, start=df.index[0], end=df.index[-1])
    # balayage automatique (23/12) : structure locale opposée confirmée → entrées suspendues
    notes = apply_local_guard(notes, df, oi["close"] if oi is not None and len(oi) else None)
    g = notes["local_guard"]
    print(f"balayage : {g['opposite']} {g['status'] or 'absente'}, {len(g['links'])} maillons"
          + (" → entrées suspendues" if g["suspend"] else ""), file=sys.stderr)
    if a.notes_out:
        Path(a.notes_out).write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
    build_interactive_html(a.symbol, tf, df, a.out, struct=None, notes=notes, oi_ohlc=oi)
    print(f"→ zoom : {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
