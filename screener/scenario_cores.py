"""Cœurs de confluence par scénario (Gauthier, 21/12/2026).

Les cœurs dépendent des scénarios, en deux temps :

1. **le schéma trace la zone** : chaque sous-scénario des notes porte un `schema` qui dit où son
   rebond doit s'arrêter, et son trajet donne la fenêtre de temps (l'horloge) :

   - ``{"kind": "retest", "lo": 45649, "hi": 46148, "why": "LPSY léger sous la borne cassée"}`` ;
   - ``{"kind": "retracement", "from": 47478, "to": 45391, "cap": 47442, "ratios": [0.618, 0.786],
     "why": "LPSY profond : retracement de la dernière jambe, sous le dernier sommet"}`` ;
   - ``{"kind": "zone", "lo": …, "hi": …}`` (zone écrite à la main) ;
   - ``t0`` / ``t1`` (décalages en bougies) forcent la fenêtre, sinon lue sur le trajet ;

2. **la confluence resserre la zone de l'intérieur** : order blocks, FVG, Fibonacci, liquidité et
   POC, en 1h et en 4h, ne comptent que s'ils tombent dans la zone
   (:func:`screener.confluence.schema_core`) ; hors de la zone, ils sont ignorés.

Réglages dans les notes, clé ``cores_cfg`` : ``legs`` (jambes des Fibonacci : ``{"name", "from":
[heure de Paris, prix], "to": [heure, prix], "mode": "deep" | "shallow"}``) et ``vp_from`` (début
de la plage du profil de volume, heure de Paris).

CLI : ``python -m screener.scenario_cores --notes analyses/btc_4h/AAAA-MM-JJ_HHMM.json
--until "21/12 01:00" --write`` (bougie du plan ; écrit ``cores``, ``forecast.bands`` et
``entries.bands`` dans les notes).
"""
from __future__ import annotations

import argparse
import json
import re
import sys

import pandas as pd

from screener import clock
from screener import confluence as C

FVG_LOOKBACK = {"1h": 72, "4h": 120, "8h": 75, "12h": 50}
OB_LOOKBACK = {"1h": 120, "4h": 150, "8h": 75, "12h": 50}
LIQ_LOOKBACK = {"1h": (168, 3), "4h": (80, 2), "8h": (75, 2), "12h": (50, 2)}   # (bougies, pivots de chaque côté)
_EXTRA = {"8h": 4 * 3600, "12h": 8 * 3600}          # bougie de structure dessinée sur ses 2 ou 3 bougies 4h


def collect_levels(frames: dict[str, pd.DataFrame], legs=(), vp_from=None,
                   year: int | None = None) -> list[C.Level]:
    """Confluences admises dans les zones du schéma : order blocks, FVG et pools de liquidité en
    1h, en 4h et à l'unité de structure (8h ou 12h, si ``frames`` la contient : l'order block 12h du
    27/12 où s'est arrêté le LPSY, Gauthier, 29/12), Fibonacci des jambes ``legs``, POC de la plage commençant à ``vp_from``."""
    out: list[C.Level] = []
    for tf in C.SCHEMA_TFS:
        df = frames.get(tf)
        if df is None or df.empty:
            continue
        out += C.fair_value_gaps(df, FVG_LOOKBACK[tf], tf)
        out += C.order_blocks(df, OB_LOOKBACK[tf], tf)
        lb, sw = LIQ_LOOKBACK[tf]
        out += C.liquidity_pools(df, lb, sw, tf=tf)
    for g in legs or ():
        (t0, p0), (t1, p1) = g["from"], g["to"]
        ts0 = clock.parse(t0, year) if isinstance(t0, str) else t0
        ts1 = clock.parse(t1, year) if isinstance(t1, str) else t1
        out += C.fib_levels(float(p0), float(p1), g["name"], mode=g.get("mode", "deep"),
                            t_start=ts0, t_end=ts1)
    base = frames.get("1h")
    if vp_from is not None and base is not None and not base.empty:
        t = clock.parse(vp_from, year) if isinstance(vp_from, str) else pd.Timestamp(vp_from)
        rng = base[base.index >= t]
        if len(rng) > 10:
            out += [lv for lv in C.volume_profile(rng, 80, name="de la plage") if lv.label.startswith("POC")]
    return out


def make_zone(sid: str, sch: dict) -> C.SchemaZone:
    """Zone du schéma d'un sous-scénario depuis son `schema` (voir le module)."""
    kind = sch.get("kind", "zone")
    if kind == "retracement":
        z = C.zone_retracement(sid, float(sch["from"]), float(sch["to"]), sch.get("cap"),
                               tuple(sch.get("ratios", (0.618, 0.786))), sch.get("why", ""),
                               sch.get("label", "retracement de la dernière jambe"))
    elif kind == "retest":
        z = C.zone_retest(sid, float(sch["lo"]), float(sch["hi"]), sch.get("why", ""),
                          sch.get("label", "borne cassée"))
    else:
        z = C.SchemaZone(sid, *C._band(float(sch["lo"]), float(sch["hi"])),
                         sch.get("label", "zone du schéma"), sch.get("why", ""))
    return z


def _draw(lv: C.Level, U) -> dict:
    """Tracé d'une confluence sur la page (`draw`), horodatages UTC en secondes."""
    m = lv.meta
    if lv.family == "ob":
        d = {"kind": "box", "t": U(m["t"]), "tf": m.get("tf", "")}
        if d["tf"] in _EXTRA:
            d["t1"] = d["t"] + _EXTRA[d["tf"]]
        return d
    if lv.family == "fvg":
        b = m.get("gap", (lv.lo, lv.hi))
        d = {"kind": "box", "t": U(m["t0"]), "t1": U(m["t1"]) + _EXTRA.get(m.get("tf", ""), 0), "lo": round(b[0]), "hi": round(b[1]),
             "tf": m.get("tf", ""), "line": None}
        if m.get("cut") is not None:                # partie retracée : le tracé s'arrête à cette bougie
            d.update(cut=round(m["cut"]), t_cut=U(m["t_cut"]))
        elif lv.lo < sum(b) / 2 < lv.hi:
            d["line"] = round(sum(b) / 2)
        return d
    if lv.family == "fib":
        ts, ps, te, pe = m["leg"]
        return {"kind": "fib", "leg": [U(ts) if ts is not None else None, ps, U(te) if te is not None else None, pe],
                "ratio": m.get("ratio"), "ratios": list(m["ratios"]), "band": list(m["band"])}
    if lv.family == "liq":
        return {"kind": "liq", "ts": [U(t) for t in m["ts"]]}
    if lv.family == "vp":
        return {"kind": "vp", "t": U(m["from"]), "poc": [round(m["poc"][0]), round(m["poc"][1])],
                "vah": round(m["vah"]), "val": round(m["val"])}
    return {"kind": "line"}


def _label(lv: C.Level) -> str:
    lab = lv.label.replace("Fibonacci ", "Fib ").replace(" : stops au-delà", "")
    if lv.family in ("ob", "fvg") and lv.meta.get("t") is not None:
        w = clock.wall_index(pd.DatetimeIndex([lv.meta["t"]]))[0]
        lab = re.sub(r"\d\d/\d\d \d\dh", f"{w:%d/%m %H}h", lab)
        if lv.meta.get("why"):
            lab += f" ({lv.meta['why']})"
        if lv.meta.get("cut") is not None:
            cut = f"{round(lv.meta['cut']):,}".replace(",", " ")
            lab += f", retracé jusqu'à {cut}"
    return lab


def build_cores(notes: dict, levels: list[C.Level], atr: float, start: float,
                floor: str = "4h") -> list[dict]:
    """Un cœur par sous-scénario qui porte un `schema` : zone du schéma (prix, fenêtre de temps,
    raison), plage resserrée par les confluences qui tombent dedans, prix de l'ordre, confluences
    voisines ignorées. Format des notes (`cores`), lu par la page."""
    U = lambda ts: int(pd.Timestamp(ts).floor(floor).timestamp())
    out = []
    for sc in (notes.get("forecast") or {}).get("scenarios", []):
        sch = sc.get("schema")
        if not sch:
            continue
        z = make_zone(str(sc["id"]), sch)
        if sch.get("t0") is not None and sch.get("t1") is not None:
            z.t0, z.t1 = int(sch["t0"]), int(sch["t1"])
        else:
            w = C.path_window(sc.get("points"), start, z.lo, z.hi)
            z.t0, z.t1 = w if w else (None, None)
        lv = levels
        if sch.get("kind") == "retracement":
            # le Fibonacci de la jambe qui trace la zone ne compte pas comme confluence dans sa
            # propre zone (double compte)
            leg = (float(sch["from"]), float(sch["to"]))
            lv = [l for l in levels if not (l.family == "fib" and l.meta.get("leg")
                                             and abs(l.meta["leg"][1] - leg[0]) < 1 and abs(l.meta["leg"][3] - leg[1]) < 1)]
        core = C.schema_core(z, lv, atr)
        items = [dict(family=lv.family, label=_label(lv), lo=round(lv.lo), hi=round(lv.hi), draw=_draw(lv, U))
                 for lv in sorted(core.levels, key=lambda l: -l.mid)]
        out.append(dict(
            id=f"C{len(out) + 1}", scenario=z.scenario,
            zone=dict(lo=round(z.lo), hi=round(z.hi), kind=z.kind, why=z.why, t0=z.t0, t1=z.t1),
            lo=round(core.lo), hi=round(core.hi), score=core.score, order=round(core.order),
            ignored=[_label(lv) for lv in C.one_per_source(core.ignored)], items=items))
    return out


def apply_cores(notes: dict, cores: list[dict]) -> dict:
    """Écrit les cœurs dans les notes, et leurs bandes dans les vues Scénarios (zone du schéma sur
    sa fenêtre de temps + cœur) et Entrées (cœur)."""
    def title(c):
        return f"Cœur {(c['lo'] + c['hi']) / 2000:.1f}k, score {c['score']}".replace(".", ",")
    fb, eb = [], []
    for c in cores:
        z = c["zone"]
        win = {"t0": z["t0"], "t1": z["t1"]} if z.get("t0") is not None else {}
        fb.append(dict(lo=z["lo"], hi=z["hi"], label=f"{c['scenario']} : zone du schéma", scen=c["scenario"],
                       zone=True, **win))
        fb.append(dict(lo=c["lo"], hi=c["hi"], label=title(c), core=c["id"], scen=c["scenario"], **win))
        eb.append(dict(lo=c["lo"], hi=c["hi"], label=title(c), core=c["id"]))
    n = dict(notes, cores=cores)
    if n.get("forecast"):
        n["forecast"] = dict(n["forecast"], bands=fb)
    if n.get("entries"):
        n["entries"] = dict(n["entries"], bands=eb)
    return n


def _frames(symbol: str, until_wall: str, year: int, structure: str | None = None) -> tuple[dict[str, pd.DataFrame], float]:
    from screener.data import get_exchange
    ex = get_exchange("binance")
    plan = clock.parse(until_wall, year)               # ouverture de la bougie 4h du plan (UTC)
    end = plan + pd.Timedelta(hours=4)
    frames = {}
    for tf in ("1h", "4h"):
        r = ex.fetch_ohlcv(symbol, tf, limit=500)
        d = pd.DataFrame(r, columns=["ts", "open", "high", "low", "close", "volume"])
        d["ts"] = pd.to_datetime(d.ts, unit="ms", utc=True)
        d = d.set_index("ts")
        step = d.index[-1] - d.index[-2]
        frames[tf] = d[d.index + step <= end]
    if structure and structure not in frames:               # order blocks et FVG de l'unité de structure (29/12)
        from .units import resample
        frames[structure] = resample(frames["4h"], structure)
    return frames, float(frames["4h"]["close"].iloc[-1])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--notes", required=True)
    ap.add_argument("--until", required=True, help="bougie 4h du plan, heure de Paris (« 21/12 01:00 »)")
    ap.add_argument("--symbol", default="BTC/USDT")
    ap.add_argument("--atr", type=float, help="ATR de l'unité de structure (défaut : entries.atr des notes)")
    ap.add_argument("--year", type=int, default=pd.Timestamp.now(tz="UTC").year)
    ap.add_argument("--write", action="store_true", help="écrit les cœurs dans les notes")
    a = ap.parse_args(argv)
    notes = json.load(open(a.notes, encoding="utf-8"))
    atr = a.atr or float((notes.get("entries") or {}).get("atr") or 0)
    if not atr:
        sys.exit("ATR de structure manquante (--atr ou entries.atr)")
    frames, start = _frames(a.symbol, a.until, a.year, notes.get("structure_tf"))
    cfg = notes.get("cores_cfg") or {}
    levels = collect_levels(frames, cfg.get("legs", ()), cfg.get("vp_from"), a.year)
    cores = build_cores(notes, levels, atr, start)
    for c in cores:
        z = c["zone"]
        print(f'{c["id"]} {c["scenario"]:3} zone {z["lo"]}–{z["hi"]} ({z["kind"]}, bougies {z["t0"]}–{z["t1"]}) '
              f'→ cœur {c["lo"]}–{c["hi"]}, score {c["score"]}, ordre {c["order"]}')
        for it in c["items"]:
            print(f'      {it["family"]:4} {it["label"]} {it["lo"]}–{it["hi"]}')
        if c["ignored"]:
            print(f'      ignorées hors zone : {"; ".join(c["ignored"])}')
    if a.write:
        json.dump(apply_cores(notes, cores), open(a.notes, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("→ notes écrites :", a.notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
