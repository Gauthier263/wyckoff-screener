"""Contenu du zoom 1h du 21/12 7h30 CET (rejeu) sous le plan BTC 4h du 21/12 7h30."""
import json, pickle, pandas as pd
from screener import zoom
from screener.zoom import Check, SubScenario
from screener.guard import StructureTF
from screener.features import add_features
from screener import confluence as cf
SP = "/tmp/claude-0/s/267260271212/scratchpad/zoom/"
u = lambda s: pd.Timestamp(s, tz="UTC")
master = zoom.load_master("analyses/btc_4h/2026-12-21_0730.json")
mp = zoom.master_probs(master)                                    # D1 24, D2 14, D3 12, B 28, A2 14, A1 8
raw = pd.read_parquet(SP + "ohlcv_1h_0730.parquet"); df = add_features(raw)
closed = df[df.index <= u("2026-12-21 05:00")]
oi = pd.read_pickle(SP + "oi_1h.pkl")["close"]; pdl = pd.read_pickle(SP + "pdelta_1h.pkl"); sdl = pd.read_pickle(SP + "sdelta_1h.pkl")
st = zoom.rebound_stats(closed, u("2026-12-21 04:00"), oi, pdl, sdl, leg_high=46999.8)
SS = zoom.short_stock(oi, pdl, pd.read_pickle(SP + "liq_1h.pkl")["short_liq"], u("2026-12-20 18:00"), u("2026-12-21 05:00"))
st["short_stock_pct"] = SS["pct"]
print("stock de shorts", {k: round(v, 2) for k, v in SS.items()})
STOCK_UP = Check(f"Carburant en stock : shorts d'initiative non liquidés depuis le sommet de 46 999 (≥ {zoom.SHORT_STOCK_PCT:g} % de l'OI)".replace(".", ","), "short_stock_pct", ">", zoom.SHORT_STOCK_PCT)
STOCK_LOW = Check(f"Pas de stock de shorts à purger (sous {zoom.SHORT_STOCK_PCT:g} % de l'OI)".replace(".", ","), "short_stock_pct", "<", zoom.SHORT_STOCK_PCT)
ATR8, ATR1 = 1336.0, round(float(df["atr"].iloc[-1]))
struct = StructureTF("8h", ATR8, 40833, 51460, 50, 8.0, True)
PRICE = 45925.0                                                   # cours à 7h30 (clôture 15m 7h15)
WHEN = u("2026-12-21 06:30")

# ---- zones du schéma et confluence dans la zone (K4 seule est nouvelle ; D1 / D2 gardent les cœurs 4h)
K4 = zoom.ice_zone(45649, 46067, "CP – T3 (bande K4, support 8h cassé)")
lv = pickle.load(open(SP + "levels_0730.pkl", "rb"))
lv += [cf.Level("wyckoff", 46067, 46067, "CP 46 067 : haut de la bande cassée K4"),
       cf.Level("wyckoff", 45649, 45649, "T3 45 649 : bas de la bande cassée K4"),
       cf.Level("wyckoff", 46148, 46148, "LPS 46 148 : sa reprise relance A1")]
cz = zoom.zone_confluence(lv, K4, ATR1, side="short", price=PRICE)
print("tous", [(round(z.lo), round(z.hi), z.score) for z in cz["all"]])
core = cz["core"]
print("cœur K4", round(core.lo), round(core.hi), core.score, core.reasons(), "hors zone", cz["outside"])
core_k4 = zoom.core_note(K4, cz)
core_k4["note"] = ("Zone du schéma : 45 649–46 067 (bande K4, CP – T3, support 8h cassé le 21/12 à 1h ; un LPSY court revient y caler par en dessous). "
                   f"Dans la zone, la confluence se resserre en haut, {round(core.lo)}–{round(core.hi)} : bearish order block 1h du 21/12 1h (corps 45 994–46 094) "
                   "sous le CP (46 067). Le VWAP ancré sur le creux (45 694) est seul en bas de zone ; les 33 autres confluences sont hors zone et ne comptent pas.")
ENTRY_K4 = round((core.lo + core.hi) / 2 / 10) * 10

# ---- sous-scénarios 1h de D (le reste du plan inchangé)
proj = {sc["id"]: zoom.project_points(sc["points"], 4, 3) for sc in master["forecast"]["scenarios"]}
def splice(early, sid):
    return early + [p for p in proj[sid] if p[0] > early[-1][0]]
subs = [
  SubScenario("D3a", "D3", "LPSY sous la glace (K4) puis cassure", 0.5, zone=K4, window=(1, 4), role="glace", checks=[
     Check("Rebond porté par des longs neufs (OI coin en hausse) : pas de carburant de sorties de shorts", "oi_pct", ">", 0),
     Check("Pas de demande spot (delta spot cumulé sous +150 BTC)", "sdelta", "<", 150),
     Check("Horloge : la bande K4 atteinte en 1 à 4 bougies", "clock", "reached")],
     points=splice([[1, 46000, ""], [2, 46050, "LPSY"], [3, 45800, ""], [4, 45550, ""], [5, 45300, "SOW"], [6, 45200, ""], [8, 45380, "LPSY 2"], [10, 45050, ""], [13, 44800, ""]], "D3")),
  SubScenario("D3b", "D3", "cassure sans rebond", 0.5, role="cassure", checks=[
     Check("Le rebond reste sous T3 (45 649)", "high", "not_reached", 45649),
     Check("Delta perp négatif sur le rebond", "pdelta", "<", 0),
     Check("Volume du rebond sous ×0,8", "vol_mean", "<", 0.8), STOCK_LOW],
     points=splice([[1, 45750, ""], [2, 45450, ""], [3, 45250, "SOW"], [4, 45380, "LPSY"], [6, 45050, ""], [9, 44800, ""]], "D3")),
  SubScenario("D1", "D1", "LPSY au cœur 46,4k", 1.0, role="profond", zone=zoom.WyckoffZone(46371, 46505, "cœur 46,4k du plan 4h"), window=(4, 12), checks=[
     Check("Carburant d'un rebond plus haut : des shorts sortent (OI coin en baisse)", "oi_pct", "<", 0),
     Check("Clôture 1h au-dessus de T3 (45 649) qui tient", "last", ">", 45649),
     Check("Horloge : le cœur 46,4k atteint en 4 à 12 bougies", "clock", "reached"), STOCK_UP],
     points=splice([[1, 46050, ""], [2, 46150, ""], [3, 46000, ""], [5, 46250, ""], [7, 46400, ""], [9, 46450, "LPSY"], [11, 46250, ""], [14, 45900, ""], [18, 45500, ""]], "D1")),
  SubScenario("D2", "D2", "LPSY au cœur 46,9k", 1.0, role="profond", zone=zoom.WyckoffZone(46825, 46959, "cœur 46,9k du plan 4h"), window=(12, 24), checks=[
     Check("Carburant : des shorts sortent (OI coin en baisse)", "oi_pct", "<", 0),
     Check("Demande spot franche (delta spot cumulé au-dessus de +300 BTC)", "sdelta", ">", 300),
     Check("Horloge : le cœur 46,9k atteint en 12 à 24 bougies", "clock", "reached"), STOCK_UP],
     points=splice([[1, 46050, ""], [3, 46250, ""], [6, 46550, ""], [9, 46450, ""], [13, 46750, ""], [17, 46950, "LPSY"], [20, 46600, ""], [23, 46250, ""]], "D2")),
]
LPSY_OK, LPSY_WHY = zoom.lpsy_validated(df.loc[u("2026-12-21 00:00")])   # bougie de 1h CET, sommet 46 473
print("LPSY de 1h validé ?", LPSY_OK, LPSY_WHY)
rows = zoom.arbitrate(subs, st, mp, lpsy_ok=LPSY_OK)
for r in rows: print(r["id"], round(r["prior"], 1), round(r["mult"], 2), round(r["post"], 1), round(r["share_fam"] * 100))
post = {r["id"]: r["post_r"] for r in rows}
style = {"D1": "solid", "D3a": "dash", "D2": "dotted", "D3b": "long"}
track = {"D1": "lpsy-coeur-46k4", "D3a": "lpsy-k4", "D2": "lpsy-coeur-46k9", "D3b": "cassure-sans-rebond"}
leg = {"D1": "LPSY 46,4k", "D3a": "LPSY K4", "D2": "LPSY 46,9k", "D3b": "cassure"}
scen = [dict(id=s.id, parent=s.parent, label=s.label, prob=f"{post[s.id]} %", style=style[s.id],
             legend=f"{s.id} {post[s.id]} % {leg[s.id]}", track=track[s.id], points=s.points) for s in subs]
scen.sort(key=lambda s: -post[s["id"]])

# ---- entrées (shorts) : zones, deux stops, garde-fou
mirror = "A1 : reprise de 46 148 en clôture 1h avec volume ≥ ×1,3 et spot acheteur → couper, le rebond devient un SOS"
def entry(eid, name, e, invalid, ext1h, target, zone, why, sw, tw, cut, cond=None, span=10267, inv_note=""):
    s = zoom.two_stops("short", invalid, ATR8, ext1h, ATR1)
    g4 = zoom.guard_line("short", e, s["struct"], target, WHEN, struct, invalid, span, mirror=mirror, extreme_24h=47442)
    g1 = zoom.guard_line("short", e, s["ltf"], target, WHEN, struct, ext1h, span, mirror=mirror, extreme_24h=47442)
    d = dict(id=eid, side="short", entry=e, stop=s["struct"], target=target, verdict=g4["verdict"], score=g4["score"],
             frame="bear", name=name, zone=zone, scenarios="auto", entry_why=why,
             stop_why=sw.replace("{stop}", f"{s['struct']:,}".replace(",", " ")), target_why=tw, cut=cut, target_label="N23",
             stop_alt=dict(tf="1h", price=s["ltf"], verdict=g1["verdict"], ko=", ".join(k.split(" (")[0] for k in g1["ko"]),
                           why=f"{inv_note} + 0,5 ATR 1h ({round(0.5 * ATR1)} points) : " + f"{s['ltf']:,}".replace(",", " ")
                               + ". Plus serré : R plus grand, mais sous 0,5 ATR 8h de l'invalidation (règle A8, leçon du 22/11)."),
             why_red="; ".join(k for k in g4["ko"]))
    if cond: d["cond"] = cond
    print(eid, e, s, g4["verdict"], g4["score"], round(g4["r"], 2), g4["ko"], "| 1h", g1["verdict"], round(g1["r"], 2), g1["ko"])
    return d
setups = [
  entry("EK4", "Short sur le LPSY sous la glace, dans la bande K4", ENTRY_K4, 46148, 46148, 43818, [round(core.lo), round(core.hi)],
        f"Zone du schéma de {{D3a}} : la bande K4 (45 649–46 067), support 8h cassé, où un LPSY court revient caler par en dessous. "
        f"La confluence la resserre en haut ({{C4}}, {round(core.lo)}–{round(core.hi)} : bearish order block 1h du 21/12 1h sous le CP). "
        f"Entrée au milieu du cœur, {ENTRY_K4:,} : assez bas pour être servie si le LPSY cale sous le CP, sans courir après le prix.".replace(",", " "),
        "LPS 46 148 (sa reprise en clôture relance A1) + 0,5 ATR 8h (668 points) : {stop}. Il est au-dessus du cœur 46,4k : le LPSY de {D1} (46 450) ne le touche pas, le short survit à D1 ; il ne survit pas à {D2} (46 950).",
        "Test du spring (43 818) : premier support structurel du plan 4h sous le creux de 45 391.",
        "clôture 1h au-dessus de 46 148 (LPS) avec volume ≥ ×1,3", inv_note="LPS 46 148"),
  entry("ES2", "Short sur le LPSY au cœur 46,4k (S2 du plan 4h)", 46450, 46873, 46505, 43818, [46371, 46505],
        "Entrée S2 du plan 4h, inchangée : cœur 46,4k (bearish order block 4h du 20/12 17h, EMA 50 4h, Fibonacci 0,618 de la jambe 46 999 → 45 391). Zone du schéma de {D1}. Le cœur a déjà servi de LPSY 1h à 0h (46 473) : une deuxième visite est possible, mais elle demande du carburant.",
        "Haut du bearish order block 4h (46 873) + 0,5 ATR 8h : {stop}.",
        "Test du spring (43 818).", "clôture 1h au-dessus de 46 873 (haut de l'order block 4h)", inv_note="haut du cœur 46,4k (46 505)"),
  entry("ES1b", "Short sur le LPSY au cœur 46,9k (S1b du plan 4h)", 46900, 47478, 46959, 43818, [46825, 46959],
        "Entrée S1b du plan 4h : cœur 46,9k, zone du schéma de {D2} (LPSY profond, sous le sommet du jump).",
        "Sommet du jump (47 478) + 0,5 ATR 8h : {stop}.", "Test du spring (43 818).",
        "clôture 1h au-dessus de 47 478", inv_note="haut du cœur 46,9k (46 959)"),
  entry("ES1", "Rattrapage : short sur le retest du creux cassé, après une clôture 1h sous 45 391", 45350, 45391, 45391, 43818, [45300, 45400],
        "Entrée de rattrapage (S1 du plan 4h) : si le prix casse sans servir les zones du haut ({D3b}), ou après le LPSY de {D3a}, le retour par en dessous dans 45 300–45 400 est le LPSY suivant. Condition : une clôture 1h sous 45 391 d'abord.",
        "Creux 45 391 + 0,5 ATR 8h : {stop}.", "Test du spring (43 818).", "clôture 1h au-dessus de 45 649 (T3)",
        cond="si clôture 1h sous 45 391", inv_note="creux 45 391"),

]

# EK4 : ordre limite au-dessus du cours ; D3b ne remonte pas à 46 050 (la lecture auto le comptait servi à 0,3 % près)
setups[0]["scenarios"] = {sid: "auto" for sid in ["D1", "D3a", "D2", "D3b", "B", "A2", "A1"]} | {"D3b": "na"}
setups[3]["rattrapage"] = True
setups[0]["scen_notes"] = {"D3b": "le prix ne remonte pas à 46 050 : ordre non servi"}
spec = json.load(open(SP + "spec_text.json"))
spec.update(scenarios=scen, setups=setups, cores=[core_k4],
            blocks={"arbitrage": zoom.arbitrage_html(rows)},
            plan=dict(at="21/12 07:00", price=PRICE, made="21/12 7h30 (rejeu)",
                      probs={**{s["id"]: post[s["id"]] for s in scen}, "B": mp["B"], "A2": mp["A2"], "A1": mp["A1"]}),
            stats={k: (round(v, 3) if isinstance(v, float) else v) for k, v in st.items()}, atr_1h=ATR1, entry_k4=ENTRY_K4)
json.dump(spec, open(SP + "spec.json", "w"), ensure_ascii=False, indent=1)
print("ok", post)
