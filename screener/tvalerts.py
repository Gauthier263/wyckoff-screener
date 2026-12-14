"""Alertes TradingView d'une analyse : code d'une ligne pour le script Pine fixe.

Le script `tradingview/wyckoff_alertes.pine` est installé une seule fois dans TradingView. À
chaque analyse, la page fournit un **code d'alertes** (bouton « Copier ») que Gauthier colle
dans le paramètre de l'indicateur, puis il recrée une seule alerte (« Tout appel de fonction
alert() »). Aucun niveau à saisir.

Format : ``WY1;TF=240;AR=48767;S1 short=50642-51100;Invalidation=51100>`` (cf. le script).
Contenu, depuis les notes :
- ``alerts.levels`` (IDs de niveaux ; défaut : ``entries.levels``) → niveaux franchis en clôture ;
- ``alerts.zones`` ``[{"id", "lo", "hi"}]`` (défaut : ``zone`` de chaque entrée, les rouges
  marquées « rouge » dans le message) → zones d'entrée ;
- ``alerts.rules`` ``[{"name", "price", "dir": "above"|"below"}]`` → 2 clôtures au-delà.
"""
from __future__ import annotations

import re
from pathlib import Path

PINE_PATH = Path(__file__).resolve().parent.parent / "tradingview" / "wyckoff_alertes.pine"

_TF = {"m": "", "h": 60, "d": "D", "w": "W"}


def tv_period(timeframe: str) -> str:
    """Unité ccxt (« 4h », « 15m », « 1d ») → période TradingView (« 240 », « 15 », « D »)."""
    m = re.fullmatch(r"(\d+)([mhdw])", timeframe.strip().lower())
    if not m:
        return ""
    n, u = int(m.group(1)), m.group(2)
    if u == "m":
        return str(n)
    if u == "h":
        return str(n * 60)
    return ("" if n == 1 else str(n)) + _TF[u]


def _name(s: str) -> str:
    """Nom sûr pour le code : sans « ; » ni « = » (séparateurs)."""
    return re.sub(r"[;=]", " ", str(s)).strip()


def _px(v: float) -> str:
    v = float(v)
    return str(int(v)) if v.is_integer() else f"{v:g}"


def alert_code(notes: dict, levels: dict[str, dict], timeframe: str) -> str:
    """Code d'alertes d'une ligne (vide si les notes n'ont rien à surveiller).
    `levels` = niveaux du modèle par ID (avec `tag` et `price`)."""
    spec = notes.get("alerts") or {}
    entries = notes.get("entries") or {}
    parts = ["WY1"]
    tf = tv_period(timeframe)
    if tf:
        parts.append(f"TF={tf}")
    for i in spec.get("levels") or entries.get("levels", []):
        lv = levels.get(i)
        if lv:
            parts.append(f"{_name(lv.get('tag') or lv['id'])}={_px(lv['price'])}")
    zones = spec.get("zones")
    if zones is None:                      # toutes les entrées qui ont une zone ; les rouges marquées
        # « cond » (entrée stratégique conditionnelle) s'ajoute au nom : « S1b short si SOW »
        zones = [dict(id=" ".join(x for x in (st.get("id", ""), st.get("side", ""),
                                               "rouge" if str(st.get("verdict", "")).upper().startswith("ROUGE") else "",
                                               st.get("cond", "")) if x),
                      lo=min(st["zone"]), hi=max(st["zone"]))
                 for st in entries.get("setups", []) if st.get("zone")]
    for z in zones:
        parts.append(f"{_name(z['id'])}={_px(z['lo'])}-{_px(z['hi'])}")
    for r in spec.get("rules", []):
        parts.append(f"{_name(r['name'])}={_px(r['price'])}{'>' if r.get('dir') == 'above' else '<'}")
    return ";".join(parts) if len(parts) > (2 if tf else 1) else ""


def pine_script() -> str:
    """Texte du script Pine fixe (installation unique)."""
    return PINE_PATH.read_text(encoding="utf-8")
