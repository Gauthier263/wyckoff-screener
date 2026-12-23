"""Zoom 1h short du 22/12 à 18h CET (rejeu), sous le plan BTC 4h (suivi du 21/12 16h30)."""
import json, pickle, pandas as pd
from screener import zoom
from screener.zoom import Check, SubScenario
from screener.guard import StructureTF
from screener.features import add_features
SP = "/tmp/claude-0/s/267260271212/scratchpad/zoom22/"
MASTER_URL = "https://claude.ai/artifact/S5CRLQvn6DuYDN8nmnH2CU"
u = lambda s: pd.Timestamp(s, tz="UTC")
master = zoom.load_master("analyses/btc_4h/2026-12-21_1630.json")
mp = zoom.master_probs(master)
df = add_features(pd.read_parquet(SP + "ohlcv_1h_1800.parquet"))
oi = pd.read_pickle(SP + "oi_1h.pkl")["close"]; pdl = pd.read_pickle(SP + "pdelta_1h.pkl"); sdl = pd.read_pickle(SP + "sdelta_1h.pkl")
liq = pd.read_pickle(SP + "liq_1h.pkl")
st = zoom.rebound_stats(df, u("2026-12-22 13:00"), oi, pdl, sdl, leg_high=45737.97)
SS = zoom.short_stock(oi, pdl, liq["short_liq"], u("2026-12-21 07:00"), u("2026-12-22 16:00"))
st["short_stock_pct"] = SS["pct"]
LPSY_OK, LPSY_WHY = zoom.link_validated(df.loc[u("2026-12-22 16:00")], "LPSY", "down")   # sommet 45 666, bougie de 17h CET
st["lpsy_ok"] = 1.0 if LPSY_OK else 0.0
print("LPSY 17h", LPSY_OK, LPSY_WHY, "stock", round(SS["pct"], 2))
ATR8, ATR1 = 1336.0, round(float(df["atr"].iloc[-1]))
struct = StructureTF("8h", ATR8, 40833, 51460, 50, 8.0, True)
PRICE = float(df["close"].iloc[-1]); WHEN = u("2026-12-22 17:00")
EXT24 = float(df[df.index > u("2026-12-21 16:00")]["high"].max())

lv = pickle.load(open(SP + "levels_1800.pkl", "rb"))
ZL = zoom.WyckoffZone(45562, 45666, "LPSY validé de 17h : retour sous la glace (T3 45 649), corps et mèche de la bougie de 17h", "LPSY")
K4 = zoom.ice_zone(45649, 46067, "la bande K4 (CP – T3, 45 649–46 067)")
cores, entry_px = [], {}
for key, z, why in [("ZL", ZL, "LPSY de 17h (D3a)"), ("K4", K4, "LPSY plus haut de D3b")]:
    cz = zoom.zone_confluence(lv, z, ATR1, side="short", price=PRICE)
    c = zoom.core_note(z, cz); co = cz["core"]
    others = [f"{round(x.lo)}–{round(x.hi)} (score {x.score})" for x in cz["all"] if x is not co]
    c["note"] = (f"Zone du schéma du {why} : {z.why[0].lower() + z.why[1:]}. La confluence la resserre à {round(co.lo)}–{round(co.hi)} "
                 f"({co.score} familles en plus du schéma)." + (f" Autres cœurs de la zone : {', '.join(others)}." if others else "")
                 + f" {cz['outside']} confluences hors zone ne comptent pas.")
    cores.append(c); entry_px[key] = round((co.lo + co.hi) / 2 / 10) * 10
print("entrées", entry_px)

proj = {sc["id"]: zoom.project_points(sc["points"], 4, 37) for sc in master["forecast"]["scenarios"]}
def splice(early, sid):
    return early + [p for p in proj[sid] if p[0] > early[-1][0]]
NO_FUEL = Check("Carburant d'un rebond plus haut : des shorts sortent (OI coin en baisse)", "oi_pct", "<", 0)
NO_SPOT = Check("Demande spot (delta spot cumulé au-dessus de +150 BTC)", "sdelta", ">", 150)
STOCK_UP = Check("Carburant en stock : shorts d'initiative non liquidés depuis le sommet de 46 085 (≥ 1 % de l'OI)", "short_stock_pct", ">", zoom.SHORT_STOCK_PCT)
STOCK_LOW = Check("Pas de stock de shorts à purger (sous 1 % de l'OI)", "short_stock_pct", "<", zoom.SHORT_STOCK_PCT)
subs = [
  SubScenario("D3a", "D3", "SOW après le LPSY de 17h", 0.6, zone=ZL, checks=[
     Check("Le LPSY de 17h est validé (volume ≤ ×0,85, clôture ≤ 0,5)", "lpsy_ok", ">", 0.5),
     Check("Comptant vendeur sur le rebond (delta spot cumulé négatif)", "sdelta", "<", 0), STOCK_LOW],
     points=splice([[1, 45150, ""], [2, 45000, "SOW"], [3, 45100, ""], [5, 44700, ""], [7, 44450, ""], [10, 44200, ""], [14, 43900, ""], [17, 43800, "test"]], "D3")),
  SubScenario("D3b", "D3", "LPSY plus haut, dans K4", 0.4, zone=K4, checks=[
     NO_FUEL, NO_SPOT, Check("Le rebond reprend le haut de K4 (46 030)", "high", "reached", 46030), STOCK_UP],
     points=splice([[1, 45450, ""], [3, 45650, ""], [5, 45850, ""], [7, 46050, "LPSY"], [9, 45800, ""], [12, 45300, ""], [15, 44900, ""], [18, 44450, "SOW"], [22, 44000, ""]], "D3")),
  SubScenario("D1", "D1", "LPSY au cœur 46,4k", 1.0, checks=[
     NO_FUEL, NO_SPOT, Check("Le rebond reprend le LPS (46 148)", "high", "reached", 46148), STOCK_UP],
     points=splice([[2, 45600, ""], [5, 45900, ""], [8, 46200, ""], [11, 46450, "LPSY"], [14, 46100, ""], [18, 45500, ""], [22, 44900, ""], [26, 44400, ""]], "D1")),
  SubScenario("D2", "D2", "LPSY au cœur 46,9k", 1.0, checks=[
     NO_FUEL, NO_SPOT, Check("Le rebond reprend le LPS (46 148)", "high", "reached", 46148), STOCK_UP],
     points=splice([[3, 45700, ""], [7, 46100, ""], [11, 46500, ""], [15, 46950, "LPSY"], [19, 46500, ""], [23, 45900, ""], [27, 45300, ""]], "D2")),
]
rows = zoom.arbitrate(subs, st, mp, pending=set() if LPSY_OK else {"LPSY"})
for r in rows: print(r["id"], round(r["prior"], 1), round(r["mult"], 2), r["post_r"], round(r["share_fam"] * 100))
post = {r["id"]: r["post_r"] for r in rows}
style = {"D3a": "solid", "D3b": "dash", "D1": "dotted", "D2": "long"}
track = {"D3a": "sow-apres-lpsy", "D3b": "lpsy-k4", "D1": "lpsy-coeur-46k4", "D2": "lpsy-coeur-46k9"}
leg = {"D3a": "SOW", "D3b": "LPSY K4", "D1": "LPSY 46,4k", "D2": "LPSY 46,9k"}
scen = [dict(id=s.id, parent=s.parent, label=s.label, prob=f"{post[s.id]} %", style=style[s.id],
             legend=f"{s.id} {post[s.id]} % {leg[s.id]}", track=track[s.id], points=s.points) for s in subs]
scen.sort(key=lambda s: -post[s["id"]])

mirror = "A : clôture 1h au-dessus de 46 148 (LPS) avec volume ≥ ×1,3 et spot acheteur → SOS de l'accumulation locale, couper"
SUSP = "suspendue : accumulation locale 1h confirmée (relecture à rebours), mise à niveau 4h proposée"
def entry(eid, name, e, invalid, inv_note, target, zone, why, sw, tw, cut, cond=None, span=10267, rattrapage=False):
    s = zoom.two_stops("short", invalid, ATR8, invalid, ATR1)
    g4 = zoom.guard_line("short", e, s["struct"], target, WHEN, struct, invalid, span, mirror=mirror, extreme_24h=EXT24)
    g1 = zoom.guard_line("short", e, s["ltf"], target, WHEN, struct, invalid, span, mirror=mirror, extreme_24h=EXT24)
    sc = {sid: "auto" for sid in ["D3a", "D3b", "D1", "D2", "B", "A2"]}
    d = dict(id=eid, side="short", entry=e, stop=s["struct"], target=target, verdict=g4["verdict"], score=g4["score"],
             frame="bear", name=name, zone=zone, scenarios=sc, entry_why=why,
             stop_why=sw.replace("{stop}", f"{s['struct']:,}".replace(",", " ")), target_why=tw, cut=cut, target_label="N23",
             stop_alt=dict(tf="1h", price=s["ltf"], verdict=g1["verdict"], ko=", ".join(k.split(" (")[0] for k in g1["ko"]),
                           why=f"{inv_note} + 0,5 ATR 1h ({round(0.5 * ATR1)} points) : " + f"{s['ltf']:,}".replace(",", " ")
                               + ". Plus serré : R plus grand, mais à moins de 0,5 ATR 8h de l'invalidation (règle A8)."),
             why_red="; ".join([SUSP] + [k for k in g4["ko"]]))
    if cond: d["cond"] = cond
    if rattrapage: d["rattrapage"] = True
    print(eid, e, s, g4["verdict"], g4["score"], round(g4["r"], 2), [k.split(" (")[0] for k in g4["ko"]], "| 1h", g1["verdict"], round(g1["r"], 2))
    return d
TW = "Test du spring 4h (43 818) ; support intermédiaire : le creux de la structure 1h (44 468)."
setups = [
  entry("EZ", "Short sur un retour dans le LPSY de 17h (sous la glace)", entry_px["ZL"], 45666, "sommet du LPSY 45 666", 43818, [45606, 45668],
        f"Zone du schéma de {{D3a}} : le LPSY validé de 17h (45 562–45 666), sous la glace T3. La confluence la resserre à 45 606–45 668 ({{C4}} : Fibonacci 0,75–0,786 de la jambe 45 917 → 44 640, T3, sommet du LPSY). Entrée au milieu, {entry_px['ZL']:,}.".replace(",", " "),
        "Sommet du LPSY (45 666) + 0,5 ATR 8h : {stop}.", TW, "clôture 1h au-dessus de 45 666 avec volume ≥ ×1,3"),
  entry("EK4", "Short sur un LPSY plus haut, dans K4", entry_px["K4"], 46148, "LPS 46 148", 43818, [46030, 46074],
        f"Zone du schéma de {{D3b}} : la bande K4 ; la confluence la resserre en haut, 46 030–46 074 ({{C5}} : EMA 50 4h, CP, bearish order blocks 1h). Entrée {entry_px['K4']:,}.".replace(",", " "),
        "LPS 46 148 + 0,5 ATR 8h : {stop}.", TW, "clôture 1h au-dessus de 46 148"),
  entry("EA", "Rattrapage : short sur le retest de 45 073 par en dessous, après une clôture 1h dessous", 45050, 45073, "creux de 14h 45 073", 43818, [45000, 45073],
        "Entrée de {D3a} si le SOW part sans retour dans la zone du LPSY : retour par en dessous sur le creux de 14h. Condition : une clôture 1h sous 45 073 à ≥ ×1,3 avec un OI en hausse.",
        "Creux de 14h (45 073) + 0,5 ATR 8h : {stop}.", TW, "clôture 1h au-dessus de 45 073", cond="si clôture 1h sous 45 073", rattrapage=True),
  entry("ES2", "Short sur le LPSY au cœur 46,4k (S2 du plan 4h)", 46450, 46873, "haut du bearish order block 4h (46 873)", 43818, [46371, 46505],
        "Entrée S2 du plan 4h, inchangée : cœur 46,4k, zone du schéma de {D1}.", "Haut du bearish order block 4h (46 873) + 0,5 ATR 8h : {stop}.", TW, "clôture 1h au-dessus de 46 873"),
  entry("ES1b", "Short sur le LPSY au cœur 46,9k (S1b du plan 4h)", 46900, 47478, "sommet du jump (47 478)", 43818, [46825, 46959],
        "Entrée S1b du plan 4h : cœur 46,9k, zone du schéma de {D2}.", "Sommet du jump (47 478) + 0,5 ATR 8h : {stop}.", TW, "clôture 1h au-dessus de 47 478"),
]
txt = json.load(open(SP + "text22.json"))
spec = dict(txt, scenarios=scen, setups=setups, cores=cores, blocks={"arbitrage": zoom.arbitrage_html(rows)},
            plan=dict(at="22/12 17:00", price=PRICE, made="22/12 18h (rejeu)",
                      probs={**post, "B": mp["B"], "A2": mp["A2"], "A1": mp["A1"]}),
            stats={k: (round(v, 3) if isinstance(v, float) else v) for k, v in st.items()}, atr_1h=ATR1)
json.dump(spec, open(SP + "spec22.json", "w"), ensure_ascii=False, indent=1)
print("ok", post, "extrême 24 h", EXT24)
