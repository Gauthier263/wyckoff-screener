"""Page de gestion d'une position (TP, stops, scénarios, alertes, journal) — réutilisable.

Une position = une **fiche JSON** dans ``positions/`` (modèle : ``positions/2026-12-14_btc_short_47600.json``,
heures en heure de Paris). La page est autonome (Lightweight Charts inliné, ``screener/vendor``) :

- graphe 30m / 4h / 1D (même fiche, bouton d'unité de temps), avec des couches à afficher / masquer :
  position (entrée, stop, boîtes risque / gain), TP, niveaux par unité de temps, alertes, trajets
  prospectifs des scénarios, événements de la position ;
- échelle des TP croisée avec les niveaux 2h / 4h / 1D / 1W (diagramme) ;
- scénarios : probabilités, historique des probabilités à chaque mise à jour, signaux qui les font bouger,
  résultat en R par trajectoire ;
- alertes TradingView (codes d'une ligne pour ``tradingview/wyckoff_alertes.pine``, une par unité de temps)
  et action à prendre à chaque alerte ;
- annexe : journal des positions (``journal/trades.csv``).

Mise à jour : modifier la fiche (nouveau stop dans ``stops``, nouvelle ligne dans ``prob_history``,
TP exécutés, événements), regénérer et republier le même artifact.

CLI :
    python -m screener.position --spec positions/2026-12-14_btc_short_47600.json --out page.html
"""
from __future__ import annotations

import argparse
import html
import json
import math
from pathlib import Path

import pandas as pd

from . import clock
from .tvalerts import tv_period

_VENDOR = Path(__file__).with_name("vendor") / "lightweight-charts-5.0.8.js"
TIMEFRAMES = (("30m", 300), ("4h", 300), ("1d", 250))
TF_SEC = {"30m": 1800, "4h": 14400, "1d": 86400}


def _sec(s: str) -> int:
    """Heure de Paris saisie (« AAAA-MM-JJ HH:MM ») → secondes « murales » pour le graphe."""
    ts = clock.parse(s, pd.Timestamp.now(tz="UTC").year)
    return clock.wall_sec(ts)


def r_multiple(side: str, entry: float, stop_init: float, price: float) -> float:
    """Gain (ou perte) en R à ``price`` ; 1 R = distance entrée → stop initial."""
    risk = abs(entry - stop_init)
    gain = (entry - price) if side == "short" else (price - entry)
    return gain / risk if risk else float("nan")


def _px(v: float) -> str:
    v = float(v)
    return str(int(v)) if v.is_integer() else f"{v:g}"


def alert_codes(alerts: list[dict]) -> dict[str, str]:
    """Codes d'alertes (format ``WY1`` du script Pine fixe), un par unité de temps."""
    out: dict[str, list[str]] = {}
    for a in alerts:
        parts = out.setdefault(a["tf"], ["WY1", f"TF={tv_period(a['tf'])}"])
        name = str(a["name"]).replace(";", " ").replace("=", " ").strip()
        if a["kind"] == "zone":
            parts.append(f"{name}={_px(a['lo'])}-{_px(a['hi'])}")
        elif a["kind"] == "rule":
            parts.append(f"{name}={_px(a['price'])}{'>' if a.get('dir') == 'above' else '<'}")
        else:
            parts.append(f"{name}={_px(a['price'])}")
    return {tf: ";".join(p) for tf, p in out.items()}


def _candles(df: pd.DataFrame) -> list[dict]:
    return [{"time": clock.wall_sec(t), "open": round(float(r.open), 2), "high": round(float(r.high), 2),
             "low": round(float(r.low), 2), "close": round(float(r.close), 2), "v": round(float(r.volume), 1)}
            for t, r in df.iterrows()]


def _journal_rows(df: pd.DataFrame | None) -> list[dict]:
    if df is None or df.empty:
        return []
    rows = []
    for _, r in df.iterrows():
        rows.append({k: (None if (isinstance(v, float) and math.isnan(v)) or v is pd.NA else
                         (float(v) if isinstance(v, (int, float)) else str(v))) for k, v in r.items()})
    return rows


def build_position_model(spec: dict, frames: dict[str, pd.DataFrame],
                         journal: pd.DataFrame | None = None) -> dict:
    """Modèle de la page (pur : aucune requête réseau). ``frames`` = {"30m": df, "4h": df, "1d": df},
    index en UTC réel ; le cours courant est la dernière clôture de la plus petite unité."""
    side, entry, stop_init = spec["side"], float(spec["entry"]), float(spec["stop_init"])
    risk = abs(entry - stop_init)
    small = min(frames, key=lambda k: TF_SEC.get(k, 10 ** 9))
    last = frames[small].iloc[-1]
    price = float(last["close"])
    stops = [dict(s, time=_sec(s["at"])) for s in spec.get("stops", [])] or \
        [{"at": spec["entry_at"], "price": stop_init, "time": _sec(spec["entry_at"]), "why": ""}]
    stop_now = float(stops[-1]["price"])
    tps = []
    for tp in spec.get("tps", []):
        tps.append(dict(tp, r=round(r_multiple(side, entry, stop_init, tp["price"]), 2),
                        pts=round(abs(entry - tp["price"]))))
    scen = []
    for sc in spec.get("scenarios", []):
        scen.append(dict(sc, path=[[_sec(t), float(p)] for t, p in sc.get("path", [])],
                         marks=[[_sec(t), txt] for t, txt in sc.get("marks", [])]))
    horizon = max([p[0] for s in scen for p in s["path"]] or [clock.wall_sec(frames[small].index[-1])])
    pnl_px = float(spec["exit"]["price"]) if spec.get("exit") else price
    hist = [dict(h, label=clock.fmt(clock.parse(h["at"], 2026), "%d/%m %Hh%M")) for h in spec.get("prob_history", [])]
    return {
        "title": spec.get("title", ""), "label": spec.get("label", spec["symbol"]), "side": side,
        "entry": entry, "entry_time": _sec(spec["entry_at"]), "entry_at": spec["entry_at"],
        "stop_init": stop_init, "risk": risk, "stops": stops, "stop_now": stop_now,
        "price": price, "price_at": clock.fmt(frames[small].index[-1], "%d/%m %Hh%M"),
        # position clôturée (« exit » dans la fiche) : le résultat se lit au prix de sortie
        "closed": bool(spec.get("exit")), "exit": spec.get("exit"),
        "pnl_pts": round((entry - pnl_px) if side == "short" else (pnl_px - entry)),
        "pnl_r": round(r_multiple(side, entry, stop_init, pnl_px), 2),
        "stop_r": round(r_multiple(side, entry, stop_init, stop_now), 2),
        "tps": tps, "levels": spec.get("levels", []), "scenarios": scen, "horizon": horizon,
        "prob_history": hist, "signals": spec.get("signals", []), "alerts": spec.get("alerts", []),
        "codes": alert_codes(spec.get("alerts", [])), "outcomes": spec.get("outcomes", []),
        "answer": spec.get("answer"), "reading": spec.get("reading", []),
        "risk_notes": spec.get("risk_notes", []), "structure": spec.get("structure", ""),
        "context": spec.get("context", ""), "updated": spec.get("updated", ""),
        "events": [dict(e, time=_sec(e["at"])) for e in spec.get("events", [])],
        "journal": _journal_rows(journal), "journal_id": spec.get("journal_id"),
        "candles": {tf: _candles(df) for tf, df in frames.items()}, "tf_sec": TF_SEC,
    }


def build_position_html(model: dict, out_path: str) -> str:
    payload = json.dumps(model, ensure_ascii=False).replace("</", "<\\/")
    page = (_TEMPLATE.replace("__TITLE__", html.escape(model["title"]))
            .replace("__LIB__", _VENDOR.read_text(encoding="utf-8")).replace("__DATA__", payload))
    Path(out_path).write_text(page, encoding="utf-8")
    return out_path


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Page de gestion d'une position")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--journal", default=None, help="CSV du journal (défaut : journal/trades.csv)")
    a = ap.parse_args(argv)
    from .data import fetch_ohlcv, get_exchange
    from . import journal as jr
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    ex = get_exchange("binance")
    frames = {tf: fetch_ohlcv(ex, spec["symbol"], tf, limit=n, use_cache=False) for tf, n in TIMEFRAMES}
    model = build_position_model(spec, frames, jr.load(a.journal or jr.DEFAULT_PATH))
    print(build_position_html(model, a.out))


_TEMPLATE = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="claude:search" content="Page de gestion d'une position de trading : graphe en chandeliers avec entrée, stop, paliers de prise de profit, niveaux par unité de temps et trajets de scénarios à afficher ou masquer ; échelle des TP, probabilités des scénarios, alertes et journal des positions en annexe. Tableau de bord de suivi de trade, plan de sortie.">
<style>
:root{color-scheme:light;
 --bg:#ffffff;--ink:#16181d;--mut:#5d6573;
 --line:#e2e5ea;--soft:#f4f6f8;--grid:#eef0f3;
 --up:#26a69a;--down:#ef5350;--gain:#0a7d36;--loss:#c62828;
 --B:#257de0;--D:#ec4647;--A:#008a17;
 --l2h:#6a4ce2;--l4h:#f47230;--l1D:#0b8f74;--l1W:#0b8f74;
 --alert:#b07a00}
:root,:root[data-theme]{color-scheme:light}
*{box-sizing:border-box;min-width:0}
[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,sans-serif;overflow-x:clip}
main{max-width:1240px;margin:0 auto;padding:12px 16px 60px}
h1{font-size:30px;line-height:1.1;margin:6px 0 2px}
h2{font-size:20px;margin:34px 0 10px;padding-top:10px;border-top:1px solid var(--line)}
h3{font-size:15px;margin:18px 0 6px}
p{margin:6px 0}.mut{color:var(--mut)}.sm{font-size:13px}
nav{display:flex;gap:6px;overflow-x:auto;padding:8px 0;position:sticky;top:0;background:var(--bg);z-index:5;border-bottom:1px solid var(--line)}
nav a{flex:none;color:var(--ink);text-decoration:none;font-size:14px;padding:6px 10px;border-radius:6px;background:var(--soft)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:12px 0}
.tile{background:var(--soft);border-radius:8px;padding:10px 12px}
.tile b{display:block;font-size:24px;line-height:1.2;font-variant-numeric:tabular-nums}
.tile span{font-size:13px;color:var(--mut)}
.g{color:var(--gain)}.r{color:var(--loss)}
.bar-row{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0;align-items:center}
button{font:inherit;font-size:14px;min-height:36px;padding:4px 11px;border-radius:18px;border:1px solid var(--line);background:var(--bg);color:var(--ink);cursor:pointer}
button[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
button:focus-visible{outline:2px solid var(--B);outline-offset:2px}
button .sw{display:inline-block;width:18px;height:0;border-top:3px solid;vertical-align:middle;margin-right:6px}
#tip{position:absolute;z-index:6;max-width:270px;background:var(--bg);color:var(--ink);border:1px solid var(--line);border-radius:8px;box-shadow:0 4px 14px rgba(0,0,0,.14);padding:8px 10px;font-size:13px;line-height:1.4;pointer-events:none}
#tip b{display:block;margin-bottom:2px}#tip span{color:var(--mut);font-size:12px}
.chartbox{position:relative;height:62vh;min-height:380px;border:1px solid var(--line);border-radius:8px;overflow:hidden}
#ov{position:absolute;inset:0;pointer-events:none;z-index:3}
.answer{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px}
.card{border:1px solid var(--line);border-radius:8px;padding:10px 12px;border-top:4px solid var(--c,var(--line))}
.card .big{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums}
.verdict{font-size:17px;font-weight:600;margin:6px 0 10px}
ul{margin:6px 0;padding-left:20px}li{margin:3px 0}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:13px;color:var(--mut);font-weight:500}
td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
.pbar{position:relative;height:12px;background:var(--soft);border-radius:3px;min-width:90px}
.pbar i{position:absolute;left:0;top:0;bottom:0;border-radius:3px;background:var(--gain)}
.pbar u{position:absolute;top:-2px;bottom:-2px;width:2px;background:var(--mut)}
.stackbar{display:flex;height:34px;border-radius:6px;overflow:hidden;gap:2px;margin:8px 0}
.stackbar div{display:flex;align-items:center;justify-content:center;color:#fff;font-weight:600;font-size:14px;white-space:nowrap}
.chip{display:inline-block;font-size:12px;padding:1px 7px;border-radius:10px;color:#fff;font-weight:600}
.orow{display:grid;grid-template-columns:minmax(0,15em) minmax(0,1fr) 4em;gap:8px;align-items:center;margin:5px 0;font-size:14px}
.otrack{position:relative;height:16px}
.otrack i{position:absolute;top:0;bottom:0;border-radius:0 4px 4px 0}
.otrack .z{position:absolute;top:-3px;bottom:-3px;width:1px;background:var(--mut)}
.steps{display:grid;gap:8px}
.step{display:grid;grid-template-columns:2.2em minmax(0,1fr);gap:10px;border-left:3px solid var(--alert);padding:6px 10px;background:var(--soft);border-radius:0 8px 8px 0}
.step .k{font-size:20px;font-weight:700;color:var(--alert)}
.code{display:flex;gap:8px;align-items:center;margin:6px 0;flex-wrap:wrap}
.code code{flex:1 1 300px;font:13px ui-monospace,Menlo,monospace;background:var(--soft);padding:8px;border-radius:6px;overflow-wrap:anywhere}
svg text{fill:var(--ink);font-size:12px}
svg .mut{fill:var(--mut)}
details summary{cursor:pointer;color:var(--mut)}
@media(max-width:600px){h1{font-size:24px}.chartbox{height:56vh}.tiles{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}.tile{padding:6px 8px}.tile b{font-size:17px}.tile:nth-child(5){display:none}.tiles{grid-template-columns:repeat(4,minmax(0,1fr))}.tile span:last-child{display:none}.tile span{font-size:13px}#tb{flex-wrap:nowrap;overflow-x:auto}#tb>span{flex:none;flex-wrap:nowrap}#tb button{flex:none}.orow{grid-template-columns:minmax(0,9em) minmax(0,1fr) 3.4em;font-size:13px}
 table{font-size:13px}.stack thead{display:none}.stack tr{display:grid;padding-block:8px}.stack td{display:flow-root;border:0;padding:3px 0;padding-inline-start:7.5em;text-align:start}.stack td::before{content:attr(data-l);float:inline-start;width:7em;margin-inline-start:-7.5em;color:var(--mut)}.stack td:empty{display:none}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
html{scroll-behavior:smooth;scroll-padding-top:56px}
</style>
<script>new MutationObserver(()=>{for(const c of document.querySelectorAll('.stack td:not([data-l])')){let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}).observe(document,{childList:true,subtree:true})</script>
</head>
<body>
<main>
<h1 id="ttl">__TITLE__</h1>
<p class="mut sm" id="sub"></p>
<nav><a href="#graphe">Graphe</a><a href="#reponse">TP final</a><a href="#tp">Échelle des TP</a><a href="#scen">Scénarios</a><a href="#alertes">Alertes et actions</a><a href="#journal">Journal</a></nav>
<div class="tiles" id="tiles"></div>

<section id="graphe">
<div class="bar-row" id="tb"><span id="tfs" class="bar-row" style="margin:0"></span><span id="layers" class="bar-row" style="margin:0"></span><button id="more" aria-pressed="false">Plus</button></div>
<div class="bar-row" id="layers2" hidden></div>
<div class="chartbox"><div id="ch" style="position:absolute;inset:0"></div><canvas id="ov"></canvas><div id="tip" hidden></div></div>
<p class="mut sm" id="chnote"></p>
<h3>Lecture à froid</h3><ul id="reading"></ul>
</section>

<section id="reponse"><h2>Un TP final plus bas ?</h2><p class="verdict" id="verdict"></p><div class="answer" id="answer"></div><p class="mut sm" id="caveat"></p></section>

<section id="tp"><h2>Échelle des TP et niveaux multi-unités de temps</h2>
<div class="scroll"><svg id="ladder" style="width:100%;min-width:640px;height:720px;display:block"></svg></div>
<div class="scroll"><table class="stack" id="tptab"></table></div>
<p class="mut sm">Probabilité d'atteinte : barre verte = appréciation structurelle (non mesurée) ; trait gris = base d'une marche aléatoire sans dérive avec le stop actuel.</p>
<h3>Risque</h3><ul id="risk"></ul>
</section>

<section id="scen"><h2>Scénarios et probabilités</h2>
<div class="stackbar" id="stack"></div>
<div class="answer" id="scards"></div>
<h3>Résultat de la position par trajectoire (en R)</h3><div id="outcomes"></div>
<h3>Ce qui fera bouger les probabilités</h3><div class="scroll"><table class="stack" id="signals"></table></div>
<h3>Suivi des probabilités, mise à jour après mise à jour</h3>
<svg id="hist" style="width:100%;height:200px;display:block"></svg>
<div class="scroll"><table class="stack" id="histtab"></table></div>
</section>

<section id="alertes"><h2>Alertes et actions</h2>
<p class="sm">Ordres limites à poser sur la plateforme (pas des alertes) : <span id="orders"></span>.</p>
<div class="steps" id="steps"></div>
<h3>Codes TradingView</h3>
<p class="sm mut">Indicateur « Wyckoff – alertes de l'analyse » : un graphe par unité de temps, coller le code dans « Code d'alertes », puis créer une alerte « Tout appel de fonction alert() ». La notification « Alertes actives » confirme ce qui est surveillé.</p>
<div id="codes"></div>
</section>

<section id="journal"><h2>Annexe : journal des positions</h2>
<div class="scroll"><table class="stack" id="jtab"></table></div>
<h3>Historique de cette position</h3><div class="scroll"><table class="stack" id="evtab"></table></div>
</section>
</main>
<script>__LIB__</script>
<script>
{
const D = __DATA__;
const LW = window.LightweightCharts;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const nf = new Intl.NumberFormat('fr-FR', {maximumFractionDigits: 0});
const fmt = v => nf.format(Math.round(v));
const fr = (v, d = 1) => (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(d).replace('.', ',');
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const col = n => { const el = document.createElement('i'); el.style.color = `var(${n})`; document.body.appendChild(el); const c = getComputedStyle(el).color; el.remove(); return c; };
const store = {get(k, d) { try { const v = localStorage.getItem('pos:' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('pos:' + k, JSON.stringify(v)); } catch (e) {} }};
const scById = Object.fromEntries(D.scenarios.map(s => [s.id, s]));
const sc = id => scById[id]?.color || `var(--${id})`;  // couleur de la fiche, sinon variable CSS

/* ---------- en-tête ---------- */
$('#sub').textContent = `${D.label} · mis à jour le ${D.updated.slice(8, 10)}/${D.updated.slice(5, 7)} ${D.updated.slice(11)} (heure de Paris) · ${D.structure}`;
const nextTp = D.closed ? null : D.tps.find(t => (D.side === 'short' ? t.price < D.price : t.price > D.price));
$('#tiles').innerHTML = [
  ['Cours', fmt(D.price), D.price_at + ' (Paris)'],
  [D.closed ? `Résultat (clôturé le ${D.exit.at.slice(8, 10)}/${D.exit.at.slice(5, 7)} ${D.exit.at.slice(11)} à ${fmt(D.exit.price)})` : 'Gain latent', fr(D.pnl_r, 2) + ' R', `${D.pnl_pts >= 0 ? '+' : '−'}${fmt(Math.abs(D.pnl_pts))} points · 1 R = ${fmt(D.risk)}`],
  [D.closed ? 'Dernier stop' : 'Stop actuel', fmt(D.stop_now), `si touché : ${fr(D.stop_r, 2)} R`],
  ['Prochain palier', nextTp ? fmt(nextTp.price) : '—', nextTp ? `${nextTp.id} · ${fr(nextTp.r)} R · à ${fmt(Math.abs(D.price - nextTp.price))} points` : ''],
  ['Scénario en tête', D.scenarios.length ? `${D.scenarios[0].id} ${D.scenarios[0].prob} %` : '—', D.scenarios[0]?.name || '']
].map(([a, b, c], i) => `<div class="tile"><span>${a}</span><b class="${i === 1 ? (D.pnl_pts >= 0 ? 'g' : 'r') : ''}">${b}</b><span>${c}</span></div>`).join('');
$('#reading').innerHTML = D.reading.map(x => `<li>${esc(x)}</li>`).join('');
$('#risk').innerHTML = D.risk_notes.map(x => `<li>${esc(x)}</li>`).join('');

/* ---------- graphe ---------- */
const TFL = {'30m': '30m', '4h': '4h', '1d': '1D'};
let tf = store.get('tf', '30m'); if (!D.candles[tf]) tf = Object.keys(D.candles)[0];
const LAYERS = [
  {id: 'pos', label: 'Position', on: true, c: '--loss'},
  {id: 'tp', label: 'TP', on: true, c: '--gain'},
  {id: 'ev', label: 'Événements', on: true, c: '--mut'},
  ...D.scenarios.map((s, i) => ({id: 'sc' + s.id, label: `${s.id} ${s.prob} %`, on: i === 0, color: sc(s.id), scen: s})),
  {id: 'l2h', label: 'Niveaux 2h', on: false, c: '--l2h'},
  {id: 'l4h', label: 'Niveaux 4h', on: false, c: '--l4h'},
  {id: 'l1D', label: 'Niveaux 1D · 1W', on: false, c: '--l1D'},
  {id: 'al', label: 'Alertes', on: false, c: '--alert'},
];
const state = store.get('layers', {}); LAYERS.forEach(l => { if (!(l.id in state)) state[l.id] = l.on; });
// scénarios exclusifs : au plus un affiché (un ancien choix « plusieurs » garde le premier)
{ let seen = false; for (const l of LAYERS) if (l.scen) { if (state[l.id] && !seen) seen = true; else state[l.id] = false; } }
$('#tfs').innerHTML = Object.keys(D.candles).map(k => `<button data-tf="${k}" aria-pressed="${k === tf}">${TFL[k] || k}</button>`).join('');
const btn = l => `<button data-ly="${l.id}" aria-pressed="${!!state[l.id]}"><span class="sw" style="border-color:${l.color || `var(${l.c})`};border-top-style:${l.scen && l.scen.dash ? 'dashed' : 'solid'}"></span>${esc(l.label)}</button>`;
const MAIN = l => ['pos', 'tp'].includes(l.id) || l.scen;
$('#layers').innerHTML = LAYERS.filter(MAIN).map(btn).join('');
$('#layers2').innerHTML = LAYERS.filter(l => !MAIN(l)).map(btn).join('');
$('#more').onclick = () => { const h = $('#layers2'); h.hidden = !h.hidden; $('#more').setAttribute('aria-pressed', !h.hidden); };

let chart, cs, vs, lines = {}, ser = {}, marks;
// initiales d'un fait de marché : « short » de la fiche, sinon premières lettres des mots du texte
const ini = e => e.short || e.text.split(/\s+/).filter(w => /^\p{L}/u.test(w)).slice(0, 2).map(w => w[0].toUpperCase()).join('');
const snap = t => { const b = D.candles[tf][0].time, st = D.tf_sec[tf]; return b + Math.floor((t - b) / st) * st; };  // grille des bougies (heure de Paris)
function priceLine(layer, price, color, title, style = 2, width = 1, axis = true) {
  (lines[layer] ||= []).push(cs.createPriceLine({price, color, lineWidth: width, lineStyle: style, axisLabelVisible: axis, title}));
}
function draw() {
  const vr = chart.timeScale().getVisibleLogicalRange();
  for (const k in lines) { lines[k].forEach(p => cs.removePriceLine(p)); } lines = {};
  for (const k in ser) chart.removeSeries(ser[k]); ser = {};
  const lossC = col('--loss'), gainC = col('--gain'), mutC = col('--mut');
  if (state.pos) {
  }
  // TP : simples traits dans la boîte de la position (dessinés dans overlay), sans chiffre
  // niveaux clés de la position ("key": true) : affichés par défaut, en trait plein
  for (const [ly, tfs] of [['l2h', ['2h', '30m']], ['l4h', ['4h']], ['l1D', ['1D', '1W']]]) if (state[ly])
    D.levels.filter(l => tfs.includes(l.tf)).forEach(l => priceLine(ly, l.price, col('--' + ly), '', 3, 1, false));
  if (state.al) D.alerts.forEach(a => {
    if (a.kind === 'zone') { priceLine('al', a.hi, col('--alert'), `Alerte ${a.n} haut`, 1); priceLine('al', a.lo, col('--alert'), `Alerte ${a.n} bas`, 1); }
    else priceLine('al', a.price, col('--alert'), `Alerte ${a.n} · ${a.tf}`, 1);
  });
  for (const s of D.scenarios) if (state['sc' + s.id]) {
    const pts = []; for (const [t, p] of s.path) { const x = snap(t); if (pts.length && pts[pts.length - 1].time >= x) continue; pts.push({time: x, value: p}); }
    const sCol = s.color || col('--' + s.id);
    const ls = chart.addSeries(LW.LineSeries, {color: sCol, lineWidth: 2, lineStyle: s.dash || 0, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, title: ''});
    ls.setData(pts); ser[s.id] = ls;
    const at = x => pts.find(p => p.time === x);
    const mk = s.marks.map(([t, txt]) => ({time: snap(t), position: 'atPriceMiddle', price: at(snap(t))?.value, color: sCol, shape: 'circle', text: txt, size: 0.6}))
      .filter(m => m.price != null);
    mk.sort((a, b) => a.time - b.time); LW.createSeriesMarkers(ls, mk);
  }
  // faits de marché : numéro seul sur le graphe (le texte est dans « Historique de cette position »)
  // entrée et sortie : flèche dans le sens de l'ordre (vente = au-dessus, vers le bas ; achat = en dessous, vers le haut)
  const sells = e => (e.kind === 'entry') === (D.side === 'short');
  const em = state.ev ? D.events.filter(e => e.kind !== 'info' || tf === '30m').map(e => ({time: snap(e.time),
    position: e.kind === 'stop' ? (D.side === 'short' ? 'aboveBar' : 'belowBar') : (['entry', 'exit'].includes(e.kind) ? (sells(e) ? 'aboveBar' : 'belowBar') : 'belowBar'),
    color: e.kind === 'stop' ? lossC : (['entry', 'exit'].includes(e.kind) ? css('--ink') || '#000' : mutC),
    shape: ['entry', 'exit'].includes(e.kind) ? (sells(e) ? 'arrowDown' : 'arrowUp') : 'circle',
    size: e.kind === 'info' ? 0.6 : 1,
    text: e.kind === 'info' ? ini(e) : ({entry: 'Entrée', exit: 'Sortie', stop: 'St'}[e.kind] ?? e.text)})) : [];
  em.sort((a, b) => a.time - b.time); marks.setMarkers(em);
  if (vr) { chart.timeScale().setVisibleLogicalRange(vr); requestAnimationFrame(() => chart.timeScale().setVisibleLogicalRange(vr)); }
  overlay();
}
function build() {
  if (chart) chart.remove(); lines = {}; ser = {};
  const el = $('#ch');
  chart = LW.createChart(el, {autoSize: true, layout: {background: {color: css('--bg') ? col('--bg') : '#fff'}, textColor: col('--mut'), attributionLogo: false, fontSize: 11},
    grid: {vertLines: {visible: false}, horzLines: {visible: false}}, rightPriceScale: {borderVisible: false},
    timeScale: {timeVisible: tf !== '1d', borderVisible: false, rightOffset: 4}, crosshair: {mode: 0},
    localization: {priceFormatter: p => fmt(p), locale: 'fr-FR'}});
  cs = chart.addSeries(LW.CandlestickSeries, {upColor: css('--up'), downColor: css('--down'), wickUpColor: css('--up'), wickDownColor: css('--down'), borderVisible: false, priceLineVisible: false});
  vs = chart.addSeries(LW.HistogramSeries, {priceScaleId: 'v', priceFormat: {type: 'volume'}, lastValueVisible: false, priceLineVisible: false});
  chart.priceScale('v').applyOptions({scaleMargins: {top: 0.9, bottom: 0}});
  const c = D.candles[tf], step = D.tf_sec[tf], ws = [];
  for (let t = c[c.length - 1].time + step; t <= snap(D.horizon) + 3 * step; t += step) ws.push({time: t});
  cs.setData([...c, ...ws]);
  vs.setData(c.map(b => ({time: b.time, value: b.v, color: b.close >= b.open ? 'rgba(38,166,154,.22)' : 'rgba(239,83,80,.22)'})));
  marks = LW.createSeriesMarkers(cs, []);
  draw();
  const n = c.length, back = {'30m': 110, '4h': 70, '1d': 60}[tf] || 100, fwd = {'30m': 70, '4h': 50, '1d': 12}[tf] || 30;
  const setView = () => chart.timeScale().setVisibleLogicalRange({from: n - back, to: n + fwd});
  setView(); requestAnimationFrame(setView); window._pos = {chart, cs};
  chart.timeScale().subscribeVisibleLogicalRangeChange(() => requestAnimationFrame(overlay));
  chart.subscribeClick(showTip);
  $('#chnote').textContent = `Bougies ${TFL[tf]} en heure de Paris. Trajets des scénarios = hypothèses datées, pas des prévisions.`;
}
function visibleLevels() {
  const out = [], mutC = col('--mut');
  for (const [ly, tfs] of [['l2h', ['2h', '30m']], ['l4h', ['4h']], ['l1D', ['1D', '1W']]]) if (state[ly])
    D.levels.filter(l => tfs.includes(l.tf)).forEach(l => out.push({price: l.price, tag: l.tag, color: col('--' + ly)}));
  return out;
}
// bulle : clic sur la bougie d'un événement (± 1 bougie) → heure, nom et explication
function showTip(param) {
  const tip = $('#tip'); tip.hidden = true;
  if (!state.ev || !param || param.time == null || !param.point) return;
  const st = D.tf_sec[tf];
  const ev = D.events.filter(e => e.kind !== 'info' || tf === '30m')
    .map(e => ({e, d: Math.abs(snap(e.time) - param.time)})).filter(x => x.d <= st).sort((a, b) => a.d - b.d)[0];
  if (!ev) return;
  const e = ev.e, stopWhy = e.kind === 'stop' ? (D.stops.find(s => s.at === e.at)?.why || '') : '';
  tip.innerHTML = `<span>${esc(e.at.slice(8, 10) + '/' + e.at.slice(5, 7) + ' ' + e.at.slice(11))} CET${e.kind === 'info' ? ' · ' + esc(ini(e)) : ''}</span><b>${esc(e.text)}</b>${esc(e.detail || stopWhy)}`;
  tip.hidden = false;
  const box = $('#ch'), w = box.clientWidth, h = box.clientHeight;
  const x = Math.min(Math.max(param.point.x + 12, 4), w - tip.offsetWidth - 4), y = Math.min(Math.max(param.point.y - tip.offsetHeight - 12, 4), h - tip.offsetHeight - 4);
  tip.style.left = x + 'px'; tip.style.top = y + 'px';
}
function overlay() {
  const cv = $('#ov'), box = $('#ch'), w = box.clientWidth, h = box.clientHeight, dpr = window.devicePixelRatio || 1;
  cv.width = w * dpr; cv.height = h * dpr; cv.style.width = w + 'px'; cv.style.height = h + 'px';
  const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
  if (!chart) return;
  { const g2 = g, yl = p => cs.priceToCoordinate(p), xr = chart.timeScale().width() - 6;
    g2.font = '11px -apple-system,BlinkMacSystemFont,sans-serif'; g2.textAlign = 'right'; g2.textBaseline = 'bottom';
    // noms empilés sans chevauchement (12 px au moins entre deux noms)
    const lab = visibleLevels().map(l => ({...l, y: yl(l.price)})).filter(l => l.y != null).sort((p, q) => p.y - q.y);
    let last = -1e9; for (const l of lab) { const yy = Math.max(l.y - 2, last + 12); last = yy; g2.fillStyle = l.color; g2.fillText(l.tag, xr, yy); }
    g2.textAlign = 'start'; }
  if (!state.pos && !state.tp) return;
  const ts = chart.timeScale(); let x0 = ts.timeToCoordinate(snap(D.entry_time));
  if (x0 == null) x0 = 0; const x1 = ts.width();
  const y = p => cs.priceToCoordinate(p);
  const rect = (a, b, fill) => { const ya = y(a), yb = y(b); if (ya == null || yb == null) return; g.fillStyle = fill; g.fillRect(x0, Math.min(ya, yb), x1 - x0, Math.abs(yb - ya)); };
  if (state.pos) {
    rect(D.entry, D.stop_now, 'rgba(239,83,80,.12)');
    const tp2 = D.tps[1] || D.tps[0], tpf = D.tps.filter(t => t.size > 0).slice(-1)[0];
    if (tp2) rect(D.entry, tp2.price, 'rgba(38,166,154,.10)');
    // entrée (gris) et stop (rouge) : traits dans la boîte seulement, sans chiffre
    for (const [p, c] of [[D.entry, col('--mut')], [D.stop_now, col('--loss')]]) { const yy = y(p); if (yy == null) continue;
      g.strokeStyle = c; g.lineWidth = 1.5; g.beginPath(); g.moveTo(x0, yy); g.lineTo(x1, yy); g.stroke(); }
  }
  if (state.tp) {
    g.strokeStyle = col('--gain'); g.lineWidth = 1.5; g.setLineDash([6, 4]);
    for (const t of D.tps) { const yt = y(t.price); if (yt == null) continue; g.beginPath(); g.moveTo(x0, yt); g.lineTo(x1, yt); g.stroke(); }
    g.setLineDash([]);
  }
}
document.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.tf) { tf = b.dataset.tf; store.set('tf', tf); document.querySelectorAll('[data-tf]').forEach(x => x.setAttribute('aria-pressed', x === b)); build(); }
  if (b.dataset.ly) {
    const ly = b.dataset.ly, on = !state[ly];
    if (LAYERS.find(l => l.id === ly)?.scen) for (const l of LAYERS) if (l.scen) state[l.id] = false;  // un clic sur un scénario masque les autres
    state[ly] = on; store.set('layers', state);
    document.querySelectorAll('[data-ly]').forEach(x => x.setAttribute('aria-pressed', !!state[x.dataset.ly])); draw();
  }
  if (b.dataset.copy) { const t = b.previousElementSibling.textContent; navigator.clipboard.writeText(t).then(() => { b.textContent = 'Copié'; setTimeout(() => b.textContent = 'Copier', 1500); }).catch(() => { b.textContent = 'Copie refusée'; }); }
});
new ResizeObserver(() => requestAnimationFrame(overlay)).observe($('#ch'));
build();

/* ---------- réponse : TP final plus bas ---------- */
if (D.answer) {
  $('#verdict').textContent = D.answer.verdict;
  $('#answer').innerHTML = D.answer.items.map(it => `<div class="card" style="--c:${sc(it.scen)}"><span class="chip" style="background:${sc(it.scen)}">${esc(it.scen)} ${scById[it.scen]?.prob ?? ''} %</span> <span class="mut sm">${esc(scById[it.scen]?.name || '')}</span>
    <div class="big">TP final ${fmt(it.tp)} <span class="g">${fr(it.r)} R</span></div><p class="sm">${esc(it.text)}</p></div>`).join('');
  $('#caveat').textContent = D.answer.caveat || '';
}

/* ---------- échelle des TP × niveaux multi-TF ---------- */
function ladder() {
  const svg = $('#ladder'), W = svg.clientWidth, H = svg.clientHeight;
  const prices = [D.stop_init, D.entry, D.price, ...D.tps.map(t => t.price), ...D.levels.map(l => l.price)];
  const hi = Math.max(...prices) + 300, lo = Math.min(...prices) - 300;
  const top = 26, bot = H - 10, y = p => top + (hi - p) / (hi - lo) * (bot - top);
  const ax = 52, posW = Math.max(220, W * 0.36), cols = ['2h', '4h', '1D', '1W'], cw = (W - ax - posW) / cols.length;
  const colX = i => ax + posW + i * cw, colOf = tfx => tfx === '30m' ? '2h' : tfx;
  let s = '';
  for (let p = Math.ceil(lo / 1000) * 1000; p <= hi; p += 1000) s += `<line x1="${ax}" x2="${W}" y1="${y(p)}" y2="${y(p)}" stroke="var(--grid)"/><text x="${ax - 6}" y="${y(p) + 4}" text-anchor="end" class="mut">${fmt(p)}</text>`;
  // zones risque / gain
  const band = (a, b, f) => `<rect x="${ax}" width="${posW - 8}" y="${Math.min(y(a), y(b))}" height="${Math.abs(y(a) - y(b))}" fill="${f}"/>`;
  s += band(D.entry, D.stop_now, 'rgba(239,83,80,.18)') + band(D.stop_now, D.stop_init, 'rgba(239,83,80,.07)');
  const core = D.tps[1] || D.tps[0]; if (core) s += band(D.entry, core.price, 'rgba(38,166,154,.16)');
  const fin = D.tps[D.tps.length - 1]; if (fin && core) s += band(core.price, fin.price, 'rgba(38,166,154,.06)');
  // trajectoire du cours depuis l'entrée
  s += `<line x1="${ax + 14}" x2="${ax + 14}" y1="${y(D.entry)}" y2="${y(D.price)}" stroke="var(--gain)" stroke-width="5" stroke-linecap="round"/>`;
  // TP : traits sur toute la largeur
  D.tps.forEach(t => s += `<line x1="${ax}" x2="${W}" y1="${y(t.price)}" y2="${y(t.price)}" stroke="var(--gain)" stroke-dasharray="5 4"/>`);
  // étiquettes de la colonne position (anti-chevauchement)
  const pos = [
    {p: D.stop_init, t: `Stop initial ${fmt(D.stop_init)}`, c: 'var(--loss)'},
    {p: D.stop_now, t: `Stop ${fmt(D.stop_now)} · ${fr(D.stop_r, 2)} R`, c: 'var(--loss)', b: 1},
    {p: D.entry, t: `Entrée ${fmt(D.entry)}`, c: 'var(--ink)', b: 1},
    {p: D.price, t: `Cours ${fmt(D.price)} · ${fr(D.pnl_r, 2)} R`, c: 'var(--B)', b: 1},
    ...D.tps.map(t => ({p: t.price, t: `${t.id} ${fmt(t.price)} · ${t.size ? t.size + ' % · ' : ''}${fr(t.r)} R`, c: 'var(--gain)', b: 1}))];
  const place = (items, gap = 14) => { items.sort((a, b) => y(a.p) - y(b.p)); let last = -1e9; for (const it of items) { it.y = Math.max(y(it.p), last + gap); last = it.y; } return items; };
  for (const it of place(pos)) {
    s += `<line x1="${ax + 22}" x2="${ax + 34}" y1="${y(it.p)}" y2="${it.y}" stroke="${it.c}"/><text x="${ax + 38}" y="${it.y + 4}" style="fill:${it.c};font-weight:${it.b ? 600 : 400}">${esc(it.t)}</text>`;
    s += `<circle cx="${ax + 14}" cy="${y(it.p)}" r="3.5" fill="${it.c}"/>`;
  }
  // colonnes des unités de temps
  cols.forEach((c, i) => {
    const x = colX(i), cvar = `var(--l${c})`;
    s += `<line x1="${x}" x2="${x}" y1="${top - 6}" y2="${bot}" stroke="var(--line)"/><text x="${x + 6}" y="${top - 10}" style="font-weight:600;fill:${cvar}">${c}</text>`;
    const items = place(D.levels.filter(l => colOf(l.tf) === c).map(l => ({p: l.price, t: `${l.tag} ${fmt(l.price)}`})), 13);
    for (const it of items) s += `<line x1="${x}" x2="${x + 10}" y1="${y(it.p)}" y2="${y(it.p)}" stroke="${cvar}" stroke-width="3"/><line x1="${x + 10}" x2="${x + 14}" y1="${y(it.p)}" y2="${it.y}" stroke="${cvar}"/><text x="${x + 16}" y="${it.y + 4}" style="font-size:11px">${esc(it.t)}</text>`;
  });
  s += `<text x="${ax + 4}" y="${top - 10}" style="font-weight:600">Position</text>`;
  svg.innerHTML = s;
}
new ResizeObserver(() => requestAnimationFrame(ladder)).observe($('#ladder'));
$('#tptab').innerHTML = '<thead><tr><th>Palier</th><th>Prix</th><th>Tranche</th><th>R</th><th>Atteinte</th><th>Pourquoi ce niveau</th><th>Ensuite</th></tr></thead><tbody>' +
  D.tps.map(t => `<tr><td><b>${t.id}</b></td><td class="n">${fmt(t.price)}</td><td class="n">${t.size ? t.size + ' %' : 'dernier quart'}</td><td class="n g">${fr(t.r)} R</td>
  <td><div class="pbar" title="appréciation ${t.p} % · base ${t.p_rw} %"><i style="width:${t.p}%"></i><u style="left:${t.p_rw}%"></u></div><span class="sm">${t.p} % <span class="mut">(base ${t.p_rw} %)</span></span></td>
  <td class="sm">${esc(t.why)}${t.cond ? `<br><span class="mut">${esc(t.cond)}</span>` : ''}</td><td class="sm">${esc(t.then)}</td></tr>`).join('') + '</tbody>';

/* ---------- scénarios ---------- */
$('#stack').innerHTML = D.scenarios.map(s => `<div style="flex:${s.prob};background:${sc(s.id)}">${s.id} ${s.prob} %</div>`).join('');
$('#scards').innerHTML = D.scenarios.map(s => `<div class="card" style="--c:${sc(s.id)}"><span class="chip" style="background:${sc(s.id)}">${s.id} ${s.prob} %</span> <b>${esc(s.name)}</b>
  <p class="sm"><span class="mut">Signature :</span> ${esc(s.trigger)}</p><p class="sm"><span class="mut">Plan :</span> ${esc(s.plan)}</p><p class="sm"><span class="mut">TP final :</span> <b>${fmt(s.tp_final)}</b></p></div>`).join('');
{ const vals = D.outcomes.map(o => o.r), mn = Math.min(0, ...vals), mx = Math.max(...vals), span = mx - mn || 1, z = (0 - mn) / span * 100;
  $('#outcomes').innerHTML = D.outcomes.map(o => { const a = (Math.min(0, o.r) - mn) / span * 100, w = Math.abs(o.r) / span * 100;
    return `<div class="orow"><span>${esc(o.path)}</span><div class="otrack"><span class="z" style="left:${z}%"></span><i style="left:${a}%;width:${Math.max(w, 0.8)}%;background:${o.r < 0 ? 'var(--loss)' : sc(o.scen)}"></i></div><b class="n" style="text-align:right">${fr(o.r)} R</b></div>`; }).join('') +
    `<p class="mut sm">Couleur = scénario. Calcul avec la répartition 25 / 25 / 50 et les stops suiveurs de l'échelle.</p>`; }
$('#signals').innerHTML = '<thead><tr><th>Signal à surveiller</th><th>Fait monter</th><th>Fait baisser</th></tr></thead><tbody>' +
  D.signals.map(x => `<tr><td class="sm">${esc(x.signal)}</td><td><span class="chip" style="background:${sc(x.up)}">${x.up} ↑</span></td><td><span class="chip" style="background:${sc(x.down)}">${x.down} ↓</span></td></tr>`).join('') + '</tbody>';
function hist() {
  const svg = $('#hist'), W = svg.clientWidth, H = svg.clientHeight, L = 34, R = 70, T = 12, B = 24, n = D.prob_history.length;
  const x = i => n < 2 ? L + (W - L - R) / 2 : L + i * (W - L - R) / (n - 1), y = v => T + (100 - v) / 100 * (H - T - B);
  let s = ''; for (const v of [0, 25, 50, 75, 100]) s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" class="mut">${v}</text>`;
  D.prob_history.forEach((h, i) => s += `<text x="${x(i)}" y="${H - 6}" text-anchor="middle" class="mut">${esc(h.label)}</text>`);
  for (const scn of D.scenarios) {
    const pts = D.prob_history.map((h, i) => [x(i), y(h[scn.id] ?? 0)]);
    if (pts.length > 1) s += `<polyline fill="none" stroke="${sc(scn.id)}" stroke-width="2" points="${pts.map(p => p.join(',')).join(' ')}"/>`;
    pts.forEach(p => s += `<circle cx="${p[0]}" cy="${p[1]}" r="5" fill="${sc(scn.id)}" stroke="var(--bg)" stroke-width="2"/>`);
    const lp = pts[pts.length - 1]; if (lp) s += `<text x="${lp[0] + 9}" y="${lp[1] + 4}" style="font-weight:600;fill:${sc(scn.id)}">${scn.id} ${D.prob_history[n - 1][scn.id]} %</text>`;
  }
  svg.innerHTML = s;
}
new ResizeObserver(() => requestAnimationFrame(hist)).observe($('#hist'));
$('#histtab').innerHTML = '<thead><tr><th>Mise à jour</th>' + D.scenarios.map(s => `<th>${s.id}</th>`).join('') + '<th>Ce qui a changé</th></tr></thead><tbody>' +
  D.prob_history.map(h => `<tr><td class="n">${esc(h.label)}</td>${D.scenarios.map(s => `<td class="n">${h[s.id] ?? ''} %</td>`).join('')}<td class="sm">${esc(h.note || '')}</td></tr>`).join('') + '</tbody>';

/* ---------- alertes ---------- */
$('#orders').textContent = D.tps.filter(t => t.size > 0 && !t.cond).map(t => `${t.id} ${fmt(t.price)} (${t.size} %)`).join(' · ') + ' ; les TP du runner seulement après la condition de l\'alerte SOW.';
$('#steps').innerHTML = D.alerts.map(a => `<div class="step"><div class="k">${a.n}</div><div><b>${esc(a.where)}</b> <span class="chip" style="background:var(--alert)">${esc(a.tf)}</span>
  <p class="sm"><span class="mut">Vérifier :</span> ${esc(a.check)}</p><p class="sm"><span class="mut">Action :</span> ${esc(a.action)}</p></div></div>`).join('');
$('#codes').innerHTML = Object.entries(D.codes).map(([k, c]) => `<p class="sm"><b>Graphe ${esc(k)}</b></p><div class="code"><code>${esc(c)}</code><button data-copy="1">Copier</button></div>`).join('');

/* ---------- journal ---------- */
const jcols = [['id', 'N°'], ['sens', 'Sens'], ['entree_at', 'Entrée le'], ['entree', 'Entrée'], ['stop', 'Stop initial'], ['cible', 'Cible'], ['sortie_at', 'Sortie le'], ['sortie', 'Sortie'], ['r', 'R'], ['garde_fou', 'Garde-fou'], ['raison', 'Raison'], ['lecon', 'Leçon']];
const jv = (r, k) => { const v = r[k]; if (v == null || v === '') return k === 'sortie' && r.id == D.journal_id ? 'ouverte' : ''; return typeof v === 'number' ? (k === 'r' ? fr(v, 2) : (k === 'id' ? v : fmt(v))) : esc(v); };
$('#jtab').innerHTML = '<thead><tr>' + jcols.map(c => `<th>${c[1]}</th>`).join('') + '</tr></thead><tbody>' +
  (D.journal.length ? D.journal.map(r => `<tr>${jcols.map(c => `<td class="${['raison', 'lecon', 'garde_fou'].includes(c[0]) ? 'sm' : 'n'}">${jv(r, c[0])}</td>`).join('')}</tr>`).join('') : '<tr><td colspan="12" class="mut">Journal vide</td></tr>') + '</tbody>';
const evs = [...D.stops.map(s => ({at: s.at, text: `Stop à ${fmt(s.price)}`, why: s.why})), ...D.events.filter(e => e.kind !== 'stop').map(e => ({at: e.at, text: (e.kind === 'info' ? `(${ini(e)}) ` : '') + e.text, why: e.detail || ''}))].sort((a, b) => a.at < b.at ? -1 : 1);
$('#evtab').innerHTML = '<thead><tr><th>Heure (Paris)</th><th>Fait</th><th>Raison</th></tr></thead><tbody>' + evs.map(e => `<tr><td class="n">${esc(e.at.slice(8, 10) + '/' + e.at.slice(5, 7) + ' ' + e.at.slice(11))}</td><td>${esc(e.text)}</td><td class="sm">${esc(e.why)}</td></tr>`).join('') + '</tbody>';

/* thème clair imposé (fond blanc), quel que soit le thème du visualiseur */
}
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
