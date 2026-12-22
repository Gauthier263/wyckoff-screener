"""Zoom 1h short du 21/12 à 20h CET (rejeu), sous le plan BTC 4h (suivi de 16h30)."""
import json, pickle, pandas as pd
from screener import zoom
from screener.zoom import Check, SubScenario
from screener.guard import StructureTF
from screener.features import add_features
SP = "/tmp/claude-0/s/267260271212/scratchpad/zoom20/"
MASTER_URL = "https://claude.ai/artifact/S5CRLQvn6DuYDN8nmnH2CU"
u = lambda s: pd.Timestamp(s, tz="UTC")
master = zoom.load_master("analyses/btc_4h/2026-12-21_1630.json")
mp = zoom.master_probs(master)
print("plan 4h (suivi 16h30)", mp)
df = add_features(pd.read_parquet(SP + "ohlcv_1h_2000.parquet"))
oi = pd.read_pickle(SP + "oi_1h.pkl")["close"]; pdl = pd.read_pickle(SP + "pdelta_1h.pkl"); sdl = pd.read_pickle(SP + "sdelta_1h.pkl")
st = zoom.rebound_stats(df, u("2026-12-21 14:00"), oi, pdl, sdl, leg_high=46085.11)
SS = zoom.short_stock(oi, pdl, pd.read_pickle(SP + "liq_1h.pkl")["short_liq"], u("2026-12-21 07:00"), u("2026-12-21 18:00"))
st["short_stock_pct"] = SS["pct"]
print("stock de shorts", {k: round(v, 2) for k, v in SS.items()})
ATR8, ATR1 = 1336.0, round(float(df["atr"].iloc[-1]))
struct = StructureTF("8h", ATR8, 40833, 51460, 50, 8.0, True)
PRICE = float(df["close"].iloc[-1])                     # 44 827, clôture de la bougie 1h de 19h
WHEN = u("2026-12-21 19:00")
EXT24 = float(df[df.index > u("2026-12-20 19:00")]["high"].max())
print("ATR1", ATR1, "prix", PRICE, "extrême 24 h", EXT24)

lv = pickle.load(open(SP + "levels_2000.pkl", "rb"))
ZB = zoom.WyckoffZone(45391, 45649, "LPSY court : rebond qui cale sous la glace (T3), dans le creux cassé (45 391–45 649)", "LPSY")
K4 = zoom.ice_zone(45649, 46067, "la bande K4 (CP – T3, 45 649–46 067)")
cores, entry_px = [], {}
for key, z, why in [("ZB", ZB, "LPSY court de D3b"), ("K4", K4, "LPSY sous la glace de D3c")]:
    cz = zoom.zone_confluence(lv, z, ATR1, side="short", price=PRICE)
    c = zoom.core_note(z, cz); co = cz["core"]
    others = [f"{round(x.lo)}–{round(x.hi)} (score {x.score})" for x in cz["all"] if x is not co]
    c["note"] = (f"Zone du schéma du {why} : {z.why[0].lower() + z.why[1:]}. La confluence la resserre à {round(co.lo)}–{round(co.hi)} "
                 f"({co.score} familles en plus du schéma). Autres cœurs de la zone, de score plus faible : {', '.join(others)}. "
                 f"{cz['outside']} confluences hors zone ne comptent pas.")
    cores.append(c); entry_px[key] = round((co.lo + co.hi) / 2 / 10) * 10
print("entrées", entry_px)

proj = {sc["id"]: zoom.project_points(sc["points"], 4, 15) for sc in master["forecast"]["scenarios"]}
def splice(early, sid):
    return early + [p for p in proj[sid] if p[0] > early[-1][0]]
NO_FUEL = Check("Carburant d'un rebond plus haut : des shorts sortent (OI coin en baisse)", "oi_pct", "<", 0)
STOCK_UP = Check(f"Carburant en stock : shorts d'initiative non liquidés depuis le sommet de 46 085 (≥ {zoom.SHORT_STOCK_PCT:g} % de l'OI)".replace(".", ","), "short_stock_pct", ">", zoom.SHORT_STOCK_PCT)
STOCK_LOW = Check(f"Pas de stock de shorts à purger (sous {zoom.SHORT_STOCK_PCT:g} % de l'OI)".replace(".", ","), "short_stock_pct", "<", zoom.SHORT_STOCK_PCT)
NO_SPOT = Check("Demande spot (delta spot cumulé au-dessus de +150 BTC)", "sdelta", ">", 150)
subs = [
  SubScenario("D3a", "D3", "cassure directe : le LPSY de 17h était le bon", 0.5, role="cassure", checks=[
     Check("Le rebond de 17h cale sous T3 (45 649)", "high", "not_reached", 45649),
     Check("Comptant vendeur sur la séquence (delta spot cumulé négatif)", "sdelta", "<", 0),
     Check("Le prix a rendu le rebond (clôture sous 45 000)", "last", "<", 45000), STOCK_LOW],
     points=splice([[1, 44780, ""], [2, 44700, ""], [3, 44560, "SOW"], [4, 44640, "LPSY"], [6, 44400, ""], [9, 44200, ""], [13, 44000, ""], [17, 43800, "test"]], "D3")),
  SubScenario("D3b", "D3", "LPSY court, sous T3 (45 391–45 649)", 0.3, zone=ZB, role="court", checks=[
     Check("Le creux de 15h tient (clôture au-dessus de 44 673)", "last", ">", 44673),
     Check("Les creux sont rachetés (CLV moyenne au-dessus de 0,4)", "clv_mean", ">", 0.4),
     Check("Le perp reste acheteur sur la séquence (delta perp cumulé positif)", "pdelta", ">", 0)],
     points=splice([[1, 44900, ""], [2, 45050, ""], [4, 45250, ""], [6, 45400, ""], [7, 45480, "LPSY"], [8, 45350, ""], [10, 45050, ""], [12, 44750, ""], [14, 44560, "SOW"], [16, 44640, ""], [19, 44200, ""], [23, 43800, "test"]], "D3")),
  SubScenario("D3c", "D3", "LPSY sous la glace, dans K4 (45 649–46 067)", 0.2, zone=K4, role="glace", checks=[
     NO_FUEL, NO_SPOT, Check("Le rebond reprend T3 (45 649)", "high", "reached", 45649), STOCK_UP],
     points=splice([[1, 44950, ""], [3, 45200, ""], [5, 45450, ""], [7, 45650, ""], [9, 45780, "LPSY"], [11, 45550, ""], [14, 45150, ""], [17, 44800, ""], [20, 44560, "SOW"], [24, 44150, ""], [29, 43800, "test"]], "D3")),
  SubScenario("D1", "D1", "LPSY au cœur 46,4k (plus tard)", 1.0, role="profond", checks=[
     NO_FUEL, NO_SPOT, Check("Le rebond reprend le LPS (46 148)", "high", "reached", 46148), STOCK_UP],
     points=splice([[2, 45100, ""], [5, 45500, ""], [8, 45900, ""], [11, 46200, ""], [14, 46450, "LPSY"], [17, 46100, ""], [21, 45500, ""], [26, 44900, ""], [30, 44500, ""]], "D1")),
  SubScenario("D2", "D2", "LPSY au cœur 46,9k (plus tard)", 1.0, role="profond", checks=[
     NO_FUEL, NO_SPOT, Check("Le rebond reprend le LPS (46 148)", "high", "reached", 46148), STOCK_UP],
     points=splice([[3, 45200, ""], [7, 45700, ""], [11, 46200, ""], [15, 46600, ""], [19, 46950, "LPSY"], [23, 46500, ""], [27, 45900, ""], [31, 45300, ""]], "D2")),
]
LPSY_OK, LPSY_WHY = zoom.lpsy_validated(df.loc[u("2026-12-21 16:00")])   # bougie de 17h CET, sommet 45 480
print("LPSY de 17h validé ?", LPSY_OK, LPSY_WHY)
rows = zoom.arbitrate(subs, st, mp, lpsy_ok=LPSY_OK)
for r in rows: print(r["id"], round(r["prior"], 1), round(r["mult"], 2), r["post_r"], round(r["share_fam"] * 100))
post = {r["id"]: r["post_r"] for r in rows}
style = {"D3c": "solid", "D3b": "dash", "D3a": "dotted", "D1": "long", "D2": "long"}
track = {"D3a": "cassure-directe", "D3b": "lpsy-court-creux", "D3c": "lpsy-glace-k4", "D1": "lpsy-coeur-46k4", "D2": "lpsy-coeur-46k9"}
leg = {"D3a": "cassure", "D3b": "LPSY court 45,5k", "D3c": "LPSY glace K4", "D1": "LPSY 46,4k", "D2": "LPSY 46,9k"}
scen = [dict(id=s.id, parent=s.parent, label=s.label, prob=f"{post[s.id]} %", style=style[s.id],
             legend=f"{s.id} {post[s.id]} % {leg[s.id]}", track=track[s.id], points=s.points) for s in subs]
scen.sort(key=lambda s: -post[s["id"]])

mirror = "A2 : clôture 1h au-dessus de T3 (45 649) avec un OI en baisse et un spot acheteur → couper : la mèche de 15h devient le LPS profond"
def entry(eid, name, e, invalid, inv_note, target, zone, why, sw, tw, cut, cond=None, span=10267, scen_override=None):
    s = zoom.two_stops("short", invalid, ATR8, invalid, ATR1)
    g4 = zoom.guard_line("short", e, s["struct"], target, WHEN, struct, invalid, span, mirror=mirror, extreme_24h=EXT24)
    g1 = zoom.guard_line("short", e, s["ltf"], target, WHEN, struct, invalid, span, mirror=mirror, extreme_24h=EXT24)
    sc = {sid: "auto" for sid in ["D3a", "D3b", "D3c", "D1", "D2", "B", "A2"]}
    sc.update(scen_override or {})
    d = dict(id=eid, side="short", entry=e, stop=s["struct"], target=target, verdict=g4["verdict"], score=g4["score"],
             frame="bear", name=name, zone=zone, scenarios=sc, entry_why=why,
             stop_why=sw.replace("{stop}", f"{s['struct']:,}".replace(",", " ")), target_why=tw, cut=cut, target_label="N23",
             stop_alt=dict(tf="1h", price=s["ltf"], verdict=g1["verdict"], ko=", ".join(k.split(" (")[0] for k in g1["ko"]),
                           why=f"{inv_note} + 0,5 ATR 1h ({round(0.5 * ATR1)} points) : " + f"{s['ltf']:,}".replace(",", " ")
                               + ". Plus serré : R plus grand, mais à moins de 0,5 ATR 8h de l'invalidation (règle A8)."),
             why_red="; ".join(k for k in g4["ko"]))
    if cond: d["cond"] = cond
    print(eid, e, s, g4["verdict"], g4["score"], round(g4["r"], 2), [k.split(" (")[0] for k in g4["ko"]], "| 1h", g1["verdict"], round(g1["r"], 2))
    return d
TW = "Test du spring (43 818) : premier support structurel du plan 4h sous le creux de 15h ; au-delà, la bande SC – ST (42 000–40 833)."
setups = [
  entry("EB", "Short sur le LPSY court, sous T3 (45 391–45 649)", entry_px["ZB"], 45649, "T3 45 649", 43818, [45443, 45511],
        f"Zone du schéma de {{D3b}} : la bande entre le creux cassé (45 391) et T3 (45 649), où un LPSY court revient caler par en dessous. "
        f"La confluence la resserre à 45 443–45 511 ({{C4}} : Fibonacci 0,5–0,618 de la jambe 46 085 → 44 673, sommet de 17h, FVG baissier 1h de 8h). "
        f"Entrée au milieu du cœur, {entry_px['ZB']:,} : sur les sommets égaux de 10h et 17h (45 476 / 45 480).".replace(",", " "),
        "T3 (45 649 : sa reprise en clôture ferait passer le rebond en D3c ou A2) + 0,5 ATR 8h (668 points) : {stop}.", TW,
        "clôture 1h au-dessus de 45 649 (T3) avec un OI en baisse"),
  entry("EK4", "Short sur le LPSY sous la glace, dans la bande K4", entry_px["K4"], 46148, "LPS 46 148", 43818, [45701, 45851],
        f"Zone du schéma de {{D3c}} : la bande K4 (45 649–46 067), support 8h cassé. La confluence la resserre en bas, 45 701–45 851 "
        f"({{C5}} : FVG baissier 1h de 8h, Fibonacci 0,75–0,786 de la jambe, bearish order block 1h du 21/12 7h). Entrée au milieu, {entry_px['K4']:,}.".replace(",", " "),
        "LPS 46 148 (sa reprise relance A) + 0,5 ATR 8h : {stop}. Au-dessus de K4 : le short survit au LPSY de D3c.", TW,
        "clôture 1h au-dessus de 46 148 (LPS)"),
  entry("EA", "Rattrapage : short sur le retest de 44 673 par en dessous, après une clôture 1h dessous", 44620, 44673, "creux 44 673", 43818, [44580, 44673],
        "Entrée de {D3a} : si le prix casse le creux de 15h sans servir les zones du haut, le retour par en dessous sur 44 673 est le LPSY suivant. Condition : une clôture 1h sous 44 673 à ≥ ×1,3 d'abord.",
        "Creux de 15h (44 673) + 0,5 ATR 8h : {stop}.", TW, "clôture 1h au-dessus de 44 673", cond="si clôture 1h sous 44 673",
        scen_override={"D3b": "auto", "D3c": "auto"}),

  entry("ES2", "Short sur le LPSY au cœur 46,4k (S2 du plan 4h)", 46450, 46873, "haut du bearish order block 4h (46 873)", 43818, [46371, 46505],
        "Entrée S2 du plan 4h, inchangée : cœur 46,4k, zone du schéma de {D1}.", "Haut du bearish order block 4h (46 873) + 0,5 ATR 8h : {stop}.", TW,
        "clôture 1h au-dessus de 46 873"),
  entry("ES1b", "Short sur le LPSY au cœur 46,9k (S1b du plan 4h)", 46900, 47478, "sommet du jump (47 478)", 43818, [46825, 46959],
        "Entrée S1b du plan 4h : cœur 46,9k, zone du schéma de {D2}.", "Sommet du jump (47 478) + 0,5 ATR 8h : {stop}.", TW,
        "clôture 1h au-dessus de 47 478"),
]
setups[2]["rattrapage"] = True
txt = json.load(open(SP + "text20.json"))
spec = dict(txt, scenarios=scen, setups=setups, cores=cores, blocks={"arbitrage": zoom.arbitrage_html(rows)},
            plan=dict(at="21/12 19:00", price=PRICE, made="21/12 20h (rejeu)",
                      probs={**post, "B": mp["B"], "A2": mp["A2"], "A1": mp["A1"]}),
            stats={k: (round(v, 3) if isinstance(v, float) else v) for k, v in st.items()}, atr_1h=ATR1)
json.dump(spec, open(SP + "spec20.json", "w"), ensure_ascii=False, indent=1)
print("ok", post)
