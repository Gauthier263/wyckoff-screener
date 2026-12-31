"""
interactive.py — Graphe interactif HTML (texte de l'analyse ↔ graphe, sur une seule page).

But : supprimer l'aller-retour analyse ↔ TradingView. La page embarque :
  * un graphe **Lightweight Charts** (librairie open-source de TradingView, même rendu,
    zoom/pan à la souris) en 3 panneaux synchronisés : cours / volume (+ vol MA) / OI ;
    bougies **dans la même TF que l'analyse**, horodatage heure de Paris (CET l'hiver, CEST l'été) ;
  * un **panneau latéral** : texte de l'analyse + table des niveaux + table des événements.
    Chaque référence du texte (`{BH}`, `{SC}`, `{N1}`, `{M1}`…) devient une **référence
    cliquable** (étiquette neutre, sans pastille de couleur) : clic → le graphe se recentre et met l'élément en surbrillance ; survol →
    surbrillance seule. Inversement, survoler une bougie d'événement surligne sa ligne.

La librairie est **inlinée** (screener/vendor, Apache-2.0) : le fichier marche hors-ligne,
sans CDN, et se partage tel quel.

Deux sources de contenu, combinables :
  1. `struct` (`WindowStructure` détectée) → bornes de plage + événements auto ;
  2. `notes` (dict / JSON écrit pour une analyse discrétionnaire) :
       {
         "title": "BTC H1 — redistribution ?",
         "levels": [{"id": "N1", "price": 75736, "label": "plancher",
                     "reason": "low de l'AR, borne basse", "kind": "range"}],
         "zones":  [{"id": "M1", "from": "03/11 14:00", "to": "03/11 20:00",
                     "label": "rebond sur la borne", "kind": "range"}],
         "events": [{"id": "UT1", "name": "UT?", "time": "03/11 18:00",
                     "kind": "trap", "where": "high", "why": "…"}],
         "text":   "### Lecture\\n{BC} fixe le plafond {BH}… **{N1}** tient."
       }
     Heures des notes en **heure de Paris** (CET/CEST selon la date, heure affichée sur le graphe), formats acceptés :
     « JJ/MM HH:MM », « AAAA-MM-JJ HH:MM ». `kind` = sens/couleur (palette CLAUDE.md) :
     demand (vert) · supply (rouge) · trap (orange) · range (bleu) · pivot (violet).

CLI :
    python -m screener.interactive --symbol BTC/USDT --timeframe 1h [--notes notes.json]
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from . import clock
from .tvalerts import local_specs
from .window import LocalScan, WindowStructure, event_price, scan_local

_VENDOR = Path(__file__).with_name("vendor") / "lightweight-charts-5.0.8.js"

# Palette fixe CLAUDE.md : couleur = sens.
KIND_COLOR = {
    "demand": "#22a861",   # vert  : demande / force (SC, SOS, OI coin↑)
    "supply": "#e0473e",   # rouge : offre / résistance (BC, SOW)
    "trap": "#f08c1a",     # orange: piège / faux signal (UTAD, upthrust, faux SOS)
    "range": "#3b82f6",    # bleu  : bornes de plage / support / repli (LPS)
    "pivot": "#9b5de5",    # violet: spring / pivot / Phase C
    "neutral": "#8a8f98",
}
# Familles de confluence (cœurs, 18/12) : couleur, nom, et ce que la famille veut dire
OB_BULL_COLOR = "#26a69a"   # couleur des bougies haussières
FAMILY_STYLE = {
    "wyckoff": ("#3b82f6", "Wyckoff", "niveau de la structure Wyckoff (borne, zone cassée, test) : là où l'offre ou la demande s'est déjà montrée."),
    "ob": ("#e0473e", "Order block", "bearish order block (rouge) : dernière bougie haussière avant une baisse d'au moins 2 ATR en 3 bougies, ou d'au moins 1 ATR qui casse le dernier creux de pivot (règle ICT, 19/12) ; bullish order block (vert) : miroir, dernière bougie baissière avant une hausse qui casse le dernier sommet ; jamais clôturé au-delà depuis : ceux qui y ont ouvert défendent souvent la zone au retour."),
    "fvg": ("#f08c1a", "FVG", "trou entre la mèche de la bougie 1 et celle de la bougie 3 : le prix y est passé sans échanger ; il revient souvent le combler, et son milieu (CE) sert de repère tant qu'il n'est pas touché ; retracé en partie, seule sa partie intacte compte."),
    "fib": ("#9b5de5", "Fibonacci", "retracement d'une jambe : 0,75 et 0,786 (retracement profond) par défaut, là où un retour profond se place ; 0,5 et 0,618 (retracement faible) seulement sur l'hypothèse d'un signal fort, après un SOS ou un SOW franc."),
    "ema": ("#0ea5a4", "EMA", "EMA 50 en 4h, 1D et 1W seulement : support ou résistance dynamique suivi par beaucoup de traders."),
    "liq": ("#c8961a", "Liquidité", "sommets ou creux égaux : des stops reposent juste au-delà ; le prix va souvent les chercher avant de repartir."),
    "vp": ("#6b7280", "Volume profile", "POC = prix le plus échangé depuis le SC ; VAH et VAL = bornes de la zone de valeur (70 % du volume)."),
    "vwap": ("#22a861", "VWAP", "prix moyen pondéré par le volume depuis le SC : le coût moyen des positions prises dans la plage."),
}
EVENT_KIND = {
    "SC": "demand", "SOS": "demand", "BC": "supply", "SOW": "supply",
    "UTAD": "trap", "SPRING": "pivot", "AR": "range", "ST": "range",
    "LPS": "range", "LPSY": "supply",
}
# Extrême de la barre sur lequel poser le marqueur (cohérent avec plot._wanted_extreme).
_HIGH_EVENTS_ACC = {"AR", "SOS", "UTAD", "LPSY", "BC"}
_HIGH_EVENTS_DIS = {"BC", "ST", "SOS", "UTAD", "LPSY"}


def _fmt_price(v: float) -> str:
    a = abs(v)
    if a >= 1000:
        return f"{v:,.0f}".replace(",", " ")
    if a >= 1:
        return f"{v:.2f}"
    if a >= 0.01:
        return f"{v:.4f}"
    return f"{v:.6f}"


def _plain(s: str) -> str:
    """Texte affiché tel quel en table : retire l'emphase markdown (*x*, **x**) et les
    accolades de référence ({M2} → M2), qui ne sont cliquables que dans le texte."""
    s = re.sub(r"\*{1,2}([^*]+)\*{1,2}", r"\1", s or "")
    return re.sub(r"\{([A-Za-z][A-Za-z0-9_+\-?]*)\}", r"\1", s)


def _precision(v: float) -> int:
    a = abs(v)
    return 0 if a >= 10000 else 1 if a >= 1000 else 2 if a >= 1 else 4 if a >= 0.01 else 6


def _parse_local(s: str, year: int, tz_hours: int | None) -> pd.Timestamp:
    """Heure locale (texte) → Timestamp UTC réel. `tz_hours=None` (défaut) = heure de Paris
    (CET/CEST selon la date) ; un entier = décalage fixe (ancien comportement)."""
    if tz_hours is None:
        return clock.parse(s, year)
    s = s.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M", "%d/%m %H:%M",
                "%d/%m %Hh", "%Y-%m-%d %Hh"):
        try:
            d = datetime.strptime(s, fmt)
            if "%Y" not in fmt:
                d = d.replace(year=year)
            return pd.Timestamp(d, tz="UTC") - pd.Timedelta(hours=tz_hours)
        except ValueError:
            continue
    raise ValueError(f"heure non reconnue : {s!r} (attendu « JJ/MM HH:MM »)")


def _sec(ts: pd.Timestamp, tz_hours: int | None) -> int:
    """Secondes epoch de l'heure locale « étiquetée UTC » : Lightweight Charts affiche en
    UTC. `None` = heure de Paris (CET/CEST), sinon décalage fixe."""
    if tz_hours is None:
        return clock.wall_sec(ts)
    return int(ts.timestamp()) + tz_hours * 3600


def _fmt(ts: pd.Timestamp, tz_hours: int | None, f: str = "%d/%m %H:%M") -> str:
    if tz_hours is None:
        return clock.fmt(ts, f)
    return (ts + pd.Timedelta(hours=tz_hours)).strftime(f)


# --------------------------------------------------------------------------- #
# Texte : mini-markdown + références cliquables
# --------------------------------------------------------------------------- #
_REF = re.compile(r"\{([A-Za-z][A-Za-z0-9_+\-?]*)\}")


def render_text(text: str, refs: dict[str, dict], thumbs_on: bool = False) -> str:
    """Mini-markdown (### titres, - listes, **gras**, paragraphes) ; une ligne seule
    `[[events]]` / `[[levels]]` / `[[zones]]` place la table correspondante à cet endroit du
    texte (format canonique : tableau événement en section 2, niveaux en section 5) ; `{ID}` → référence
    cliquable si l'ID est connu (niveau, zone ou événement), sinon laissé tel quel.
    Sous le **premier** bloc (paragraphe / puce) qui cite une zone `{M…}`, insère une
    **vignette zoomée** (`<div class="thumb">`) dessinée côté page : le mouvement évoqué
    est visible juste sous la phrase, sans aller le chercher sur le graphe."""
    thumbed: set[str] = set()
    found: list[str] = []
    seen: set[str] = set()          # niveaux déjà cités dans la section (prix à la 1re mention)

    def thumbs() -> str:
        if not thumbs_on:                                  # défaut : graphe principal seul
            found.clear()
            return ""
        new = [z for z in found if z not in thumbed]
        thumbed.update(new)
        found.clear()
        return "".join(f'<div class="thumb" data-zone="{html.escape(z)}"></div>' for z in new)

    def inline(s: str) -> str:
        s = html.escape(s, quote=False)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"\*([^*\s][^*]*?)\*", r"<em>\1</em>", s)
        # ancre {#ID} : cible du défilement depuis la légende des scénarios / entrées
        s = re.sub(r"\{#([A-Za-z0-9_-]+)\}", r'<span class="anc" id="anc-\1"></span>', s)

        def chip(m):
            rid = m.group(1)
            r = refs.get(rid)
            if r is None:
                return m.group(0)
            if r["type"] == "zone":
                found.append(rid)
            if r["type"] == "scenario":
                return f'<button class="ref tx" data-scref="{html.escape(rid)}">{html.escape(rid)}</button>'
            if r["type"] == "core":                     # {C2} → passage du chapitre des cœurs
                return f'<button class="ref tx" data-coreref="{html.escape(rid)}">{html.escape(r["chip"])}</button>'
            # référence neutre et discrète (13/12) : texte souligné en pointillé, sans cadre ;
            # un niveau porte son prix à sa première mention dans la section, son nom ensuite
            label = r["chip"]
            if r["type"] == "level" and r.get("tag"):
                label = r["chip"] if rid not in seen else r["tag"]
                seen.add(rid)
            return (f'<button class="ref tx" data-ref="{html.escape(rid)}">'
                    f'{html.escape(label)}</button>')
        return _REF.sub(chip, s)

    out, para, items = [], [], []        # items : (sous-puce ?, texte)

    def flush():
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>{thumbs()}")
            para.clear()
        if items:
            # vraies sous-listes (13/12) : une puce indentée se range sous la puce qui précède
            html_, open_li, open_sub = ["<ul>"], False, False
            for sub, txt in items:
                if sub and open_li:
                    if not open_sub:
                        html_.append('<ul class="sub">')
                        open_sub = True
                    html_.append(f"<li>{inline(txt)}{thumbs()}</li>")
                    continue
                if open_sub:
                    html_.append("</ul>")
                    open_sub = False
                if open_li:
                    html_.append("</li>")
                html_.append(f"<li>{inline(txt)}{thumbs()}")
                open_li = True
            if open_sub:
                html_.append("</ul>")
            if open_li:
                html_.append("</li>")
            out.append("".join(html_) + "</ul>")
            items.clear()

    sec_open, fold_open = False, False                     # section repliée / bloc replié
    cell_open, sub_open = False, False                     # cellule de scénario / d'entrée (13/12)

    def close_cell():
        nonlocal cell_open, sub_open
        if sub_open:
            out.append("</div>")
            sub_open = False
        if cell_open:
            out.append("</div>")
            cell_open = False

    def open_cell(anchor: str, title: str, rest: str, sub: bool):
        """Cellule : en-tête = titre du scénario / de l'entrée, corps = le reste de la puce."""
        nonlocal cell_open, sub_open
        if sub and cell_open:
            if sub_open:
                out.append("</div>")
            out.append('<div class="cell sub">')
            sub_open = True
        else:
            close_cell()
            out.append('<div class="cell">')
            cell_open = True
        rest = re.sub(r"^:\s*", "", rest)               # le « : » suivait le titre devenu en-tête
        out.append(f'<div class="ch"><span class="anc" id="anc-{html.escape(anchor)}"></span>'
                   f'{inline(title)}</div>' + (f"<p>{inline(rest)}</p>" if rest else ""))

    def close_fold():
        nonlocal fold_open
        if fold_open:
            out.append("</div></details>")
            fold_open = False

    def close_sec():
        nonlocal sec_open
        close_fold()
        if sec_open:
            out.append("</div></details>")
            sec_open = False

    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            flush()
        elif re.fullmatch(r"\[\[(events|levels|zones|macro|phase|entries|forecast|alerts|suivi|cores|double|maillons|local|bands|tweets|eliz|rlinda|hyblock|unites)\]\]", line):
            flush()
            out.append(f'<div class="slot" data-slot="{line[2:-2]}"></div>')
        elif m := re.fullmatch(r"\[\[keys:\s*([A-Za-z0-9_-]+)\]\]", line):
            flush()                                        # points clés d'un scénario, dans sa cellule (26/12)
            out.append(f'<div class="slot" data-slot="keys-{m.group(1)}"></div>')
        elif line == "[[space]]":
            # espace vertical d'une ligne (autour des blocs d'entrée et des alertes : 13/12)
            flush()
            if not fold_open:
                close_cell()
            out.append('<div class="vspace"></div>')
        elif m := re.fullmatch(r"\[\[fold(\.plain|\.cell)?:\s*(.+?)\]\]", line):
            # bloc dépliable, fermé par défaut, jusqu'à [[/fold]] (ou au titre suivant) ;
            # `[[fold.plain: …]]` = même bloc sans cadre ni fond (entrées : 13/12) ; dans une
            # cellule ouverte, il en devient un onglet ; `[[fold.cell: …]]` = bloc présenté
            # comme une cellule (alertes TradingView)
            flush()
            close_fold()
            if m.group(1) == ".cell":
                close_cell()
            cls = {".plain": "fold plain", ".cell": "fold plain fcell"}.get(m.group(1), "fold")
            out.append(f'<details class="{cls}"><summary>{inline(m.group(2))}</summary>'
                       f'<div class="foldbody">')
            fold_open = True
        elif line == "[[/fold]]":
            flush()
            close_fold()
        elif line.startswith("#"):
            flush()
            close_cell()
            close_sec()
            title = line.lstrip("#")
            sub_part = len(line) - len(title) >= 4         # « ####+ » = sous-partie repliée (13/12)
            seen.clear()                                   # nouvelle section : prix rappelés
            if title.startswith("+"):                      # « ###+ Titre » = section repliée
                tag = "h4" if sub_part else "h3"
                out.append(f'<details class="fold sec{" subsec" if sub_part else ""}"><summary>'
                           f'<{tag}>{inline(title[1:].strip())}</{tag}></summary><div class="foldbody">')
                sec_open = True
            else:
                out.append(f"<h3>{inline(title.strip())}</h3>")
            found.clear()                                  # pas de vignette sous un titre
        elif line[:2] in ("- ", "* ", "• "):
            if para:
                out.append(f"<p>{inline(' '.join(para))}</p>{thumbs()}")
                para.clear()
            sub = raw[:1] in (" ", "\t")                  # puce indentée = sous-puce
            m = re.match(r"\{#([A-Za-z0-9_-]+)\}\*\*(.+?)\*\*\s*(.*)$", line[2:])
            if m and not fold_open:
                # puce de scénario / d'entrée ({#ID}**Titre** …) : une cellule, titre en en-tête
                flush()
                open_cell(m.group(1), m.group(2), m.group(3), sub)
                continue
            if cell_open and not fold_open and not sub:
                flush()
                close_cell()                               # puce ordinaire : fin de la cellule
            items.append((sub, line[2:]))
        else:
            if items:
                flush()
            if cell_open and not fold_open:
                close_cell()
            para.append(line)
    flush()
    close_cell()
    close_sec()
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Modèle : niveaux, zones, événements
# --------------------------------------------------------------------------- #
def _struct_items(struct: WindowStructure | None) -> tuple[list[dict], list[dict]]:
    """Bornes (BH/BB) + événements issus de la détection automatique."""
    if struct is None or not struct.events:
        return [], []
    acc = struct.bias == "accumulation"
    ev = {e.name: e for e in struct.events}
    levels: list[dict] = []
    if acc and "SC" in ev:
        levels.append(dict(id="BB", price=ev["SC"].bar_low, label="borne basse",
                           reason="plancher = low du SC (climax vendeur absorbé)", kind="range"))
        if "AR" in ev:
            levels.append(dict(id="BH", price=ev["AR"].bar_high, label="borne haute",
                               reason="plafond = high de l'AR (rebond réflexe post-SC)", kind="range"))
    elif not acc and "BC" in ev:
        levels.append(dict(id="BH", price=ev["BC"].bar_high, label="borne haute",
                           reason="plafond = high du BC (climax acheteur distribué)", kind="range"))
        if "AR" in ev:
            levels.append(dict(id="BB", price=ev["AR"].bar_low, label="borne basse",
                               reason="plancher = low de l'AR (repli réflexe post-BC)", kind="range"))
    highs = _HIGH_EVENTS_ACC if acc else _HIGH_EVENTS_DIS
    events, seen = [], {}
    for e in struct.events:
        n = seen.get(e.name, 0) + 1
        seen[e.name] = n
        where = "high" if e.name in highs else "low"
        events.append(dict(
            id=e.name if n == 1 else f"{e.name}{n}", name=e.name, ts=e.ts,
            kind=EVENT_KIND.get(e.name, "neutral"), where=where,
            price=e.bar_high if where == "high" else e.bar_low,
            vol_ratio=e.vol_ratio, spread_atr=e.spread_atr, clv=e.clv,
            oi_chg=None if pd.isna(e.oi_chg) else float(e.oi_chg),
            why=e.why, theory=e.theory, auto=True))
    return levels, events


def structure_view(df: pd.DataFrame, tf: str, T, step: int) -> tuple[dict, pd.DataFrame] | None:
    """Vue à l'unité de structure (Gauthier, 29/12) : les bougies de la page (4h) regroupées à ``tf``
    (12h) et **dessinées larges sur le même axe des temps**. Trajets, entrées, niveaux, bandes et
    clics restent donc exacts dans les deux vues. Renvoie (données de la page, bougies avec leurs
    mesures) ou None si ``tf`` n'est pas un multiple de l'unité de la page."""
    from .features import add_features
    from .units import resample
    try:
        n = pd.Timedelta(tf.replace("D", "d")).total_seconds() / step
    except ValueError:
        return None
    if n <= 1 or n != int(n):
        return None
    n = int(n)
    big = add_features(resample(df[["open", "high", "low", "close", "volume"]], tf))
    keys = df.index.floor(tf)
    first = pd.Series(df.index, index=keys).groupby(level=0).first()
    count = pd.Series(1, index=keys).groupby(level=0).sum()
    rows = []
    for ts, b in big.iterrows():
        rows.append(dict(time=T(first[ts]), n=int(count[ts]), open=float(b["open"]), high=float(b["high"]),
                         low=float(b["low"]), close=float(b["close"]), vol=float(b["volume"]),
                         ma=None if pd.isna(b["vol_ma"]) else float(b["vol_ma"])))
    return dict(tf=tf, n=n, bars=rows), big


def _bar_at(df: pd.DataFrame, ts: pd.Timestamp) -> int:
    """Index de la barre contenant `ts` (dernière barre ouverte ≤ ts)."""
    i = int(df.index.searchsorted(ts, side="right")) - 1
    return min(max(i, 0), len(df) - 1)


# --------------------------------------------------------------------------- #
# Suivi d'un plan figé (Gauthier, 17/12)
# --------------------------------------------------------------------------- #
def plan_frame(df: pd.DataFrame, plan: dict | None) -> pd.DataFrame:
    """Bougies telles qu'au moment du plan : coupées à la bougie `plan.at` (heure de Paris),
    clôture de cette bougie remplacée par `plan.price` (cours au moment du plan, bougie alors en
    cours). Sans plan, `df` tel quel."""
    if not plan or not plan.get("at"):
        return df
    ts = clock.parse(plan["at"], int(df.index[-1].year))
    out = df[df.index <= ts]
    if out.empty:
        return df
    if plan.get("price") is not None:
        out = out.copy()
        p = float(plan["price"])
        out.iloc[-1, out.columns.get_loc("close")] = p
        out.iloc[-1, out.columns.get_loc("high")] = max(float(out["high"].iloc[-1]), p)
        out.iloc[-1, out.columns.get_loc("low")] = min(float(out["low"].iloc[-1]), p)
    return out


def plan_notes(notes: dict) -> dict:
    """Notes avec les probabilités du plan (`plan.probs`) et, si elles sont données, les matrices
    des entrées au moment du plan (`plan.matrices` : {ID: scenarios}) : le code d'alertes reste
    celui du plan, même quand une entrée dépassée disparaît de la page."""
    probs = (notes.get("plan") or {}).get("probs")
    mats = (notes.get("plan") or {}).get("matrices")
    if mats and notes.get("entries"):
        notes = {**notes, "entries": {**notes["entries"], "setups": [
            {**st, "scenarios": mats.get(str(st.get("id")), st.get("scenarios"))}
            for st in notes["entries"].get("setups", [])]}}
    fc = notes.get("forecast")
    if not probs or not fc:
        return notes
    def fmt(v):   # probabilités du plan en nombres (« 32 ») → « 32 % », comme dans les scénarios
        return f"{v:g} %" if isinstance(v, (int, float)) else v
    scs = [{**sc, "prob": fmt(probs.get(str(sc.get("id")), sc.get("prob")))} for sc in fc.get("scenarios", [])]
    return {**notes, "forecast": {**fc, "scenarios": scs}}


def scenario_track_state(points: list, start: float, j: int, price: float, atr: float) -> tuple[str, float]:
    """État d'un trajet figé à la bougie `j` après le plan : « conforme » (écart ≤ 0,5 ATR),
    « en avance / en retard de n bougies » (le prix est à moins de 0,5 ATR du trajet quelques
    bougies plus loin / plus tôt), « dévié » (≤ 1,5 ATR) ou « hors trajet ». Renvoie (état, écart)."""
    dense = dict(_densify([(0.0, start)] + [(float(p[0]), float(p[1])) for p in points]))
    ks = sorted(dense)
    at = lambda k: dense[min(ks, key=lambda x: abs(x - k))]
    gap = price - at(j)
    if abs(gap) <= 0.5 * atr:
        return "conforme", gap
    near = [k for k in ks if abs(k - j) <= 8 and abs(price - dense[k]) <= 0.5 * atr]
    if near:
        k = min(near, key=lambda x: abs(x - j))
        n = int(round(k - j))
        if n:
            return (f"en avance de {n} bougie{'s' if n > 1 else ''}" if n > 0
                    else f"en retard de {-n} bougie{'s' if n < -1 else ''}"), gap
    return ("dévié" if abs(gap) <= 1.5 * atr else "hors trajet"), gap


def suivi_html(notes: dict, df: pd.DataFrame, df_plan: pd.DataFrame) -> str:
    """Section « Suivi du plan » (17/12) : état de chaque trajet figé à la dernière bougie et
    probabilités depuis le plan (`plan.history` + probabilités actuelles des notes)."""
    plan, fc = notes.get("plan") or {}, notes.get("forecast") or {}
    if not plan or not fc.get("scenarios"):
        return ""
    j = len(df) - len(df_plan)
    price = float(df["close"].iloc[-1])
    start = float(df_plan["close"].iloc[-1])
    atr = float((notes.get("entries") or {}).get("atr") or df.get("atr", pd.Series([1.0])).iloc[-1])
    hist = list(plan.get("history", []))
    cur = scenario_probs(fc)
    manual = plan.get("status") or {}
    fams = {f["id"]: f for f in _families(fc)}

    def seq(sid):
        vals = [h["probs"].get(sid) for h in hist if sid in h.get("probs", {})]
        vals.append(cur.get(sid))
        return " → ".join(f"{v:g}" for v in vals if v is not None)

    def fam_seq(fid):
        mem = fams[fid]["members"]
        vals = [sum(h["probs"].get(m, 0) for m in mem) for h in hist if any(m in h.get("probs", {}) for m in mem)]
        vals.append(sum(cur.get(m, 0) for m in mem))
        return " → ".join(f"{v:g}" for v in vals)

    rows, done = [], set()
    for sc in fc["scenarios"]:
        sid = str(sc.get("id", ""))
        f = next((q for q in fams.values() if sid in q["members"]), None)
        if f and f["id"] not in done:
            done.add(f["id"])
            rows.append(f'<tr class="sfam"><td><b>{html.escape(f["id"])}</b></td><td><b>{fam_seq(f["id"])} %</b></td><td></td><td></td></tr>')
        if sid in manual:
            st, why = (manual[sid] + [""])[:2] if isinstance(manual[sid], list) else (str(manual[sid]), "")
            gap_txt = html.escape(why)
        else:
            st, gap = scenario_track_state(sc.get("points", []), start, j, price, atr)
            gap_txt = (("+" if gap >= 0 else "−") + _sp(abs(gap)) + f" ({abs(gap) / atr:.1f} ATR)".replace(".", ","))
        name = f'{sid} · {html.escape(sc.get("label", ""))}'
        rows.append(f'<tr><td>{"<b>" + name + "</b>" if not f else name}</td><td>{seq(sid)} %</td>'
                    f'<td class="sst">{html.escape(st)}</td><td>{gap_txt}</td></tr>')
    made = plan.get("made") or plan.get("at")
    head = (f'<p class="tvhow">Plan figé du {html.escape(made)} (trajets et entrées inchangés). '
            f'{j} bougie{"s" if j > 1 else ""} depuis ; dernier cours {_sp(price)}. Écart = cours − trajet à la dernière bougie '
            f'(ATR de structure {_sp(atr)}).</p>')
    return (head + '<table class="suivi"><tr><th>Scénario</th><th>Probabilités</th><th>État</th><th>Écart</th></tr>'
            + "".join(rows) + "</table>")


# Hiérarchie des niveaux (Gauthier, 18/12) : « major » = trait plein épais (bornes et climax de la
# plage, niveaux de TF supérieure, niveaux des trajets) ; « minor » = pointillé fin (défaut) ;
# « hidden » = caduc ou interne, masqué (bouton « Tous les niveaux »).
LEVEL_RANKS = ("major", "minor", "hidden")


def build_model(symbol: str, timeframe: str, df: pd.DataFrame,
                struct: WindowStructure | None = None, notes: dict | None = None,
                oi_ohlc: pd.DataFrame | None = None, tz_hours: int | None = None,
                tz_label: str | None = None, min_bars: int = 80,
                ema_frames: dict[str, pd.Series] | None = None) -> dict:
    """Assemble les données sérialisées en JSON pour la page (fonction pure, hors-ligne).
    Heures en heure de Paris par défaut (CET l'hiver, CEST l'été)."""
    notes = notes or {}
    # suivi d'un plan figé (17/12) : trajets, entrées et code d'alertes restent ancrés sur la bougie
    # et le cours du plan (`plan.at`, `plan.price`) ; les bougies suivantes se dessinent par-dessus
    df_plan = plan_frame(df, notes.get("plan"))
    # matrices « auto » : issue de chaque entrée lue sur le trajet de chaque scénario (16/12)
    t_wall = _sec(df_plan.index[-1], tz_hours)
    step0 = int(pd.Series(df.index).diff().median().total_seconds()) if len(df) > 1 else 60
    _auto = lambda n: resolve_auto(n, float(df_plan["close"].iloc[-1]),
                                   lambda k: clock_fmt_wall(t_wall + int(k) * step0))
    alert_notes = None
    if (notes.get("plan") or {}).get("matrices"):        # suivi : le code d'alertes garde les entrées du plan
        alert_notes = _auto(plan_notes(notes))
        alert_notes = {**alert_notes, "entries": {**alert_notes["entries"], "setups": split_setups(alert_notes)[0]}}
    notes = _auto(notes)
    kept, removed = split_setups(notes)                 # entrées sous 5 % de déclenchement : retirées (15/12)
    if removed:
        notes = {**notes, "entries": {**notes["entries"], "setups": kept,
                                      "_removed": [st for st, _ in removed]}}
    if "vol_ma" not in df.columns:
        from .features import add_features
        df = add_features(df)
    year = int(df.index[-1].year)
    if tz_label is None:
        tz_label = clock.label(df.index[-1]) if tz_hours is None else "CEST"
    # Temps d'affichage par bougie, strictement croissant (le passage à l'heure d'hiver
    # répète une heure murale : on décale ces bougies d'un pas pour garder l'ordre).
    tmap, prev = {}, None
    step = int(pd.Series(df.index).diff().median().total_seconds()) if len(df) > 1 else 60
    for ts in df.index:
        t = _sec(ts, tz_hours)
        if prev is not None and t <= prev:
            t = prev + step
        tmap[ts] = prev = t

    def T(ts):
        return tmap.get(ts, _sec(ts, tz_hours))

    levels, events = _struct_items(struct)
    by_id = {lv["id"]: lv for lv in levels}
    for lv in notes.get("levels", []):          # les notes priment sur l'auto (même ID)
        by_id[lv["id"]] = {"kind": "range", "label": "", "reason": "", **lv}
    levels = list(by_id.values())

    ev_by_id = {e["id"]: e for e in events}
    oi_pct = None
    if oi_ohlc is not None and len(oi_ohlc):
        oi_pct = oi_ohlc["close"].pct_change() * 100           # ΔOI coin % de la barre
    bias_notes = notes.get("bias")                             # "accumulation" | "distribution"
    # (29/12) unité de structure : seconde vue du graphe, et événements mesurés sur ses bougies
    s_tf = notes.get("structure_tf")
    sview, big = (structure_view(df, s_tf, T, step) or (None, None)) if s_tf else (None, None)
    oi_big = None
    if big is not None and oi_ohlc is not None and len(oi_ohlc):
        oi_big = oi_ohlc["close"].groupby(oi_ohlc.index.floor(s_tf)).last().pct_change() * 100
    for e in notes.get("events", []):
        ts = _parse_local(e["time"], year, tz_hours)
        i = _bar_at(df, ts)
        bar = df.iloc[i]
        where = e.get("where", "high")
        big_ev = big is not None and e.get("tf") == s_tf       # événement lu sur la bougie de structure
        oi_src, oi_ts = oi_pct, df.index[i]
        if big_ev:
            t0b = df.index[i].floor(s_tf)
            bar, seg = big.loc[t0b], df[df.index.floor(s_tf) == t0b]
            i = df.index.get_loc(seg["high"].idxmax() if where == "high" else seg["low"].idxmin())
            oi_src, oi_ts = oi_big, t0b
        ev_by_id[e["id"]] = dict(
            tf=s_tf if big_ev else "", t_big=T(seg.index[0]) if big_ev else None,
            id=e["id"], name=e.get("name", e["id"]), ts=df.index[i],
            kind=e.get("kind", EVENT_KIND.get(e.get("name", ""), "neutral")), where=where,
            price=float(bar["high"] if where == "high" else bar["low"]),
            vol_ratio=float(bar.get("vol_ratio", np.nan)),
            spread_atr=float(bar.get("spread_atr", np.nan)), clv=float(bar.get("clv", np.nan)),
            oi_chg=_note_oi(e, oi_src, oi_ts), why=e.get("why", ""),
            theory=e.get("theory") or _note_theory(e, bias_notes),
            verdict=e.get("verdict", ""), sense=e.get("sense", ""), full=e.get("full", ""),
            naming=e.get("naming", ""), auto=False, alt=e.get("alt") or {}, alt_why=e.get("alt_why", ""),
            alt_verdict=e.get("alt_verdict") or {}, alt_theory=e.get("alt_theory") or {})
    events = sorted(ev_by_id.values(), key=lambda e: e["ts"])

    zones = []
    for z in notes.get("zones", []):
        t0 = _parse_local(z["from"], year, tz_hours)
        t1 = _parse_local(z["to"], year, tz_hours)
        i0, i1 = sorted((_bar_at(df, t0), _bar_at(df, t1)))
        seg = df.iloc[i0:i1 + 1]
        zones.append(dict(
            id=z["id"], label=z.get("label", ""), reason=z.get("reason", ""),
            kind=z.get("kind", "range"), i0=i0, i1=i1,
            t0=T(df.index[i0]), t1=T(df.index[i1]),
            lo=float(z.get("low", seg["low"].min())), hi=float(z.get("high", seg["high"].max()))))

    # Fenêtre initiale : ≥ min_bars, couvrant les événements/zones + la dernière barre.
    anchors = [_bar_at(df, e["ts"]) for e in events] + [z["i0"] for z in zones]
    first = min(anchors) - 12 if anchors else len(df) - min_bars
    first = max(0, min(first, len(df) - min_bars))
    last_i = len(df) - 1
    view = notes.get("view") or {}
    if view.get("to"):
        last_i = _bar_at(df, _parse_local(view["to"], year, tz_hours))
    if view.get("from"):
        first = _bar_at(df, _parse_local(view["from"], year, tz_hours))
    # Page de suivi : vue resserrée sur la position (`view.min_bars`, ex. 30).
    first = max(0, min(first, last_i - int(view.get("min_bars", min_bars)) + 1))

    pr = _precision(float(df["close"].iloc[-1]))
    candles, volume, vol_ma = [], [], []
    ev_bars = {_bar_at(df, e["ts"]): e for e in events}
    for i, (ts, r) in enumerate(df.iterrows()):
        t = T(ts)
        candles.append(dict(time=t, open=round(float(r["open"]), pr + 1),
                            high=round(float(r["high"]), pr + 1),
                            low=round(float(r["low"]), pr + 1),
                            close=round(float(r["close"]), pr + 1)))
        e = ev_bars.get(i)
        volume.append(dict(time=t, value=float(r["volume"]),
                           up=bool(r["close"] >= r["open"]),
                           ev=(KIND_COLOR[e["kind"]] if e else None)))
        if not math.isnan(float(r["vol_ma"])):
            vol_ma.append(dict(time=t, value=float(r["vol_ma"])))

    oi, oi_unit = [], ""
    if oi_ohlc is not None and len(oi_ohlc):
        med = float(oi_ohlc["close"].median())
        scale, oi_unit = (1e9, "Md$") if med > 1e6 else (1e3, "k coin")
        lo_ts, hi_ts = df.index[0], df.index[-1]
        for ts, r in oi_ohlc.loc[lo_ts:hi_ts].iterrows():
            oi.append(dict(time=T(ts),
                           **{k: float(r[k]) / scale for k in ("open", "high", "low", "close")}))

    def ev_out(e):
        return dict(id=e["id"], name=e["name"], time=T(e["ts"]), tf=e.get("tf", ""), t_big=e.get("t_big"),
                    label=_fmt(e["ts"], tz_hours),
                    kind=e["kind"], color=KIND_COLOR.get(e["kind"], KIND_COLOR["neutral"]),
                    where=e["where"], price=e["price"], price_txt=_fmt_price(e["price"]),
                    vol_ratio=None if pd.isna(e["vol_ratio"]) else round(float(e["vol_ratio"]), 2),
                    spread_atr=None if pd.isna(e["spread_atr"]) else round(float(e["spread_atr"]), 2),
                    clv=None if pd.isna(e.get("clv", np.nan)) else round(float(e["clv"]), 2),
                    oi_chg=None if e["oi_chg"] is None else round(e["oi_chg"], 2),
                    why=_plain(e["why"]), theory=_plain(e["theory"]),
                    verdict=e.get("verdict", ""), sense=_plain(e.get("sense", "")),
                    full=e.get("full", ""), naming=_plain(e.get("naming", "")), auto=e["auto"],
                    alt=e.get("alt") or {}, alt_why=_plain(e.get("alt_why", "")),
                    alt_verdict=e.get("alt_verdict") or {},
                    alt_theory={k: _plain(v) for k, v in (e.get("alt_theory") or {}).items()})

    def lv_anchor(lv):
        """Bougie d'origine du niveau : `from` des notes (CEST), sinon la bougie dont le
        high ou le low vaut le prix (± 0.02 %). None → ligne sur toute la largeur."""
        if lv.get("from"):
            return T(df.index[_bar_at(df, _parse_local(lv["from"], year, tz_hours))])
        p = float(lv["price"])
        d = np.minimum((df["high"] - p).abs(), (df["low"] - p).abs())
        if len(d) and float(d.min()) <= p * 2e-4:
            return T(d.idxmin())
        return None

    lv_out = [dict(id=lv["id"], tag=lv.get("tag") or lv["id"], price=float(lv["price"]),
                   price_txt=_fmt_price(float(lv["price"])),
                   t0=lv_anchor(lv),
                   label=lv.get("label", ""), reason=lv.get("reason", ""), kind=lv["kind"],
                   rank=lv.get("rank") if lv.get("rank") in LEVEL_RANKS else "minor",
                   color=KIND_COLOR.get(lv["kind"], KIND_COLOR["neutral"]))
              for lv in sorted(levels, key=lambda x: -float(x["price"]))]
    zn_out = [dict(z, color=KIND_COLOR.get(z["kind"], KIND_COLOR["neutral"]),
                   span=f"{_fmt(df.index[z['i0']], tz_hours)} → {_fmt(df.index[z['i1']], tz_hours)}")
              for z in zones]
    ev_list = [ev_out(e) for e in events]

    refs = {lv["id"]: dict(type="level", color=lv["color"],
                           chip=f'{lv["tag"]} {lv["price_txt"]}', tag=lv["tag"]) for lv in lv_out}
    refs.update({z["id"]: dict(type="zone", color=z["color"],
                               chip=f'{z["id"]} {z["label"]}'.strip()) for z in zn_out})
    refs.update({e["id"]: dict(type="event", color=e["color"], chip=_ev_btn(e)) for e in ev_list})
    cores = cores_model(notes, T)
    for c in cores:                       # fenêtre de temps de la zone du schéma (21/12), heure d'affichage
        z = c.get("zone") or {}
        if z.get("t0") is not None and z.get("t1") is not None:
            c["_t0"] = int(T(df_plan.index[-1]) + int(z["t0"]) * step)
            c["_t1"] = int(T(df_plan.index[-1]) + int(z["t1"]) * step)
    refs.update({c["id"]: dict(type="core", color="", chip=c["title"]) for c in cores})
    # scénarios de la prospective : {D3} → bouton qui affiche ce trajet seul sur le graphe (15/12)
    for sc in ((notes or {}).get("forecast") or {}).get("scenarios", []):
        sid = str(sc.get("id", ""))
        if sid and sid not in refs:
            refs[sid] = dict(type="scenario", color="", chip=sid)

    bias = struct.bias if struct is not None and struct.events else "—"
    seq = " → ".join(e["name"] for e in ev_list) or "—"
    text = notes.get("text") or _auto_text(bias, lv_out, ev_list)
    last = float(df["close"].iloc[-1])
    hb = hyblock_model(notes, df)
    # contexte du code d'alertes ; `alerts.from` (heure de Paris) = heure du plan : le contact d'une zone
    # avant elle ne compte pas (26/12)
    t_from = ((alert_notes or notes).get("alerts") or {}).get("from")
    yr = int(df_plan.index[-1].year)
    t_loc = {lc["id"]: int(clock.parse(lc["from"], yr).timestamp())                      # plage locale déjà née (27/12)
             for lc in local_specs(alert_notes or notes) if lc.get("from")}
    tv_ctx = dict(t_last=int(df_plan.index[-1].timestamp()), step=step, last=float(df_plan["close"].iloc[-1]),
                  **({"t_plan": int(clock.parse(t_from, int(df_plan.index[-1].year)).timestamp())} if t_from else {}),
                  t_local=t_loc)
    model = dict(
        symbol=symbol, timeframe=timeframe, tz=tz_label, bias=bias, seq=seq,
        title=notes.get("title") or f"{symbol} {timeframe} — {bias}",
        last=last, last_txt=_fmt_price(last),
        last_time=_fmt(df.index[-1], tz_hours),
        precision=pr, candles=candles, volume=volume, vol_ma=vol_ma, oi=oi, oi_unit=oi_unit,
        levels=lv_out, zones=zn_out, events=ev_list, first=first, last_i=last_i,
        label_family=notes.get("label_family"), cores=cores,
        # bandes clés de structure haute (20/12) : les mêmes que le code d'alertes (`alerts.bands`)
        # id K1… (21/12) : un clic sur le nom d'une bande amène le texte à son passage du chapitre « Bandes »
        key_bands=[dict(text=b.get("text", ""), lo=float(b["lo"]), hi=float(b["hi"]), id=b.get("id") or f"K{k + 1}",
                        minor=b.get("rank") == "minor")
                   for k, b in enumerate(_key_bands(notes))],
        subtitle=notes.get("subtitle", ""), footer=notes.get("footer", ""),
        page_title=notes.get("page_title", ""),
        hyblock=hb,                            # amas de liquidations et murs d'OI (22/12)
        # derniers tracés de CrypNuevo, d'Eliz et de RLinda (23/12)
        ext_paths=[p for p in (ext_path_model(notes, df.index, k[0], df["close"]) for k in EXT_PATHS) if p],
        emas=ema_curves(df, ema_frames, T),    # bouton « EMA 50 » : 4h et 1D (23/12)
        alerts=_alerts_model(alert_notes or plan_notes(notes), {lv["id"]: lv for lv in lv_out}, timeframe,
                             tv_ctx),
        proj=_projections(notes, df_plan, T(df_plan.index[-1]), step, {lv["id"]: lv for lv in lv_out}),
        sview=sview,                           # bougies de l'unité de structure (bouton 12h / 4h, 29/12)
        show_oi=bool(notes.get("oi_pane", False)),          # panneau OI retiré par défaut (12/12)
        text_html=render_text(text, refs, thumbs_on=bool(notes.get("thumbs", False))).replace(
            '<div class="slot" data-slot="macro"></div>', macro_svg(notes.get("macro"))).replace(
            '<div class="slot" data-slot="phase"></div>', phase_svg(notes.get("phase"))).replace(
            '<div class="slot" data-slot="entries"></div>',
            entries_slot(notes.get("entries"), df_plan, {lv["id"]: lv for lv in lv_out}, notes, refs)).replace(
            '<div class="slot" data-slot="forecast"></div>',
            forecast_svg(notes.get("forecast"), df_plan, {lv["id"]: lv for lv in lv_out})).replace(
            '<div class="slot" data-slot="suivi"></div>', suivi_html(notes, df, df_plan)).replace(
            '<div class="slot" data-slot="double"></div>', double_html(ev_list, notes)).replace(
            '<div class="slot" data-slot="maillons"></div>', chains_html(ev_list, notes)).replace(
            '<div class="slot" data-slot="local"></div>', local_html(_local_scan(df_plan, notes, oi_ohlc),
                                                                     tz_hours)).replace(
            '<div class="slot" data-slot="unites"></div>', units_html(notes)).replace(
            '<div class="slot" data-slot="cores"></div>', cores_html(cores)).replace(
            '<div class="slot" data-slot="bands"></div>', bands_html(_key_bands(notes))).replace(
            '<div class="slot" data-slot="tweets"></div>', tweets_html(notes.get("tweets"), "CN", df.index[-1])).replace(
            '<div class="slot" data-slot="eliz"></div>', tweets_html(notes.get("eliz"), "EL", df.index[-1])).replace(
            '<div class="slot" data-slot="rlinda"></div>', tweets_html(notes.get("rlinda"), "RL", df.index[-1])).replace(
            '<div class="slot" data-slot="hyblock"></div>', hyblock_html(notes)).replace(
            '<div class="slot" data-slot="alerts"></div>',
            # code d'alertes du plan : mêmes fenêtres, mêmes probabilités → rien à recoller en suivi
            alerts_html(alert_notes or plan_notes(notes), {lv["id"]: lv for lv in lv_out}, timeframe,
                        tv_ctx)),
    )
    for sc in (notes.get("forecast") or {}).get("scenarios", []):      # points clés par scénario (26/12)
        model["text_html"] = model["text_html"].replace(
            f'<div class="slot" data-slot="keys-{sc.get("id", "")}"></div>',
            keys_html(sc, df_plan, float(df_plan["close"].iloc[-1])))
    return model


def _note_oi(e: dict, oi_pct: "pd.Series | None", ts: pd.Timestamp) -> "float | None":
    """ΔOI coin % de la barre de l'événement : valeur des notes si fournie, sinon calculée."""
    if e.get("oi_chg") is not None:
        return float(e["oi_chg"])
    if oi_pct is None or ts not in oi_pct.index or pd.isna(oi_pct.loc[ts]):
        return None
    return float(oi_pct.loc[ts])


_THEORY_ALIASES = {"SPRING?": "SPRING", "SOS?": "SOS", "UTAD?": "UTAD", "UT": "UTAD",
                   "UPTHRUST": "UTAD", "LPS?": "LPS", "LPSY?": "LPSY", "BC?": "BC", "SC?": "SC"}


def _note_theory(e: dict, bias: "str | None") -> str:
    """Mémo théorie (rôle + seuils vol×/ATR/clôture) d'un événement des notes, via
    `window._theory` et les `Thresholds` courants. Clé = `theory_of` (ex. « SOW ») ou le
    nom de l'événement ; cadre = `bias` de l'événement sinon celui des notes. Vide si inconnu."""
    from .events import Thresholds
    from .window import _THEORY_DESC, _theory
    key = (e.get("theory_of") or e.get("name") or "").upper().strip()
    key = _THEORY_ALIASES.get(key, key.rstrip(" ?"))
    b = e.get("bias") or bias
    if not b or (b, key) not in _THEORY_DESC:
        return ""
    return _theory(b, key, Thresholds())


def _vcls(v: str) -> str:
    """Classe de couleur d'un verdict (même règle que `vcls` côté page)."""
    v = str(v or "").lower()
    if v.startswith("non valid") or v.startswith("manquant"):
        return "v-no"
    if v.startswith("valid"):
        return "v-ok"
    if v.startswith("ambigu"):
        return "v-amb"
    return "v-pend"


def _verdict_in(e: dict, fam: str) -> str:
    """Verdict d'un événement dans la lecture ``fam`` : `alt_verdict` des notes, sinon le verdict
    général."""
    return (e.get("alt_verdict") or {}).get(fam) or e.get("verdict", "")


def _ev_btn(e: dict) -> str:
    """Nom d'un événement dans les tableaux de la Synthèse : l'ID, ou « ST 12h » à l'unité de structure."""
    return f'{e["name"]} {e["tf"]}' if e.get("tf") else e["id"]


def double_html(events: list[dict], notes: dict) -> str:
    """Tableau de double lecture (`[[double]]`, 19/12) : chaque événement qui change de nom selon le
    cadre, avec son étiquette dans chaque famille de scénarios (`alt` : {"D": "SOW", "A": "SC"}), son
    verdict dans chaque lecture (`alt_verdict` : {"D": "ambigu", "A": "validé"}) et la raison du nom
    alternatif (`alt_why`). Règle « Relecture à rebours » de CLAUDE.md."""
    rows = [e for e in events if e.get("alt")]
    if not rows:
        return ""
    fams = [f for f in ("D", "A", "B") if any(f in e["alt"] for e in rows)]
    names = (notes.get("forecast") or {}).get("families", {})
    head = "".join(f"<th>{html.escape(names.get(f, f))}</th>" for f in fams)

    def cell(e, f):
        v = _verdict_in(e, f) if (e.get("alt_verdict") or {}) else ""
        vd = f'<div class="{_vcls(v)}">{html.escape(v)}</div>' if v else ""
        return f'<td><b>{html.escape(e["alt"].get(f, e["name"]))}</b>{vd}</td>'

    line = lambda e: (
        f'<tr><td><button class="ref dot" data-ref="{html.escape(e["id"])}">{html.escape(_ev_btn(e))}</button>'
        f'<div class="why">{html.escape(e["label"])}</div></td>'
        + "".join(cell(e, f) for f in fams)
        + f'<td class="why">{html.escape(e.get("alt_why", ""))}</td></tr>')
    table = lambda rs: (f'<table class="suivi double"><tr><th>Événement</th>{head}<th>Pourquoi l\'autre nom</th></tr>'
                        + "".join(map(line, rs)) + "</table>")
    big, loc = [e for e in rows if e.get("tf")], [e for e in rows if not e.get("tf")]
    if not big:
        return table(rows)
    return table(big) + (f'<details class="fold plain"><summary>Double lecture des événements locaux ({len(loc)})</summary>'
                         f'{table(loc)}</details>' if loc else "")


def chains_html(events: list[dict], notes: dict) -> str:
    """Bilan des maillons par scénario (`[[maillons]]`, Gauthier 19/12) : pour chaque famille de
    `notes["chains"]`, les maillons attendus du schéma (climax, AR, ST, spring, test, SOS, LPS…),
    l'événement qui les remplit (`ref`) et son verdict **dans cette lecture** (`alt_verdict`, à
    défaut `verdict` du maillon) ; un maillon sans événement est « manquant » ou « à venir ». En tête
    de chaque famille, le compte validés / ambigus / manquants, cité pour justifier les probabilités."""
    chains = notes.get("chains") or {}
    if not chains:
        return ""
    by_id = {e["id"]: e for e in events}
    names = (notes.get("forecast") or {}).get("families", {})
    out = []
    for fam, steps in chains.items():
        rows, n = [], {"v-ok": 0, "v-amb": 0, "v-no": 0, "v-pend": 0}
        for st in steps:
            e = by_id.get(st.get("ref", ""))
            v = st.get("verdict") or (_verdict_in(e, fam) if e else "à venir")
            n[_vcls(v)] += 1
            ev = (f'<button class="ref dot" data-ref="{html.escape(e["id"])}">{html.escape(_ev_btn(e))}</button>'
                  f'<div class="why">{html.escape(e["label"])}</div>') if e else "—"
            rows.append(f'<tr><td>{html.escape(st["step"])}</td><td>{ev}</td>'
                        f'<td class="{_vcls(v)}">{html.escape(v)}</td>'
                        f'<td class="why">{html.escape(st.get("note", ""))}</td></tr>')
        tally = ", ".join(t for t in (
            f'{n["v-ok"]} validé{"s" * (n["v-ok"] > 1)}' if n["v-ok"] else "",
            f'{n["v-amb"]} ambigu{"s" * (n["v-amb"] > 1)}' if n["v-amb"] else "",
            f'{n["v-no"]} manquant{"s" * (n["v-no"] > 1)} ou non validé{"s" * (n["v-no"] > 1)}' if n["v-no"] else "",
            f'{n["v-pend"]} en attente' if n["v-pend"] else "") if t)
        out.append(f'<tr class="sfam"><td colspan="4"><b>{html.escape(names.get(fam, fam))}</b> : '
                   f'{tally}</td></tr>' + "".join(rows))
    return ('<table class="suivi chains"><tr><th>Maillon</th><th>Événement</th><th>Verdict</th>'
            f'<th>Pourquoi</th></tr>{"".join(out)}</table>')


def _local_scan(df: pd.DataFrame, notes: dict, oi_ohlc: "pd.DataFrame | None") -> "LocalScan | None":
    """Balayage des structures locales (`[[local]]`, 19/12) sur les bougies du plan : cadre =
    ``notes["local_scan"]["frame"]``, à défaut le cadre des notes (`bias`), à défaut distribution."""
    if "[[local]]" not in (notes.get("text") or ""):
        return None
    cfg = notes.get("local_scan") or {}
    frame = cfg.get("frame") or ("accumulation" if notes.get("bias") == "accumulation" else "distribution")
    oi = None if oi_ohlc is None or not len(oi_ohlc) else oi_ohlc["close"].loc[:df.index[-1]]
    kw = {"lookbacks": tuple(cfg["lookbacks"])} if cfg.get("lookbacks") else {}
    return scan_local(df, frame, oi=oi, **kw)


def local_html(scan: "LocalScan | None", tz_hours: int | None = None) -> str:
    """Tableau du balayage : une ligne par fenêtre (lecture du détecteur, événements datés en heure
    de Paris avec leur prix), puis le statut (structure locale opposée au cadre naissante /
    confirmée). Le détecteur ne remplace pas la lecture : il dit où regarder."""
    if scan is None:
        return ""
    fr = lambda v: f"{v:,.0f}".replace(",", " ")
    rows = []
    for lb, w in scan.rows:
        opp = w.bias == scan.opposite
        evs = " → ".join(f"{e.name} {_fmt(e.ts, tz_hours, '%d/%m %Hh')} ({fr(event_price(e))})"
                         for e in w.events) or "—"
        lec = {"accumulation": "accumulation", "distribution": "distribution"}.get(w.bias, "rien")
        rows.append(f'<tr><td>{lb} bougies</td><td class="{"v-amb" if opp else ""}">{lec}</td>'
                    f'<td class="why">{html.escape(evs)}</td></tr>')
    return ('<table class="suivi local"><tr><th>Fenêtre</th><th>Lecture</th><th>Événements du détecteur</th></tr>'
            + "".join(rows) + f'</table><p class="why">{html.escape(scan.summary())}</p>')


def units_html(notes: dict) -> str:
    """Contrôle des unités de temps (`[[unites]]`, 29/12) : mesures et lecture du détecteur par
    unité (``notes["units"]``, écrit par `units.check_units`). Une lecture opposée au cadre est
    en ambre : c'est un désaccord à expliquer dans la Synthèse."""
    rows = notes.get("units") or []
    if not rows:
        return ""
    opp = "distribution" if notes.get("bias") == "accumulation" else "accumulation"
    out = []
    for r in rows:
        main = r.get("role") == "structure"
        sc = r.get("scan") or {}
        lec = " ; ".join(f'<span class="{"v-amb" if b == opp else ""}">{b} ({", ".join(map(str, w))})</span>'
                         for b, w in sc.items()) or "rien"
        b0, b1 = ("<b>", "</b>") if main else ("", "")
        out.append(f'<tr><td>{b0}{html.escape(r["tf"])}{b1}</td><td>{r["bars"]}</td>'
                   f'<td>{str(r["height_atr"]).replace(".", ",")}</td><td>{b0}{html.escape(r["role"])}{b1}</td>'
                   f'<td class="why">{lec}</td></tr>')
    return ('<table class="suivi unites"><tr><th>Unité</th><th>Bougies</th><th>Hauteur (ATR)</th><th>Rôle</th>'
            '<th>Détecteur (fenêtres)</th></tr>' + "".join(out) + "</table>")


def core_title(lo: float, hi: float, score: int) -> str:
    """« Cœur 46,5k, score 4 » (Gauthier, 18/12)."""
    return f"Cœur {(lo + hi) / 2000:.1f}k, score {score}".replace(".", ",")


def cores_model(notes: dict | None, T=None) -> list[dict]:
    """Cœurs de confluence des notes (`cores`, calculés avec `screener.confluence`) → modèle de la
    page : titre, confluences avec leur famille, couleur et tracé (`draw`, horodatages UTC en
    secondes convertis en heure d'affichage par ``T``)."""
    conv = (lambda u: T(pd.Timestamp(int(u), unit="s", tz="UTC"))) if T else (lambda u: int(u))
    out = []
    for c in (notes or {}).get("cores", []) or []:
        items = []
        for it in c.get("items", []):
            col, name, _ = FAMILY_STYLE.get(it["family"], ("#8a8f98", it["family"], ""))
            if it["family"] == "ob" and "bullish" in it.get("label", ""):
                col = OB_BULL_COLOR                    # bullish order block en vert (19/12)
            dr = dict(it.get("draw") or {"kind": "line"})
            for k in ("t", "t1", "t_cut"):
                if dr.get(k) is not None:
                    dr[k] = conv(dr[k])
            if dr.get("leg"):
                ts_, ps, te, pe = dr["leg"]
                dr["leg"] = [conv(ts_) if ts_ else None, ps, conv(te) if te else None, pe]
            if dr.get("ts"):
                dr["ts"] = [conv(u) for u in dr["ts"]]
            if dr.get("pts"):
                dr["pts"] = [[conv(u), v] for u, v in dr["pts"]]
            lab = it["label"]
            items.append(dict(family=it["family"], fam_name=name, color=col, label=lab,
                              lo=float(it["lo"]), hi=float(it["hi"]), draw=dr))
        lo, hi = float(c["lo"]), float(c["hi"])
        score = int(c.get("score") or len({i["family"] for i in items}))
        out.append(dict(id=c["id"], lo=lo, hi=hi, score=score, items=items,
                        title=core_title(lo, hi, score), note=c.get("note", ""),
                        # cœurs par scénario (21/12) : zone du schéma, ordre, confluences ignorées
                        scenario=c.get("scenario", ""), zone=c.get("zone"), order=c.get("order"),
                        ignored=list(c.get("ignored") or [])))
    return out


def _key_bands(notes: dict) -> list[dict]:
    """Bandes clés de structure haute (20/12) : celles du code d'alertes (`alerts.bands`)."""
    return list((notes.get("alerts") or {}).get("bands") or notes.get("key_bands") or [])


def bands_html(bands: list[dict]) -> str:
    """Chapitre « Bandes » (`[[bands]]`, Gauthier 21/12) : par bande, sa plage, son échelle, ses
    composants (les niveaux qui la bornent ou qu'elle entoure, avec leur raison) et son rôle dans les
    scénarios. Ancre `anc-K1…` : un clic sur le nom de la bande, sur le graphe, amène le texte ici."""
    if not bands:
        return ""
    o = []
    for k, b in enumerate(bands):
        bid = b.get("id") or f"K{k + 1}"
        parts = "".join(f"<li>{html.escape(p)}</li>" for p in (b.get("parts") or []))
        scale = (f'<p><b>Échelle</b> : {html.escape(b["scale"])}'
                 + (" ; bande secondaire, tracée plus pâle" if b.get("rank") == "minor" else "") + "</p>") if b.get("scale") else ""
        why = f'<p><b>Rôle</b> : {html.escape(b["why"])}</p>' if b.get("why") else ""
        comp = f'<p><b>Composants</b> :</p><ul>{parts}</ul>' if parts else ""
        o.append(f'<div class="cell band-k"><div class="ch"><span class="anc" id="anc-{html.escape(bid)}"></span>'
                 f'{html.escape(b.get("text", ""))} · {_sp(b["lo"])}–{_sp(b["hi"])}</div>{scale}{comp}{why}</div>')
    return '<div class="bands-k">' + "".join(o) + "</div>"


LIQ_TOL = 0.05       # reste d'un amas sous 5 % de sa hauteur (lecture au pixel) = consommé


def liq_pieces(lo: float, hi: float, bars, tol: float = LIQ_TOL) -> list[tuple]:
    """Découpe un amas de liquidations par le passage du cours (23/12) — pur. `bars` = (i, haut, bas)
    après la date de la carte. Renvoie [(bas, haut, i du passage | None si jamais touché)…]. Même
    règle que le script Pine."""
    live, dead, t = [(lo, hi)], [], tol * (hi - lo)
    for i, h, l in bars:
        nxt = []
        for a, b in live:
            if h < a or l > b:
                nxt.append((a, b))
                continue
            c0, c1 = max(a, l), min(b, h)
            if c0 - a > t:
                nxt.append((a, c0))
            else:
                c0 = a
            if b - c1 > t:
                nxt.append((c1, b))
            else:
                c1 = b
            dead.append((c0, c1, i))
        live = nxt
    return sorted(dead + [(a, b, None) for a, b in live])


def hyblock_model(notes: dict, df: "pd.DataFrame | None" = None) -> dict:
    """Carte Hyblock relevée sur les images de CrypNuevo (`hyblock` des notes, 22/12) : `liq` = amas
    de liquidations (`lo`, `hi`, `rows` = [[bas, haut, intensité]…] pour garder l'aspect heatmap),
    `oi` = positions ouvertes par prix (`price`, `usd` en M$ ; `text` = mur nommé, sinon barre seule).
    Avec `at` (heure de Paris de la carte) et `df` (23/12) : chaque amas part du dernier passage du
    cours avant la carte (`i0`) et s'arrête là où le cours est passé depuis (4e valeur des rangées :
    indice de la bougie ; None = jamais touché, la bande va au bout)."""
    hb = notes.get("hyblock") or {}
    liq = []
    im = None
    if hb.get("at") and df is not None and len(df):
        last = df.index[-1] if df.index.tz is not None else df.index[-1].tz_localize("UTC")
        at = clock.parse(hb["at"], last.year)
        idx = df.index if df.index.tz is not None else df.index.tz_localize("UTC")
        im = max(int(idx.searchsorted(at, side="right")) - 1, 0)      # bougie qui contient la carte
        H, L = df["high"].to_numpy(float), df["low"].to_numpy(float)
    for k, a in enumerate(hb.get("liq") or []):
        lo, hi = sorted((float(a["lo"]), float(a["hi"])))
        rows = [[float(x), float(y), float(v)] for x, y, v in (a.get("rows") or [[lo, hi, 1.0]])]
        out = dict(id=a.get("id") or f"H{k + 1}", text=a.get("text", ""), lo=lo, hi=hi, rows=rows)
        if im is not None:
            before = [i for i in range(im) if H[i] >= lo and L[i] <= hi]
            pcs = liq_pieces(lo, hi, [(i, H[i], L[i]) for i in range(im, len(df))])
            out.update(i0=before[-1] if before else None, rows=[
                [max(x, p), min(y, q), v, i] for x, y, v in rows for p, q, i in pcs if min(y, q) > max(x, p)])
        liq.append(out)
    vmax = max((r[2] for a in liq for r in a["rows"]), default=1.0) or 1.0
    for a in liq:
        a["rows"] = [[r[0], r[1], round(r[2] / vmax, 3), *r[3:]] for r in a["rows"]]
    oi = [dict(id=w.get("id") or "", text=w.get("text", ""), price=float(w["price"]), usd=float(w["usd"]))
          for w in hb.get("oi") or []]
    return dict(liq=liq, oi=oi)


# tracés prospectifs d'analystes tiers : clé des notes, ID, nom, couleur, place de l'étiquette
EXT_PATHS = (("crypnuevo_path", "CN", "CrypNuevo", "#8a3ffc", "end"),
             ("eliz_path", "EL", "Eliz", "#d81b78", "top"),
             ("rlinda_path", "RL", "RLinda", "#00838f", "top"))


def mark_new_paths(notes: dict, prev: dict | None) -> dict:
    """Bouton rouge d'un analyste tiers (Gauthier, 25/12) : `new` = son tracé vient d'un post plus récent que
    celui de l'analyse précédente (``prev``). Seule l'étiquette datée compte (« Eliz, 21/12 10h44 ») : un relevé
    corrigé du même post n'est pas un nouveau tracé. Sans analyse précédente, rien n'est marqué."""
    if prev is None:
        return notes
    out = dict(notes)
    for key, *_ in EXT_PATHS:
        cp = notes.get(key)
        if cp:
            out[key] = dict(cp, new=cp.get("text") != (prev.get(key) or {}).get("text"))
    return out


def previous_notes(notes: dict, folder: str) -> dict | None:
    """Analyse archivée la plus récente du dossier, hors celle-ci (même titre et même fin de vue : la page
    republiée après une correction se compare toujours à l'analyse d'avant, pas à elle-même)."""
    sig = lambda n: (n.get("title"), (n.get("view") or {}).get("to"))
    names = sorted(f for f in (os.listdir(folder) if os.path.isdir(folder) else [])
                   if re.match(r"\d{4}-\d\d-\d\d_\d{4}\.json$", f))
    for f in reversed(names):
        with open(os.path.join(folder, f), encoding="utf-8") as h:
            n = json.load(h)
        if sig(n) != sig(notes):
            return n
    return None


def ext_path_model(notes: dict, index: pd.DatetimeIndex, key: str = "crypnuevo_path",
                   close: pd.Series | None = None) -> dict | None:
    """Dernier tracé prospectif d'un analyste tiers (CrypNuevo 23/12, Eliz 23/12) : `points` =
    [[heure de Paris, prix]…] relevés sur son graphe, `text` = étiquette datée. Hors des scénarios
    calculés, sans probabilité. Chaque point → [décalage en bougies depuis la dernière, prix].
    `context` (23/12) = ce que l'image montre autour du tracé : bande {`lo`, `hi`, `from`, `to`}, ligne ou
    flèche {`points`, `arrow`, `w`}, moyenne {`ema`, `from`, `to`} recalculée sur nos clôtures ; `text`,
    `pos` (end, above, below, tip = après la flèche), `at` = heure de Paris où écrire le nom. Couleurs de
    l'image (facultatif, sinon celle du tracé) : `color` (trait ; « ink » = couleur du texte, « none » = sans
    bord), `fill` (fond d'une bande, ou [haut, bas] en dégradé), `dash` ([plein, vide]), `tcolor` (nom)."""
    cp = notes.get(key) or {}
    if len(cp.get("points") or []) < 2 or len(index) < 2:
        return None
    _, pid, name, color, label = next(p for p in EXT_PATHS if p[0] == key)
    last = index[-1] if index.tz is not None else index[-1].tz_localize("UTC")
    step = pd.Series(index).diff().median()

    def at(t):
        x = clock.parse(t, last.year)
        if last - x > pd.Timedelta("183D"):        # « 01/01 » relevé en décembre = année suivante
            x = clock.parse(t, last.year + 1)
        elif x - last > pd.Timedelta("183D"):
            x = clock.parse(t, last.year - 1)
        return round((x - last) / step, 3)
    ctx = []
    for c in cp.get("context") or []:
        base = dict(text=c.get("text", ""), pos=c.get("pos", "end"), arrow=bool(c.get("arrow")), w=c.get("w", 1),
                    **({"kt": at(c["at"])} if c.get("at") else {}),
                    **{k: c[k] for k in ("color", "fill", "dash", "tcolor") if c.get(k)})
        if "lo" in c:
            ctx.append(dict(base, lo=float(c["lo"]), hi=float(c["hi"]), k0=at(c["from"]), k1=at(c["to"])))
        elif "ema" in c:
            if close is None:
                continue
            k0, k1, n = at(c["from"]), at(c["to"]), len(index) - 1
            ema = close.ewm(span=int(c["ema"]), adjust=False).mean()
            pts = [[i - n, round(float(v), 1)] for i, v in enumerate(ema) if k0 <= i - n <= k1]
            if len(pts) > 1:
                ctx.append(dict(base, pts=pts))
        else:
            ctx.append(dict(base, pts=[[at(t), float(p)] for t, p in c["points"]]))
    return dict(id=cp.get("id", pid), text=cp.get("text", name), color=cp.get("color") or color, label=label, ctx=ctx,
                new=bool(cp.get("new")),
                pts=[[at(t), float(p)] for t, p in cp["points"]])


EMA_SHOWN = (("4h", "EMA 50 4h", "#e07b00"), ("1d", "EMA 50 1D", "#7a4b1e"))


def ema_curves(df: pd.DataFrame, frames: dict[str, pd.Series] | None, T, span: int = 50) -> list[dict]:
    """EMA 50 4h et 1D du bouton « EMA 50 » (Gauthier, 23/12). ``frames`` = clôtures par unité, avec assez
    d'historique pour que la moyenne soit établie. Une valeur par bougie de l'unité, posée sur la dernière
    bougie du graphe qu'elle contient ; la bougie en cours prend le dernier cours du graphe (provisoire,
    comme TradingView) : rien de postérieur au graphe. Unité plus petite que celle du graphe : ignorée."""
    out, last = [], df.index[-1]
    step = pd.Series(df.index).diff().median()
    for tf, text, color in EMA_SHOWN:
        c = (frames or {}).get(tf)
        dur = pd.Timedelta(tf.replace("d", "D"))
        if c is None or dur < step:
            continue
        c = c[c.index <= last].astype(float).copy()
        if len(c) < 2 * span:
            continue
        c.iloc[-1] = float(df["close"].iloc[-1])
        e, pts = c.ewm(span=span, adjust=False).mean().iloc[span:], {}
        for ts, v in e.items():
            i = int(df.index.searchsorted(ts + dur)) - 1     # dernière bougie ouverte avant sa clôture
            if i >= 0 and df.index[i] >= ts:
                pts[T(df.index[i])] = round(float(v), 2)
        if len(pts) > 1:
            out.append(dict(text=text, color=color, pts=[[t, v] for t, v in pts.items()]))
    return out


def hyblock_html(notes: dict) -> str:
    """Fiches de la carte Hyblock (`[[hyblock]]`) : date du relevé, puis par amas / mur nommé sa
    plage, ce qu'il représente et son état à la dernière bougie. Ancres `anc-H1`…, `anc-W1`…"""
    hb = notes.get("hyblock") or {}
    items = [(a, f'{_sp(a["lo"])}–{_sp(a["hi"])}') for a in hb.get("liq") or []]
    items += [(w, f'{_sp(w["price"])} · {w["usd"]:.0f} M$') for w in hb.get("oi") or [] if w.get("text")]
    if not items:
        return ""
    o = [f'<p>{html.escape(hb["asof"])}</p>'] if hb.get("asof") else []
    for a, rng in items:
        lines = "".join(f"<p><b>{t}</b> : {html.escape(a[k])}</p>" for k, t in
                        (("why", "Ce que c'est"), ("state", "État"), ("role", "Rôle dans les scénarios"))
                        if a.get(k))
        o.append(f'<div class="cell band-k"><div class="ch"><span class="anc" id="anc-{html.escape(a.get("id", ""))}">'
                 f'</span>{html.escape(a.get("text", ""))} · {rng}</div>{lines}</div>')
    return '<div class="bands-k">' + "".join(o) + "</div>"


def _image_uri(src: str, max_w: int = 1400) -> str:
    """Image d'un post → data URI JPEG (page autonome : la page publiée ne charge rien au dehors).
    `src` = fichier local, sinon adresse https d'un serveur d'images de X / Telegram. Échec → ""."""
    import base64
    import io
    try:
        from PIL import Image
        if src.startswith("https://"):
            import requests
            from urllib.parse import urlparse
            host = urlparse(src).hostname or ""
            if not (host == "pbs.twimg.com" or host.endswith(".telesco.pe")):
                return ""
            r = requests.get(src, timeout=20)
            r.raise_for_status()
            raw = r.content
        else:
            raw = Path(src).read_bytes()
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        if im.width > max_w:
            im = im.resize((max_w, round(im.height * max_w / im.width)))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception as exc:                      # une image absente ne bloque pas la page
        print(f"image non chargée ({src}) : {exc}")
        return ""


def _post_ts(when: str, ref: pd.Timestamp | None) -> int | None:
    """« 23/12 14h38 CET » (heure de Paris) → secondes UTC ; année la plus proche de ``ref`` (pur)."""
    m = re.match(r"(\d{1,2})/(\d{1,2}) (\d{1,2})h(\d{2})", when or "")
    if not m or ref is None:
        return None
    d, mo, h, mi = map(int, m.groups())
    ref = ref if ref.tz is not None else ref.tz_localize("UTC")
    xs = [clock.parse(f"{d:02d}/{mo:02d} {h:02d}:{mi:02d}", y) for y in (ref.year - 1, ref.year, ref.year + 1)]
    return int(min(xs, key=lambda x: abs(x - ref)).timestamp())


def tweets_html(posts: list[dict] | None, anchor: str = "", ref: pd.Timestamp | None = None) -> str:
    """Chapitre des posts externes (`[[tweets]]`, Gauthier 22/12) : par post, sa date (Paris), sa
    source, le texte d'origine et ses images (embarquées, un clic agrandit), sans commentaire (23/12 ;
    `brief`, facultatif, n'est plus utilisé). `anchor` = ancre du tracé cliqué sur le graphe. `parts` =
    messages d'un fil, dans l'ordre : [{"text", "images": [{"src", "caption"}]}]. L'ancienneté (« il y a
    2 j 3 h ») est calculée par la page à l'ouverture, depuis l'heure de `when` (année : celle de `ref`)."""
    if not posts:
        return ""
    o = []
    for p in posts:
        body = []
        for part in p.get("parts") or [p]:
            for t in (part.get("text") or "").split("\n"):
                if t.strip():
                    body.append(f"<p>{html.escape(t.strip())}</p>")
            for im in part.get("images") or []:
                uri = _image_uri(im["src"])
                cap = html.escape(im.get("caption", ""))
                body.append(f'<figure class="twimg"><img src="{uri}" alt="{cap}" loading="lazy">'
                            + (f'<figcaption>{cap}</figcaption>' if cap else '') + '</figure>' if uri else
                            f'<p class="twmiss">Image non chargée : {cap}</p>')
        url = p.get("url", "")
        link = (f' · <a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener">voir le post</a>'
                if url.startswith("https://") else "")
        brief = f'<p class="twbrief"><b>En bref</b> : {html.escape(p["brief"])}</p>' if p.get("brief") else ""
        # `plan` (23/12) : premier post qui dévoile un tracé prospectif → étoile et fond rouge
        cls, star = (' plan', '<span class="twplan">★ Nouveau plan</span> ') if p.get("plan") else ('', '')
        ts = _post_ts(p.get("when", ""), ref)
        age = f' · <span class="twage" data-ts="{ts}"></span>' if ts else ""
        o.append(f'<div class="tw{cls}"><div class="twh">{star}<b>{html.escape(p.get("when", ""))}</b>{age} · '
                 f'{html.escape(p.get("source", ""))}{link}</div>{brief}'
                 f'<blockquote lang="{html.escape(p.get("lang", "en"))}">{"".join(body)}</blockquote></div>')
    anc = f'<span class="anc" id="anc-{html.escape(anchor)}"></span>' if anchor else ""
    return f'<div class="tweets">{anc}' + "".join(o) + "</div>"


def cores_html(cores: list[dict]) -> str:
    """Chapitre des cœurs (`[[cores]]`, 18/12) : par cœur, sa plage, sa lecture, puis chaque
    confluence en lien qui la trace sur le graphe (order block / FVG : la bougie ; Fibonacci : la
    jambe et ses retracements ; EMA / VWAP : la courbe ; niveau, liquidité, POC : la ligne)."""
    if not cores:
        return ""
    fams = sorted({i["family"] for c in cores for i in c["items"]}, key=list(FAMILY_STYLE).index)
    legend = "".join(f'<li><b style="color:{FAMILY_STYLE[f][0]}">{FAMILY_STYLE[f][1]}</b> : '
                     f'{html.escape(FAMILY_STYLE[f][2])}</li>' for f in fams if f in FAMILY_STYLE)
    o = [f'<details class="fold plain"><summary>Les familles de confluence</summary><div class="foldbody">'
         f'<ul>{legend}</ul></div></details>']
    for c in cores:
        rows = []
        for k, it in enumerate(c["items"]):
            price = _sp(it["lo"]) if abs(it["hi"] - it["lo"]) < 1 else f'{_sp(it["lo"])}–{_sp(it["hi"])}'
            rows.append(f'<li><button class="ref tx conf" data-conf="{c["id"]}:{k}" '
                        f'style="text-decoration-color:{it["color"]}"><b style="color:{it["color"]}">'
                        + (f'{html.escape(it["label"])}</b>' if "order block" in it["label"] or it["family"] == "fvg"
                           else f'{html.escape(it["fam_name"])}</b> · {html.escape(it["label"])}')
                        + f'</button> · {price}</li>')
        note = f'<p>{html.escape(c["note"])}</p>' if c.get("note") else ""
        head = f'{html.escape(c["title"])} · {_sp(c["lo"])}–{_sp(c["hi"])}'
        sch = ""
        z = c.get("zone")
        if z:                                   # cœur par scénario (21/12) : le schéma trace la zone
            head = f'{html.escape(c.get("scenario", ""))} · ' + head
            why = f' : {html.escape(z["why"])}' if z.get("why") else ""
            win = (f' ; fenêtre : {clock_fmt_wall(c["_t0"])} → {clock_fmt_wall(c["_t1"])}'
                   if c.get("_t0") is not None else "")
            sch = (f'<p><b>Zone du schéma</b> ({html.escape(z.get("kind", ""))}) : {_sp(z["lo"])}–{_sp(z["hi"])}{win}{why}.</p>'
                   + (f'<p><b>Ordre</b> : {_sp(c["order"])} (milieu du cœur, resserré par {c["score"]} famille'
                      f'{"s superposées" if c["score"] > 1 else " de confluence"}).</p>' if c.get("score") and c.get("order") is not None
                      else '<p><b>Ordre</b> : aucune confluence dans la zone ; le cœur est la zone du schéma entière.</p>')
                   + (f'<p class="muted"><b>Ignorées hors zone</b> : {html.escape("; ".join(c["ignored"]))}.</p>'
                      if c.get("ignored") else ""))
        o.append(f'<div class="cell core"><div class="ch"><span class="anc" id="anc-{html.escape(c["id"])}"></span>'
                 f'{head}</div>{sch}{note}'
                 f'<ul class="conflist">{"".join(rows)}</ul></div>')
    return '<div class="cores">' + "".join(o) + "</div>"


def macro_svg(macro: dict | None) -> str:
    """Petit schéma de la tendance macro (ligne `[[macro]]` du texte, section 1).

    `macro` = {"points": [{"date": "04/10/25", "price": 126199, "label": "ATH"}, …],
               "lines": [{"price": 74968, "label": "plus-bas montant 3D"}], "caption": "…"}.
    Schéma, pas graphe : points équidistants, segments verts (hausse) / rouges (baisse),
    dernier point = prix actuel. Couleurs via les variables du thème (clair et sombre)."""
    if not macro or len(macro.get("points", [])) < 2:
        return ""
    pts = macro["points"]
    W, H, L, R, T, B = 480, 190, 22, 150, 26, 30
    prices = [float(p["price"]) for p in pts] + [float(x["price"]) for x in macro.get("lines", [])]
    lo, hi = min(prices), max(prices)
    pad = (hi - lo) * 0.08 or 1.0
    lo, hi = lo - pad, hi + pad
    X = lambda i: L + i * (W - L - R) / (len(pts) - 1)
    Y = lambda v: T + (hi - v) * (H - T - B) / (hi - lo)
    k = lambda v: f"{v / 1000:.1f}k".replace(".0k", "k")
    out = [f'<svg class="macro" viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="{html.escape(macro.get("caption", "Tendance macro"))}">']
    for ln in macro.get("lines", []):
        y = Y(float(ln["price"]))
        out.append(f'<line x1="{L}" x2="{W - R + 6}" y1="{y:.1f}" y2="{y:.1f}" class="mline"/>'
                   f'<text x="{W - R + 9}" y="{y + 3:.1f}" class="mlab">{html.escape(k(float(ln["price"])))} '
                   f'{html.escape(ln.get("label", ""))}</text>')
    for i in range(len(pts) - 1):
        a, b = float(pts[i]["price"]), float(pts[i + 1]["price"])
        cls = "mup" if b >= a else "mdn"
        out.append(f'<line x1="{X(i):.1f}" y1="{Y(a):.1f}" x2="{X(i + 1):.1f}" y2="{Y(b):.1f}" class="{cls}"/>')
    for i, p in enumerate(pts):
        v = float(p["price"]); x, y = X(i), Y(v)
        prev = float(pts[i - 1]["price"]) if i else None
        nxt = float(pts[i + 1]["price"]) if i < len(pts) - 1 else None
        top = (prev is None or v >= prev) and (nxt is None or v >= nxt)
        last = i == len(pts) - 1
        ty = y - 8 if top else y + 16
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4 if last else 3}" class="{"mnow" if last else "mpt"}"/>')
        anc = "start" if i == 0 else ("end" if last else "middle")
        tx = x - 4 if i == 0 else (x + 4 if last else x)
        if last:                                   # sous le point : ne pas chevaucher les niveaux
            ty = y + 16
        out.append(f'<text x="{tx:.1f}" y="{ty:.1f}" class="mtxt" text-anchor="{anc}">'
                   f'{html.escape(p.get("label", ""))} {html.escape(k(v))}</text>')
        out.append(f'<text x="{tx:.1f}" y="{H - 8}" class="mdate" text-anchor="{anc}">'
                   f'{html.escape(p.get("date", ""))}</text>')
    out.append("</svg>")
    cap = macro.get("caption")
    return (f'<figure class="macrofig">{"".join(out)}'
            + (f"<figcaption>{html.escape(cap)}</figcaption>" if cap else "") + "</figure>")


def phase_svg(phase: dict | None) -> str:
    """Schéma de l'épisode Wyckoff à l'échelle intermédiaire (ligne `[[phase]]`).

    `phase` = {"tf": "Daily", "title": "Distribution", "caption": "…",
               "points": [{"label": "BC", "price": 87396, "date": "21/09"}, …],   # dernier = ici
               "range": {"hi": 87396, "lo": 79800},                               # plage (optionnel)
               "phases": [{"from": 1, "to": 3, "label": "A"}, …]}                 # indices de points
    Schéma : points équidistants ; bandes de phases A-E ; plage en pointillé ; segments verts
    (hausse) / rouges (baisse) ; dernier point = « ici »."""
    if not phase or len(phase.get("points", [])) < 2:
        return ""
    pts = phase["points"]
    W, H, L, R, T, B = 480, 252, 26, 26, 52, 48
    rng = phase.get("range") or {}
    prices = [float(p["price"]) for p in pts] + [float(v) for v in (rng.get("hi"), rng.get("lo")) if v]
    lo, hi = min(prices), max(prices)
    pad = (hi - lo) * 0.10 or 1.0
    lo, hi = lo - pad, hi + pad
    X = lambda i: L + i * (W - L - R) / (len(pts) - 1)
    Y = lambda v: T + (hi - v) * (H - T - B) / (hi - lo)
    k = lambda v: f"{v / 1000:.1f}k".replace(".0k", "k")
    out = [f'<svg class="phase" viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="{html.escape(phase.get("caption", "Phase Wyckoff"))}">']
    for j, ph in enumerate(phase.get("phases", [])):
        x0, x1 = X(int(ph["from"])), X(int(ph["to"]))
        out.append(f'<rect x="{x0:.1f}" y="{T - 22}" width="{max(x1 - x0, 2):.1f}" height="{H - T - B + 22}" '
                   f'class="pband{j % 2}"/>'
                   f'<text x="{(x0 + x1) / 2:.1f}" y="{T - 9}" class="ptag" text-anchor="middle">'
                   f'{html.escape(ph.get("label", ""))}</text>')
    if rng.get("hi") and rng.get("lo"):
        for v in (rng["hi"], rng["lo"]):
            y = Y(float(v))
            out.append(f'<line x1="{L}" x2="{W - R}" y1="{y:.1f}" y2="{y:.1f}" class="mline"/>')
    for i in range(len(pts) - 1):
        a, b = float(pts[i]["price"]), float(pts[i + 1]["price"])
        out.append(f'<line x1="{X(i):.1f}" y1="{Y(a):.1f}" x2="{X(i + 1):.1f}" y2="{Y(b):.1f}" '
                   f'class="{"mup" if b >= a else "mdn"}"/>')
    for i, p in enumerate(pts):
        v = float(p["price"]); x, y = X(i), Y(v)
        prev = float(pts[i - 1]["price"]) if i else None
        nxt = float(pts[i + 1]["price"]) if i < len(pts) - 1 else None
        top = (prev is None or v >= prev) and (nxt is None or v >= nxt)
        last = i == len(pts) - 1
        anc = "start" if i == 0 else ("end" if last else "middle")
        ty = y - 8 if top else y + 15
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4.5 if last else 3}" class="{"mnow" if last else "mpt"}"/>')
        py = ty - 11 if top else ty + 11           # prix sur une 2e ligne (au-dessus d'un sommet)
        out.append(f'<text x="{x:.1f}" y="{ty:.1f}" class="mtxt" text-anchor="{anc}">'
                   f'{html.escape(p.get("label", ""))}</text>'
                   f'<text x="{x:.1f}" y="{py:.1f}" class="mprice" text-anchor="{anc}">{html.escape(k(v))}</text>')
        if p.get("date"):
            out.append(f'<text x="{x:.1f}" y="{H - 8}" class="mdate" text-anchor="{anc}">'
                       f'{html.escape(p["date"])}</text>')
    out.append("</svg>")
    head = " · ".join(x for x in (phase.get("tf"), phase.get("title")) if x)
    cap = phase.get("caption")
    return (f'<figure class="macrofig">'
            + (f'<div class="figttl">{html.escape(head)}</div>' if head else "")
            + "".join(out)
            + (f"<figcaption>{html.escape(cap)}</figcaption>" if cap else "") + "</figure>")


def entry_on_path(st: dict, dense: list[tuple[int, float]], at: int | None = None) -> dict:
    """Position d'une entrée sur le trajet d'un scénario (16/12), pour dessiner sa boîte au bon
    moment. `dense` = une valeur par bougie (décalage, prix) ; `at` = décalage imposé (entrée sur un
    test après un spring, sur une reprise…). Déclenchement = première bougie où le trajet passe par
    le prix d'entrée ; puis issue = première bougie où il touche la cible (`ok`) ou le stop
    (`stop`), sinon `open`. Jamais atteint : boîte posée au plus près du prix d'entrée (`none`)."""
    e, stp, tgt = float(st["entry"]), float(st["stop"]), float(st["target"])
    short = st.get("side") == "short"
    ks = [k for k, _ in dense]
    p = dict(dense)
    k0 = None
    if at is not None:
        k0 = int(at)
    elif dense and abs(dense[0][1] - e) <= 0.003 * e:     # entrée au prix actuel : tout de suite
        k0 = 0
    else:
        for (ka, a), (kb, b) in zip(dense, dense[1:]):
            if min(a, b) <= e <= max(a, b):
                k0 = ka + (round((e - a) / (b - a)) if b != a else 0)
                break
    if k0 is None:                               # jamais atteint : au plus près, pour illustrer
        near = [k for k in ks if 0 < k <= 40] or ks
        k0 = min(near, key=lambda k: abs(p[k] - e))
        return dict(k0=k0, k1=k0 + 8, status="none", hit=None)
    for k in ks:
        if k <= k0:
            continue
        v = p[k]
        if (v >= stp) if short else (v <= stp):
            return dict(k0=k0, k1=max(k + 1, k0 + 4), status="stop", hit=k)
        if (v <= tgt) if short else (v >= tgt):
            return dict(k0=k0, k1=max(k + 1, k0 + 4), status="ok", hit=k)
    return dict(k0=k0, k1=min(k0 + 12, ks[-1]), status="open", hit=None)


def entry_window(st: dict, fc: dict | None, last: float) -> tuple[int, int] | None:
    """Fenêtre de temps probable d'une entrée (16/12), en bougies depuis la dernière : autour de
    la **médiane pondérée** des bougies de déclenchement des scénarios qui la déclenchent (matrice
    `scenarios` : « ok » ou « stop » ; poids = probabilité du scénario × part), une bougie avant et
    trois après — une fenêtre courte, au moment le plus probable.
    Sert à placer la boîte sur le graphe de la page et le cadre de TradingView au bon moment
    (L1 sur la reprise d'un spring, plusieurs jours plus tard). None si rien ne la déclenche."""
    m = st.get("scenarios") or {}
    probs = scenario_probs(fc)
    ks = []
    for sc in (fc or {}).get("scenarios", []):
        v = m.get(sc.get("id"))
        if isinstance(v, str):
            status, w = v, 1.0
        elif isinstance(v, (list, tuple)):
            status, w = v[0], float(v[1])
        elif isinstance(v, dict) and v:
            status, w = "ok", float(sum(v.values()))
        else:
            continue
        if status not in ("ok", "stop"):
            continue
        dense = _densify([(0.0, last)] + [(float(p[0]), float(p[1])) for p in sc.get("points", [])])
        r = entry_on_path(st, dense, (st.get("scen_at") or {}).get(sc.get("id")))
        if r["status"] != "none":
            ks.append((r["k0"], probs.get(sc.get("id"), 1.0) * w))
    if not ks:
        return None
    ks.sort()
    half, acc, km = sum(w for _, w in ks) / 2, 0.0, ks[-1][0]
    for k, w in ks:
        acc += w
        if acc >= half:
            km = k
            break
    return max(0, km - 1), km + 3


def _densify(pts: list[tuple[float, float]]) -> list[tuple[int, float]]:
    """Points (décalage en bougies, prix) → une valeur par bougie entière, lissée
    (Catmull-Rom sur le prix), pour tracer un trajet sur le graphe principal."""
    pts = sorted(pts)
    out: list[tuple[int, float]] = []
    for k in range(len(pts) - 1):
        p0, p1, p2 = pts[max(0, k - 1)], pts[k], pts[k + 1]
        p3 = pts[min(len(pts) - 1, k + 2)]
        a, b = int(round(p1[0])), int(round(p2[0]))
        for i in range(a, b):
            u = (i - p1[0]) / ((p2[0] - p1[0]) or 1)
            m1 = (p2[1] - p0[1]) / 2
            m2 = (p3[1] - p1[1]) / 2
            h00, h10 = 2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u
            h01, h11 = -2 * u**3 + 3 * u**2, u**3 - u**2
            out.append((i, h00 * p1[1] + h10 * m1 + h01 * p2[1] + h11 * m2))
    out.append((int(round(pts[-1][0])), pts[-1][1]))
    return out


_LINE_STYLE = {"solid": 0, "dot": 1, "dash": 2, "long": 3}
_STYLE_NAMES = {"dotted": "dot", "dashed": "dash"}


def _scenario_style(sc: dict) -> str:
    """Trait d'un scénario, comme sur TradingView (27/12) : 1 et B trait plein, 2 pointillés, 3 tirets,
    4 traits longs ; `style` des notes prioritaire (« dotted » / « dashed » admis : ils tombaient avant
    tous les deux en tirets)."""
    st = _STYLE_NAMES.get(sc.get("style"), sc.get("style"))
    if st in _LINE_STYLE:
        return st
    return {"2": "dot", "3": "dash", "4": "long"}.get(str(sc.get("id", ""))[1:2], "solid")


def clock_fmt_wall(sec: int) -> str:
    """Secondes « heure de Paris étiquetée UTC » (axe du graphe) → « 17/12 21h »."""
    t = pd.Timestamp(sec, unit="s")
    return f"{t:%d/%m} {t.hour}h"


def scenario_keys(sc: dict, df: pd.DataFrame, start: float) -> list[dict]:
    """Points clés d'un trajet (`keys` du scénario, Gauthier 26/12), dans l'ordre du temps : ce que
    le graphe trace et ce que le texte explique viennent de la même liste. Quatre genres :

    - ``{"point": 4, "why": …}`` : un repère du trajet (LPSY, SOW…) ; nom et prix lus sur `points` ;
    - ``{"break": 48201, "from": "24/12 21:00", "text": "MSS baissier", "why": …}`` : trait du pivot
      d'origine jusqu'à la bougie où **le trajet** le franchit (sens et date calculés, à partir du
      décalage ``after``) ; un niveau que le trajet ne franchit pas est une erreur ;
    - ``{"zone": [lo, hi], "at": [t0, t1], "text": …, "why": …}`` : rectangle posé sur sa fenêtre ;
    - ``{"leg": [["25/12 09:00", 50705], ["26/12 09:00", 48688]]}`` : la jambe qui donne un
      retracement, tracée sans ligne dans le tableau.

    Temps en décalages de bougies depuis la dernière (négatifs dans le passé)."""
    keys = sc.get("keys") or []
    if not keys:
        return []
    pts = [(float(p[0]), float(p[1])) for p in sc.get("points", [])]
    names = {int(round(float(p[0]))): (str(p[2]) if len(p) > 2 else "", float(p[1])) for p in sc.get("points", [])}
    path = _densify([(0.0, float(start))] + pts)
    year, n = int(df.index[-1].year), len(df) - 1

    def off(v):                                     # heure de Paris ou décalage → décalage
        return _bar_at(df, clock.parse(v, year)) - n if isinstance(v, str) else int(v)

    out = []
    for q in keys:
        why, text = q.get("why", ""), q.get("text", "")
        if "leg" in q:
            out.append(dict(kind="leg", k=off(q["leg"][1][0]), pts=[[off(t), float(v)] for t, v in q["leg"]]))
        elif "break" in q:
            lv, k0 = float(q["break"]), int(q.get("after", 0))
            v0 = dict(path).get(k0, float(start))
            hit = next((k for k, v in path if k > k0 and (v > lv if v0 <= lv else v < lv)), None)
            if hit is None:
                raise ValueError(f'{sc.get("id")} : le trajet ne franchit pas {lv:.0f} après la bougie {k0}')
            out.append(dict(kind="break", k=hit, k0=off(q.get("from", 0)), price=lv, up=v0 <= lv, text=text, why=why,
                            right=bool(q.get("right"))))
        elif "zone" in q:
            lo, hi = sorted(float(v) for v in q["zone"])
            t0, t1 = (off(v) for v in q["at"])
            out.append(dict(kind="zone", k=t0, k1=t1, lo=lo, hi=hi, text=text, why=why,
                            below=bool(q.get("below"))))
        else:
            k = int(q["point"])
            if k not in names:
                raise ValueError(f'{sc.get("id")} : aucun point du trajet à la bougie {k}')
            out.append(dict(kind="point", k=k, price=names[k][1], text=text or names[k][0], why=why))
    # endroit que la flèche désigne au clic sur l'étape (26/12) : [bougie, prix, vers le haut ?]
    seq, val = [(0, float(start))] + [(int(round(a)), b) for a, b in pts], dict(path)

    def low(k):                                     # même règle que les noms : sommet → au-dessus
        i = next((i for i, x in enumerate(seq) if x[0] == k), None)
        return i is None or not (seq[i][1] >= seq[max(i - 1, 0)][1] and seq[i][1] >= seq[min(i + 1, len(seq) - 1)][1])

    for q in out:
        if q["kind"] == "point":
            q["tip"] = [q["k"], q["price"], low(q["k"])]
        elif q["kind"] == "break":
            q["tip"] = [q["k"], q["price"], q["up"] != q["right"]]
        elif q["kind"] == "zone":                   # le repère nommé du trajet, sinon son extrême dans la fenêtre
            ins = [k for k in range(q["k"], q["k1"] + 1) if k in val]
            named = [k for k in ins if names.get(k, ("",))[0] and q["lo"] <= names[k][1] <= q["hi"]]
            if named:
                q["tip"] = [named[0], val[named[0]], low(named[0])]
            elif ins:
                k = (min if q["below"] else max)(ins, key=val.get)
                q["tip"] = [k, val[k], q["below"]]
            else:
                q["tip"] = [q["k"], q["lo"] if q["below"] else q["hi"], q["below"]]
    return sorted(out, key=lambda q: q["k"])


def keys_html(sc: dict, df: pd.DataFrame, start: float) -> str:
    """Tableau « points clés » d'un scénario (ligne `[[keys: D1]]`) : étape et raison ; un clic sur
    l'étape la désigne sur le graphe, avec son prix et sa date (Gauthier, 26/12 : pas de colonne)."""
    rows = []
    for i, q in enumerate(scenario_keys(sc, df, start)):
        if q["kind"] == "leg" or not q["why"]:
            continue
        rows.append(f'<tr data-key="{html.escape(str(sc.get("id", "")))}:{i}">'
                    f'<td><button title="Montrer sur le graphe">{html.escape(q["text"])}</button></td>'
                    # espace insécable dans les prix
                    f'<td>{html.escape(re.sub(r"(?<=[0-9]) (?=[0-9]{3})", chr(160), q["why"]))}</td></tr>')
    if not rows:
        return ""
    return ('<table class="suivi keys"><thead><tr><th>Étape</th><th>Pourquoi là</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def _projections(notes: dict, df: pd.DataFrame, last_t: int, step: int,
                 levels: dict[str, dict]) -> dict | None:
    """Trajets des sections « Entrées possibles » et « Prospective » convertis en séries du
    graphe principal (temps futurs = dernière bougie + k × pas), pour les voir en grand,
    avec zoom et défilement. None si les notes n'en ont pas."""
    fc, en = notes.get("forecast"), notes.get("entries")
    if not (fc and fc.get("scenarios")) and not (en and en.get("setups")):
        return None
    last = float(df["close"].iloc[-1])
    tt = lambda k: int(last_t + int(k) * step)

    def series(points, last_val):
        dense = _densify([(0.0, last_val)] + [(float(p[0]), float(p[1])) for p in points])
        return [dict(time=tt(k), value=round(v, 2)) for k, v in dense]

    out: dict = dict(future=[], fut_n=0)
    horizon = 0
    if fc and fc.get("scenarios"):
        paths = []
        for sc in fc["scenarios"]:
            pts = sc.get("points", [])
            labels = []
            seq = [(0.0, last)] + [(float(p[0]), float(p[1])) for p in pts]
            for k, p in enumerate(pts, start=1):
                if len(p) > 2 and p[2]:
                    nxt = seq[k + 1][1] if k + 1 < len(seq) else seq[k][1]
                    top = seq[k][1] >= seq[k - 1][1] and seq[k][1] >= nxt
                    labels.append(dict(time=tt(round(float(p[0]))), text=str(p[2]),
                                       pos="aboveBar" if top else "belowBar"))
            tag = " ".join(x for x in (sc.get("id", ""), sc.get("prob", "")) if x)
            if pts:
                labels.append(dict(time=tt(round(float(pts[-1][0]))), text=tag, pos="aboveBar"))
            paths.append(dict(id=sc.get("id", ""), style=_LINE_STYLE[_scenario_style(sc)],
                              # légende courte si `legend` (13/12, ex. « D2 45 % · 2/3 haut »)
                              name=scenario_button_label(sc, fc) if sc.get("legend") else " · ".join(x for x in (tag, sc.get("label", "")) if x),
                              muted=sc.get("style") == "long", data=series(pts, last),
                              labels=sorted(labels, key=lambda l: l["time"]),
                              # repères de structure (26/12) : MSS, cassures, zones, jambes
                              keys=[dict(q, when=clock_fmt_wall(tt(q["tip"][0])) if "tip" in q else "")
                                    for q in scenario_keys(sc, df, last)]))
            horizon = max([horizon] + [int(round(float(p[0]))) for p in pts])
        out["forecast"] = dict(paths=paths, families=_families(fc),
                               back=int(fc.get("bars", 60)), fut=max(horizon, int(fc.get("fut", 0))),
                               levels=[i for i in fc.get("extend", fc.get("levels", [])) if i in levels],
                               # bandes posées sur leur fenêtre de temps (`t0`, `t1` en bougies, 21/12)
                               bands=[dict(b, **({"t0": tt(b["t0"]), "t1": tt(b["t1"])} if b.get("t0") is not None
                                                 and b.get("t1") is not None else {}))
                                      for b in fc.get("bands", [])],
                               marks=[dict(time=tt(round(float(m["at"]))), label=m.get("label", ""))
                                      for m in fc.get("marks", [])])
        horizon = max(horizon, int(fc.get("fut", 0)))
    if en and en.get("setups"):
        fut = int(en.get("fut", 20))
        boxes, paths = [], []
        for st in en["setups"]:
            e, s_, t = float(st["entry"]), float(st["stop"]), float(st["target"])
            _, be, part = _risk_marks(st["side"], e, s_)
            # boîte placée sur sa fenêtre de déclenchement probable (16/12), à défaut sur `box`
            win = entry_window(st, fc, last)
            b0, b1 = win if win else st.get("box", [round(fut * 0.32), fut])
            # niveau clé qui fixe le stop (invalidation) et règle de marge en ATR
            kl = levels.get(st.get("stop_level", ""))
            rule = ""
            if st.get("stop_rule"):                 # règle libellée à la main (stop au-delà d'un autre repère)
                rule = st["stop_rule"]
            elif kl:
                gap = abs(s_ - float(kl["price"]))
                rule = (f'{kl["tag"]} {"+" if st["side"] == "short" else "−"} '
                        + (f'{gap / float(en["atr"]):.1f}'.replace(".", ",") + " ATR" if en.get("atr") else _sp(gap)))
            scen = {}
            for sc in (fc or {}).get("scenarios", []):
                dense = _densify([(0.0, last)] + [(float(p[0]), float(p[1])) for p in sc.get("points", [])])
                r = entry_on_path(st, dense, (st.get("scen_at") or {}).get(sc.get("id")))
                when = lambda k: clock_fmt_wall(tt(k))
                msg = {"ok": f"déclenchée le {when(r['k0'])}, cible atteinte le {when(r['hit'] or r['k0'])}",
                       "stop": f"déclenchée le {when(r['k0'])}, stop touché le {when(r['hit'] or r['k0'])}",
                       "open": f"déclenchée le {when(r['k0'])}, ni cible ni stop à l'horizon",
                       "none": f"non déclenchée (au plus près le {when(r['k0'])})"}[r["status"]]
                scen[sc.get("id", "")] = dict(t0=tt(r["k0"]), t1=tt(r["k1"]), st=r["status"],
                                              msg=f'{sc.get("id", "")} : {msg}')
            boxes.append(dict(id=st.get("id", ""), side=st["side"], entry=e, stop=s_, target=t, scen=scen,
                              be=be, part=part, t0=tt(b0), t1=tt(b1),
                              red=str(st.get("verdict", "")).upper().startswith("ROUGE"),
                              key=float(kl["price"]) if kl else None, key_tag=kl["tag"] if kl else "",
                              key_color=kl["color"] if kl else "", rule=rule,
                              name=st.get("name", ""), tgt=_lv_tag(levels, st.get("target_label", "")),
                              # R recalculé depuis entrée / stop / cible (16/12 : un `r` saisi à la main
                              # restait périmé quand le stop bougeait)
                              verd=" · ".join(x for x in (f'{st.get("verdict", "")} {st.get("score", "")}'.strip(),
                                                          _r_txt(abs(t - e) / abs(s_ - e)) if s_ != e else st.get("r", "")) if x)))
            # plus de trajet pointillé propre à l'entrée (16/12) : la boîte seule, ou posée sur le
            # trajet du scénario choisi
        side_of = {st.get("id", ""): st.get("side") for st in en.get("setups", [])}
        paths.sort(key=lambda q: side_of.get(q["id"]) != "short")      # shorts d'abord (14/12)
        boxes.sort(key=lambda q: side_of.get(q.get("id")) != "short")
        out["entries"] = dict(paths=paths, boxes=boxes, back=int(en.get("bars", 60)), fut=fut,
                              levels=[i for i in en.get("extend", en.get("levels", [])) if i in levels],
                              bands=en.get("bands", []))
        horizon = max(horizon, fut)
    out["fut_n"] = horizon
    out["future"] = [tt(k) for k in range(1, horizon + 1)]
    return out


def _risk_marks(side: str, entry: float, stop: float) -> tuple[float, float, float]:
    """Risque (points), point mort (+1 R) et partiel (+2 R) d'une entrée."""
    risk = abs(stop - entry)
    sgn = 1 if side == "long" else -1
    return risk, entry + sgn * risk, entry + sgn * 2 * risk


def _smooth_path(pts: list[tuple[float, float]]) -> str:
    """Courbe lissée (Catmull-Rom → Bézier) passant par les points."""
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for k in range(len(pts) - 1):
        p0, p1, p2 = pts[max(0, k - 1)], pts[k], pts[k + 1]
        p3 = pts[min(len(pts) - 1, k + 2)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def _alerts_model(notes: dict, levels: dict[str, dict], timeframe: str, ctx: dict) -> "dict | None":
    """Morceaux du code et entrées à cocher, pour le panneau des alertes de la page."""
    from .tvalerts import alert_entries, alert_parts
    ent = alert_entries(notes, timeframe)
    return dict(parts=alert_parts(notes, levels, timeframe, ctx), entries=ent) if ent else None


def tv_panel(entries: list[dict]) -> str:
    """Panneau « Alertes d'entrée » (26/12) : une case par entrée, une petite case par alerte. Le code
    d'alertes ne garde que ce qui est coché ; cocher une entrée la dessine sur le graphe."""
    if not entries:
        return ""
    chip = lambda i, f, t: (f'<label class="tvchip"><input type="checkbox" data-tvf="{html.escape(i)}:{f}" checked>'
                            f'{t}</label>')
    nb = lambda t: re.sub(r"(?<=\d) (?=\d{3})", "\u00a0", html.escape(t))      # prix jamais coupé en fin de ligne
    names = {"z": "Zone", "q": "MSS 15m", "h": "MSS 1h", "s": "Entrée possible", "c": "Annulation",
             "b": "BC et plage", "u": "UTAD", "l": "LPSY", "n": "Sans UTAD"}
    out = ['<div class="tvpanel"><p class="tvsel"><b>Alertes d\'entrée</b> '
           '<button class="tvall" type="button">Tout cocher</button></p>']
    for e in entries:
        v = str(e["verdict"]).lower()
        cls = {"vert": "v-ok", "orange": "v-amb", "rouge": "v-no"}.get(v, "v-pend")
        steps = "".join(f'<li data-step="{k}">{nb(t)}</li>' for k, t in e["steps"])
        head = (html.escape(e["name"]) if e.get("local") else f'{html.escape(e["side"])} {_sp(e["entry"])} '
                f'<span class="{cls}">{html.escape(str(e["verdict"]).lower())} {html.escape(str(e["score"]))}</span>')
        out.append(f'<div class="tvent" data-tvent="{html.escape(e["id"])}"><label class="tvmain"><input type="checkbox" '
                   f'data-tve="{html.escape(e["id"])}"><b>{html.escape(e["id"])}</b> {head}</label>'
                   f'<div class="tvmore" hidden><div class="tvchips">{"".join(chip(e["id"], f, names[f]) for f in e["flags"])}</div>'
                   f'<ol>{steps}</ol></div></div>')
    return "".join(out) + '<p class="tvnote" aria-live="polite"></p></div>'


def alerts_html(notes: dict, levels: dict[str, dict], timeframe: str, ctx: dict | None = None) -> str:
    """Bloc « Alertes TradingView » (ligne `[[alerts]]`) : bouton qui copie le code d'alertes de
    l'analyse (à coller dans l'indicateur fixe), et, replié, le script Pine à installer une fois."""
    from .tvalerts import alert_code, alert_entries, pine_script, signal_text
    code = alert_code(notes, levels, timeframe, ctx)
    if not code:
        return ""
    try:
        pine = pine_script()
    except OSError:
        pine = ""
    out = ['<div class="tvalerts">', tv_panel(alert_entries(notes, timeframe)),
           '<div class="tvrow"><button class="tvcopy" data-copy="tv-code">Copier le code d\'alertes</button>'
           '<span class="tvok" aria-live="polite"></span>'
           + ('<button class="tvcopy" data-copy="tv-pine">Copier le script Pine</button>'
              '<span class="tvok" aria-live="polite"></span>' if pine else '') + '</div>',
           '<details><summary>Code, signaux surveillés et mode d\'emploi</summary>',
           f'<code class="tvcode">{html.escape(code)}</code>',
           # signaux à surveiller (16/12) : ce que l'alerte vérifiera, en clair
           *([('<p class="tvsig"><b>Signaux surveillés</b> (l\'alerte écrit les valeurs mesurées et le compte des '
               'conditions remplies) :</p><ul class="tvsig">'
               + "".join(f'<li><b>{html.escape(sg["name"])}</b> : {html.escape(signal_text(sg))}</li>'
                         for sg in (notes.get("alerts") or {}).get("signals", [])) + '</ul>')]
             if (notes.get("alerts") or {}).get("signals") else []),
           f'<textarea id="tv-code" class="tvsrc" readonly hidden>{html.escape(code)}</textarea>',
           '<p class="tvhow">Dans TradingView (même depuis le téléphone) : paramètres de l\'indicateur '
           '« Wyckoff – alertes de l\'analyse » → coller dans « Code d\'alertes » → recréer une seule '
           'alerte, condition = l\'indicateur, déclencheur « Tout appel de fonction alert() ». Une notification « Alertes actives » '
           'arrive aussitôt et liste les zones surveillées : si elle manque ou si une zone n\'y est pas, '
           'l\'alerte tourne sur un ancien code (la supprimer et la recréer).</p>']
    if pine:
        ver = re.search(r'scriptVer = "([^"]+)"', pine)
        out += [f'<p class="tvhow">Script attendu : <b>{html.escape(ver.group(1)) if ver else "?"}</b> (écrit dans la notification '
                '« Alertes actives »). S\'il diffère ou manque, recopier le script (bouton « Copier le script Pine ») : un ancien script ne lit pas '
                'les cadres datés et n\'affiche aucun rectangle.</p>',
                '<details><summary>Installation unique du script (ordinateur ou application mobile)</summary>',
                '<ol><li>Copier le script, ouvrir l\'éditeur Pine de TradingView, coller, enregistrer.</li>'
                '<li>« Ajouter au graphe » sur BTCUSDT, dans l\'unité de temps de l\'analyse.</li>'
                '<li>Ensuite, à chaque analyse : seulement le code ci-dessus.</li></ol>',
                '</details>',
                f'<textarea id="tv-pine" class="tvsrc" readonly hidden>{html.escape(pine)}</textarea>']
    out.append('</details></div>')
    return "".join(out)


def _lv_tag(levels: dict, ref: str) -> str:
    """Nom affiché d'un niveau : son `tag` (événement qui le cause) si `ref` est un ID connu."""
    lv = levels.get(ref)
    return (lv.get("tag") or lv["id"]) if lv else ref


def _sp(v: float) -> str:
    return f"{v:,.0f}".replace(",", " ")


def _mini_chart(df: pd.DataFrame, spec: dict, levels: dict[str, dict], extra: list[float],
                nb_def: int, fut_def: int, H: int, cls: str, label: str):
    """Fond commun des graphes de section (entrées, prospective) : grille, zone « hypothèses »,
    bandes, niveaux N cités, dernières bougies, dates (heure de Paris) sous l'axe.
    Renvoie (morceaux SVG, X(i), Y(prix), nb, dernier cours, xs/xe utiles)."""
    nb, fut = int(spec.get("bars", nb_def)), int(spec.get("fut", fut_def))
    d = df.iloc[-nb:]
    nb = len(d)
    last = float(d["close"].iloc[-1])
    lv = [levels[i] for i in spec.get("levels", []) if i in levels]
    bands = spec.get("bands", [])
    prices = [float(d["low"].min()), float(d["high"].max()), last] + [float(x) for x in extra]
    prices += [float(l["price"]) for l in lv] + [float(b[k]) for b in bands for k in ("lo", "hi")]
    lo, hi = min(prices), max(prices)
    pad = (hi - lo) * 0.04 or 1.0
    lo, hi = lo - pad, hi + pad
    if spec.get("range"):                                  # fenêtre de prix imposée (bougies coupées)
        lo, hi = (float(v) for v in spec["range"])
    W, L, R, T, B = 480, 40, 392, 14, H - 34
    sw = (R - L) / (nb + fut)
    X = lambda i: L + (i + 0.5) * sw
    Y = lambda v: T + (hi - v) * (B - T) / (hi - lo)
    xnow = X(nb - 1) + sw / 2
    o = [f'<svg class="{cls}" viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(label)}">',
         f'<defs><marker id="arr-{cls}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" '
         'markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="earh"/>'
         f'</marker><clipPath id="clip-{cls}"><rect x="{L}" y="{T}" width="{R - L}" height="{B - T}"/>'
         '</clipPath></defs>']
    mag = 10 ** max(0, len(str(int(hi - lo))) - 1)
    step = next((m * mag / 10 for m in (1, 2, 5, 10, 20, 50) if (hi - lo) / (m * mag / 10) <= 7), mag)
    g = math.ceil(lo / step) * step
    while g <= hi:
        o.append(f'<line x1="{L}" x2="{R}" y1="{Y(g):.1f}" y2="{Y(g):.1f}" class="egrid"/>'
                 f'<text x="{L - 4}" y="{Y(g) + 3:.1f}" class="eax" text-anchor="end">'
                 f'{f"{g / 1000:g}".replace(".", ",")}k</text>')
        g += step
    o.append(f'<rect x="{xnow:.1f}" y="{T}" width="{R - xnow:.1f}" height="{B - T}" class="efut"/>'
             f'<line x1="{xnow:.1f}" x2="{xnow:.1f}" y1="{T}" y2="{B}" class="enow"/>'
             f'<text x="{xnow + 4:.1f}" y="{T + 10}" class="eax">hypothèses →</text>')
    # dates sous l'axe (heure de Paris), passé et futur, environ 6 repères
    step_td = pd.Series(d.index).diff().median() if nb > 1 else pd.Timedelta(hours=4)
    every = max(1, round((nb + fut) / 6))
    for i in range(0, nb + fut, every):
        ts = d.index[i] if i < nb else d.index[-1] + step_td * (i - nb + 1)
        o.append(f'<text x="{X(i):.1f}" y="{B + 14}" class="eax" text-anchor="middle">'
                 f'{clock.fmt(ts, "%d/%m")}</text>')
    for b in bands:
        y0, y1 = Y(float(b["hi"])), Y(float(b["lo"]))
        o.append(f'<rect x="{L}" y="{y0:.1f}" width="{R - L}" height="{max(y1 - y0, 1):.1f}" class="eband"/>'
                 f'<text x="{R + 4}" y="{y0 + 3:.1f}" class="elv">{html.escape(b.get("label", ""))}</text>'
                 f'<text x="{R + 4}" y="{y0 + 14:.1f}" class="eax">{_sp(float(b["lo"]))}–{_sp(float(b["hi"]))}</text>')
    for l in lv:
        y = Y(float(l["price"]))
        o.append(f'<line x1="{L}" x2="{R}" y1="{y:.1f}" y2="{y:.1f}" class="elvl"/>'
                 f'<text x="{R + 4}" y="{y + 3:.1f}" class="elv">{html.escape(l.get("tag") or l["id"])} {_sp(float(l["price"]))}</text>')
    o.append(f'<g clip-path="url(#clip-{cls})">')
    for i, (_, r) in enumerate(d.iterrows()):
        c = "eup" if r["close"] >= r["open"] else "edn"
        yt, yb = Y(max(r["open"], r["close"])), Y(min(r["open"], r["close"]))
        o.append(f'<line x1="{X(i):.1f}" x2="{X(i):.1f}" y1="{Y(r["high"]):.1f}" y2="{Y(r["low"]):.1f}" class="{c}"/>'
                 f'<rect x="{X(i) - sw * .35:.1f}" y="{yt:.1f}" width="{max(sw * .7, .8):.1f}" '
                 f'height="{max(yb - yt, 1):.1f}" class="{c}f"/>')
    o.append("</g>")
    return o, X, Y, nb, fut, last, R


MIN_TRIGGER_PCT = 5.0        # entrée retirée sous ce % de déclenchement (Gauthier, 15/12)


def _pct(v) -> float:
    """« 25 % » / 25 / "25" → 25.0 (0 si illisible)."""
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(v if v is not None else ""))
    return float(m.group(0).replace(",", ".")) if m else 0.0


def scenario_probs(forecast: dict | None) -> dict[str, float]:
    """Probabilité totale (en %) de chaque scénario de la prospective, lue dans `prob`."""
    return {str(sc.get("id", "")): _pct(sc.get("prob")) for sc in (forecast or {}).get("scenarios", [])}


def resolve_auto(notes: dict, last: float, when=None) -> dict:
    """Matrices de scénarios « auto » (16/12) : pour chaque scénario marqué « auto » dans
    `scenarios` d'une entrée — ou tous les scénarios si la matrice vaut « auto » — l'issue est lue
    sur le trajet (`entry_on_path`) : cible touchée avant le stop = « ok » (la position est soldée,
    même si le prix revient ensuite), stop d'abord = « stop », jamais atteinte = « na », ni l'un ni
    l'autre à l'horizon = « stop » (prudence). Le détail (« déclenchée le…, cible atteinte le… »)
    complète `scen_notes`. Les statuts écrits à la main restent prioritaires : ils servent aux
    conditions que le trajet ne voit pas (volume sec, spring repris)."""
    en, fc = notes.get("entries") or {}, notes.get("forecast") or {}
    scs = {str(sc.get("id")): sc for sc in fc.get("scenarios", [])}
    if not en.get("setups") or not scs:
        return notes
    out = []
    for st in en["setups"]:
        m = st.get("scenarios")
        if m == "auto":
            m = {sid: "auto" for sid in scs}
        if not isinstance(m, dict) or "auto" not in m.values() or not all(k in st for k in ("entry", "stop", "target")):
            out.append(st)
            continue
        m, notes_sc = dict(m), dict(st.get("scen_notes") or {})
        for sid, v in list(m.items()):
            if v != "auto" or sid not in scs:
                continue
            pts = scs[sid].get("points", [])
            dense = _densify([(0.0, last)] + [(float(p[0]), float(p[1])) for p in pts])
            r = entry_on_path(st, dense, (st.get("scen_at") or {}).get(sid))
            m[sid] = {"ok": "ok", "stop": "stop", "open": "stop", "none": "na"}[r["status"]]
            if when and sid not in notes_sc and r["status"] != "none":
                # (21/12) message construit pour le seul statut lu : « open » n'a pas de bougie
                # de sortie (r["hit"] vaut None), l'évaluer d'avance faisait planter la page
                st_ = r["status"]
                end = ("ni cible ni stop à l'horizon" if st_ == "open" else
                       f'cible atteinte le {when(r["hit"])} (position soldée)' if st_ == "ok" else
                       f'stop touché le {when(r["hit"])}')
                notes_sc[sid] = f'déclenchée le {when(r["k0"])}, ' + end
        out.append({**st, "scenarios": m, "scen_notes": notes_sc})
    return {**notes, "entries": {**en, "setups": out}}


def entry_stats(st: dict, probs: dict[str, float]) -> dict | None:
    """Probabilités d'une entrée calculées depuis sa matrice de scénarios (fiche validée le 15/12).

    `st["scenarios"]` = {ID: "ok" | "stop" | "na" | [statut, part] | {"ok": part, "stop": part}} ;
    `part` = fraction du scénario concernée (B à moitié : ["stop", 0.5]). Clé `autres` :
    [statut, %] pour une masse hors des trajets dessinés (ex. test sec du SC dans D, 3 %).
    Déclenchement = somme des parts ; réussite = part « ok » / déclenchement ;
    espérance = réussite × R − (1 − réussite), R = |cible − entrée| / |stop − entrée|.
    None si l'entrée n'a pas de matrice (ancien format)."""
    m = st.get("scenarios")
    if not isinstance(m, dict):
        return None
    ok = stop = 0.0
    for k, v in m.items():
        base = 1.0 if k == "autres" else probs.get(k, 0.0)
        if isinstance(v, dict):
            parts = [(a, float(b)) for a, b in v.items()]
        elif isinstance(v, (list, tuple)):
            parts = [(v[0], float(v[1]))]
        else:
            parts = [(v, 1.0 if k != "autres" else 0.0)]
        for status, w in parts:
            if status == "ok":
                ok += base * w
            elif status == "stop":
                stop += base * w
    trig = ok + stop
    r = abs(float(st["target"]) - float(st["entry"])) / abs(float(st["stop"]) - float(st["entry"]))
    win = ok / trig if trig else 0.0
    return dict(trig=trig, win=win, ev=win * r - (1 - win), r=r)


def split_setups(notes: dict) -> tuple[list[dict], list[tuple[dict, dict]]]:
    """(entrées gardées, entrées retirées avec leurs stats) : une entrée à matrice de scénarios
    dont le déclenchement calculé est sous `MIN_TRIGGER_PCT` est retirée de la page, du graphe et
    du code d'alertes (15/12)."""
    en = notes.get("entries") or {}
    probs = scenario_probs(notes.get("forecast"))
    kept, removed = [], []
    for st in en.get("setups", []):
        stt = entry_stats(st, probs)
        if stt is not None and stt["trig"] < MIN_TRIGGER_PCT:
            removed.append((st, stt))
        else:
            kept.append(st)
    return kept, removed


def _r_txt(x: float) -> str:
    return f"{x:.2f}".replace(".", ",") + " R"


def _ev_txt(x: float) -> str:
    return ("+" if x >= 0 else "−") + f"{abs(x):.1f}".replace(".", ",") + " R"


def _vclass(verdict: str) -> str:
    v = str(verdict).upper()
    return "v-ok" if v.startswith("VERT") else "v-amb" if v.startswith("ORANGE") else "v-no" if v.startswith("ROUGE") else "v-pend"


def entry_cards(notes: dict, refs: dict[str, dict]) -> str:
    """Fiches d'entrée standardisées (validées par Gauthier le 15/12) : tableau comparatif, puis une
    fiche par entrée (bandeau de 7 chiffres, matrice des scénarios cliquable, niveau d'entrée / stop /
    cible justifiés, gestion, onglets du `body`), shorts puis longs ; entrées retirées (< 5 %) nommées."""
    en = notes.get("entries") or {}
    probs = scenario_probs(notes.get("forecast"))
    kept, removed = split_setups(notes)
    removed += [(st, entry_stats(st, probs)) for st in en.get("_removed", [])]
    rows = [(st, entry_stats(st, probs)) for st in kept]
    if not rows or any(stt is None for _, stt in rows):
        return ""
    rows.sort(key=lambda q: q[0].get("side") != "short")            # shorts d'abord (14/12)
    e = html.escape
    o = ['<div class="efiche"><div class="scroll"><table class="ecmp"><thead><tr><th>Entrée</th><th>Prix</th>'
         '<th>R</th><th>Verdict</th><th>Décl.</th><th>Réussite</th><th>Espérance</th>'
         '</tr></thead><tbody>']
    for st, x in rows:
        o.append(f'<tr><td><button class="ref tx" data-eref="{e(st["id"])}"><b>{e(st["id"])}</b></button>'
                 f'</td><td>{_sp(st["entry"])}</td><td>{_r_txt(x["r"])}</td>'
                 f'<td class="{_vclass(st.get("verdict", ""))}">{e(st.get("verdict", "").upper())}</td>'
                 f'<td><b>{x["trig"]:.0f} %</b></td><td><b>{x["win"] * 100:.0f} %</b></td>'
                 f'<td class="{"pos" if x["ev"] >= 0 else "neg"}">{_ev_txt(x["ev"])}</td></tr>')
    o.append('</tbody></table></div>')
    o.append('<p class="eleg">Scénarios : <span class="chip c-ok">réussit</span><span class="chip c-no">échoue (stop)</span>'
             '<span class="chip c-na">ne déclenche pas</span> · déclenchement = somme des scénarios colorés ; '
             'réussite = part verte ; espérance = réussite × R − échec. Appréciations, non mesurées.</p>')
    group = None
    for st, x in rows:
        if st.get("side") != group:
            group = st.get("side")
            o.append(f'<div class="egrp">{"Shorts" if group == "short" else "Longs"}</div>')
        risk, be, part = _risk_marks(st["side"], float(st["entry"]), float(st["stop"]))
        m = st.get("scenarios", {})
        chips = []
        for sid, p in probs.items():
            v = m.get(sid, "na")
            if isinstance(v, dict):
                cls = "c-mix"
                extra = " · ".join(f'{"réussit" if a == "ok" else "stop"} {b * 100:.0f} %' for a, b in v.items())
                extra = f" ({extra})"
            else:
                status, w = (v[0], float(v[1])) if isinstance(v, (list, tuple)) else (v, 1.0)
                cls = {"ok": "c-ok", "stop": "c-no"}.get(status, "c-na")
                extra = f" (× {w * 100:.0f} %)" if status in ("ok", "stop") and w < 1 else ""
            chips.append(f'<button class="chip {cls}" data-scref="{e(sid)}">{e(sid)} {p:.0f} %{e(extra)}</button>')
        if "autres" in m:
            a = m["autres"]
            chips.append(f'<span class="chip {"c-ok" if a[0] == "ok" else "c-no"}">hors trajets {float(a[1]):.0f} %</span>')
        notes_sc = st.get("scen_notes") or {}
        detail = (" ; ".join(f"<b>{e(k)}</b> : {e(v)}" for k, v in notes_sc.items()))
        verd = " · ".join(x for x in (" ".join(y for y in (st.get("verdict", "").upper(), st.get("score", "")) if y),
                                      st.get("why_red", "")) if x)
        o.append(f'<div class="cell ecard"><div class="ch"><span class="anc" id="anc-{e(st["id"])}"></span>'
                 f'{e(st["id"])} · {e(st.get("name", ""))}</div>'
                 f'<span class="evd {_vclass(st.get("verdict", ""))}">{e(verd)}</span>'
                 f'<div class="band"><div class="t"><span>Entrée</span><b>{_sp(st["entry"])}</b></div>'
                 f'<div class="t"><span>Stop</span><b>{_sp(st["stop"])}</b></div>'
                 f'<div class="t"><span>Cible</span><b>{_sp(st["target"])}</b></div>'
                 f'<div class="t"><span>Gain / risque</span><b>{_r_txt(x["r"])}</b></div>'
                 f'<div class="t hi"><span>Déclenchement</span><b>{x["trig"]:.0f} %</b></div>'
                 f'<div class="t hi"><span>Réussite</span><b>{x["win"] * 100:.0f} %</b></div>'
                 f'<div class="t hi"><span>Espérance</span><b class="{"pos" if x["ev"] >= 0 else "neg"}">{_ev_txt(x["ev"])}</b></div></div>'
                 f'<div class="sc">{"".join(chips)}</div>'
                 + (f'<p class="scd">{detail}</p>' if detail else "")
                 + '<dl class="edl">'
                 f'<dt>Niveau d\'entrée</dt><dd><b>{_sp(st["entry"])}</b> : {render_inline(st.get("entry_why", ""), refs)}</dd>'
                 f'<dt>Stop</dt><dd><b>{_sp(st["stop"])}</b> : {render_inline(st.get("stop_why", ""), refs)}</dd>'
                 f'<dt>Cible</dt><dd><b>{_sp(st["target"])}</b> : {render_inline(st.get("target_why", ""), refs)}</dd>'
                 f'<dt>Gestion</dt><dd>point mort <b>{_sp(be)}</b> (+1 R) · partiel <b>{_sp(part)}</b> (+2 R)'
                 + (f' · couper sur {render_inline(st["cut"], refs)}' if st.get("cut") else "") + '</dd></dl>'
                 + (render_text(st["body"], refs) if st.get("body") else "") + '</div>')
    if removed:
        o.append('<p class="erem">Retirées (déclenchement sous 5 %) : '
                 + " ; ".join(f'{e(st["id"])}, {e(st.get("name", "")[:1].lower() + st.get("name", "")[1:])} ({x["trig"]:.0f} %)' for st, x in removed)
                 + ".</p>")
    o.append('</div>')
    return "".join(o)


def render_inline(s: str, refs: dict[str, dict]) -> str:
    """Une ligne de texte des notes (gras, références) sans paragraphe englobant."""
    h = render_text(s, refs)
    return re.sub(r"^<p>(.*)</p>$", r"\1", h.strip(), flags=re.S)


def entries_slot(entries: dict | None, df: pd.DataFrame, levels: dict[str, dict],
                 notes: dict | None = None, refs: dict | None = None) -> str:
    """Ligne `[[entries]]` : bouton qui trace les entrées sur le graphe principal (13/12), puis, si
    les entrées ont une matrice de scénarios, les fiches standardisées (`entry_cards`, 15/12).
    `"figure": true` dans `entries` remet la figure statique (`entries_svg`)."""
    if not entries or not entries.get("setups"):
        return ""
    if entries.get("figure"):
        return entries_svg(entries, df, levels)
    btn = ('<div class="entriesfig"><button class="bigbtn" data-mode="entries">'
           'Afficher les entrées sur le graphe principal</button></div>')
    return btn + (entry_cards(notes, refs or {}) if notes else "")


def entries_svg(entries: dict | None, df: pd.DataFrame, levels: dict[str, dict]) -> str:
    """Graphe des entrées possibles (ligne `[[entries]]`, section « Entrées possibles »).

    `entries` = {"bars": 60, "fut": 20, "caption": "…",
                 "levels": ["N3", "N4", …],                         # IDs des niveaux à tracer
                 "bands": [{"lo": 50642, "hi": 51100, "label": "Zone UT"}],
                 "setups": [{"id": "S1", "side": "short", "entry": 50900, "stop": 51700,
                             "target": 48767, "verdict": "VERT", "score": "9/9", "r": "2,67 R",
                             "target_label": "N3", "path": [[4, 48600], [8, 50950], [17, 48767]]}]}
    Dernières `bars` bougies, puis une zone « hypothèses » de `fut` bougies. Chaque entrée :
    boîte risque (entrée → stop, rouge) et gain (entrée → cible, vert), point mort (+1 R) et
    partiel (+2 R) en pointillés, étiquette « ID SENS prix · verdict note · R ». `path` = trajet
    supposé (décalage en bougies depuis la dernière, prix), dessiné en flèche noire depuis le
    dernier cours. Seules les entrées des notes sont tracées (les rouges n'y sont pas mises)."""
    if not entries or not entries.get("setups"):
        return ""
    setups = [st for st in entries["setups"] if not st.get("main_only")]   # rouges : graphe principal seul
    if not setups:
        return ""
    extra = [float(st[k]) for st in setups for k in ("entry", "stop", "target")]
    o, X, Y, nb, fut, last, R = _mini_chart(df, entries, levels, extra, 60, 20, 440,
                                            "entries", "Entrées possibles")
    xs, xe = X(nb - 1 + fut * 0.32), R - 2
    for st in setups:
        side = st["side"]
        sh = side == "short"
        e, s_, t = float(st["entry"]), float(st["stop"]), float(st["target"])
        _, be, part = _risk_marks(side, e, s_)
        rect = lambda a, b_, cls: (f'<rect x="{xs:.1f}" y="{Y(max(a, b_)):.1f}" width="{xe - xs:.1f}" '
                                   f'height="{abs(Y(a) - Y(b_)):.1f}" class="{cls}"/>')
        hl = lambda v, cls: f'<line x1="{xs:.1f}" x2="{xe:.1f}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="{cls}"/>'
        tx = lambda v, dy, txt, cls, anc="end", x=None: (
            f'<text x="{(xe - 3) if x is None else x:.1f}" y="{Y(v) + dy:.1f}" class="{cls}" '
            f'text-anchor="{anc}">{html.escape(txt)}</text>')
        o.append(f'<g class="eset" data-id="{html.escape(st.get("id", ""))}">')
        o += [rect(e, s_, "erisk"), rect(e, t, "erew"), hl(e, "eent"), hl(s_, "estop"),
              hl(t, "etgt"), hl(be, "emark"), hl(part, "emark")]
        head = f'{st.get("id", "")} {"SHORT" if sh else "LONG"} {_sp(e)}'.strip()
        verd = " · ".join(x for x in (f'{st.get("verdict", "")} {st.get("score", "")}'.strip(), st.get("r", "")) if x)
        o += [tx(e, -15 if sh else 13, head, "ehead"), tx(e, -4 if sh else 24, verd, "everd"),
              tx(s_, -3 if sh else 10, f"stop {_sp(s_)}", "estopt"),
              tx(t, 10 if sh else -3, f'cible {_lv_tag(levels, st.get("target_label", ""))} {_sp(t)}'.replace("  ", " "), "etgtt"),
              tx(be, -2, f"point mort {_sp(be)}", "emarkt", "start", xs + 3),
              tx(part, -2, f"partiel {_sp(part)}", "emarkt", "start", xs + 3)]
        pts = [(X(nb - 1), Y(last))] + [(X(nb - 1 + float(k)), Y(float(v))) for k, v in st.get("path", [])]
        if len(pts) > 1:
            o.append(f'<path d="{_smooth_path(pts)}" class="epath" marker-end="url(#arr-entries)"/>')
        o.append("</g>")
    o.append(f'<text x="{X(nb - 1) - 4:.1f}" y="{Y(last) - 6:.1f}" class="elast" text-anchor="end">{_sp(last)}</text>')
    o.append("</svg>")
    cap = entries.get("caption")
    return (f'<figure class="macrofig entriesfig">{"".join(o)}'
            + (f"<figcaption>{html.escape(cap)}</figcaption>" if cap else "")
            + '<button class="bigbtn" data-mode="entries">Voir en grand sur le graphe principal</button></figure>')


def scenario_button_label(sc: dict, fc: dict) -> str:
    """Libellé du bouton d'un scénario (`legend`). Pour un sous-scénario (famille d'au moins deux
    membres), le % affiché est la probabilité **sachant la famille** (D1 sachant D = prob D1 /
    somme des prob de D ; Gauthier, 16/12) : « D1 30 % LPSY tient » → « D1 46 % LPSY tient ». Le
    bouton de famille garde la probabilité totale."""
    sid = str(sc.get("id", ""))
    lab = sc.get("legend") or " ".join(x for x in (sid, sc.get("label", ""), sc.get("prob", "")) if x)
    mates = [m for m in fc.get("scenarios", []) if str(m.get("id", ""))[:1] == sid[:1]]
    total = sum(_pct(m.get("prob")) for m in mates)
    if len(mates) < 2 or not total or not _pct(sc.get("prob")):
        return lab
    cond = f"{_pct(sc.get('prob')) / total * 100:.0f} %"
    new, n = re.subn(rf"^({re.escape(sid)}\s+)\d+(?:[.,]\d+)?\s*%", rf"\g<1>{cond}", lab)
    return new if n else f"{sid} {cond} · {lab}"


def _families(fc) -> list[dict]:
    """Familles de scénarios (même 1re lettre : D1, D2… → D), dans l'ordre d'apparition, avec
    leur libellé (`forecast.families` = {"D": "D 70 % redistrib."}, à défaut la lettre). Seules
    les familles d'au moins deux scénarios ont un bouton propre (15/12)."""
    fams: dict[str, list[str]] = {}
    for sc in fc.get("scenarios", []):
        sid = str(sc.get("id", ""))
        fams.setdefault(sid[:1], []).append(sid)
    names = fc.get("families", {}) or {}
    return [dict(id=f, name=names.get(f, f), members=m) for f, m in fams.items() if len(m) > 1]


def forecast_svg(fc: dict | None, df: pd.DataFrame, levels: dict[str, dict]) -> str:
    """Graphe de prospective Wyckoff (ligne `[[forecast]]`, section « Prospective »).

    `fc` = {"bars": 36, "fut": 60, "caption": "…", "levels": [IDs], "bands": [...],
            "marks": [{"at": 18, "label": "2× Phase A"}],               # repères de timing
            "scenarios": [{"id": "A", "label": "Redistribution", "style": "dash",
                           "points": [[6, 48300, "LPSY ?"], [18, 42000, "ST-B"], …]}]}
    Plusieurs trajets supposés depuis le dernier cours (décalage en bougies, prix, étiquette
    Wyckoff facultative), chacun avec son style de trait (`solid` / `dash` / `dot` / `long`) et
    sa lettre au bout ; repères verticaux de timing dans la zone d'hypothèses. Toutes les flèches
    sont noires : le style les distingue, pas la couleur."""
    if not fc or not fc.get("scenarios"):
        return ""
    sc = fc["scenarios"]
    extra = [float(p[1]) for s in sc for p in s.get("points", [])]
    o, X, Y, nb, fut, last, R = _mini_chart(df, fc, levels, extra, 36, 60, 470,
                                            "forecast", "Scénarios Wyckoff")
    for m in fc.get("marks", []):
        x = X(nb - 1 + float(m["at"]))
        o.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="24" y2="436" class="fmark"/>'
                 f'<text x="{x + 2:.1f}" y="40" class="eax">{html.escape(m.get("label", ""))}</text>')
    # affiché par défaut : la famille du premier scénario (même lettre : D1, D2…), les autres
    # via la légende (13/12)
    # à l'ouverture : le premier scénario seul (D1 ; Gauthier, 15/12) ; les autres via la légende
    shown = [i == 0 for i in range(len(sc))]
    for i, s in enumerate(sc):
        pts = [(X(nb - 1), Y(last))] + [(X(nb - 1 + float(p[0])), Y(float(p[1]))) for p in s["points"]]
        o.append(f'<g class="fsc{"" if shown[i] else " off"}" data-id="{html.escape(s.get("id", ""))}">'
                 f'<path d="{_smooth_path(pts)}" class="fpath f-{_scenario_style(s)}" '
                 f'marker-end="url(#arr-forecast)"/>')
        for k, ((x, y), p) in enumerate(zip(pts[1:], s["points"]), start=1):
            if len(p) > 2 and p[2]:
                nxt = pts[k + 1][1] if k + 1 < len(pts) else y
                up = y <= pts[k - 1][1] and y <= nxt          # sommet local (y SVG inversé)
                o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" class="fdot"/>'
                         f'<text x="{x:.1f}" y="{y - 6 if up else y + 12:.1f}" class="flab" '
                         f'text-anchor="middle">{html.escape(str(p[2]))}</text>')
        ex, ey = pts[-1]
        tag = " ".join(x for x in (s.get("id", ""), s.get("prob", "")) if x)
        o.append(f'<text x="{min(ex + 5, R + 2):.1f}" y="{ey + 4:.1f}" class="fid">{html.escape(tag)}</text></g>')
    o.append(f'<text x="{X(nb - 1) - 4:.1f}" y="{Y(last) - 6:.1f}" class="elast" text-anchor="end">{_sp(last)}</text>')
    o.append("</svg>")
    cap = fc.get("caption")
    # légende au-dessus du graphe : un bouton par famille (D, A…) puis par scénario ; un clic
    # n'affiche que ce scénario (ou cette famille). Par défaut : la famille du premier (15/12).
    fams = {f["id"]: f for f in _families(fc)}
    first_sel = str(sc[0].get("id", ""))
    # (17/12) une ligne par famille ; un scénario seul (B) en gras, comme les familles, pour
    # comparer d'un coup d'œil les probabilités des scénarios principaux
    leg, seen_f, last_g = [], set(), None
    for s in sc:
        sid = str(s.get("id", "")); f = sid[:1]
        grp = f if f in fams else "solo:" + sid
        if last_g is not None and grp != last_g:
            leg.append('<span class="lgbr"></span>')
        last_g = grp
        if f in fams and f not in seen_f:
            seen_f.add(f)
            leg.append(f'<button class="ffam{" on" if first_sel == "fam:" + f else ""}" data-ffam="{html.escape(f)}" '
                       f'data-members="{html.escape(" ".join(fams[f]["members"]))}">{html.escape(fams[f]["name"])}</button>')
        cls = " ".join(c for c in ("on" if first_sel == sid else "", "" if f in fams else "ffam") if c)
        leg.append(f'<button data-fsc="{html.escape(sid)}"{f" class=\"{cls}\"" if cls else ""}>'
                   f'{html.escape(scenario_button_label(s, fc))}</button>')
    leg = "".join(leg)
    return (f'<figure class="macrofig forecastfig"><div class="fclegend">{leg}</div>{"".join(o)}'
            + (f"<figcaption>{html.escape(cap)}</figcaption>" if cap else "")
            + '<button class="bigbtn" data-mode="forecast">Voir en grand sur le graphe principal</button></figure>')


# Acronymes Wyckoff connus : ils ne sont PAS développés sur la page (Gauthier les connaît).
# Seuls les libellés maison (BB, T1, ABS…) reçoivent un `full` + un `naming` dans les notes.
# Table gardée pour `_full_name` (utilitaire, ex. vérifier qu'un id est un événement Wyckoff).
ACRONYMS = {
    "SC": "Selling Climax (climax de vente)", "BC": "Buying Climax (climax d'achat)",
    "AR": "Automatic Rally / Reaction (réaction automatique)", "ST": "Secondary Test (test secondaire)",
    "SOS": "Sign of Strength (signe de force)", "SOW": "Sign of Weakness (signe de faiblesse)",
    "LPS": "Last Point of Support (dernier point de support)",
    "LPSY": "Last Point of Supply (dernier point d'offre)",
    "UTAD": "Upthrust After Distribution (fausse cassure haussière de fin de distribution)",
    "UT": "Upthrust (fausse cassure haussière)", "SPRING": "Spring (fausse cassure baissière)",
    "PS": "Preliminary Support (support préliminaire)", "PSY": "Preliminary Supply (offre préliminaire)",
    "JAC": "Jump Across the Creek (saut au-dessus de la résistance)",
    "BUEC": "Back-Up to the Edge of the Creek (retour sur la résistance franchie)",
}


def _full_name(e: dict) -> str:
    """Nom complet d'un événement : `full` des notes, sinon via `theory_of` ou le nom."""
    if e.get("full"):
        return e["full"]
    for key in (e.get("theory_of"), e.get("name"), e.get("id")):
        k = re.sub(r"[^A-Z]", "", re.split(r"[\s\-(/]", (key or "").upper().strip() or "_")[0])
        if k in ACRONYMS:
            return ACRONYMS[k]
    return ""


def _auto_text(bias: str, levels: list[dict], events: list[dict]) -> str:
    if not events:
        return "Aucune structure détectée sur la fenêtre — ajoute des `notes` pour annoter."
    lines = [f"### Structure détectée : {bias}"]
    ids = {lv["id"] for lv in levels}
    if {"BH", "BB"} <= ids:
        lines.append("Plage bornée par {BH} et {BB}.")
    lines.append("")
    for e in events:
        lines.append(f"- {{{e['id']}}} {e['label']} — {e['why']}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Rendu HTML
# --------------------------------------------------------------------------- #
def build_interactive_html(symbol: str, timeframe: str, df: pd.DataFrame, out_path: str,
                           struct: WindowStructure | None = None, notes: dict | None = None,
                           oi_ohlc: pd.DataFrame | None = None, tz_hours: int | None = None,
                           tz_label: str | None = None, ema_frames: dict[str, pd.Series] | None = None) -> str:
    """Écrit la page interactive autonome (librairie inlinée) et renvoie son chemin."""
    model = build_model(symbol, timeframe, df, struct, notes, oi_ohlc, tz_hours, tz_label, ema_frames=ema_frames)
    payload = json.dumps(model, ensure_ascii=False).replace("</", "<\\/")
    lib = _VENDOR.read_text(encoding="utf-8")
    page = (_TEMPLATE.replace("__TITLE__", html.escape(model.get("page_title") or model["title"]))
            .replace("__LIB__", lib).replace("__DATA__", payload))
    Path(out_path).write_text(page, encoding="utf-8")
    return out_path


_TEMPLATE = r"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="claude:search" content="Analyse Wyckoff interactive : graphe en chandeliers relié au texte, avec niveaux, scénarios, entrées possibles et couches à afficher ou masquer.">
<style>
:root{
  --bg:#ffffff; --panel:#f6f7f9; --text:#16181d; --muted:#626a76; --border:#dfe2e7;
  --grid:#eef0f3; --up:#26a69a; --down:#ef5350; --volma:#6b7280; --hl:rgba(59,130,246,.10);
}
/* Clair (fond blanc) par défaut, même si l'OS est en sombre (préférence Gauthier) ;
   le sombre n'est appliqué que via le bouton ◐ (data-theme="dark"). */
:root[data-theme="dark"]{
  --bg:#131722; --panel:#1a1f2b; --text:#d8dbe2; --muted:#8b93a1; --border:#2a3040;
  --grid:#1f2533; --volma:#9aa3b2; --hl:rgba(59,130,246,.18); color-scheme:dark;
}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--bg);color:var(--text);
  font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
.app{display:grid;grid-template-columns:minmax(0,1fr) 560px;height:100vh}
.chartcol{position:relative;display:flex;flex-direction:column;min-width:0}
header{display:flex;gap:12px;align-items:baseline;flex-wrap:wrap;padding:10px 14px;
  border-bottom:1px solid var(--border)}
header h1{font-size:15px;margin:0}
header .meta{color:var(--muted);font-size:12px}
header .tools{margin-left:auto;display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}
header button{background:var(--panel);color:var(--text);border:1px solid var(--border);
  border-radius:6px;padding:3px 9px;font-size:12px;cursor:pointer}
header button.fresh{color:#d32f2f;border-color:#d32f2f;font-weight:600}
header button:focus-visible,#nav button:focus-visible,.ref:focus-visible{outline:2px solid var(--muted);outline-offset:1px}
#chartwrap{position:relative;flex:1;min-height:420px}
#chart{position:absolute;inset:0}
#overlay{position:absolute;inset:0;pointer-events:none;z-index:3}
#legend{position:absolute;left:10px;top:6px;z-index:4;font-size:12px;color:var(--muted);
  pointer-events:none;font-variant-numeric:tabular-nums}
#legend b{color:var(--text);font-weight:600}
#sclegend{display:flex;flex-wrap:wrap;gap:4px;padding:4px 14px 6px;border-bottom:1px solid var(--border)}
#sclegend button.fam{font-weight:600}
#sclegend .lgbr,.fclegend .lgbr{flex-basis:100%;height:0}
#sclegend .lgsep{color:var(--muted);font-size:12px;align-self:center;margin-left:6px}
#sclegend button{background:var(--panel);color:var(--text);border:1px solid var(--border);border-radius:5px;padding:2px 8px;font-size:12px;cursor:pointer}
#sclegend button.off{opacity:.45;text-decoration:line-through}
#sclegend button.on{background:var(--hl);border-color:var(--muted)}
aside{border-left:1px solid var(--border);background:var(--panel);overflow-y:auto;padding:4px 16px 24px}
#foot~.tailspace{margin-bottom:60vh}
aside h2{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);
  margin:18px 0 6px}
.text h3{font-size:17px;line-height:1.3;margin:20px 0 8px;padding-top:10px;border-top:1px solid var(--border)}
.text{font-size:13px}
.text p,.text li{margin:4px 0}
.text ul{padding-left:18px;margin:4px 0}
table{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}
th{text-align:left;color:var(--muted);font-weight:500;padding:4px 4px;border-bottom:1px solid var(--border)}
td{padding:5px 4px;border-bottom:1px solid var(--border);vertical-align:top}
tr.row{cursor:pointer}
tr.row:hover, tr.row.on{background:var(--hl)}
#events tr.row,#levels tr.row{scroll-margin-top:52px}
tr.row.flash td{background:var(--hl);box-shadow:inset 0 0 0 1px var(--muted)}
.text li.flash,.text p.flash{background:var(--hl);box-shadow:0 0 0 4px var(--hl);border-radius:4px}
#chart{cursor:crosshair}
td.num{text-align:right;white-space:nowrap}
td.why{color:var(--muted);font-size:12px}
details{font-size:12px;color:var(--muted);margin-top:3px}
summary{cursor:pointer}
.ref{display:inline-flex;align-items:center;border:1px solid var(--border);
  background:var(--panel);color:var(--text);border-radius:5px;text-decoration:underline dotted;
  padding:0 6px;margin:0 1px;font:600 12.5px/1.6 inherit;cursor:pointer;white-space:nowrap}
.ref:hover,.ref.on{background:var(--hl);border-color:var(--muted)}
/* références dans le texte : discrètes (13/12) */
.ref.tx{display:inline;border:0;background:none;padding:0;margin:0;font:inherit;color:inherit;
  text-decoration:underline dotted;text-underline-offset:3px;text-decoration-color:var(--muted);border-radius:3px}
.ref.tx:hover,.ref.tx.on{background:var(--hl)}
.hint{color:var(--muted);font-size:12px;margin:8px 0 0}
#nav{position:sticky;top:0;z-index:6;display:flex;flex-wrap:wrap;gap:4px;padding:8px 0;
  background:var(--panel);border-bottom:1px solid var(--border)}
#nav button{background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:5px;
  padding:2px 8px;font-size:12px;cursor:pointer}
#nav button.on{border-color:var(--muted);background:var(--hl)}
#sub{color:var(--muted);font-size:12.5px;margin:10px 0 0}
.text h3{scroll-margin-top:var(--navh,110px)}
.text li,.text p,.text .anc{scroll-margin-top:var(--navh,110px)}
.text .anc{display:inline-block;width:0;height:1em;vertical-align:top}
.slot{margin:6px 0 10px;overflow-x:auto}
.tfsw{display:inline-flex}
.tfsw[hidden]{display:none}
.tfsw button{border-radius:0;font-weight:600}
.tfsw button:first-child{border-radius:6px 0 0 6px}
.tfsw button:last-child{border-radius:0 6px 6px 0;margin-left:-1px}
#events tr.evgrp td{font-weight:600;color:var(--muted);padding-top:10px}
table.suivi{border-collapse:collapse;font-size:12.5px;margin:4px 0 8px}table.suivi td,table.suivi th{padding:3px 8px;border-bottom:1px solid var(--border);text-align:left}table.suivi tr.sfam td{background:var(--panel)}table.keys td{vertical-align:top}table.keys tr[data-key]{cursor:pointer}table.keys tr[data-key]:hover,table.keys tr.on{background:var(--hl)}table.keys tr.on td:first-child{box-shadow:inset 3px 0 #f57c00}table.keys button{border:0;background:none;padding:0;font:inherit;font-weight:650;color:inherit;text-align:left;cursor:pointer;text-decoration:underline dotted;text-underline-offset:3px}
.macrofig{margin:8px 0 12px;padding:8px 8px 6px;border:1px solid var(--border);border-radius:10px;background:var(--bg)}
.macrofig figcaption{font-size:11.5px;color:var(--muted);margin-top:2px}
svg.macro{width:100%;height:auto;display:block}
svg.macro .mup{stroke:var(--up);stroke-width:2.2}
svg.macro .mdn{stroke:var(--down);stroke-width:2.2}
svg.macro .mline{stroke:var(--muted);stroke-width:1;stroke-dasharray:3 3}
svg.macro .mpt{fill:var(--text)}
svg.macro .mnow{fill:var(--bg);stroke:var(--text);stroke-width:2}
svg.macro .mtxt{fill:var(--text);font-size:10.5px;font-weight:600}
svg.macro .mdate,svg.macro .mlab{fill:var(--muted);font-size:9.5px}
td.vd{font-weight:400}
/* verdicts : couleur selon le verdict, sans gras (13/12) */
.v-ok{color:var(--up)}.v-amb{color:#b7791f}.v-no{color:var(--down)}.v-pend{color:var(--muted)}
td.why .full{display:block;color:var(--text);font-weight:600;margin-bottom:2px}
td.why .vd-m{display:none}
.figttl{font-size:12px;font-weight:600;color:var(--text);margin:0 0 2px}
svg.phase{width:100%;height:auto;display:block}
svg.phase .pband0{fill:var(--hl)}
svg.phase .pband1{fill:var(--grid)}
svg.phase .ptag{fill:var(--muted);font-size:10.5px;font-weight:700}
svg.phase .mup{stroke:var(--up);stroke-width:2.2}
svg.phase .mdn{stroke:var(--down);stroke-width:2.2}
svg.phase .mline{stroke:var(--muted);stroke-width:1;stroke-dasharray:3 3}
svg.phase .mpt{fill:var(--text)}
svg.phase .mnow{fill:var(--bg);stroke:var(--text);stroke-width:2}
svg.phase .mtxt{fill:var(--text);font-size:10px;font-weight:600}
svg.phase .mdate{fill:var(--muted);font-size:9px}
svg.phase .mprice{fill:var(--muted);font-size:9.5px;font-variant-numeric:tabular-nums}
svg.entries,svg.forecast{width:100%;height:auto;display:block;font-variant-numeric:tabular-nums}
svg.entries .egrid,svg.forecast .egrid{stroke:var(--grid)}
svg.entries .eax,svg.forecast .eax{fill:var(--muted);font-size:9.5px}
svg.entries .efut,svg.forecast .efut{fill:var(--panel)}
svg.entries .enow,svg.forecast .enow{stroke:var(--muted);stroke-dasharray:2 3}
svg.entries .eband,svg.forecast .eband{fill:rgba(239,83,80,.10)}
svg.entries .elvl,svg.forecast .elvl{stroke:var(--muted);stroke-dasharray:3 3;stroke-width:.8}
svg.entries .elv,svg.forecast .elv{fill:var(--text);font-size:10px}
.eup{stroke:var(--up)} .eupf{fill:var(--up)} .edn{stroke:var(--down)} .ednf{fill:var(--down)}
svg.entries .erisk{fill:rgba(239,83,80,.16)} svg.entries .erew{fill:rgba(38,166,154,.16)}
svg.entries .eent{stroke:var(--text);stroke-width:1.2}
svg.entries .estop{stroke:var(--down);stroke-dasharray:4 3}
svg.entries .etgt{stroke:var(--up);stroke-dasharray:4 3}
svg.entries .emark{stroke:var(--muted);stroke-dasharray:1 3}
svg.entries .ehead{fill:var(--text);font-size:10px}
svg.entries .everd{fill:var(--up);font-size:10px}
svg.entries .estopt{fill:var(--down);font-size:9.5px}
svg.entries .etgtt{fill:var(--up);font-size:9.5px}
svg.entries .emarkt{fill:var(--muted);font-size:9px}
svg.entries .epath{fill:none;stroke:var(--text);stroke-width:1.6;stroke-dasharray:6 4}
.earh{fill:var(--text)}
svg.entries .elast,svg.forecast .elast{fill:var(--text);font-size:10px}
svg.forecast .fpath{fill:none;stroke:var(--text);stroke-width:1}
svg.forecast g.fsc.off{display:none}
.fclegend{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 4px}
.fclegend button{background:var(--panel);color:var(--text);border:1px solid var(--border);border-radius:5px;padding:2px 8px;font-size:12px;cursor:pointer}
.fclegend button.off{opacity:.45;text-decoration:line-through}
.fclegend button.on{background:var(--hl);border-color:var(--muted)}
.fclegend button.ffam{font-weight:600}
svg.forecast .f-solid{stroke-dasharray:none} svg.forecast .f-dash{stroke-dasharray:6 4}
svg.forecast .f-dot{stroke-dasharray:1.5 3} svg.forecast .f-long{stroke-dasharray:12 4 2 4;stroke:var(--muted)}
svg.forecast .fdot{fill:var(--text)}
svg.forecast .flab{fill:var(--text);font-size:9px}
svg.forecast .fid{fill:var(--text);font-size:11px}
svg.forecast .fmark{stroke:var(--muted);stroke-dasharray:1 3}
.tvalerts{margin:8px 0 12px;padding:8px 10px;border:1px solid var(--border);border-radius:6px;background:var(--bg)}
.tvrow{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:6px}
.tvcopy{background:var(--panel);color:var(--text);border:1px solid var(--border);border-radius:6px;padding:4px 10px;font-size:12.5px;cursor:pointer}
.tvok{color:var(--up);font-size:12px}
.tvpanel{margin-bottom:8px;font-size:13px} .tvsel{margin:0 0 4px}
.tvall{background:none;border:0;color:var(--muted);font-size:12px;text-decoration:underline;cursor:pointer;padding:4px 6px}
.tvent{border-top:1px solid var(--border)} .tvent.on{background:var(--hl)}
.tvmain{display:flex;gap:7px;align-items:center;padding:7px 4px;cursor:pointer} .tvmain span{margin-left:auto;font-size:12px}
.tvalerts input{width:16px;height:16px;margin:0;flex:none}
.tvmore{padding:0 4px 8px 27px} .tvmore[hidden]{display:none}
.tvchips{display:flex;flex-wrap:wrap;gap:4px 14px} .tvchip{display:flex;gap:5px;align-items:center;font-size:12.5px;padding:4px 0;cursor:pointer}
.tvalerts .tvmore ol{margin:4px 0 0;padding-left:16px;color:var(--text)} .tvmore li.off{color:var(--muted);text-decoration:line-through}
.tvnote{font-size:12px;color:var(--muted);margin:6px 0 0}
.tvcode{display:block;margin:6px 0;padding:6px 8px;background:var(--panel);border-radius:4px;font-size:11.5px;word-break:break-all;user-select:all}
.tvhow{font-size:12px;color:var(--muted);margin:4px 0}
.tvalerts ol{font-size:12px;color:var(--muted);padding-left:18px;margin:4px 0}
.bigbtn{display:block;margin:6px 0 2px;background:var(--panel);color:var(--text);border:1px solid var(--border);border-radius:6px;padding:4px 10px;font-size:12px;cursor:pointer}
header button.on,header button[aria-pressed="true"]{background:var(--hl);border-color:var(--muted)}
details.fold{margin:4px 0 8px;border:none;background:transparent;padding:0}
details.fold>summary{cursor:pointer;color:var(--muted);font-weight:400;font-size:13px;padding:5px 0}
/* sections repliées : même titre que les sections visibles, en gris (13/12) */
details.fold.sec{margin:20px 0 8px;padding-top:10px;border-top:1px solid var(--border)}
details.fold.sec>summary{color:var(--muted)}
details.fold.sec>summary h3{display:inline;margin:0;padding:0;border:0;font-size:17px;color:var(--muted)}
/* sous-parties repliées d'une section (« ####+ », ex. tierces, note fractale) : petites (13/12) */
details.fold.sec.subsec{margin:4px 0 6px;padding-top:0;border-top:0}
details.fold.sec.subsec>summary h4{display:inline;margin:0;font-size:13px;font-weight:400;color:var(--muted)}
details.fold[open]>.foldbody{border-left:2px solid var(--border);padding-left:10px;margin-left:3px}
details.fold .foldbody{padding:0 0 6px}
details.fold.plain{border:none;background:transparent;padding:0;margin:2px 0 4px}
.vspace{height:14px}
/* posts externes (22/12) : texte d'origine et images, un clic agrandit */
.tw{border-top:1px solid var(--border);padding:8px 0 4px}.twh{color:var(--muted);font-size:12px}.twh b{color:var(--text)}
.tw.plan{background:rgba(224,62,62,.13);border:1px solid rgba(224,62,62,.45);border-radius:6px;padding:8px 10px;margin:8px 0}.twplan{color:#c62828;font-weight:600}:root[data-theme=dark] .twplan{color:#ff8a80}
.twh a{color:inherit}.tw blockquote{margin:6px 0;padding-left:10px;border-left:2px solid var(--border)}
.twimg{margin:8px 0}.twimg img{display:block;border:1px solid var(--border);border-radius:6px;cursor:zoom-in;max-width:100%;max-height:480px;width:auto;height:auto}
.twimg figcaption,.twmiss{color:var(--muted);font-size:11.5px;margin-top:2px}
#lightbox{position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.88);overflow:auto;cursor:zoom-out}
#lightbox img{display:block;margin:auto;width:max(100%,1100px);height:auto}
.cores .core{margin:8px 0 12px}.conflist{margin:4px 0 0}.conflist li{margin:2px 0}
button.conf.on{background:var(--panel)}
button.ref.tx.conf{white-space:normal;text-align:left}
/* fiches d'entrée standardisées (15/12) */
.efiche{margin:6px 0}
.ecmp{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:12px}
.ecmp th,.ecmp td{padding:5px 4px;border-bottom:1px solid var(--border);text-align:right;white-space:nowrap}
.ecmp th{color:var(--muted);font-weight:500}.ecmp th:first-child,.ecmp td:first-child{text-align:left}
.pos{color:var(--up);font-weight:600}.neg{color:var(--down);font-weight:600}
.eleg{color:var(--muted);font-size:12px;margin:8px 0}
.egrp{font-weight:650;margin:14px 0 2px}
.ecard .evd{margin-left:8px;font-size:12.5px}
.band{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:1px;background:var(--border);border:1px solid var(--border);border-radius:7px;overflow:hidden;margin:6px 0}
.band .t{background:var(--bg);padding:5px 7px;grid-column:span 3}.band .t.hi{grid-column:span 4}.band .t span{display:block;color:var(--muted);font-size:11px}
.band .t b{font-size:13px;font-weight:650;font-variant-numeric:tabular-nums}.band .t.hi{background:var(--panel)}
.sc{display:flex;flex-wrap:wrap;gap:4px;margin:6px 0 2px}
.chip{border:0;border-radius:5px;padding:2px 7px;font:inherit;font-size:11.5px;font-variant-numeric:tabular-nums;cursor:pointer}
.c-ok{background:rgba(38,166,154,.15);color:#1f7a4f}.c-no{background:rgba(239,83,80,.13);color:#b3261e}
.c-na{background:var(--panel);color:var(--muted);border:1px solid var(--border)}.c-mix{background:rgba(183,121,31,.15);color:#8a5a12}
:root[data-theme="dark"] .c-ok{color:#6fd3a5}:root[data-theme="dark"] .c-no{color:#ff8a80}:root[data-theme="dark"] .c-mix{color:#f0b45a}
.scd{color:var(--muted);font-size:12px;margin:2px 0 4px}
.edl{display:grid;grid-template-columns:7.2em minmax(0,1fr);gap:3px 10px;margin:6px 0}
.edl dt{color:var(--muted)}.edl dd{margin:0}
.erem{color:var(--muted);font-size:12px;margin:12px 0 4px}
p.tvsig{margin:8px 0 2px}ul.tvsig{margin:0 0 6px;padding-left:18px;font-size:12.5px}

/* cellules : un modèle unique pour scénarios, entrées, figures, alertes (13/12) */
/* blocs de scénario / d'entrée : pleine largeur, séparés par un filet ; titre encadré cliquable (13/12) */
.cell,details.fcell{border-top:1px solid var(--border);padding:8px 0 2px;margin:6px 0 4px}
.cell.sub{border-top:1px dashed var(--border);margin:8px 0 0;padding:6px 0 0}
.cell .ch{display:inline-block;font-weight:650;line-height:1.35;margin:0 0 4px;background:var(--bg);
  border:1px solid var(--border);border-radius:5px;padding:1px 8px;cursor:pointer}
.cell .ch:hover{background:var(--hl)}
.cell>details.fold{margin:0;border-top:1px solid var(--border)}
.cell>p+details.fold{margin-top:6px}
details.fcell>summary{color:var(--text);font-weight:650;font-size:14.5px}
.text ul.sub{list-style:none;padding-left:12px;margin:4px 0 2px;border-left:2px solid var(--border)}
/* titre de scénario / d'entrée (texte en gras juste après une ancre {#ID}) : encadré (13/12) */
.anc+strong{background:var(--bg);border:1px solid var(--border);border-radius:5px;padding:1px 6px;
  -webkit-box-decoration-break:clone;box-decoration-break:clone}
details.fold.plain>summary{padding:3px 0}
td.why details.evd>summary{color:var(--muted)}
#events td:nth-child(2){white-space:nowrap}
#foot{margin:14px 0 0;padding:8px 10px;border:1px solid var(--border);border-radius:6px;
  background:var(--bg);font-size:12.5px}
.thumb{position:relative;height:150px;margin:6px 0 10px;border:1px solid var(--border);
  border-radius:6px;background:var(--bg);overflow:hidden;cursor:pointer}
.thumb .tc{position:absolute;inset:18px 0 0 0}
.thumb canvas.ov{position:absolute;inset:18px 0 0 0;pointer-events:none;z-index:3}
.thumb .cap{position:absolute;left:6px;top:2px;right:6px;font-size:11px;color:var(--muted);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.thumb .cap b{color:var(--text)}
.thumb.on{outline:2px solid var(--muted)}
@media (max-width: 900px){
  .app{grid-template-columns:1fr;grid-template-rows:auto auto;height:auto}
  .chartcol{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--border)}
  header{padding:6px 10px;gap:6px}
  header h1{font-size:13px}
  header .meta{display:none}
  #chartwrap{flex:none;min-height:0;height:42vh}
  #legend{font-size:10.5px;right:60px}
  aside{border-left:0;border-top:1px solid var(--border);padding:4px 16px 24px}
  #nav{position:static}
  /* tableau événements : le verdict passe dans la ligne de détail pour tenir en largeur */
  #events th:last-child, #events td.vd{display:none}
  td.why .vd-m{display:block;font-weight:400;margin-bottom:2px}
  #events{font-size:11.5px}
  #events td, #events th{padding:4px 2px}
  #events tr.row,#levels tr.row{scroll-margin-top:calc(48vh + 60px)}
}
</style>
</head>
<body>
<div class="app">
  <div class="chartcol">
    <header>
      <span class="meta" id="meta"></span>
      <div class="tools">
        <span id="tfsw" class="tfsw" role="group" aria-label="Unité de temps du graphe" hidden></span>
        <button id="fcbtn" hidden title="Afficher les scénarios de la prospective Wyckoff sur le graphe" aria-pressed="false">Scénarios</button>
        <button id="enbtn" hidden title="Afficher les entrées possibles sur le graphe" aria-pressed="false">Entrées</button>
        <button id="corebtn" hidden title="Afficher / masquer les cœurs de confluence" aria-pressed="false">Cœurs</button>
        <button id="bandbtn" hidden title="Bandes clés de structure haute (8h, 1D)" aria-pressed="false">Bandes</button>
        <button id="liqbtn" hidden title="Amas de liquidations Hyblock" aria-pressed="false">Liquidations</button>
        <button id="wallbtn" hidden title="Murs d'OI Hyblock (positions ouvertes par prix)" aria-pressed="false">Murs OI</button>
        <button id="cnbtn" hidden title="Dernier tracé publié par CrypNuevo, hors de nos scénarios" aria-pressed="false">CrypNuevo</button>
        <button id="elbtn" hidden title="Dernier tracé publié par Eliz, hors de nos scénarios" aria-pressed="false">Eliz</button>
        <button id="rlbtn" hidden title="Dernier tracé publié par RLinda, hors de nos scénarios" aria-pressed="false">RLinda</button>
        <button id="emabtn" hidden title="EMA 50 en 4h et en 1D" aria-pressed="false">EMA 50</button>
        <button id="evbtn" hidden title="Afficher / masquer les événements (ronds, noms et traits de niveau)" aria-pressed="false">Événements</button>
        <button id="zonesbtn" title="Afficher / masquer les rectangles des mouvements M1, M2…" aria-pressed="false">Zones M</button>
        <button id="confhide" hidden title="Effacer le tracé de la confluence">Masquer le tracé</button>
        <button id="lvbtn" hidden title="Afficher aussi les niveaux caducs ou internes" aria-pressed="false">Niveaux</button>
        <button id="all" hidden title="Tout l'historique chargé">Tout</button>
        <button id="theme" hidden title="Thème clair / sombre">◐</button>
      </div>
    </header>
    <div id="sclegend" hidden></div>
    <div id="chartwrap"><div id="chart"></div><canvas id="overlay"></canvas><div id="legend"></div></div>
  </div>
  <aside>
    <nav id="nav"></nav>
    <p id="sub"></p>
    <h2>Analyse</h2>
    <div class="text" id="text"></div>
    <div id="foot" hidden></div>
    <div class="tailspace"></div>
    <h2 id="lh">Niveaux</h2>
    <table id="levels"><thead><tr><th>Niveau</th><th class="num">Prix</th><th>Pourquoi ce niveau</th></tr></thead><tbody></tbody></table>
    <h2 id="zh">Mouvements</h2>
    <table id="zones"><thead><tr><th>Zone</th><th>Période</th><th>Lecture</th></tr></thead><tbody></tbody></table>
    <h2 id="eh">Événements</h2>
    <table id="events"><thead><tr><th>Évt</th><th class="num">Prix</th><th class="num">Rvol</th><th class="num">Spread</th><th class="num">Clôture</th><th class="num">ΔOI</th><th>Verdict</th></tr></thead><tbody></tbody></table>
  </aside>
</div>
<script>__LIB__</script>
<script>
const D = __DATA__;
const LW = LightweightCharts;
const $ = s => document.querySelector(s);
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmt = (v, p) => v == null ? '—' : Number(v).toLocaleString('fr-FR', {maximumFractionDigits: p ?? D.precision});

// En-tête sur une seule ligne : actif + TF, puis dernier prix (le titre long n'est pas affiché).
$('#meta').textContent = `dernier ${D.last_txt} @ ${D.last_time} (${D.tz})`;
$('#text').innerHTML = D.text_html;
if (D.subtitle) $('#sub').textContent = D.subtitle; else $('#sub').hidden = true;
// la phrase du mémo théorie (`footer`) reste dans le fil, pas sur la page (13/12)

// ---------------- Graphe ----------------
const el = $('#chart');
const chart = LW.createChart(el, {
  autoSize: true,
  layout: {attributionLogo: false, fontSize: 10, panes: {separatorColor: css('--border')}},
  rightPriceScale: {borderVisible: false},
  timeScale: {timeVisible: true, secondsVisible: false, borderVisible: false, rightOffset: 6},
  crosshair: {mode: LW.CrosshairMode.Normal},
});
// (23/12) échelle de droite : seuls les prix des niveaux clés (majeurs) ; sans niveau majeur → échelle ordinaire
const KEYAX = D.levels.some(l => l.rank === 'major');
const priceFormat = {type: 'price', precision: D.precision, minMove: Math.pow(10, -D.precision)};
if (KEYAX) Object.assign(priceFormat, {type: 'custom', formatter: v => v.toFixed(D.precision), tickmarksFormatter: ps => ps.map(() => '')});
const candles = chart.addSeries(LW.CandlestickSeries, {
  priceLineVisible: false, lastValueVisible: !KEYAX,   // ni ligne ni étiquette du dernier prix (il est dans l'en-tête)
  upColor: css('--up'), downColor: css('--down'), wickUpColor: css('--up'), wickDownColor: css('--down'),
  borderVisible: false, priceFormat,
}, 0);
candles.setData(D.candles);

const vol = chart.addSeries(LW.HistogramSeries, {priceFormat: {type: 'volume'}, priceLineVisible: false, lastValueVisible: false}, 1);
const volMa = chart.addSeries(LW.LineSeries, {lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false}, 1);
volMa.setData(D.vol_ma);
// (29/12) unité de structure : bougies et volumes regroupés, dessinés larges sur l'axe 4h. L'axe des temps
// ne change pas : trajets, boîtes, bandes et clics restent les mêmes dans les deux vues.
const SV = D.sview; let bigView = !!SV, bigC = null, bigV = null;
const spanX = (x, n, bs) => { const g = Math.max(1, bs * n * .12); return [x - bs / 2 + g, x - bs / 2 + bs * n - g]; };
class WideBars {                             // `kind` : bougies ou volume
  constructor(kind) { this.kind = kind; }
  priceValueBuilder(r) { return this.kind === 'vol' ? [0, r.vol] : [r.high, r.low, r.close]; }
  isWhitespace(r) { return r.close === undefined; }
  defaultOptions() { return {...LW.customSeriesDefaultOptions, up: '#26a69a', down: '#ef5350'}; }
  update(d, o) { this.d = d; this.o = o; }
  renderer() { return {draw: (target, py) => target.useBitmapCoordinateSpace(s => {
    const d = this.d, o = this.o; if (!d || !d.visibleRange) return;
    const c = s.context, hr = s.horizontalPixelRatio, vr = s.verticalPixelRatio;
    // (31/12) la bibliothèque ne met `x` à jour que pour les barres visibles : celle qui déborde à gauche se place depuis la première
    const v = d.bars[d.visibleRange.from]; if (!v) return;
    for (let i = Math.max(0, d.visibleRange.from - 1); i < Math.min(d.bars.length, d.visibleRange.to); i++) {
      const b = d.bars[i], r = b.originalData; if (r.close === undefined) continue;
      const [x0, x1] = spanX(v.x + (b.time - v.time) * d.barSpacing, r.n, d.barSpacing), up = r.close >= r.open, X0 = Math.round(x0 * hr), W = Math.max(1, Math.round((x1 - x0) * hr));
      c.fillStyle = up ? o.up : o.down;
      if (this.kind === 'vol') { const y0 = py(0), y1 = py(r.vol); if (y0 == null || y1 == null) continue;
        c.globalAlpha = .6; c.fillRect(X0, Math.round(y1 * vr), W, Math.max(1, Math.round((y0 - y1) * vr))); c.globalAlpha = 1; continue; }
      const yh = py(r.high), yl = py(r.low), yo = py(r.open), yc = py(r.close); if ([yh, yl, yo, yc].some(v => v == null)) continue;
      const ww = Math.max(1, Math.round(hr)), xm = Math.round((x0 + x1) / 2 * hr - ww / 2), top = Math.min(yo, yc), bot = Math.max(yo, yc);
      c.fillRect(xm, Math.round(yh * vr), ww, Math.max(1, Math.round((yl - yh) * vr)));
      c.fillRect(X0, Math.round(top * vr), W, Math.max(1, Math.round((bot - top) * vr)));
    } })}; }
}
if (SV) {
  const opt = {priceLineVisible: false, lastValueVisible: false};
  bigC = chart.addCustomSeries(new WideBars('px'), {...opt, priceFormat}, 0); bigC.setData(SV.bars);
  bigV = chart.addCustomSeries(new WideBars('vol'), {...opt, priceFormat: {type: 'volume'}}, 1); bigV.setData(SV.bars);
}
// x du milieu de la bougie qui porte un événement, dans la vue affichée
const barX = (t, tb) => { const ts = chart.timeScale(); if (!bigView || !SV) return ts.timeToCoordinate(t);
  const r = bigAt(tb ?? t), x = r && ts.timeToCoordinate(r.time); if (x == null) return null;
  const [a, b] = spanX(x, r.n, ts.options().barSpacing); return (a + b) / 2; };
function bigAt(t) { let hit = null; for (const r of SV.bars) { if (r.time <= t) hit = r; else break; } return hit; }
// événements affichés : chaque vue montre les siens (en 4h, les deux noms d'une même bougie se superposaient)
const evShown = e => !SV || (bigView ? e.tf === SV.tf : e.tf !== SV.tf);
function syncTf() {
  if (!SV) return;
  const none = 'rgba(0,0,0,0)', up = css('--up'), dn = css('--down');
  candles.applyOptions(bigView ? {upColor: none, downColor: none, wickUpColor: none, wickDownColor: none}
    : {upColor: up, downColor: dn, wickUpColor: up, wickDownColor: dn});
  bigC.applyOptions({visible: bigView, up, down: dn}); bigV.applyOptions({visible: bigView, up, down: dn});
  vol.applyOptions({visible: !bigView});
  volMa.setData(bigView ? SV.bars.filter(r => r.ma != null).map(r => ({time: r.time, value: r.ma})) : D.vol_ma);
  const box = $('#tfsw'); box.hidden = false;
  box.innerHTML = [[SV.tf, true], [D.timeframe, false]].map(([t, b]) => `<button data-tf="${b ? 1 : 0}" aria-pressed="${bigView === b}" title="Bougies ${esc(t)}">${esc(t)}</button>`).join('');
  legend(null); requestAnimationFrame(drawOverlay);
}
$('#tfsw').addEventListener('click', ev => { const b = ev.target.closest('button[data-tf]'); if (!b) return; bigView = b.dataset.tf === '1'; syncTf(); });
let oiSeries = null;
if (D.oi.length && D.show_oi) {
  oiSeries = chart.addSeries(LW.CandlestickSeries, {borderVisible: false, priceLineVisible: false,
    priceFormat: {type: 'price', precision: 3, minMove: 0.001}, title: 'OI ' + D.oi_unit}, 2);
  oiSeries.setData(D.oi);
}
function paneHeights() {
  // cours / volume / OI ≈ 60 / 18 / 22 %
  const ps = chart.panes(), f = [4.6, 0.8, 1.0];          // plus de place au cours
  ps.forEach((p, i) => p.setStretchFactor(f[i] ?? 1));
}

// Niveaux = segments pointillés qui partent de la bougie d'origine (sommet / creux qui
// définit le niveau, `t0`) jusqu'à la dernière bougie ; sans origine connue → toute la largeur.
// Hors autoscale (comme une price line) : un niveau lointain n'écrase pas les bougies.
const plines = {};
function levelData(lv, a, b) {
  const t0 = Math.max(lv.t0 ?? a, a);
  return t0 <= b ? (t0 === b ? [{time: b, value: lv.price}] : [{time: t0, value: lv.price}, {time: b, value: lv.price}]) : [];
}
// Rang du niveau (18/12) : majeur = plein épais, secondaire = pointillé fin et plus pâle, masqué = caché
// tant que « Tous les niveaux » n'est pas activé.
let showAllLv = false, showEv = false;
// étiquettes d'événement selon le cadre du scénario choisi (19/12) : `alt` = {"D": "SOW", "A": "SC"}
let labelFam = D.label_family || null;
const evLabel = e => (labelFam && e.alt && e.alt[labelFam]) || e.id;
let confSel = null, confSeries = null, confCore = null;   // confluence tracée (19/12)
function lvStyle(lv, on) {
  if (confSel) return {visible: false, lastValueVisible: false};   // tracé d'une confluence : rien d'autre (19/12)
  if (on) return {lineWidth: 3, lineStyle: LW.LineStyle.Solid, visible: true, lineVisible: true, lastValueVisible: true, color: lv.color};
  // 19/12 : majeurs en pointillé discret, secondaires en pointillé espacé et plus pâle encore
  const major = lv.rank === 'major';
  return {lineWidth: 1, lastValueVisible: major || !KEYAX, lineStyle: major ? LW.LineStyle.Dotted : LW.LineStyle.SparseDotted,
    color: lv.color + (major ? 'b3' : '59'), visible: lv.rank !== 'hidden' || showAllLv,
    lineVisible: showEv || showAllLv};       // traits : boutons « Événements » et « Niveaux » ; le prix reste sur l'échelle (23/12)
}
function syncLevels() { for (const [k, pl] of Object.entries(plines)) pl.applyOptions(lvStyle(D.levels.find(l => l.id === k), k === focusId)); }
for (const lv of D.levels) {
  const ls = chart.addSeries(LW.LineSeries, {...lvStyle(lv, false),
    priceLineVisible: false, title: '', crosshairMarkerVisible: false,   // (20/12) prix seul sur l'échelle
    pointMarkersVisible: false, autoscaleInfoProvider: () => null, priceFormat}, 0);
  ls.setData(levelData(lv, D.candles[0].time, D.candles[D.candles.length - 1].time));
  plines[lv.id] = ls;
}
// Événements = marqueurs ronds sur l'extrême réel de la barre.
let focusId = null;
const markersApi = LW.createSeriesMarkers(candles, []);
function drawMarkers() {
  // (20/12) ronds dessinés par l'overlay (rayon 2 px, 3,5 à la sélection, transparents) : les marqueurs
  // de la bibliothèque ne descendent pas sous une taille minimale
  markersApi.setMarkers([]);
  requestAnimationFrame(drawOverlay);
}

function applyTheme() {
  const t = css('--text'), g = css('--grid');
  chart.applyOptions({layout: {background: {color: css('--bg')}, textColor: css('--muted'),
    panes: {separatorColor: css('--border')}}, grid: {vertLines: {color: g}, horzLines: {color: g}}});
  candles.applyOptions({upColor: css('--up'), downColor: css('--down'), wickUpColor: css('--up'), wickDownColor: css('--down')});
  if (oiSeries) oiSeries.applyOptions({upColor: css('--up'), downColor: css('--down'), wickUpColor: css('--up'), wickDownColor: css('--down')});
  volMa.applyOptions({color: css('--volma')});
  const up = css('--up') + '99', dn = css('--down') + '99';
  vol.setData(D.volume.map(v => ({time: v.time, value: v.value, color: v.ev || (v.up ? up : dn)})));
  syncTf();
  if (mode) { const m = mode; mode = null; setMode(m); }      // trajets recolorés au thème
  drawOverlay();
}

// ---------------- Overlay : zones + traits d'événements + surbrillance ----------------
const cv = $('#overlay'), ctx = cv.getContext('2d');
let showCores = false, coreHits = [], bandHits = [], showBands = true;   // bandes affichées à l'ouverture (Gauthier, 26/12)
                      // cœurs de confluence masqués par défaut (Gauthier, 20/12)
let showZones = false;                       // zones M masquées par principe (Gauthier, 11/12)
// carte Hyblock (22/12) : amas de liquidations et murs d'OI, un bouton chacun ; toutes les couches sont éteintes à l'ouverture (23/12)
const HB = D.hyblock || {liq: [], oi: []};
let showLiq = false, showWall = false, hbHits = [];
function drawHyblock(plotW) {
  hbHits = []; if (confSel) return;
  const Y = v => candles.priceToCoordinate(v), X = i => chart.timeScale().logicalToCoordinate(i) ?? 0;
  ctx.font = '9px sans-serif'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
  const name = (id, t, x, y, col) => { ctx.fillStyle = col; ctx.fillText(t, x, y);
    hbHits.push({id, x0: x - 4, x1: x + ctx.measureText(t).width + 6, y0: y - 8, y1: y + 8}); };
  if (showLiq) for (const a of HB.liq) {
    const ya = Y(a.hi), yb = Y(a.lo); if (ya == null || yb == null) continue;
    const x0 = a.i0 == null ? 0 : Math.max(X(a.i0), 0); let far = 0;
    for (const [lo, hi, v, end] of a.rows) { const y0 = Y(hi), y1 = Y(lo); if (y0 == null || y1 == null) continue;
      // (23/12) la bande s'arrête là où le cours est passé ; jamais touchée, elle va au bout
      const x1 = end == null ? plotW : X(end); if (x1 <= x0) continue; far = Math.max(far, x1);
      ctx.fillStyle = `rgba(214,158,0,${(0.04 + 0.26 * v * v).toFixed(3)})`; ctx.fillRect(x0, y0, x1 - x0, Math.max(y1 - y0, 1)); }
    if (far > 6) name(a.id, a.text, Math.max(6, x0 + 2), ya - 6, 'rgba(150,105,0,.95)'); }
  if (showWall && HB.oi.length) {
    const top = Math.max(...HB.oi.map(w => w.usd)), len = Math.min(plotW * 0.22, 190);
    for (const w of HB.oi) { const y = Y(w.price); if (y == null) continue;
      const L = len * w.usd / top; ctx.fillStyle = w.text ? 'rgba(20,150,70,.75)' : 'rgba(20,150,70,.32)';
      ctx.fillRect(0, y - (w.text ? 1.5 : 1), L, w.text ? 3 : 2);
      if (w.text) name(w.id, w.text, L + 5, y, 'rgba(14,110,52,.95)'); } }
  ctx.textBaseline = 'alphabetic';
}
// derniers tracés de CrypNuevo, d'Eliz et de RLinda (23/12) : hors de nos scénarios, sans probabilité ; un bouton chacun
const EXT = D.ext_paths || [], showExt = {};
for (const p of EXT) showExt[p.id] = false;
const inkCol = c => c === 'ink' ? getComputedStyle(document.documentElement).getPropertyValue('--text').trim() || '#111' : c;
// bandes, niveaux, moyenne et repères de l'image d'origine, à ses couleurs (23/12) ; sans couleur donnée : celle du tracé, plus légère
function drawExtCtx(E, X, plotW) {
  const Y = v => candles.priceToCoordinate(v);
  ctx.save(); ctx.lineJoin = 'round'; ctx.font = '9px sans-serif'; ctx.textBaseline = 'middle';
  for (const c of E.ctx || []) {
    let P; const own = c.color || c.fill;            // couleurs reprises de l'image
    ctx.strokeStyle = ctx.fillStyle = inkCol(c.color && c.color !== 'none' ? c.color : E.color); ctx.setLineDash(c.dash || []);
    if (c.lo != null) {
      const x0 = X(c.k0), x1 = X(c.k1), ya = Y(c.hi), yb = Y(c.lo); if (ya == null || yb == null) continue;
      if (c.fill) { if (Array.isArray(c.fill)) { const g = ctx.createLinearGradient(0, ya, 0, yb); c.fill.forEach((f, i) => g.addColorStop(i, f)); ctx.fillStyle = g; }
        else ctx.fillStyle = c.fill; }
      ctx.globalAlpha = c.fill ? 1 : .13; ctx.fillRect(x0, ya, x1 - x0, yb - ya);
      if (c.color !== 'none') { ctx.globalAlpha = own ? .9 : .45; ctx.lineWidth = own ? c.w : .8; ctx.strokeRect(x0, ya, x1 - x0, yb - ya); }
      P = [[x0, ya], [x1, ya]];
    } else {
      P = c.pts.map(([k, v]) => [X(k), Y(v)]); if (P.some(q => q[1] == null)) continue;
      ctx.globalAlpha = own ? .9 : .6; ctx.lineWidth = c.w;
      ctx.beginPath(); P.forEach((q, i) => i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]));
      if (c.arrow) { const [x, y] = P[P.length - 1], [xp, yp] = P[P.length - 2], a = Math.atan2(y - yp, x - xp);
        for (const s of [-1, 1]) { ctx.moveTo(x, y); ctx.lineTo(x - 6 * Math.cos(a + s * .5), y - 6 * Math.sin(a + s * .5)); } }
      ctx.stroke();
    }
    if (!c.text) continue;
    ctx.globalAlpha = .85; ctx.setLineDash([]); ctx.fillStyle = inkCol(c.tcolor || (c.color && c.color !== 'none' ? c.color : E.color));
    if (c.kt != null) {                      // nom au-dessus de la courbe, à la date `at`
      const xt = X(c.kt), q = P.reduce((m, r) => Math.abs(r[0] - xt) < Math.abs(m[0] - xt) ? r : m);
      ctx.textAlign = 'left'; ctx.fillText(c.text, q[0] + 3, q[1] - 8);
    } else if (c.pos === 'tip') { ctx.textAlign = 'left'; ctx.fillText(c.text, P[P.length - 1][0] + 4, P[P.length - 1][1]);
    } else if (c.pos === 'end') {                   // nom au bout de la ligne, ramené dans l'écran si elle en sort
      const xe = Math.min(P[P.length - 1][0], plotW - 6); if (xe < P[0][0]) continue;
      ctx.textAlign = 'right'; ctx.fillText(c.text, xe, P[P.length - 1][1] - 7);
    } else {
      const ys = P.map(q => q[1]); ctx.textAlign = 'center';
      ctx.fillText(c.text, (P[0][0] + P[P.length - 1][0]) / 2, c.pos === 'above' ? Math.min(...ys) - 7 : Math.max(...ys) + 8);
    }
  }
  ctx.restore();
}
// repères de structure du scénario affiché (26/12) : MSS et cassures (du pivot à la bougie qui le franchit),
// zones (LPSY, LPS, excès) sur leur fenêtre, jambe d'un retracement
function clipPrice(plotW) { ctx.beginPath(); ctx.rect(0, 0, plotW, chart.panes()[0].getHeight()); ctx.clip(); }   // panneau du cours seul
function drawKeys(keys, plotW) {
  const ts = chart.timeScale(), xn = ts.logicalToCoordinate(D.candles.length - 1); if (xn == null) return;
  const X = k => xn + k * ts.options().barSpacing, Y = v => candles.priceToCoordinate(v), mu = css('--muted');
  ctx.save(); clipPrice(plotW); ctx.font = '9px sans-serif'; ctx.textBaseline = 'alphabetic'; ctx.lineWidth = 1;
  for (const q of keys) {
    if (q.kind === 'leg') { const [a, b] = q.pts.map(([k, v]) => [X(k), Y(v)]); if (a[1] == null || b[1] == null) continue;
      ctx.strokeStyle = mu; ctx.setLineDash([1, 3]); ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.stroke(); }
    if (q.kind === 'zone') { const x0 = X(q.k - .5), x1 = X(q.k1 + .5), ya = Y(q.hi), yb = Y(q.lo); if (ya == null || yb == null) continue;
      ctx.fillStyle = 'rgba(126,87,194,.14)'; ctx.fillRect(x0, ya, x1 - x0, yb - ya);
      ctx.strokeStyle = 'rgba(126,87,194,.8)'; ctx.setLineDash([3, 2]); ctx.strokeRect(x0, ya, x1 - x0, yb - ya);
      // la plage de prix seule, à droite de la zone : le nom (LPSY, LPS…) est déjà sur le trajet
      ctx.fillStyle = '#7e57c2'; ctx.textAlign = 'left'; ctx.fillText(fmt(q.lo, 0) + '–' + fmt(q.hi, 0), x1 + 4, q.below ? yb + 1 : ya + 6); }
    if (q.kind === 'break') { const x0 = X(q.k0), x1 = X(q.k), y = Y(q.price); if (y == null) continue;
      ctx.strokeStyle = ctx.fillStyle = css(q.up ? '--up' : '--down'); ctx.setLineDash([]);
      ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x1 - 3, y - 3); ctx.lineTo(x1 + 3, y + 3); ctx.moveTo(x1 - 3, y + 3); ctx.lineTo(x1 + 3, y - 3); ctx.stroke();
      // nom avant la cassure, du côté opposé à celui d'où vient le trajet
      // (`right` : après la cassure, quand un repère du trajet occupe déjà la place)
      ctx.textAlign = q.right ? 'left' : 'right';
      ctx.fillText(q.text + ' ' + fmt(q.price, 0), x1 + (q.right ? 6 : -6), q.up !== q.right ? y - 4 : y + 10); }
  }
  ctx.restore();
}
// alertes d'entrée cochées (26/12) : zone, ordre, stop, cible et cloches numérotées dans l'ordre où elles sonnent ;
// la dernière cochée en détail, les autres en zone simple. Le MSS dessiné est un schéma, pas une prévision.
const tvSel = new Map(); let tvMain = null;  // id → alertes cochées (lettres du code)
function tvBell(x, y, n, on) {
  const col = on ? '#f57c00' : css('--muted');
  ctx.save(); ctx.globalAlpha = on ? 1 : .55; ctx.setLineDash([]); ctx.fillStyle = col;
  ctx.beginPath(); ctx.roundRect(x - 13, y - 8, 26, 16, 8); ctx.fill();
  ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.moveTo(x - 9, y + 3); ctx.quadraticCurveTo(x - 7.5, y + 1, x - 7.5, y - 1.5);
  ctx.quadraticCurveTo(x - 7.5, y - 5, x - 4.5, y - 5); ctx.quadraticCurveTo(x - 1.5, y - 5, x - 1.5, y - 1.5); ctx.quadraticCurveTo(x - 1.5, y + 1, x, y + 3);
  ctx.closePath(); ctx.fill(); ctx.beginPath(); ctx.arc(x - 4.5, y + 4.4, 1.3, 0, 2 * Math.PI); ctx.fill();
  ctx.font = '600 10px sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(n, x + 6, y + .5); ctx.restore();
}
// distribution locale (27/12) : BC, AR, UTAD puis LPSY dans la zone (trait plein), ou AR cassé sans UTAD (tirets).
// Schéma : prix et durées indicatifs, seuls la zone, l'écart du stop et la cible sont réels.
function drawTvLocal(e, fl, x0, W, Y) {
  const ink = css('--text'), dn = css('--down'), up = css('--up'), mu = css('--muted'), H = e.hi - e.lo, sp = u => Math.max(u + e.stop_add, e.stop_min || 0), bc = e.lo + H * .55, ut = bc + Math.min(e.stop_add * .35, H * .6);
  const ar = Math.max(e.lo - e.stop_add, e.target + (e.lo - e.target) * .35), lp = e.lo + H * .15, X = a => x0 + a * W;
  const poly = (P, dash, col) => { ctx.strokeStyle = col; ctx.setLineDash(dash); ctx.lineWidth = 1.5; ctx.lineJoin = 'round'; ctx.beginPath();
    P.forEach(([a, v], i) => i ? ctx.lineTo(X(a), Y(v)) : ctx.moveTo(X(a), Y(v))); ctx.stroke(); ctx.setLineDash([]); };
  const seg = (v, a, b, col, dash) => { ctx.strokeStyle = col; ctx.setLineDash(dash); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(X(a), Y(v)); ctx.lineTo(X(b), Y(v)); ctx.stroke(); ctx.setLineDash([]); };
  seg(bc, .1, .95, '#5aa9ff', [3, 2]); seg(ar, .24, .95, '#5aa9ff', [3, 2]);
  poly([[-.06, ar], [.1, bc], [.24, ar], [.34, ar + (bc - ar) * .6], [.42, ar + (bc - ar) * .3], [.54, ut], [.68, ar + (bc - ar) * .15], [.8, lp], [1, ar - (ar - e.target) * .45]], [], ink);
  if (fl.has('n')) poly([[.42, ar + (bc - ar) * .3], [.54, ar - (ar - e.target) * .5], [.68, ar + (bc - ar) * .2], [.86, ar - (ar - e.target) * .7]], [4, 3], mu);
  seg(sp(ut), .5, 1, dn, [4, 3]); seg(e.target, .5, 1, up, [4, 3]);
  const labs = [[bc, 'Haut (BC)', '#1f6fd1'], [ar, 'AR', '#1f6fd1'], [sp(ut), sp(ut) > ut + e.stop_add ? 'Stop : au moins ' + fmt(e.stop_min, 0) : 'Stop : sommet + ' + fmt(e.stop_add, 0), dn], [e.target, 'Cible ' + fmt(e.target, 0), up]].map(([v, t, col]) => ({y: Y(v), t, col}));
  if (e.cut) { seg(e.cut.price, .7, 1, fl.has('c') ? '#f57c00' : mu, [2, 2]); labs.push({y: Y(e.cut.price), t: 'Annulation ' + fmt(e.cut.price, 0), col: fl.has('c') ? '#c75f00' : mu, bell: [5, fl.has('c')]}); }
  labs.sort((a, b) => a.y - b.y); labs.forEach((l, i) => { l.p = i ? Math.max(l.y, labs[i - 1].p + 16) : l.y; });
  ctx.font = '10px sans-serif'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
  for (const l of labs) { const bx = x0 + W + 5, w = ctx.measureText(l.t).width; ctx.globalAlpha = .88; ctx.fillStyle = css('--panel'); ctx.fillRect(bx - 1, l.p - 7, w + 4 + (l.bell ? 29 : 0), 14); ctx.globalAlpha = 1;
    ctx.fillStyle = l.col; ctx.fillText(l.t, bx + 1, l.p); if (l.bell) tvBell(bx + w + 18, l.p, ...l.bell); }
  tvBell(X(.1), Y(bc) - 12, 1, fl.has('b')); tvBell(X(.54), Y(ut) - 12, 2, fl.has('u')); tvBell(X(.86), Y(lp) - 12, 3, fl.has('l')); tvBell(X(.62), Y(ar - (ar - e.target) * .5) + 12, 4, fl.has('n'));
  ctx.font = '600 11px sans-serif'; ctx.textAlign = 'right'; ctx.fillStyle = 'rgb(239,83,80)'; ctx.fillText(e.id, x0 - 8, Y(e.hi) - 6);
}
function drawTv(plotW) {
  if (!tvSel.size || !D.alerts) return;
  const ts = chart.timeScale(), last = D.candles.length - 1, xn = ts.logicalToCoordinate(last); if (xn == null) return;
  const Y = v => candles.priceToCoordinate(v), step = D.candles[last].time - D.candles[last - 1].time, small = plotW < 500;
  const W = small ? 66 : 104, room = W + (small ? 128 : 150), boxes = (D.proj && D.proj.entries && D.proj.entries.boxes) || [];
  ctx.save(); clipPrice(plotW);
  const x0of = e => { const b = boxes.find(q => q.id === e.id), k = b ? (b.t0 - D.candles[last].time) / step : 4;
    return Math.max(8, Math.min(Math.max(xn + 14, xn + k * ts.options().barSpacing), plotW - room)); };
  const list = D.alerts.entries.filter(e => tvSel.has(e.id)).sort((a, b) => (a.id === tvMain) - (b.id === tvMain));
  for (const e of list) {
    const sh = e.side === 'short', rgb = sh ? '239,83,80' : '38,166,154', main = e.id === tvMain, fl = tvSel.get(e.id);
    const x0 = x0of(e), yt = Y(e.hi), yb = Y(e.lo); if (yt == null || yb == null) continue;
    const h = Math.max(yb - yt, 3);
    ctx.fillStyle = `rgba(${rgb},${main ? .24 : .12})`; ctx.fillRect(x0, yt, main ? W : W * .7, h);
    ctx.font = '600 10px sans-serif'; ctx.textBaseline = 'middle';
    if (!main) { ctx.fillStyle = `rgba(${rgb},.9)`; ctx.textAlign = 'right'; ctx.fillText(e.id, x0 - 3, (yt + yb) / 2); continue; }
    if (e.local) { drawTvLocal(e, fl, x0, W, Y); continue; }
    const s = sh ? 1 : -1, yn = sh ? yt + h : yt, ye = Y(e.entry), num = k => e.steps.findIndex(q => q[0] === k) + 1;
    const line = (v, a, b, col, dash, w = 1) => { const y = Y(v); if (y == null) return; ctx.strokeStyle = col; ctx.setLineDash(dash); ctx.lineWidth = w;
      ctx.beginPath(); ctx.moveTo(a, y); ctx.lineTo(b, y); ctx.stroke(); ctx.setLineDash([]); };
    const ink = css('--text'), up = css('--up'), dn = css('--down'), mu = css('--muted'), labs = [];
    const tag = (v, t, col) => { const y = Y(v); if (y != null) labs.push({y, t, col}); };
    const xo = x0 + W * .8, x1 = x0 + W;
    ctx.fillStyle = 'rgba(239,83,80,.10)'; ctx.fillRect(xo, Math.min(ye, Y(e.stop)), x1 - xo, Math.abs(Y(e.stop) - ye));
    ctx.fillStyle = 'rgba(38,166,154,.10)'; ctx.fillRect(xo, Math.min(ye, Y(e.target)), x1 - xo, Math.abs(Y(e.target) - ye));
    line(e.entry, xo, x1, ink, [], 1.5); line(e.stop, xo, x1, dn, [4, 3]); line(e.target, xo, x1, up, [4, 3]);
    tag(e.entry, 'Ordre ' + fmt(e.entry, 0), ink); tag(e.stop, 'Stop ' + fmt(e.stop, 0), dn);
    tag(e.target, 'Cible ' + fmt(e.target, 0) + ' (' + String(e.r).replace('.', ',') + ' R)', up);
    ctx.lineJoin = 'round'; ctx.strokeStyle = ink; ctx.lineWidth = 1.5;
    const bells = [];
    if (e.before) { const y = Y(e.before.price); line(e.before.price, Math.max(xn, x0 - 46), x0 + W * .34, mu, [2, 2]); bells.push([x0 + W * .08, y, num('p'), fl.has('s') || e.mss]); }
    const P = e.mss
      ? [[0, yn + s * 34], [.2, yn + s * 6], [.32, yn + s * 18], [.48, (yn + (sh ? yt : yt + h)) / 2], [.66, yn + s * 28], [.8, ye]]
      : [[0, yn - s * -10], [.16, e.before ? Y(e.before.price) + s * 14 : yn + s * 34], [.5, ye], [.8, yn + s * 24]];
    if (!e.mss && e.before) P[0] = [0, Y(e.before.price) - s * 14];
    ctx.setLineDash([]); ctx.strokeStyle = ink; ctx.beginPath(); P.forEach(([a, y], i) => i ? ctx.lineTo(x0 + a * W, y) : ctx.moveTo(x0 + a * W, y)); ctx.stroke();
    if (e.mss) { const yr = yn + s * 18;                    // pivot cassé en clôture après l'extrême
      ctx.strokeStyle = '#f57c00'; ctx.setLineDash([3, 2]); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x0 + .3 * W, yr); ctx.lineTo(x0 + .74 * W, yr); ctx.stroke(); ctx.setLineDash([]);
      bells.push([x0 + .36 * W, yn - s * (h + 11), num('z'), fl.has('z')], [x0 + .6 * W, yr + s * 22, num('m'), fl.has('q') || fl.has('h')]); }
    else bells.push([x0 + .5 * W, yn - s * (h + 11), num('s'), fl.has('s')]);
    if (e.back) { line(e.back.price, x0 + .5 * W, x1, mu, [2, 2]); tag(e.back.price, 'Réintégration ' + fmt(e.back.price, 0), mu); }
    if (e.cut) { line(e.cut.price, xo, x1, fl.has('c') ? '#f57c00' : mu, [2, 2]); tag(e.cut.price, 'Annulation ' + fmt(e.cut.price, 0), fl.has('c') ? '#c75f00' : mu); labs[labs.length - 1].bell = [num('c'), fl.has('c')]; }
    // légendes à droite, écartées de 14 px au moins
    labs.sort((a, b) => a.y - b.y); labs.forEach((l, i) => { l.p = i ? Math.max(l.y, labs[i - 1].p + 16) : l.y; });
    const mid = labs.reduce((a, l) => a + l.p - l.y, 0) / labs.length; labs.forEach(l => { l.p -= mid; });
    ctx.font = '10px sans-serif'; ctx.textAlign = 'left';
    for (const l of labs) { const bx = x1 + 5, w = ctx.measureText(l.t).width;
      ctx.globalAlpha = .88; ctx.fillStyle = css('--panel'); ctx.fillRect(bx - 1, l.p - 7, w + 4 + (l.bell ? 29 : 0), 14); ctx.globalAlpha = 1;
      ctx.fillStyle = l.col; ctx.fillText(l.t, bx + 1, l.p); if (l.bell) tvBell(bx + w + 18, l.p, ...l.bell); }
    ctx.font = '600 11px sans-serif'; ctx.textAlign = 'right'; ctx.fillStyle = `rgb(${rgb})`; ctx.fillText(e.id, x0 - 4, (yt + yb) / 2);
    for (const b of bells) if (b[1] != null) tvBell(...b);
  }
  ctx.restore();
}
// étape cliquée dans le tableau « points clés » (26/12) : cercle, flèche et nom · prix · date
let keySel = null;                           // « D1:2 »
function drawKeyTip(q, plotW) {
  const ts = chart.timeScale(), xn = ts.logicalToCoordinate(D.candles.length - 1), [k, v, below] = q.tip, h0 = chart.panes()[0].getHeight();
  const x = xn + k * ts.options().barSpacing, y = candles.priceToCoordinate(v); if (xn == null || y == null) return;
  // la flèche part au-delà du nom déjà écrit sur le trajet ; retournée si le panneau manque de place
  let s = below ? 1 : -1; if (y + s * 72 < 0 || y + s * 72 > h0) s = -s;
  const y1 = y + s * 26, y0 = y + s * 52, col = '#f57c00';
  ctx.save(); ctx.strokeStyle = ctx.fillStyle = col; ctx.setLineDash([]);
  ctx.globalAlpha = .18; ctx.beginPath(); ctx.arc(x, y, 9, 0, 2 * Math.PI); ctx.fill(); ctx.globalAlpha = 1;
  ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x, y, 9, 0, 2 * Math.PI); ctx.stroke();
  ctx.lineWidth = 2.5; ctx.beginPath(); ctx.moveTo(x, y0); ctx.lineTo(x, y1 + s * 6); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(x, y1); ctx.lineTo(x - 6, y1 + s * 9); ctx.lineTo(x + 6, y1 + s * 9); ctx.closePath(); ctx.fill();
  const t = q.text + ' · ' + (q.kind === 'zone' ? fmt(q.lo, 0) + '–' + fmt(q.hi, 0) : fmt(q.price, 0)) + ' · ' + q.when;
  ctx.font = '600 11px sans-serif'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
  const w = ctx.measureText(t).width + 12, bx = Math.max(2, Math.min(x - w / 2, plotW - w - 2)), by = y0 + s * 9;
  ctx.fillRect(bx, by - 9, w, 18); ctx.fillStyle = '#fff'; ctx.fillText(t, bx + 6, by);
  ctx.restore();
}
function markKey() { document.querySelectorAll('tr[data-key]').forEach(r => r.classList.toggle('on', r.dataset.key === keySel)); }
document.addEventListener('click', ev => {
  const r = ev.target.closest('tr[data-key]'); if (!r || !D.proj || !D.proj.forecast) return;
  const key = r.dataset.key, [sid, i] = key.split(':'), p = D.proj.forecast.paths.find(z => z.id === sid); if (!p) return;
  if (confSel) hideConf();
  const same = keySel === key && mode === 'forecast' && solo === sid;      // second clic : la flèche s'efface
  if (mode !== 'forecast') { solo = null; hiddenIds.clear(); setMode('forecast'); }
  fcShow([sid], sid); keySel = same ? null : key; markKey();
  // étape hors de l'écran : on élargit la vue, une fois la plage de la vue Scénarios appliquée ; les dernières
  // bougies restent visibles (sans elles, l'échelle des prix ne se lit plus)
  setTimeout(() => { const vr = chart.timeScale().getVisibleLogicalRange(), L = N - 1 + p.keys[+i].tip[0];
    if (vr && (L < vr.from + 2 || L > vr.to - 2 || vr.from > N - 5)) chart.timeScale().setVisibleLogicalRange({from: Math.min(vr.from, N - 30), to: Math.max(L + 10, vr.to)});
    requestAnimationFrame(drawOverlay); }, 60);
});
function drawExtPath(E, plotW) {
  if (!showExt[E.id] || confSel) return;
  const ts = chart.timeScale(), n = D.candles.length - 1;
  // logicalToCoordinate ne lit que des indices entiers : décalages fractionnaires posés à la largeur d'une bougie
  const xn = ts.logicalToCoordinate(n); if (xn == null) return;
  const X = k => xn + k * ts.options().barSpacing;
  drawExtCtx(E, X, plotW);
  const P = E.pts.map(([k, v]) => [X(k), candles.priceToCoordinate(v)]);
  if (P.some(q => q[1] == null)) return;
  ctx.save(); ctx.strokeStyle = ctx.fillStyle = inkCol(E.color); ctx.lineWidth = 1.6; ctx.lineJoin = 'round';
  ctx.beginPath(); P.forEach((q, i) => i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1])); ctx.stroke();
  const [x, y] = P[P.length - 1], [xp, yp] = P[P.length - 2], a = Math.atan2(y - yp, x - xp);
  ctx.beginPath(); for (const s of [-1, 1]) { ctx.moveTo(x, y); ctx.lineTo(x - 9 * Math.cos(a + s * .45), y - 9 * Math.sin(a + s * .45)); } ctx.stroke();
  ctx.font = '9px sans-serif'; ctx.textBaseline = 'middle';
  // étiquette : à gauche du dernier segment (CrypNuevo), ou au-dessus du sommet du tracé (Eliz)
  const w = ctx.measureText(E.text).width, top = P.reduce((m, q) => q[1] < m[1] ? q : m);
  const xr = E.label === 'top' ? top[0] + w / 2 : (x + xp) / 2 - 8, yt = E.label === 'top' ? top[1] - 9 : (y + yp) / 2;
  ctx.textAlign = 'right'; ctx.fillText(E.text, xr, yt);
  hbHits.push({id: E.id, x0: xr - w - 4, x1: xr + 4, y0: yt - 8, y1: yt + 8});
  ctx.restore();
}
// lignes de niveau prolongées de la dernière bougie jusqu'à l'échelle des prix (23/12), même trait
function levelTails(plotW) {
  const x0 = chart.timeScale().timeToCoordinate(D.candles[D.candles.length - 1].time), h0 = chart.panes()[0].getHeight();
  if (confSel || x0 == null || x0 >= plotW) return;
  ctx.save();
  for (const lv of D.levels) { const s = lvStyle(lv, focusId === lv.id); if (!s.visible || !s.lineVisible) continue;
    const y = candles.priceToCoordinate(lv.price); if (y == null || y < 0 || y > h0) continue;
    ctx.strokeStyle = s.color; ctx.lineWidth = s.lineWidth;
    ctx.setLineDash(s.lineStyle === LW.LineStyle.Solid ? [] : s.lineStyle === LW.LineStyle.Dotted ? [1, 1] : [1, 4]);
    const yy = Math.round(y) + .5; ctx.beginPath(); ctx.moveTo(Math.max(0, x0), yy); ctx.lineTo(plotW, yy); ctx.stroke(); }
  ctx.restore();
}
// EMA 50 4h et 1D (bouton « EMA 50 », masquées par défaut) : l'échelle s'élargit pour montrer leur dernière valeur
let showEma = false;
const emaSeries = (D.emas || []).map(m => { const v = m.pts[m.pts.length - 1][1];
  const s = chart.addSeries(LW.LineSeries, {color: m.color, lineWidth: 1, visible: showEma, priceLineVisible: false, lastValueVisible: false,
    crosshairMarkerVisible: false, priceFormat, autoscaleInfoProvider: () => ({priceRange: {minValue: v, maxValue: v}})}, 0);
  s.setData(m.pts.map(([time, value]) => ({time, value}))); return s; });
function syncEma() { emaSeries.forEach(s => s.applyOptions({visible: showEma && !confSel})); }
function drawEmaNames() {
  if (!showEma || confSel) return;
  const ts = chart.timeScale(); ctx.save(); ctx.font = '9px sans-serif'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
  for (const m of (D.emas || [])) { const [t, v] = m.pts[m.pts.length - 1], x = ts.timeToCoordinate(t), y = candles.priceToCoordinate(v);
    if (x == null || y == null) continue; ctx.fillStyle = m.color; ctx.fillText(m.text + ' · ' + fmt(v, 0), x + 8, y); }
  ctx.restore();
}
let confBoxes = [];                          // étiquettes déjà posées pendant le tracé d'une confluence (25/12)
let mode = null;                             // 'forecast' | 'entries' : trajets affichés en grand
function drawOverlay() {
  const dpr = window.devicePixelRatio || 1, w = el.clientWidth, h = el.clientHeight;
  cv.width = w * dpr; cv.height = h * dpr; cv.style.width = w + 'px'; cv.style.height = h + 'px';
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
  const ts = chart.timeScale(), plotW = w - chart.priceScale('right').width();
  const bottom = h - ts.height();
  ctx.save(); ctx.beginPath(); ctx.rect(0, 0, plotW, bottom); ctx.clip();
  const bw = Math.max(ts.options().barSpacing, 2);
  // bandes clés de structure haute (20/12) : bleu clair sur toute la largeur, nom calé à droite
  bandHits = [];
  const tvOn = !mode && tvSel.size > 0;                    // alerte dessinée : ses légendes prennent la place des noms
  if (showBands && !confSel) { ctx.save(); clipPrice(plotW); ctx.font = '9px sans-serif'; ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
    for (const kb of (D.key_bands || [])) {
      const ya = candles.priceToCoordinate(kb.hi), yb = candles.priceToCoordinate(kb.lo);
      if (ya == null || yb == null || ya > chart.panes()[0].getHeight() || yb < 0) continue;   // hors du panneau du cours
      // (21/12) bande secondaire (`rank: "minor"`) : plus pâle, nom plus transparent
      ctx.fillStyle = kb.minor ? 'rgba(90,169,255,.07)' : 'rgba(90,169,255,.16)'; ctx.fillRect(0, ya, plotW, yb - ya); if (tvOn) continue;
      ctx.fillStyle = kb.minor ? 'rgba(31,111,209,.45)' : '#1f6fd1'; ctx.fillText(kb.text, plotW - 6, (ya + yb) / 2);
      // (21/12) le nom de la bande est cliquable : le texte va à son passage du chapitre « Bandes »
      const tw = ctx.measureText(kb.text).width, ym = (ya + yb) / 2;
      bandHits.push({id: kb.id, x0: plotW - 10 - tw, x1: plotW, y0: ym - 8, y1: ym + 8}); }
    ctx.restore(); }
  drawHyblock(plotW);
  // cœurs de confluence (20/12, bouton « Cœurs ») : bandes de la dernière bougie au bord droit, titre au-dessus ;
  // un clic sur une bande de cœur amène le texte au passage du cœur (coreHits, lu par le clic du graphe)
  coreHits = [];
  if (showCores && !confSel && !(mode && D.proj && D.proj[mode])) {
    const xa = Math.max(0, ts.timeToCoordinate(D.candles[D.candles.length - 1].time) || 0);
    ctx.font = '9px sans-serif';   // titres des cœurs en 9 px (Gauthier, 20/12)
    for (const c of (D.cores || [])) { const ya = candles.priceToCoordinate(c.hi), yb = candles.priceToCoordinate(c.lo);
      if (ya == null || yb == null) continue;
      ctx.fillStyle = 'rgba(239,83,80,.10)'; ctx.fillRect(xa, ya - 1, plotW - xa, Math.max(yb - ya, 2) + 2);
      ctx.fillStyle = 'rgba(239,83,80,.75)';
      ctx.fillText('Cœur ' + ((c.lo + c.hi) / 2000).toFixed(1).replace('.', ',') + 'k, ' + c.score, xa + 4, ya - 3);
      coreHits.push({id: c.id, x0: xa, x1: plotW, y0: ya - 11, y1: Math.max(yb, ya + 2) + 1}); } }
  // zones (mouvements cités dans l'analyse)
  for (const z of D.zones) {
    if (confSel) break;                                     // tracé d'une confluence : rien d'autre
    if (!showZones && focusId !== z.id) continue;          // masquées : seule la zone cliquée reste
    const x0 = ts.timeToCoordinate(z.t0), x1 = ts.timeToCoordinate(z.t1);
    if (x0 == null || x1 == null) continue;
    const y0 = candles.priceToCoordinate(z.hi), y1 = candles.priceToCoordinate(z.lo);
    const on = focusId === z.id;
    ctx.fillStyle = z.color + (on ? '40' : '1c'); ctx.strokeStyle = z.color + (on ? 'ff' : '88');
    ctx.lineWidth = on ? 2 : 1;
    const X = x0 - bw / 2, W = x1 - x0 + bw, Y = y0 - 4, H = y1 - y0 + 8;
    ctx.fillRect(X, Y, W, H); ctx.strokeRect(X, Y, W, H);
    ctx.fillStyle = z.color; ctx.font = '600 11px sans-serif'; ctx.fillText(z.id, X + 3, Y - 4);
  }
  // événement cliqué / survolé : plus de trait vertical (18/12), seul son rond grossit (drawMarkers)
  // noms des événements en petit (9 px, 19/12), au-dessus / au-dessous du rond
  if (!confSel) { ctx.font = '9px sans-serif'; ctx.textAlign = 'center';
    for (const e of D.events) { if (!showEv && focusId !== e.id) continue;      // bouton « Événements » : ronds et noms (23/12)
      if (!evShown(e) && focusId !== e.id) continue;        // à l'unité de structure : ses événements seuls (29/12)
      const x = barX(e.time, e.t_big), c = D.candles[idxOf(e.time)];
      if (x == null || !c) continue; const hi = e.where === 'high';
      const y = candles.priceToCoordinate(hi ? c.high : c.low); if (y == null) continue;
      const yc = hi ? y - 5 : y + 5, r = focusId === e.id ? 3.5 : 2;
      ctx.globalAlpha = 0.7; ctx.fillStyle = e.color; ctx.beginPath(); ctx.arc(x, yc, r, 0, 2 * Math.PI); ctx.fill();
      ctx.globalAlpha = 1; ctx.fillText(evLabel(e), x, hi ? y - 11 : y + 17); }
    ctx.textAlign = 'left'; }
  // trajets en grand : repères de timing (prospective) ou boîtes risque / gain (entrées)
  if (mode && D.proj && D.proj[mode] && !confSel) {
    const P = D.proj[mode], tx = css('--text'), mu = css('--muted');
    ctx.font = '11px sans-serif';
    for (const m of (P.marks || [])) { const x = ts.timeToCoordinate(m.time); if (x == null) continue;
      ctx.strokeStyle = mu; ctx.setLineDash([2, 4]); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, bottom); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = mu; ctx.fillText(m.label, x + 3, 64); }
    for (const bd of (P.bands || [])) {
      if ((bd.core || bd.zone) && !showCores) continue;
      if (bd.scen && hiddenIds.has(bd.scen)) continue;     // (21/12) cœur d'un scénario masqué : masqué aussi
      // (21/12) bande posée sur sa fenêtre de temps (zone du schéma : l'horloge du scénario)
      const xa = ts.timeToCoordinate(bd.t0 != null ? bd.t0 : D.candles[N - 1].time),
            xb = ts.timeToCoordinate(bd.t1 != null ? bd.t1 : D.proj.future[D.proj.future.length - 1]);
      const ya = candles.priceToCoordinate(bd.hi), yb = candles.priceToCoordinate(bd.lo);
      if (bd.zone) {                                       // zone du schéma : contour en tirets, fond très pâle
        if (xa != null && xb != null && ya != null && yb != null) {
          ctx.fillStyle = 'rgba(239,83,80,.04)'; ctx.fillRect(xa, ya, xb - xa, yb - ya);
          ctx.strokeStyle = 'rgba(239,83,80,.45)'; ctx.setLineDash([3, 3]); ctx.lineWidth = 1;
          ctx.strokeRect(xa, ya, xb - xa, yb - ya); ctx.setLineDash([]); }
        continue; }
      if (xa != null && xb != null && ya != null && yb != null) { ctx.fillStyle = 'rgba(239,83,80,.10)'; ctx.fillRect(xa, ya, xb - xa, yb - ya);
        if (bd.core) coreHits.push({id: bd.core, x0: xa, x1: xb, y0: ya - 11, y1: Math.max(yb, ya + 2) + 1});
        // cœurs (20/12) : nom en rouge légèrement transparent, « Cœur 46,7k, 4 » (score sans le mot)
        ctx.fillStyle = bd.core ? 'rgba(239,83,80,.75)' : mu; ctx.font = bd.core ? '9px sans-serif' : '11px sans-serif';
        ctx.fillText((bd.label || '').replace(/, score (\d+)/, ', $1'), xa + 4, ya - 3); ctx.font = '11px sans-serif'; }
    }
    if (mode === 'forecast') { const seen = P.paths.filter(p => !hiddenIds.has(p.id));
      if (seen.length === 1) { drawKeys(seen[0].keys || [], plotW);
        const [sid, i] = (keySel || '').split(':'), k = sid === seen[0].id && seen[0].keys[+i]; if (k) drawKeyTip(k, plotW); } }        // un seul scénario affiché : ses repères (26/12)
    for (const b of (P.boxes || [])) {
      if (hiddenIds.has(b.id)) continue;
      const on = mode === 'entries' && entryScen && b.scen && b.scen[entryScen];
      const x0 = ts.timeToCoordinate(on ? on.t0 : b.t0), x1 = ts.timeToCoordinate(on ? on.t1 : b.t1); if (x0 == null || x1 == null) continue;
      const Y = v => candles.priceToCoordinate(v), sh = b.side === 'short';
      const box = (a, c, col) => { const y0 = Y(Math.max(a, c)), y1 = Y(Math.min(a, c)); if (y0 == null || y1 == null) return;
        ctx.fillStyle = col; ctx.fillRect(x0, y0, x1 - x0, y1 - y0); };
      box(b.entry, b.stop, 'rgba(239,83,80,.16)'); box(b.entry, b.target, 'rgba(38,166,154,.16)');
      const hl = (v, col, dash) => { const y = Y(v); if (y == null) return; ctx.strokeStyle = col; ctx.setLineDash(dash);
        ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke(); ctx.setLineDash([]); };
      ctx.lineWidth = 1; hl(b.entry, tx, []); hl(b.stop, css('--down'), [4, 3]); hl(b.target, css('--up'), [4, 3]);
      if (b.key != null) { ctx.lineWidth = 0.8; hl(b.key, css('--down'), []); ctx.lineWidth = 1; }   // niveau clé du stop : trait fin rouge
      // légendes ancrées à la boîte, juste à droite de son bord droit, à la hauteur du niveau
      const lab = (v, dy, t, col) => { const y = Y(v); if (y == null) return; ctx.fillStyle = col;
        ctx.textAlign = 'left'; ctx.fillText(t, x1 + 6, y + dy); };
      // légendes à droite : règle du stop, niveau visé (nom et verdict de l'entrée : dans le texte, 18/12)
      if (b.rule) lab(b.stop, 4, b.rule, css('--down'));
      if (b.tgt) lab(b.target, 4, b.tgt, css('--up'));
      if (on) {                       // issue de l'entrée sur ce trajet, au-dessus de la boîte
        const yt = Y(Math.max(b.entry, b.stop, b.target)); if (yt != null) {
          ctx.fillStyle = css(on.st === 'ok' ? '--up' : on.st === 'stop' ? '--down' : '--muted');
          const w = ctx.measureText(on.msg).width, xm = Math.max(4, Math.min(x0, plotW - w - 8));
          ctx.textAlign = 'left'; ctx.fillText(on.msg, xm, yt - 6); } }
    }
  }
  if (!mode && !confSel) drawTv(plotW);                     // alertes d'entrée cochées (26/12)
  if (confSel) {                                            // bande du cœur, puis la confluence
    const c = confCore, ya = c && candles.priceToCoordinate(c.hi), yb = c && candles.priceToCoordinate(c.lo);
    if (ya != null && yb != null) { ctx.fillStyle = css('--text') + '14'; ctx.fillRect(0, ya, plotW, Math.max(yb - ya, 2));
      ctx.strokeStyle = css('--muted'); ctx.lineWidth = 1; ctx.setLineDash([4, 3]); ctx.strokeRect(0, ya, plotW, Math.max(yb - ya, 2)); ctx.setLineDash([]);
      ctx.fillStyle = css('--muted'); ctx.font = '600 11px sans-serif'; const w = ctx.measureText(c.title).width, yt = yb + 13;     // titre sous la bande : les tracés s'écrivent au-dessus
      ctx.fillText(c.title, plotW - 6 - w, yt); confBoxes = [[plotW - 6 - w, yt - 10, plotW - 6, yt + 2]]; }
    drawConf(confSel, plotW, bw);
  }
  // niveau focalisé : bandeau
  const lv = D.levels.find(l => l.id === focusId);
  if (lv) { const y = candles.priceToCoordinate(lv.price);
    if (y != null) { ctx.fillStyle = lv.color + '2a'; ctx.fillRect(0, y - 5, plotW, 10); } }
  levelTails(plotW); drawEmaNames();
  EXT.forEach(E => drawExtPath(E, plotW));
  ctx.restore();
}
chart.timeScale().subscribeVisibleLogicalRangeChange(() => requestAnimationFrame(drawOverlay));
new ResizeObserver(() => requestAnimationFrame(drawOverlay)).observe(el);

// ---------------- Navigation ----------------
const N = D.candles.length;
// place à droite pour le bout des tracés de CrypNuevo et d'Eliz quand ils sont affichés
const cnEnd = () => Math.max(0, ...EXT.filter(p => showExt[p.id]).map(p => Math.ceil(Math.max(...p.pts.map(q => q[0]))) + 3));
function initialView() { chart.timeScale().setVisibleLogicalRange({from: D.first, to: (D.last_i ?? N - 1) + Math.max(6, cnEnd())}); }
function idxOf(t) { let lo = 0, hi = N - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (D.candles[m].time <= t) lo = m; else hi = m - 1; } return lo; }
function showPrice(p) {
  // s'assurer que le niveau est dans l'échelle : élargit l'autoscale si besoin
  candles.applyOptions({autoscaleInfoProvider: orig => { const r = orig(); if (!r) return r;
    return {priceRange: {minValue: Math.min(r.priceRange.minValue, p), maxValue: Math.max(r.priceRange.maxValue, p)}, margins: r.margins}; }});
}
function setFocus(id, move) {
  focusId = id;
  document.querySelectorAll('[data-ref]').forEach(n => n.classList.toggle('on', n.dataset.ref === id));
  for (const [k, pl] of Object.entries(plines)) pl.applyOptions(lvStyle(D.levels.find(l => l.id === k), k === id));
  drawMarkers();
  if (move) {
    const e = D.events.find(x => x.id === id), z = D.zones.find(x => x.id === id), lv = D.levels.find(x => x.id === id);
    const r = chart.timeScale().getVisibleLogicalRange(), span = r ? Math.max(40, r.to - r.from) : 80;
    if (e) { const i = idxOf(e.time); chart.timeScale().setVisibleLogicalRange({from: i - span / 2, to: i + span / 2}); }
    if (z) { const pad = Math.max(25, (z.i1 - z.i0)); chart.timeScale().setVisibleLogicalRange({from: z.i0 - pad, to: z.i1 + pad}); }
    if (lv) showPrice(lv.price);
  }
  requestAnimationFrame(drawOverlay);
}
document.addEventListener('click', ev => {
  const n = ev.target.closest('[data-ref]'); if (n) setFocus(n.dataset.ref, true);
});
document.addEventListener('mouseover', ev => {
  const n = ev.target.closest('[data-ref]'); if (n && focusId !== n.dataset.ref) { focusId = n.dataset.ref; drawMarkers(); requestAnimationFrame(drawOverlay); }
});
// ---------------- Trajets en grand (entrées / prospective) sur le graphe principal ----------------
const projSeries = []; let futAxis = null; const hiddenIds = new Set(); let pathSeries = {};
function clearProj() { projSeries.forEach(x => chart.removeSeries(x)); projSeries.length = 0;
  if (futAxis) { chart.removeSeries(futAxis); futAxis = null; } }
function syncProjBtns() {
  for (const [id, m] of [['#fcbtn', 'forecast'], ['#enbtn', 'entries']]) { const b = $(id);
    b.hidden = !(D.proj && D.proj[m]); b.setAttribute('aria-pressed', String(mode === m));
    b.classList.toggle('on', mode === m); }
}
function setMode(m) {
  labelFam = D.label_family || null;               // hors choix de scénario : grammaire du scénario principal
  mode = mode === m ? null : m; clearProj(); pathSeries = {}; entryScen = null; escSeries = null;
  if (mode && D.proj && D.proj[mode]) {
    const P = D.proj[mode];
    futAxis = chart.addSeries(LW.LineSeries, {lineVisible: false, priceLineVisible: false, lastValueVisible: false,
      crosshairMarkerVisible: false, pointMarkersVisible: false, autoscaleInfoProvider: () => null}, 0);
    futAxis.setData(D.proj.future.map(t => ({time: t})));
    const tEnd = D.proj.future[D.proj.future.length - 1], tNow = D.candles[N - 1].time;
    for (const id of (P.levels || [])) { const lv = D.levels.find(l => l.id === id); if (!lv) continue;
      if (lvStyle(lv, false).visible) continue;        // déjà prolongé jusqu'à l'échelle (levelTails)
      const ext = chart.addSeries(LW.LineSeries, {...lvStyle(lv, false), visible: true,
        priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, pointMarkersVisible: false,
        autoscaleInfoProvider: () => null}, 0);
      ext.setData([{time: tNow, value: lv.price}, {time: tEnd, value: lv.price}]); projSeries.push(ext); }
    for (const p of P.paths) {
      const ls = chart.addSeries(LW.LineSeries, {color: css(p.muted ? '--muted' : '--text'), lineWidth: mode === 'forecast' ? 1 : 2,
        lineStyle: p.style, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
        pointMarkersVisible: false, priceFormat}, 0);
      ls.setData(p.data);
      if (p.labels.length) LW.createSeriesMarkers(ls, p.labels.map(l => ({time: l.time, position: l.pos,
        color: css('--text'), shape: 'circle', size: 0.4, text: l.text})));
      ls.applyOptions({visible: !hiddenIds.has(p.id)}); pathSeries[p.id] = ls;
      projSeries.push(ls);
    }
    // entrées : une colonne vide à droite des boîtes pour leurs légendes
    chart.timeScale().setVisibleLogicalRange({from: N - 1 - P.back, to: N - 1 + (P.fut || D.proj.fut_n) + (mode === 'entries' ? (window.matchMedia('(max-width: 900px)').matches ? 34 : 16) : 3)});
  } else initialView();
  syncProjBtns(); drawScLegend(); requestAnimationFrame(drawOverlay);
}
// Légende des trajets, au-dessus du graphe (15/12) : un bouton par scénario / entrée.
// Sélection unique : un clic n'affiche que cette entrée, ce scénario ou cette famille (bouton D, A…) ;
// à l'ouverture, la famille du premier scénario. Le texte défile jusqu'au paragraphe qui l'explique
// (ancre {#ID} dans les notes).
let solo = null;
function drawScLegend() {
  const box = $('#sclegend'), P = mode && D.proj && D.proj[mode];
  if (!P) { box.hidden = true; box.innerHTML = ''; return; }
  box.hidden = false;
  const btn = p => `<button data-sc="${esc(p.id)}" class="${solo === p.id ? 'on' : ''}"
    aria-pressed="${!hiddenIds.has(p.id)}">${esc(p.name || p.id)}</button>`;
  if (mode === 'entries') {     // entrées (boîtes) puis trajet du scénario sur lequel les poser (16/12)
    const fc = (D.proj.forecast && D.proj.forecast.paths) || [];
    box.innerHTML = (P.boxes || []).map(b => `<button data-sc="${esc(b.id)}" class="${solo === b.id ? 'on' : ''}">${esc(b.id)}</button>`).join('')
      + (fc.length ? '<span class="lgsep">Trajet :</span>'
        + `<button data-esc="" class="${entryScen ? '' : 'on'}">aucun</button>`
        + fc.map(p => `<button data-esc="${esc(p.id)}" class="${entryScen === p.id ? 'on' : ''}">${esc(p.id)}</button>`).join('') : '');
    return; }
  if (mode !== 'forecast') { box.innerHTML = P.paths.map(btn).join(''); return; }
  // scénarios : bouton de famille (D, A…) devant ses membres ; sélection unique (15/12)
  // (17/12) une ligne par famille ; un scénario seul (B) en gras comme les familles
  const fams = P.families || [], done = new Set(); let h = '', lastG = null;
  for (const p of P.paths) {
    const f = fams.find(q => q.members.includes(p.id)), g = f ? f.id : 'solo:' + p.id;
    if (lastG !== null && g !== lastG) h += '<span class="lgbr"></span>';
    lastG = g;
    if (f && !done.has(f.id)) { done.add(f.id);
      h += `<button class="fam${solo === 'fam:' + f.id ? ' on' : ''}" data-fam="${esc(f.id)}">${esc(f.name)}</button>`; }
    h += f ? btn(p) : btn(p).replace('class="', 'class="fam ');
  }
  box.innerHTML = h;
}
function showOnly(id) {            // entrées : une seule affichée à la fois
  solo = id; hiddenIds.clear();
  (D.proj.entries.paths || []).forEach(p => { if (p.id !== id) hiddenIds.add(p.id); });
  (D.proj.entries.boxes || []).forEach(b => { if (b.id !== id) hiddenIds.add(b.id); });
  applyHidden();
}
function applyHidden() {
  for (const [id, se] of Object.entries(pathSeries)) se.applyOptions({visible: !hiddenIds.has(id)});
  drawScLegend(); requestAnimationFrame(drawOverlay);
}
// Sur téléphone, la page défile sous le graphe collé en haut : on décale de sa hauteur.
function scrollToEl(el) {
  if (window.matchMedia('(max-width: 900px)').matches) {
    const top = el.getBoundingClientRect().top + window.scrollY - document.querySelector('.chartcol').offsetHeight - 8;
    window.scrollTo({top, behavior: 'smooth'});
  } else el.scrollIntoView({behavior: 'smooth', block: 'start'});
}
function goAnchor(id) {
  const a = document.getElementById('anc-' + id); if (!a) return false;
  const block = a.closest('.cell, li, p') || a; openFolds(block);
  scrollToEl(a);                                                        // au nom de l'entrée
  block.classList.add('flash'); setTimeout(() => block.classList.remove('flash'), 1600); return true;
}
function goSection(fig) {          // titre de la section qui contient la figure
  let n = document.querySelector(fig);
  // la figure peut être dans un onglet replié : remonter au bloc de premier niveau du texte
  while (n && n.parentElement && !n.parentElement.classList.contains('text')) n = n.parentElement;
  while (n && n.tagName !== 'H3') n = n.previousElementSibling;
  if (n) { openFolds(n); scrollToEl(n); }
}
function fcShow(ids, sel) {        // scénarios : n'affiche que `ids` ; `sel` = bouton sélectionné
  solo = sel; hiddenIds.clear(); keySel = null; markKey();
  const fam = String(sel || ids[0] || '').replace(/^fam:/, '')[0];          // famille du choix → grammaire des étiquettes
  labelFam = D.events.some(e => e.alt && e.alt[fam]) ? fam : (D.label_family || null);
  (D.proj.forecast.paths || []).forEach(p => { if (!ids.includes(p.id)) hiddenIds.add(p.id); });
  applyHidden();
}
// Entrées posées sur le trajet d'un scénario (16/12) : la boîte se place au moment où le trajet
// déclenche l'entrée et s'étend jusqu'à la cible ou au stop ; sans scénario, la boîte seule.
let entryScen = null, escSeries = null;
function setEntryScen(id) {
  entryScen = id || null;
  if (escSeries) { const i = projSeries.indexOf(escSeries); if (i >= 0) projSeries.splice(i, 1);
    try { chart.removeSeries(escSeries); } catch (e) {} escSeries = null; }
  const p = entryScen && ((D.proj.forecast && D.proj.forecast.paths) || []).find(q => q.id === entryScen);
  if (p && mode === 'entries') {
    escSeries = chart.addSeries(LW.LineSeries, {color: css('--text'), lineWidth: 1, lineStyle: p.style,
      priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, pointMarkersVisible: false, priceFormat}, 0);
    escSeries.setData(p.data);
    if (p.labels.length) LW.createSeriesMarkers(escSeries, p.labels.map(l => ({time: l.time, position: l.pos,
      color: css('--text'), shape: 'circle', size: 0.4, text: l.text})));
    projSeries.push(escSeries);
  }
  drawScLegend(); requestAnimationFrame(drawOverlay);
}
$('#sclegend').addEventListener('click', ev => {
  const eb = ev.target.closest('button[data-esc]');
  if (eb) { setEntryScen(eb.dataset.esc); return; }
  const fb = ev.target.closest('button[data-fam]');
  if (fb) { const f = (D.proj.forecast.families || []).find(q => q.id === fb.dataset.fam);
    if (f) { fcShow(f.members, 'fam:' + f.id); goAnchor(f.id); } return; }
  const b = ev.target.closest('button[data-sc]'); if (!b) return;
  const id = b.dataset.sc;
  if (mode === 'entries') showOnly(id); else fcShow([id], id);
  goAnchor(id);
});
// Clic sur une référence de scénario ({D3}) : ce trajet seul sur le graphe, sans défilement (15/12).
document.addEventListener('click', ev => { const b = ev.target.closest('[data-scref]'); if (!b || !D.proj || !D.proj.forecast) return;
  const card = b.closest('.ecard'), anc = card && card.querySelector('.anc');
  if (anc && D.proj.entries) {        // pastille d'une fiche d'entrée : l'entrée posée sur ce trajet (16/12)
    if (mode !== 'entries') { solo = null; hiddenIds.clear(); setMode('entries'); }
    showOnly(anc.id.slice(4)); setEntryScen(b.dataset.scref); return; }
  if (mode !== 'forecast') { solo = null; hiddenIds.clear(); setMode('forecast'); }
  fcShow([b.dataset.scref], b.dataset.scref); });
// Tableau comparatif des entrées : clic sur l'identifiant → sa fiche et l'entrée seule sur le graphe (15/12).
document.addEventListener('click', ev => { const b = ev.target.closest('[data-eref]'); if (!b || !D.proj || !D.proj.entries) return;
  if (mode !== 'entries') { solo = null; hiddenIds.clear(); setMode('entries'); }
  showOnly(b.dataset.eref); goAnchor(b.dataset.eref); });
// Clic sur le titre d'un scénario ou d'une entrée dans le texte : il s'affiche sur le graphe (13/12).
// Scénario : seul ce trajet (ou sa famille : D → D1 + D2) ; entrée : seule cette entrée.
document.addEventListener('click', ev => {
  const h = ev.target.closest('.text .cell .ch'); if (!h || ev.target.closest('.ref')) return;
  const a = h.querySelector('.anc'); if (!a || !D.proj) return;
  const id = a.id.slice(4), P = D.proj;
  const paths = (P.forecast && P.forecast.paths) || [];
  const hit = paths.filter(q => q.id === id || (id.length === 1 && String(q.id).charAt(0) === id && String(q.id).length > 1));
  if (hit.length) {
    if (mode !== 'forecast') { solo = null; hiddenIds.clear(); setMode('forecast'); }
    fcShow(hit.map(q => q.id), hit.length > 1 ? 'fam:' + id : hit[0].id); return;
  }
  if (((P.entries && P.entries.boxes) || []).some(b => b.id === id)) {
    if (mode !== 'entries') { solo = null; hiddenIds.clear(); setMode('entries'); }
    showOnly(id);
  }
});
function fcFirstOnly() {           // scénarios : le premier seul (D1) à l'ouverture (15/12)
  const ps = D.proj.forecast.paths || [];             // à l'ouverture : le premier scénario seul (15/12)
  if (ps.length) fcShow([ps[0].id], ps[0].id);
}
$('#fcbtn').onclick = () => { solo = null; hiddenIds.clear(); setMode('forecast');
  if (mode) { fcFirstOnly(); goSection('figure.forecastfig'); } };
// Légende du graphe de la section 5 : masquer / afficher chaque scénario.
// Sélection unique : un scénario (ou une famille) affiché, les autres masqués (15/12).
document.addEventListener('click', ev => { const b = ev.target.closest('.fclegend button'); if (!b) return;
  const fig = b.closest('figure'); if (!fig) return;
  const ids = b.dataset.ffam ? b.dataset.members.split(' ') : [b.dataset.fsc];
  fig.querySelectorAll('g.fsc').forEach(g => g.classList.toggle('off', !ids.includes(g.dataset.id)));
  fig.querySelectorAll('.fclegend button').forEach(x => x.classList.toggle('on', x === b));
  goAnchor(b.dataset.ffam || b.dataset.fsc);
});
$('#enbtn').onclick = () => { solo = null; hiddenIds.clear(); setMode('entries');
  if (mode) { const first = (D.proj.entries.boxes[0] || {}).id; if (first) showOnly(first); if (!first || !goAnchor(first)) goSection('.entriesfig'); } };
// Copie du code d'alertes / du script Pine (presse-papiers, avec repli pour iPhone et iframes).
function copyText(t) {
  const fallback = () => { const ta = document.createElement('textarea'); ta.value = t; ta.setAttribute('readonly', '');
    ta.style.position = 'fixed'; ta.style.opacity = '0'; document.body.appendChild(ta); ta.select();
    ta.setSelectionRange(0, t.length); let ok = false; try { ok = document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(ta); return ok; };
  if (navigator.clipboard && window.isSecureContext)
    return navigator.clipboard.writeText(t).then(() => true, () => fallback());
  return Promise.resolve(fallback());
}
document.addEventListener('click', ev => { const b = ev.target.closest('.tvcopy'); if (!b) return;
  const src = document.getElementById(b.dataset.copy); if (!src) return;
  const ok = b.nextElementSibling && b.nextElementSibling.classList.contains('tvok') ? b.nextElementSibling : null;
  copyText(src.value).then(r => { if (ok) { ok.textContent = r ? 'Copié' : 'Copie impossible : sélectionner le code à la main'; setTimeout(() => ok.textContent = '', 2500); } });
});
// Panneau des alertes d'entrée (26/12) : le code ne garde que les entrées et les alertes cochées
function tvCode() {
  return D.alerts.parts.filter(p => !p.e || tvSel.has(p.e)).map(p => {
    if (!p.e) return p.t; const f = tvSel.get(p.e); return p.t.replace(/\|A[a-z]*$/, '|A' + [...'zqhsbulnc'].filter(k => f.has(k)).join('')); }).join(';');
}
function tvSync(view) {
  const code = tvCode(), n = tvSel.size, mute = [...tvSel].filter(([, f]) => !f.size).map(([i]) => i);
  const src = $('#tv-code'), shown = document.querySelector('.tvcode'); if (src) src.value = code; if (shown) shown.textContent = code;
  const btn = document.querySelector('.tvcopy[data-copy="tv-code"]');
  if (btn) btn.textContent = "Copier le code d'alertes (" + (n ? n + (n > 1 ? ' alertes' : ' alerte') : 'sans entrée') + ')';
  const note = document.querySelector('.tvnote');
  if (note) note.textContent = !n ? "Aucune entrée cochée : le code garde niveaux, bandes, signaux et trajets, sans alerte d'entrée."
    : mute.length ? mute.join(', ') + ' : aucune alerte cochée, zone seulement tracée.'
    : 'Les cloches portent le numéro de l\u2019alerte. ' + ((D.alerts.entries.find(q => q.id === tvMain) || {}).local ? 'La plage locale' : 'Le tracé du MSS') + ' est un schéma, pas une prévision.';
  document.querySelectorAll('.tvent').forEach(d => { const id = d.dataset.tvent, f = tvSel.get(id);
    d.classList.toggle('on', id === tvMain); d.querySelector('[data-tve]').checked = !!f; d.querySelector('.tvmore').hidden = !f;
    if (f) d.querySelectorAll('[data-step]').forEach(li => { const k = li.dataset.step, e = D.alerts.entries.find(q => q.id === id);
      li.classList.toggle('off', !(k === 'm' ? f.has('q') || f.has('h') : k === 'p' ? e.mss || f.has('s') : f.has(k))); }); });
  const all = document.querySelector('.tvall'); if (all) all.textContent = n === D.alerts.entries.length ? 'Tout décocher' : 'Tout cocher';
  if (view) {                                  // sortir des vues Scénarios / Entrées, faire tenir les niveaux à l'écran
    if (mode) setMode(mode);
    const e = D.alerts.entries.find(q => q.id === tvMain);
    if (e) { const ps = (e.local ? [e.lo, Math.max(e.hi + e.stop_add * 1.6, e.stop_min || 0), e.target] : [e.lo, e.hi, e.stop, e.target, e.entry]).concat(['before', 'back', 'cut'].filter(k => e[k]).map(k => e[k].price));
      candles.applyOptions({autoscaleInfoProvider: orig => { const r = orig(); if (!r) return r;
        return {priceRange: {minValue: Math.min(r.priceRange.minValue, ...ps), maxValue: Math.max(r.priceRange.maxValue, ...ps)}, margins: r.margins}; }});
      const sm = window.matchMedia('(max-width: 900px)').matches; chart.timeScale().setVisibleLogicalRange({from: N - 1 - (sm ? 20 : 50), to: N - 1 + (sm ? 40 : 34)}); }
    else { candles.applyOptions({autoscaleInfoProvider: undefined}); initialView(); }
  }
  requestAnimationFrame(drawOverlay); setTimeout(() => requestAnimationFrame(drawOverlay), 60);
}
if (D.alerts) {
  const add = e => tvSel.set(e.id, new Set(e.flags));
  document.addEventListener('change', ev => { const a = ev.target.dataset || {};
    if (a.tve) { const e = D.alerts.entries.find(q => q.id === a.tve);
      if (ev.target.checked) { add(e); tvMain = e.id; document.querySelectorAll('[data-tvf^="' + e.id + ':"]').forEach(c => { c.checked = true; }); }
      else { tvSel.delete(e.id); if (tvMain === e.id) tvMain = [...tvSel.keys()].pop() || null; }
      tvSync(true); }
    if (a.tvf) { const [i, f] = a.tvf.split(':'); if (tvSel.has(i)) { tvSel.get(i)[ev.target.checked ? 'add' : 'delete'](f); tvMain = i; tvSync(true); } } });
  document.addEventListener('click', ev => { if (!ev.target.closest('.tvall')) return;
    if (tvSel.size === D.alerts.entries.length) { tvSel.clear(); tvMain = null; }
    else { D.alerts.entries.forEach(e => { if (!tvSel.has(e.id)) add(e); }); tvMain = tvMain || D.alerts.entries[0].id;
      document.querySelectorAll('[data-tvf]').forEach(c => { const [i, f] = c.dataset.tvf.split(':'); c.checked = tvSel.get(i).has(f); }); }
    tvSync(true); });
  tvSync(false);
}
document.addEventListener('click', ev => { const b = ev.target.closest('.bigbtn'); if (!b) return;
  if (mode !== b.dataset.mode) { solo = null; hiddenIds.clear(); setMode(b.dataset.mode);
    if (mode === 'entries' && D.proj.entries.boxes[0]) showOnly(D.proj.entries.boxes[0].id);
    if (mode === 'forecast') fcFirstOnly(); }
  if (window.matchMedia('(max-width: 900px)').matches) window.scrollTo({top: 0, behavior: 'smooth'}); });
syncProjBtns();
$('#all').onclick = () => chart.timeScale().fitContent();
function syncZonesBtn() { const b = $('#zonesbtn'); b.setAttribute('aria-pressed', String(showZones));
  b.textContent = 'Zones M'; }                       // (20/12) état lu sur le bouton enfoncé
$('#zonesbtn').onclick = () => { showZones = !showZones; syncZonesBtn();
  requestAnimationFrame(drawOverlay); };
if (!D.zones.length) $('#zonesbtn').hidden = true;
function syncCoresBtn() { const b = $('#corebtn'); b.setAttribute('aria-pressed', String(showCores));
  b.textContent = 'Cœurs'; }
if ((D.cores || []).length) { $('#corebtn').hidden = false; syncCoresBtn();
  $('#corebtn').onclick = () => { showCores = !showCores; syncCoresBtn();
    requestAnimationFrame(drawOverlay); }; }
function hbBtn(sel, n, get, flip) { const b = $(sel); if (!n) return; b.hidden = false;
  const sync = () => b.setAttribute('aria-pressed', String(get())); sync();
  b.onclick = () => { flip(); sync(); requestAnimationFrame(drawOverlay); }; }
hbBtn('#emabtn', (D.emas || []).length, () => showEma, () => { showEma = !showEma; syncEma(); });
hbBtn('#evbtn', D.events.length, () => showEv, () => { showEv = !showEv; syncLevels(); });
hbBtn('#bandbtn', (D.key_bands || []).length, () => showBands, () => { showBands = !showBands; });
hbBtn('#liqbtn', HB.liq.length, () => showLiq, () => { showLiq = !showLiq; });
hbBtn('#wallbtn', HB.oi.length, () => showWall, () => { showWall = !showWall; });
// (25/12) nouveau tracé depuis l'analyse précédente : nom du bouton en rouge
for (const [id, sel] of [['CN', '#cnbtn'], ['EL', '#elbtn'], ['RL', '#rlbtn']]) { const p = EXT.find(q => q.id === id && q.new);
  if (p) { $(sel).classList.add('fresh'); $(sel).title = 'Nouveau tracé depuis la dernière analyse : ' + p.text; } }
for (const [id, sel] of [['CN', '#cnbtn'], ['EL', '#elbtn'], ['RL', '#rlbtn']]) hbBtn(sel, EXT.some(p => p.id === id) ? 1 : 0, () => showExt[id], () => {
  showExt[id] = !showExt[id]; const r = chart.timeScale().getVisibleLogicalRange();
  if (showExt[id] && r && r.to < N - 1 + cnEnd()) chart.timeScale().setVisibleLogicalRange({from: r.from, to: N - 1 + cnEnd()}); });
// ancienneté des posts, tenue à jour tant que la page est ouverte
function twAges() { document.querySelectorAll('.twage').forEach(n => {
  const m = Math.max(0, Math.floor((Date.now() / 1000 - n.dataset.ts) / 60)), j = Math.floor(m / 1440), h = Math.floor(m % 1440 / 60);
  n.textContent = 'il y a ' + (j ? j + ' j' + (h ? ' ' + h + ' h' : '') : h ? h + ' h' + (m % 60 ? ' ' + m % 60 + ' min' : '') : m + ' min'); }); }
twAges(); setInterval(twAges, 60000);
document.addEventListener('click', ev => { const old = document.getElementById('lightbox');
  if (old) { old.remove(); return; }
  const im = ev.target.closest('.twimg img'); if (!im) return;
  const box = document.createElement('div'); box.id = 'lightbox'; const big = new Image(); big.src = im.src; big.alt = im.alt;
  box.appendChild(big); document.body.appendChild(box); });
document.addEventListener('keydown', ev => { if (ev.key === 'Escape') document.getElementById('lightbox')?.remove(); });
if (D.levels.some(l => l.rank === 'hidden')) { const b = $('#lvbtn'); b.hidden = false;
  b.onclick = () => { showAllLv = !showAllLv; b.setAttribute('aria-pressed', String(showAllLv));
    for (const [k, pl] of Object.entries(plines)) pl.applyOptions(lvStyle(D.levels.find(l => l.id === k), k === focusId)); }; }
syncZonesBtn();
$('#theme').onclick = () => {
  const r = document.documentElement;
  const cur = r.dataset.theme || 'light';
  r.dataset.theme = cur === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem('wy-theme', r.dataset.theme); } catch (e) {}
  applyTheme();
};
try { const t = localStorage.getItem('wy-theme'); if (t) document.documentElement.dataset.theme = t; } catch (e) {}


// ---------------- Légende (crosshair) + lien bougie → ligne ----------------
const evByTime = Object.fromEntries(D.events.map(e => [e.time, e]));
function legend(t) {
  const c = t != null ? D.candles[idxOf(t)] : D.candles[N - 1];
  // légende réduite au symbole et à l'unité de temps (13/12) : OHLC, volume et OI se lisent
  // dans le tableau des événements et le texte
  $('#legend').innerHTML = `<b>${D.symbol} ${bigView && SV ? SV.tf : D.timeframe}</b>`;
  const e = evByTime[c.time];
  document.querySelectorAll('tr.row[data-ref]').forEach(n => n.classList.toggle('on', !!e && n.dataset.ref === e.id));
}
chart.subscribeCrosshairMove(p => legend(p && p.time != null ? p.time : null));
// Clic sur le graphe → la ligne correspondante du panneau :
//  1) la légende d'un niveau, à droite près de l'axe (pas le pointillé) → sa ligne du tableau Niveaux ;
//  2) sinon une bougie d'événement (± 1 bougie, clic près de son marqueur) → sa ligne Événements ;
//  3) sinon un rectangle de zone M (visible) → le passage du texte qui la cite.
// Ouvre les blocs repliés (<details>) qui contiennent un élément visé.
function openFolds(el) { for (let d = el && el.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; }
function goText(id) {
  setFocus(id, false);
  const ref = document.querySelector(`.text [data-ref="${CSS.escape(id)}"]`);
  if (!ref) return;
  const block = ref.closest('li, p') || ref;
  openFolds(block);
  block.scrollIntoView({behavior: 'smooth', block: 'center'});
  block.classList.add('flash'); setTimeout(() => block.classList.remove('flash'), 1600);
}
function goRow(table, id) {
  setFocus(id, false);
  const row = document.querySelector(`${table} tr.row[data-ref="${CSS.escape(id)}"]`);
  if (row) openFolds(row);
  if (row) { row.scrollIntoView({behavior: 'smooth', block: 'start'});
    row.classList.add('flash'); setTimeout(() => row.classList.remove('flash'), 1600); }
}
// Niveaux : seul un clic sur leur légende à droite (étiquette du niveau près de l'axe des prix)
// les met en surbrillance et amène le texte à leur ligne ; un clic sur le pointillé ne fait rien.
function levelAtLegend(x, y) {
  const plotW = el.clientWidth - chart.priceScale('right').width();
  const h0 = chart.panes()[0] ? chart.panes()[0].getHeight() : el.clientHeight;
  if (x < plotW - 70 || y > h0) return null;
  let best = null;
  for (const lv of D.levels) {
    const ly = candles.priceToCoordinate(lv.price); if (ly == null) continue;
    const d = Math.abs(ly - y); if (d <= 9 && (!best || d < best.d)) best = {lv, d};
  }
  return best && best.lv;
}
el.addEventListener('click', ev => {
  const r = el.getBoundingClientRect(), lv = levelAtLegend(ev.clientX - r.left, ev.clientY - r.top);
  if (lv) goRow('#levels', lv.id);
});
el.addEventListener('mousemove', ev => {
  const r = el.getBoundingClientRect();
  const x = ev.clientX - r.left, y = ev.clientY - r.top;
  const onBand = bandHits.concat(hbHits).some(q => x >= q.x0 && x <= q.x1 && y >= q.y0 && y <= q.y1);
  el.style.cursor = levelAtLegend(x, y) || onBand ? 'pointer' : '';
});
chart.subscribeClick(p => {
  if (p && p.point) { const h = coreHits.find(r => p.point.x >= r.x0 && p.point.x <= r.x1 && p.point.y >= r.y0 - 3 && p.point.y <= r.y1 + 3);
    if (h) { goAnchor(h.id); return; }                   // clic sur un cœur → son passage du chapitre (20/12)
    const kb = bandHits.find(r => p.point.x >= r.x0 && p.point.x <= r.x1 && p.point.y >= r.y0 && p.point.y <= r.y1);
    if (kb) { goAnchor(kb.id); return; }
    const hb = hbHits.find(r => p.point.x >= r.x0 && p.point.x <= r.x1 && p.point.y >= r.y0 && p.point.y <= r.y1);
    if (hb) { goAnchor(hb.id); return; } }               // clic sur le nom d'une bande → son passage (21/12)
  if (!p || p.time == null) return;
  if (mode && D.proj && D.proj[mode] && p.point && p.paneIndex === 0 && p.time > D.candles[N - 1].time) {
    const pr = candles.coordinateToPrice(p.point.y);
    const bd = (D.proj[mode].bands || []).find(b => b.core && showCores && pr != null && pr >= b.lo - 40 && pr <= b.hi + 40);
    if (bd) { goAnchor(bd.core); return; }
  }
  if (p.point && levelAtLegend(p.point.x, p.point.y)) return;   // clic sur une légende de niveau : traité à part
  const i = idxOf(p.time);
  let best = null;
  for (const e of D.events) {
    if (!evShown(e)) continue;
    const d = bigView && SV ? (bigAt(e.time) === bigAt(D.candles[i].time) ? 0 : 9) : Math.abs(idxOf(e.time) - i); if (d > 1) continue;
    if (p.point && p.paneIndex === 0) {          // en zone de prix : seulement près du marqueur
      const y = candles.priceToCoordinate(e.price);
      if (y != null && Math.abs(y - p.point.y) > 40) continue;
    }
    if (!best || d < best.d) best = {e, d};
  }
  if (best) { goRow('#events', best.e.id); return; }
  if (p.point && p.paneIndex === 0) {
    const pr = candles.coordinateToPrice(p.point.y);
    const z = D.zones.find(z => (showZones || focusId === z.id) && p.time >= z.t0 && p.time <= z.t1
                                && pr != null && pr >= z.lo && pr <= z.hi);
    if (z) goText(z.id);
  }
});

// ---------------- Confluences d'un cœur (18/12) : tracé d'une confluence à la fois ----------------
// confSel / confSeries / confCore : déclarés avec les niveaux (utilisés par lvStyle et drawMarkers)
const fmtP = v => Math.round(v).toLocaleString('fr-FR').replace(/\u202f|\u00a0/g, ' ');
function drawConf(it, plotW, bw) {
  const d = it.draw, ts = chart.timeScale(), Y = v => candles.priceToCoordinate(v), X = t => ts.timeToCoordinate(t);
  const col = it.color, txt = it.label.includes('order block') ? it.label.replace(/ \(.*\)$/, '')
    : it.family === 'fvg' ? it.label.split(',')[0] : it.fam_name + ' · ' + it.label;
  ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1.5; ctx.font = '11px sans-serif'; ctx.textAlign = 'left';
  // (25/12) étiquettes sans chevauchement : ramenées dans le graphe, puis montées tant qu'elles en couvrent une autre
  const label = (t, x, y) => { const w = ctx.measureText(t).width; x = Math.max(4, Math.min(x, plotW - w - 6));
    for (let k = 0; k < 8 && confBoxes.some(b => x < b[2] + 4 && x + w > b[0] - 4 && y - 10 < b[3] && y + 2 > b[1]); k++) y -= 13;
    confBoxes.push([x, y - 10, x + w, y + 2]); ctx.save(); ctx.setLineDash([]); ctx.strokeStyle = css('--bg'); ctx.lineWidth = 3; ctx.lineJoin = 'round';
    ctx.strokeText(t, x, y); ctx.restore(); ctx.fillStyle = col; ctx.fillText(t, x, y); };
  const hline = (v, x0, lab, w) => { const y = Y(v); if (y == null) return; ctx.lineWidth = w || 1.5; ctx.beginPath();
    ctx.moveTo(x0, y); ctx.lineTo(plotW, y); ctx.stroke(); if (lab) label(lab, Math.max(x0, 4) + 4, y - 4); };
  const band = (lo, hi, x0, a, xe) => { const y0 = Y(hi), y1 = Y(lo); if (y0 == null || y1 == null) return;
    ctx.fillStyle = col + (a || '30'); ctx.fillRect(x0, y0, (xe ?? plotW) - x0, Math.max(y1 - y0, 2)); ctx.fillStyle = col; };
  if (d.kind === 'box') {                                   // order block / FVG : la bougie, puis la zone projetée
    const x0 = X(d.t), x1 = d.t1 != null ? X(d.t1) : x0, lo = d.lo ?? it.lo, hi = d.hi ?? it.hi;
    if (x0 != null) { const y0 = Y(hi), y1 = Y(lo);
      const xc = d.t_cut != null ? X(d.t_cut) : null;        // FVG retracé en partie (25/12) : après cette bougie, la partie intacte
      if (y0 != null && y1 != null) {
        if (xc != null) { band(lo, hi, x0 - bw / 2, '26', xc + bw / 2); band(it.lo, it.hi, xc + bw / 2, '26'); }
        else band(lo, hi, x0 - bw / 2, '26');
        ctx.lineWidth = 2;
        ctx.strokeRect(x0 - bw / 2 - 2, y0 - 2, (x1 ?? x0) - x0 + bw + 4, y1 - y0 + 4);
        label(txt, x0 + bw, y0 - 6); }
      if (d.line != null) hline(d.line, x0, 'milieu (CE) · ' + fmtP(d.line), 1); }
  } else if (d.kind === 'fib' && d.leg) {                    // la jambe et ses retracements
    const [ta, pa, tb, pb] = d.leg, xa = X(ta), xb = X(tb);
    if (xa != null && xb != null) { const ya = Y(pa), yb = Y(pb);
      if (ya != null && yb != null) { ctx.setLineDash([5, 4]); ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(xa, ya); ctx.lineTo(xb, yb); ctx.stroke(); ctx.setLineDash([]);
        ctx.beginPath(); ctx.arc(xa, ya, 4, 0, 7); ctx.fill(); ctx.beginPath(); ctx.arc(xb, yb, 4, 0, 7); ctx.fill(); }
      const bd = d.band || [0.618, 0.786];
      if (d.ratio == null) band(pb + (pa - pb) * bd[0], pb + (pa - pb) * bd[1], xb, '22');
      for (const r of [0, ...(d.ratios || [0.5, 0.618, 0.705, 0.786]), 1]) { const v = pb + (pa - pb) * r, on = d.ratio === r;
        ctx.setLineDash(on || r === 0 || r === 1 ? [] : [3, 3]);
        hline(v, xb, null, on ? 2.5 : 1); ctx.setLineDash([]); if (Y(v) != null) label(String(r).replace('.', ',') + ' · ' + fmtP(v), plotW, Y(v) - 4); }
      label(it.label, Math.min(xa, xb) + 4, Math.min(Y(pa) ?? 20, Y(pb) ?? 20) - 18); }
  } else if (d.kind === 'liq') {                             // les sommets / creux égaux
    const xs = (d.ts || []).map(X).filter(x => x != null); hline(it.lo, xs.length ? Math.min(...xs) : 0, txt);
    for (const x of xs) { const y = Y(it.lo); if (y != null) { ctx.beginPath(); ctx.arc(x, y, 5, 0, 7); ctx.stroke(); } }
  } else if (d.kind === 'vp') {                              // POC (bande), VAH, VAL depuis le SC
    const x0 = Math.max(X(d.t) ?? 0, 0); band(d.poc[0], d.poc[1], x0, '40');
    const yp = Y(d.poc[1]); if (yp != null) label('POC · ' + fmtP(d.poc[0]) + '–' + fmtP(d.poc[1]), x0 + 4, yp - 4);
    hline(d.vah, x0, 'VAH · ' + fmtP(d.vah), 1); hline(d.val, x0, 'VAL · ' + fmtP(d.val), 1);
  } else if (d.kind === 'curve') {                           // la courbe est une série ; étiquette au bout
    const p = d.pts[d.pts.length - 1], x = X(p[0]), y = Y(p[1]); if (x != null && y != null) ctx.fillText(txt + ' · ' + fmtP(p[1]), Math.min(x + 8, plotW - 200), y - 6);
  } else {                                                   // niveau Wyckoff : la bande ou la ligne
    if (it.hi - it.lo > 1) band(it.lo, it.hi, 0); hline(it.hi, 0, txt + ' · ' + (it.hi - it.lo > 1 ? fmtP(it.lo) + '–' + fmtP(it.hi) : fmtP(it.lo)));
  }
  ctx.textAlign = 'left';
}
function confRange(it) {          // instants et prix à montrer pour lire le tracé
  const d = it.draw, t = [], p = [it.lo, it.hi];
  if (d.t != null) t.push(d.t); if (d.t1 != null) t.push(d.t1);
  if (d.leg) { if (d.leg[0] != null) t.push(d.leg[0]); if (d.leg[2] != null) t.push(d.leg[2]); p.push(d.leg[1], d.leg[3]); }
  if (d.ts) t.push(...d.ts); if (d.kind === 'vp') p.push(d.vah, d.val);
  if (d.pts) { t.push(d.pts[0][0]); p.push(...d.pts.map(q => q[1])); }
  return {t, p};
}
function confIsolate() {          // niveaux, ronds, trajets : masqués pendant le tracé, rétablis après
  for (const [k, pl] of Object.entries(plines)) pl.applyOptions(lvStyle(D.levels.find(l => l.id === k), k === focusId));
  for (const x of projSeries) x.applyOptions({visible: !confSel && !(Object.entries(pathSeries).some(([id, s]) => s === x && hiddenIds.has(id)))});
  syncEma(); drawMarkers();
}
function hideConf() { const had = !!confSel; confSel = null; confCore = null; if (confSeries) { chart.removeSeries(confSeries); confSeries = null; }
  if (had) confIsolate();
  $('#confhide').hidden = true; document.querySelectorAll('button.conf').forEach(n => n.classList.remove('on'));
  candles.applyOptions({autoscaleInfoProvider: undefined}); requestAnimationFrame(drawOverlay); }
function showConf(key) {
  const [cid, k] = key.split(':'), c = (D.cores || []).find(x => x.id === cid), it = c && c.items[+k];
  if (!it) return;
  const same = confSel === it; hideConf(); if (same) return;
  confSel = it; confCore = c; $('#confhide').hidden = false; confIsolate();
  document.querySelectorAll(`button.conf[data-conf="${CSS.escape(key)}"]`).forEach(n => n.classList.add('on'));
  if (it.draw.kind === 'curve') { confSeries = chart.addSeries(LW.LineSeries, {color: it.color, lineWidth: 2,
      priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, autoscaleInfoProvider: () => null}, 0);
    confSeries.setData(it.draw.pts.map(([time, value]) => ({time, value}))); }
  const {t, p} = confRange(it), lo = Math.min(...p), hi = Math.max(...p);
  candles.applyOptions({autoscaleInfoProvider: orig => { const r = orig(); if (!r) return r;
    return {priceRange: {minValue: Math.min(r.priceRange.minValue, lo), maxValue: Math.max(r.priceRange.maxValue, hi)}, margins: r.margins}; }});
  if (t.length) { const i0 = idxOf(Math.min(...t)); chart.timeScale().setVisibleLogicalRange({from: Math.min(i0 - 6, N - 40), to: N + 6}); }
  requestAnimationFrame(drawOverlay);                      // le texte reste sur la confluence (19/12)
}
document.addEventListener('click', ev => {
  const b = ev.target.closest('button.conf[data-conf]'); if (b) { showConf(b.dataset.conf); return; }
  const r = ev.target.closest('[data-coreref]'); if (r) goAnchor(r.dataset.coreref);
});
$('#confhide').onclick = hideConf;

// ---------------- Tables ----------------
$('#levels tbody').innerHTML = D.levels.map(l => `<tr class="row" data-ref="${esc(l.id)}">
  <td><button class="ref sq" data-ref="${esc(l.id)}">${esc(l.tag)}</button> ${esc(l.label)}</td>
  <td class="num"><b>${esc(l.price_txt)}</b></td><td class="why">${esc(l.reason)}</td></tr>`).join('')
  || '<tr><td colspan="3" class="why">—</td></tr>';
if (D.zones.length) {
  $('#zones tbody').innerHTML = D.zones.map(z => `<tr class="row" data-ref="${esc(z.id)}">
    <td><button class="ref zn" data-ref="${esc(z.id)}">${esc(z.id)}</button></td>
    <td class="why">${esc(z.span)}</td><td>${esc(z.label)}${z.reason ? `<div class="why">${esc(z.reason)}</div>` : ''}</td></tr>`).join('');
} else { $('#zones').style.display = 'none'; $('#zh').style.display = 'none'; }
function vcls(v) {                 // couleur du verdict : validé / ambigu / non validé / en attente
  v = String(v || '').toLowerCase();
  if (v.startsWith('non valid') || v.startsWith('manquant')) return 'v-no';
  if (v.startsWith('valid')) return 'v-ok';
  if (v.startsWith('ambigu')) return 'v-amb';
  return 'v-pend';
}
// verdict par lecture (19/12) : « D ambigu / A validé » quand l'événement change de nom selon le cadre
function vdCell(e) {
  const av = e.alt_verdict || {};
  if (!Object.keys(av).length) return esc(e.verdict || '');
  return Object.entries(av).map(([f, v]) => `<div class="${vcls(v)}">${esc(f)} ${esc(v)}</div>`).join('');
}
// (29/12) événements de l'unité de structure d'abord, puis les locaux
const evTab = SV && D.events.some(e => e.tf === SV.tf) ? [...D.events.filter(e => e.tf === SV.tf), ...D.events.filter(e => e.tf !== SV.tf)] : D.events;
const evHead = e => evTab === D.events ? '' : e === evTab[0] ? `<tr class="evgrp"><td colspan="7">Structure ${esc(SV.tf)}</td></tr>`
  : e === evTab.find(q => q.tf !== SV.tf) ? `<tr class="evgrp"><td colspan="7">Locaux ${esc(D.timeframe)}</td></tr>` : '';
// nom dans le tableau et le texte : l'ID, ou « ST 12h » pour un événement de l'unité de structure
const evLab = e => e.tf ? e.name + ' ' + e.tf : e.id;
$('#events tbody').innerHTML = evTab.map(e => evHead(e) + `<tr class="row" data-ref="${esc(e.id)}">
  <td><button class="ref dot" data-ref="${esc(e.id)}">${esc(evLab(e))}</button>${e.alt && Object.keys(e.alt).length ? `<div class="why">${Object.entries(e.alt).map(([f, n]) => esc(f + ' : ' + n)).join(' · ')}</div>` : ''}</td>
  <td class="num">${esc(e.price_txt)}</td>
  <td class="num">${e.vol_ratio != null ? '×' + e.vol_ratio.toFixed(2) : '—'}</td>
  <td class="num">${e.spread_atr != null ? e.spread_atr.toFixed(2) + ' ATR' : '—'}</td>
  <td class="num">${e.clv != null ? 'CLV ' + e.clv.toFixed(2) : '—'}</td>
  <td class="num">${e.oi_chg != null ? (e.oi_chg > 0 ? '+' : '') + e.oi_chg.toFixed(2) + ' %' : '—'}</td>
  <td class="vd ${vcls(e.verdict)}">${vdCell(e)}</td></tr>
  ${(e.full || e.sense || e.why || e.theory || e.naming) ? `<tr data-ref="${esc(e.id)}" class="row"><td colspan="7" class="why">${e.verdict ? `<span class="vd-m">Verdict : ${Object.keys(e.alt_verdict || {}).length ? Object.entries(e.alt_verdict).map(([f, v]) => `${esc(f)} <span class="${vcls(v)}">${esc(v)}</span>`).join(' · ') : `<span class="${vcls(e.verdict)}">${esc(e.verdict)}</span>`}</span>` : ''}<details class="evd"><summary>Détail</summary>${e.full ? `<span class="full">${esc(evLab(e))} : ${esc(e.full)}</span>` : ''}${esc(e.sense || e.why)}
    ${e.naming ? `<details><summary>Pourquoi ce nom</summary>${esc(e.naming)}</details>` : ''}
    ${e.theory ? `<details><summary>Théorie</summary>${esc(e.theory)}</details>` : ''}
    ${Object.entries(e.alt_theory || {}).map(([f, t]) => `<details><summary>Critères en ${esc(f)} (${esc((e.alt || {})[f] || e.name)})</summary>${esc(t)}</details>`).join('')}</details></td></tr>` : ''}`).join('')
  || '<tr><td colspan="7" class="why">—</td></tr>';
// Tables placées dans le texte ([[events]] / [[levels]] / [[zones]]) : on les déplace.
for (const [slot, tid, hid] of [['events', '#events', '#eh'], ['levels', '#levels', '#lh'], ['zones', '#zones', '#zh']]) {
  const box = document.querySelector(`.slot[data-slot="${slot}"]`);
  if (box) { box.appendChild($(tid)); $(hid).style.display = 'none'; }
}
// Navigation par section (une entrée par titre ### du texte).
const heads = [...document.querySelectorAll('.text h3')];
heads.forEach((h, i) => { h.id = 'sec' + i; });
$('#nav').innerHTML = heads.map((h, i) => `<button data-sec="${i}">${esc(h.textContent.split('(')[0].trim().slice(0, 30))}</button>`).join('');
if (!heads.length) $('#nav').hidden = true;
function setNavH() { document.documentElement.style.setProperty('--navh', ($('#nav').offsetHeight + 12) + 'px'); }
setNavH(); window.addEventListener('resize', setNavH);
$('#nav').addEventListener('click', ev => { const b = ev.target.closest('button[data-sec]'); if (!b) return;
  const h = document.getElementById('sec' + b.dataset.sec); openFolds(h);
  scrollToEl(h); });                               // titre visible sous le graphe collé (téléphone) ou le sommaire
const aside = document.querySelector('aside');
function navSpy() { let cur = 0; const top = window.matchMedia('(max-width: 900px)').matches ? document.querySelector('.chartcol').offsetHeight + 24
    : aside.getBoundingClientRect().top + $('#nav').offsetHeight + 28;
  heads.forEach((h, i) => { if (h.getBoundingClientRect().top <= top) cur = i; });
  document.querySelectorAll('#nav button').forEach((b, i) => b.classList.toggle('on', i === cur)); }
aside.addEventListener('scroll', () => requestAnimationFrame(navSpy));
window.addEventListener('scroll', () => requestAnimationFrame(navSpy)); navSpy();

// ---------------- Vignettes zoomées (une par mouvement cité) ----------------
const thumbs = [];
document.querySelectorAll('.thumb[data-zone]').forEach(box => {
  const z = D.zones.find(x => x.id === box.dataset.zone); if (!z) return;
  box.dataset.ref = z.id;
  box.innerHTML = `<div class="cap"><b>${esc(z.id)}</b> ${esc(z.label)} · ${esc(z.span)}${z.reason ? ' — ' + esc(z.reason) : ''}</div><div class="tc"></div><canvas class="ov"></canvas>`;
  const pad = Math.max(8, Math.round((z.i1 - z.i0) * 1.2));
  const a = Math.max(0, z.i0 - pad), b = Math.min(N - 1, z.i1 + pad), lack = z.i1 + pad - b;
  const sub = D.candles.slice(a, b + 1);
  const lo = Math.min(...sub.map(c => c.low)), hi = Math.max(...sub.map(c => c.high)), m = (hi - lo) * 0.35;
  const tc = LW.createChart(box.querySelector('.tc'), {autoSize: true, handleScroll: false, handleScale: false,
    layout: {attributionLogo: false}, rightPriceScale: {visible: false}, leftPriceScale: {visible: false},
    timeScale: {visible: false}, crosshair: {mode: LW.CrosshairMode.Hidden}});
  // échelle figée sur le mouvement : sinon les marqueurs (grosse taille relative) écrasent les bougies
  const s = tc.addSeries(LW.CandlestickSeries, {borderVisible: false, priceLineVisible: false, lastValueVisible: false, priceFormat,
    autoscaleInfoProvider: () => ({priceRange: {minValue: lo - (hi - lo) * 0.08, maxValue: hi + (hi - lo) * 0.08}, margins: {above: 4, below: 4}})});
  s.setData(sub);
  // niveaux proches du mouvement (dans la plage visible ± 35 %) : même ligne que le grand graphe
  for (const lv of D.levels) if (lv.price >= lo - m && lv.price <= hi + m) {
    const d = levelData(lv, sub[0].time, sub[sub.length - 1].time); if (!d.length) continue;
    tc.addSeries(LW.LineSeries, {color: lv.color, lineWidth: 1, lineStyle: LW.LineStyle.Dashed, priceLineVisible: false,
      lastValueVisible: false, crosshairMarkerVisible: false, pointMarkersVisible: false, title: '',
      autoscaleInfoProvider: () => null}).setData(d);
  }
  const ev = D.events.filter(e => e.time >= sub[0].time && e.time <= sub[sub.length - 1].time);
  LW.createSeriesMarkers(s, ev.map(e => ({time: e.time, position: e.where === 'high' ? 'aboveBar' : 'belowBar',
    color: e.color, shape: 'circle', text: e.id})));
  // mouvement en bord droit (dernières bougies) : on garde de l'air à droite pour le voir entier
  if (lack > 0) { tc.timeScale().applyOptions({rightOffset: lack}); tc.timeScale().setVisibleLogicalRange({from: -1, to: sub.length - 1 + lack}); }
  else tc.timeScale().fitContent();
  const cvs = box.querySelector('canvas.ov'), g = cvs.getContext('2d');
  const draw = () => {
    const w = cvs.clientWidth, h = cvs.clientHeight, dpr = window.devicePixelRatio || 1;
    cvs.width = w * dpr; cvs.height = h * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    const x0 = tc.timeScale().timeToCoordinate(z.t0), x1 = tc.timeScale().timeToCoordinate(z.t1);
    const y0 = s.priceToCoordinate(z.hi), y1 = s.priceToCoordinate(z.lo);
    if (x0 == null || x1 == null || y0 == null || y1 == null) return;
    const bw = Math.max(tc.timeScale().options().barSpacing, 3);
    g.fillStyle = z.color + '26'; g.strokeStyle = z.color; g.lineWidth = 1.5;
    g.fillRect(x0 - bw / 2, y0 - 3, x1 - x0 + bw, y1 - y0 + 6); g.strokeRect(x0 - bw / 2, y0 - 3, x1 - x0 + bw, y1 - y0 + 6);
  };
  new ResizeObserver(() => requestAnimationFrame(draw)).observe(box);
  tc.timeScale().subscribeVisibleLogicalRangeChange(() => requestAnimationFrame(draw));
  tc.timeScale().subscribeSizeChange(() => requestAnimationFrame(draw));
  setTimeout(draw, 150);
  thumbs.push({tc, s});
});
function themeThumbs() {
  for (const {tc, s} of thumbs) {
    tc.applyOptions({layout: {background: {color: css('--bg')}, textColor: css('--muted')},
      grid: {vertLines: {visible: false}, horzLines: {color: css('--grid')}}});
    s.applyOptions({upColor: css('--up'), downColor: css('--down'), wickUpColor: css('--up'), wickDownColor: css('--down')});
  }
}
const _applyTheme = applyTheme;
applyTheme = function () { _applyTheme(); themeThumbs(); };

applyTheme(); drawMarkers(); paneHeights(); initialView(); legend(null);
</script>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> None:
    from . import data as data_mod
    from .events import Thresholds
    from .features import add_features
    from .window import detect_window_structure

    p = argparse.ArgumentParser(description="Graphe interactif HTML (analyse ↔ graphe)")
    p.add_argument("--symbol", default="BTC/USDT")
    p.add_argument("--timeframe", default="1h")
    p.add_argument("--limit", type=int, default=300)
    p.add_argument("--window", type=int, default=60, help="fenêtre de détection (barres)")
    p.add_argument("--notes", help="JSON d'annotations (niveaux, zones, événements, texte)")
    p.add_argument("--no-detect", action="store_true", help="n'afficher que les notes")
    p.add_argument("--oi-source", default="binance", choices=["binance", "okx", "agg3"])
    p.add_argument("--out", help="chemin du HTML (défaut : chart_<sym>_<tf>.html)")
    p.add_argument("--until", help="heure de Paris « JJ/MM HH:MM » : coupe les bougies ouvertes après "
                                   "(republier une analyse passée sans décaler ses trajets)")
    p.add_argument("--ohlcv", help="bougies enregistrées (parquet ou pickle) au lieu d'un téléchargement : "
                                   "republier une analyse avec la bougie en cours telle qu'elle était")
    p.add_argument("--oi-ohlc", dest="oi_ohlc", help="bougies d'OI coin enregistrées (pickle, même unité) : en rejeu, "
                                   "l'OI téléchargé de la bougie en cours serait celui de sa clôture")
    a = p.parse_args(argv)

    ex = data_mod.get_exchange("binance")
    if a.ohlcv:
        raw = (pd.read_parquet(a.ohlcv) if a.ohlcv.endswith(".parquet") else pd.read_pickle(a.ohlcv))
        raw = raw[["open", "high", "low", "close", "volume"]]
    else:
        raw = data_mod.fetch_ohlcv(ex, a.symbol, a.timeframe, a.limit, use_cache=False)
    if a.until:
        raw = raw[raw.index <= clock.parse(a.until, int(raw.index[-1].year))]
    df = add_features(raw)
    saved_oi = pd.read_pickle(a.oi_ohlc) if a.oi_ohlc else None
    oi = (saved_oi["close"] if saved_oi is not None
          else data_mod.fetch_open_interest(a.symbol, a.timeframe, a.limit, source=a.oi_source))
    struct = None if a.no_detect else detect_window_structure(df, lookback=a.window, th=Thresholds(), oi=oi)
    oi_ohlc = saved_oi if saved_oi is not None else data_mod.fetch_open_interest_ohlc(
        a.symbol, a.timeframe, a.limit, source=a.oi_source, start=df.index[0], end=df.index[-1])
    notes = json.loads(Path(a.notes).read_text(encoding="utf-8")) if a.notes else None
    if notes:
        folder = Path(__file__).parent.parent / "analyses" / f"{a.symbol.split('/')[0].lower()}_{a.timeframe}"
        notes = mark_new_paths(notes, previous_notes(notes, str(folder)))
    out = a.out or f"chart_{a.symbol.replace('/', '').lower()}_{a.timeframe}.html"
    emas = {}
    for tf, text, _ in EMA_SHOWN:               # historique long : la moyenne doit être établie
        try:
            emas[tf] = data_mod.fetch_ohlcv(ex, a.symbol, tf, 600, use_cache=False)["close"]
        except Exception as err:                # noqa: BLE001 — la page reste utilisable sans la courbe
            print(f"{text} absente du graphe : {err}", file=sys.stderr)
    build_interactive_html(a.symbol, a.timeframe, df, out, struct=struct, notes=notes, oi_ohlc=oi_ohlc,
                           ema_frames=emas)
    print(f"→ graphe interactif : {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
