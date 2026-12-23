"""BTC 1h, mise à niveau du 23/12 à 21h CET (bougie 1h close : 20h)."""
import json, copy
from screener import scenario_cores as SC
SP = "/tmp/claude-0/s/267260271212/scratchpad/a1h/"
M = json.load(open("analyses/btc_4h/2026-12-23_2100.json", encoding="utf-8"))
scen = json.load(open(SP + "scen.json"))
for s in scen:
    if s["id"] == "A1b":
        s["points"][3] = [12, 46380, "test"]
cores = json.load(open(SP + "cores.json"))

L = lambda i, tag, p, lab, reason, kind, rank="minor", frm=None: dict(id=i, tag=tag, price=p, label=lab, reason=reason, kind=kind, rank=rank, **({"from": frm} if frm else {}))
levels = [
 L("N1", "BC", 49588, "BC 1h", "high du 22/12 23h : sommet de la hausse, ×2,67, 593 BTC de shorts liquidés, OI coin −0,77 % : le sommet est fait par des shorts liquidés, pas par des longs neufs.", "supply", "major"),
 L("N2", "K2 bas", 48533, "bas de K2", "bas de la bande K2 du plan 4h (AR 4h 48 767 + Fibonacci 0,786 de la grande plage) : première résistance de structure haute au-dessus de la plage 1h.", "supply", "major", "07/12 09:00"),
 L("N3", "LH 1h", 48147, "sommet plus bas 1h", "high du 23/12 1h : premier sommet plus bas après le BC.", "supply", "minor"),
 L("N4", "Creek", 47525, "creek 1h", "high du 23/12 3h : haut de la plage 1h depuis l'AR ; avec 47 478 (sommet du jump du 19/12) et 47 497 (8h), des sommets égaux. Une clôture 1h au-dessus à volume serait le SOS de A.", "range", "major"),
 L("N5", "AR", 46698, "AR 1h", "low du 23/12 3h : AR, réaction au BC, 249 BTC de longs liquidés puis rachat (CLV 0,93) ; borne basse de la plage 1h, cassée en clôture à 15h et 16h.", "range", "major"),
 L("N6", "Creux 16h", 46133, "creux du 23/12 16h", "low du 23/12 16h : SOW dans D, spring dans A ; repris au-dessus de 46 698 dès 17h. Sur le CP 4h (46 067) et l'EMA 50 4h.", "demand", "major"),
 L("N7", "Test", 46734, "test de 18h", "low du 23/12 18h : creux plus haut après le creux de 16h, ×0,77, CLV 0,52.", "demand", "minor"),
 L("N8", "T3", 45649, "T3", "low de T3 (11/12) : bas de la bande K4 ; zone du LPS de A2.", "demand", "major", "11/12 16:00"),
 L("N9", "Creux", 45391, "creux 21/12", "low du 21/12 5h : dernier creux sous T3, borne du stop de L2b.", "demand", "minor", "21/12 05:00"),
 L("N10", "Base", 44953, "base du jump", "low du 22/12 18h : dernier creux avant le SOS, 144 BTC de longs liquidés ; plancher de la base de la hausse.", "demand", "major"),
]
zones = [
 dict(id="M1", label="hausse 45 443 → 49 588", **{"from": "22/12 21:00", "to": "22/12 23:00"}, kind="demand",
      reason="+3 312 points en 3 bougies (×2,99 de moyenne), OI coin +1,50 %, delta perp +9 416 BTC, spot +2 649 BTC, 1 642 BTC de shorts liquidés : longs neufs agressifs, comptant acheteur et shorts liquidés."),
 dict(id="M2", label="réaction 48 755 → 47 468", **{"from": "23/12 00:00", "to": "23/12 03:00"}, kind="supply",
      reason="−1 287 points (×1,28), OI coin −0,53 %, perp −1 104, spot −416, 322 BTC de longs liquidés : des longs sortent ou sont liquidés ; à 0h, perp −1 723 à OI +0,29 % : des shorts d'initiative."),
 dict(id="M3", label="compression sous le creek", **{"from": "23/12 04:00", "to": "23/12 13:00"}, kind="range",
      reason="10 bougies entre 46 937 et 47 516, volume ×0,44 de moyenne ; OI coin +1,75 % à prix plat, perp −819, spot −24 : des positions s'ouvrent sans bouger le prix, le perp penche vendeur. Sommets plus bas : 47 525, 47 497, 47 414, 47 347."),
 dict(id="M4", label="cassure de l'AR", **{"from": "23/12 14:00", "to": "23/12 16:00"}, kind="supply",
      reason="47 246 → 46 678, creux 46 133 (×1,21), OI coin +0,29 %, perp +198, spot −1 217, 118 BTC de longs liquidés : le comptant vend ; à 16h, perp +1 707 à OI +0,28 % achète le creux."),
 dict(id="M5", label="rebond sec 46 678 → 47 087", **{"from": "23/12 17:00", "to": "23/12 20:00"}, kind="pivot",
      reason="+409 points sur volume ×0,61, OI coin −0,35 %, perp +835, spot −453, 33 BTC de shorts liquidés : des shorts sortent au marché, le comptant vend ; la foule longue passe de 67,2 à 71,8 % des comptes."),
]
E = []
def ev(**k): E.append(k)
ev(id="SOS", name="SOS", time="22/12 21:00", where="high", kind="demand", verdict="validé", theory_of="SOS", bias="accumulation",
   sense="Jump de 45 443 à 47 055, OI coin +2,15 %, perp +5 793, spot +1 430, 500 BTC de shorts liquidés : longs neufs agressifs et comptant acheteur.")
ev(id="BC", name="BC", time="22/12 23:00", where="high", kind="supply", verdict="validé, CLV au milieu", theory_of="BC",
   alt={"D": "BC", "A": "BC"}, alt_why="Les deux grammaires ouvrent la plage qui suit une hausse par un climax : il ne dit pas encore si la plage est une réaccumulation ou une distribution.",
   sense="Sommet 49 588, OI coin −0,77 %, perp +1 099, 593 BTC de shorts liquidés (1 735 BTC en trois bougies) : la fin de la hausse est un squeeze, le carburant vient des shorts liquidés.")
ev(id="AR", name="AR", time="23/12 03:00", where="low", kind="range", verdict="validé", theory_of="AR", bias="distribution",
   sense="Creux 46 698 en quatre bougies depuis le BC, ×1,32, 249 BTC de longs liquidés, OI coin −1,06 %, puis rachat (CLV 0,93) : débouclage forcé des longs, borne basse de la plage.")
ev(id="ST", name="ST", time="23/12 08:00", where="high", kind="supply", verdict="validé (sommet plus bas, sec)", theory_of="ST", bias="distribution",
   alt={"D": "ST", "A": "ST"}, alt_why="Dans les deux lectures, un test de la zone haute en Phase B ; en D, le sommet plus bas sous le creek dit que l'offre plafonne.",
   sense="47 497, ×0,66, au milieu de la compression : OI +1,75 % sur la compression, perp −819. Quatre sommets plus bas entre 3h et 14h.")
ev(id="SOW", name="SOW", time="23/12 15:00", where="low", kind="supply", verdict="D validé · A secousse", theory_of="SOW", bias="distribution",
   alt={"D": "SOW", "A": "SHK"}, alt_why="En A, la cassure de l'AR est le début de la secousse (shakeout) qui fait le spring.",
   alt_verdict={"D": "validé, sans suite", "A": "ambigu"},
   alt_theory={"D": "SOW : volume ≥ ×1,3 → ×1,35, oui ; spread ≥ 1,3 ATR → 1,94, oui ; clôture basse (≤ 0,5) → CLV 0,42, oui ; suite → clôture revenue au-dessus de 46 698 en deux bougies, non.",
               "A": "Secousse : cassure de l'AR à volume → oui ; offre vendue au comptant (spot −458) et longs liquidés (58 BTC), reprise attendue à la bougie suivante → 16h, oui."},
   sense="Creux 46 259, perp −1 127 à OI −0,08 % : des longs sortent ; spot −458.")
ev(id="SP", name="SP", full="SP : creux de 16h, cassure de l'AR reprise", time="23/12 16:00", where="low", kind="trap", verdict="D ambigu · A ambigu, profond",
   alt={"D": "SOW", "A": "SPRING"}, alt_why="En D, le bas du SOW ; en A, un spring : la cassure de l'AR est reprise en clôture dès 17h.",
   alt_verdict={"D": "ambigu", "A": "ambigu, profond"},
   alt_theory={"A": "Spring : cassure du support → 46 133 sous 46 698, oui ; pénétration brève (≈ 0,1 ATR) → 565 points = 1,54 ATR 1h, non : profond ; clôture de retour → 46 678 à 16h (20 points sous), 46 752 à 17h, oui à la bougie suivante ; demande sur la reprise → perp +1 707 à OI +0,28 % (longs neufs agressifs), oui ; spot → −245, non.",
               "D": "Bas du SOW : la cassure devait tenir ; elle est reprise en deux bougies, avec des longs neufs à l'achat."},
   naming="Ni ST ni LPS : la bougie casse la borne basse de la plage 1h. Selon la grammaire, c'est le creux d'un SOW (D) ou un spring profond (A).",
   theory="D : un SOW doit clôturer et rester sous la borne cassée. A : spring = pénétration brève sous le support, clôture de retour (CLV ≥ 0,5), demande sur la reprise.",
   sense="46 133, ×1,25, spread 1,82 ATR, clôture 46 678 (CLV 0,68), perp +1 707 à OI +0,28 %, spot −245, 30 BTC de longs et 28 de shorts liquidés.")
ev(id="T18", name="T18", full="T18 : creux plus haut après le creux de 16h", time="23/12 18:00", where="low", kind="demand", verdict="A validé · D rebond",
   alt={"A": "TEST", "D": "T18"}, alt_why="En A, le test du spring : creux plus haut, volume sec, clôture haute.",
   alt_verdict={"A": "validé", "D": "rebond sec"},
   alt_theory={"A": "Test du spring : creux plus haut → 46 734 au-dessus de 46 133, oui ; volume ≤ ×0,85 → ×0,77, oui ; clôture ≥ 0,5 → CLV 0,52, oui (de peu)."},
   naming="Un creux plus haut sec dans la remontée : test du spring en A, simple étape du rebond en D.",
   theory="Test du spring : creux plus haut, volume sec (≤ ×0,85), clôture haute ; un test raté refait le creux.",
   sense="46 734 → 46 949, OI coin −0,30 %, perp +719, spot −243 : des shorts sortent au marché, le comptant vend.")
ev(id="LPSY?", name="LPSY ?", time="23/12 19:00", where="high", kind="supply", verdict="dépassé à 20h", theory_of="LPSY", bias="distribution",
   alt={"D": "LPSY ?", "A": "T19"}, alt_why="En A, une pause sèche dans la remontée.",
   alt_verdict={"D": "validé sur la bougie, dépassé à 20h", "A": "pause"},
   sense="Sommet 47 030, ×0,34, CLV 0,41 : sommet sec à clôture basse ; dépassé à 20h (47 160) puis à 21h (47 236, provisoire).")

double_text = None
chains = {
 "A": [{"step": "Climax", "ref": "BC"}, {"step": "AR", "ref": "AR"}, {"step": "ST (Phase B)", "ref": "ST"},
       {"step": "Spring", "ref": "SP", "note": "profond : 1,54 ATR"}, {"step": "Test du spring", "ref": "T18"},
       {"step": "SOS au-dessus de 47 525", "verdict": "à venir"}, {"step": "BUEC sur le creek", "verdict": "à venir"}],
 "D": [{"step": "BC", "ref": "BC"}, {"step": "AR", "ref": "AR"}, {"step": "ST (sommet plus bas)", "ref": "ST"},
       {"step": "SOW", "ref": "SOW", "note": "repris en deux bougies"}, {"step": "LPSY sous 47 525", "verdict": "en attente", "note": "celui de 19h est dépassé"},
       {"step": "Cassure de 46 133", "verdict": "à venir"}],
}

def setup(**k):
    k.setdefault("frame", "bull")
    return k
setups = [
 setup(id="L1", side="long", entry=46400, stop=45940, target=47525, verdict="VERT", score="9/9", target_label="N4", stop_level="N6",
       stop_rule="creux de 16h − 0,5 ATR", name="Long sur un second test au-dessus du creux de 16h", zone=[46300, 46749], cond="si volume sec",
       scenarios={"A1b": "ok", "A1": "na", "A2": ["stop", 0.5], "D1": ["stop", 0.5], "D2": ["stop", 0.5], "D3": "na", "B": {"ok": 0.5, "stop": 0.1}},
       scen_notes={"A1b": "le test sec du 24/12 vers 8h ; cible le 24/12 vers 20h",
                    "A2": "une fois sur deux, la descente vers 45,7k passe par 46 400 sur un repli sec : stop ; sinon la baisse est volumique et l'entrée ne se prend pas",
                    "D1": "une fois sur deux, un repli sec après le SOW : stop ; sinon la baisse est volumique (SOW), pas d'entrée",
                    "D2": "après l'upthrust, une fois sur deux le retour vers 46 400 est sec : stop",
                    "D3": "cassure volumique : la condition « volume sec » ne se remplit pas",
                    "B": "le creux de Phase B vers 46 350 est le test sec : remonte à 47 400, la cible une fois sur deux ; stop une fois sur dix"}, cut="clôture 1h sous 46 133",
       entry_why="Zone du schéma de {A1b} : un creux plus haut au-dessus du spring (46 133), sous l'ancien AR (46 698) : 46 300–46 750 ({C2}). La confluence ne la resserre pas : les deux FVG haussiers (1h et 4h) du jump la couvrent entière (score 1, sans avantage mesuré). Entrée à 46 400, dans le tiers bas, pour que la première cible (47 525) paie au moins 2 R ; plus haut, le gain/risque passe sous 2.",
       stop_why="Creux de 16h (46 133) moins 0,5 ATR 1h (184 points) : 45 949, arrondi à 45 940. Sous ce creux, le spring est raté.",
       target_why="Creek (47 525) : haut de la plage 1h, premier niveau de structure sur le chemin. Au-delà, il faut le SOS.",
       body="[[fold.plain: L1 — pourquoi cette entrée]]\n- **Scénario porteur** : {A1b} (9 %, 25 % de A), le second test sec du spring ; voir ses onglets en section 4.\n- **Ce qui la fait échouer** : {A2} (le second balayage descend sous 46 133) et {D1} / {D3} (cassure de 46 133).\n- **Ce qui ne la prend pas** : {A1} (SOS sans repli), {D2}.\n- **Sans la condition de volume sec**, toute baisse qui traverse 46 400 la déclencherait : lue sur les trajets seuls, son espérance tombe à −0,6 R. La condition fait l'entrée.\n- **Au garde-fou 8h du plan 4h**, le même long est ROUGE (L2 du plan : cadre 8h baissier, milieu de la plage 8h). Le vert est celui de l'unité 1h.\n[[/fold]]\n[[fold.plain: L1 — conditions de validation et d'invalidation]]\n- **Valider** : une bougie 1h de test à volume ≤ ×0,85 dans 46 300–46 750, clôture dans la moitié haute ; mieux, avec un spot acheteur.\n- **Annuler** : une clôture 1h sous 46 133, ou une bougie à ×1,3 qui clôture bas dans la zone (l'offre revient).\n[[/fold]]"),
 setup(id="L1b", side="long", entry=47470, stop=47240, target=48533, verdict="ORANGE", score="8/9", target_label="N2", stop_level="N4",
       stop_rule="bas du creek − 0,5 ATR", name="Long sur le BUEC après un SOS au-dessus de 47 525", zone=[47449, 47493], cond="si SOS",
       scenarios={"A1": "ok", "A1b": "ok", "A2": "ok", "D2": "stop", "D1": "na", "D3": "na", "B": "na"},
       scen_notes={"D2": "la cassure de 47 525 est un upthrust : le BUEC se prend au retour, puis le stop saute", "A2": "après le LPS de 45,6k, SOS vers le 25/12"},
       cut="clôture 1h sous 47 427", why_red="position : entrée à 39 % de la plage 1h (quart bas attendu)",
       entry_why="Zone du schéma de {A1} : le creek cassé, 47 427–47 525 (sommet du jump 47 478, haut de 3h 47 525). La confluence la resserre à 47 449–47 493 ({C1} : les sommets égaux 1h 47 442–47 497, une poche de stops). Entrée au milieu, 47 470, seulement après une clôture 1h au-dessus de 47 525 à ≥ ×1,3.",
       stop_why="Bas du creek (47 427) moins 0,5 ATR 1h : 47 243, arrondi à 47 240. Un retour sous le creek défait le SOS.",
       target_why="Bas de K2 (48 533 : AR 4h + Fibonacci 0,786) : première résistance de structure haute. Le sommet plus bas 1h (48 147) est un frein en chemin, à 2,9 R.",
       body="[[fold.plain: L1b — pourquoi cette entrée]]\n- **Scénario porteur** : {A1} (20 %, 56 % de A), SOS puis BUEC ; voir ses onglets en section 4.\n- **Ce qui la fait échouer** : {D2}, l'upthrust au-dessus de 47 525.\n- **Ce qui ne la prend pas** : {D1}, {D3}, {B}.\n- ORANGE au garde-fou : l'entrée est à 39 % de la plage 1h, hors du quart bas ; c'est une entrée de continuation, qui ne vaut qu'après le SOS.\n[[/fold]]\n[[fold.plain: L1b — conditions de validation et d'invalidation]]\n- **Valider** : le SOS (clôture 1h au-dessus de 47 525, ×1,3, spread ≥ 1,3 ATR, CLV ≥ 0,6, spot acheteur), puis un retour sec (≤ ×0,85) sur 47 449–47 493.\n- **Annuler** : un SOS porté par des shorts qui sortent seulement (OI coin en baisse, spot vendeur) ; une clôture 1h sous 47 427.\n[[/fold]]"),
 setup(id="L2", side="long", entry=47230, stop=45940, target=47525, verdict="ROUGE", score="7/9", target_label="N4", stop_level="N6",
       stop_rule="creux de 16h − 0,5 ATR", name="Long au cours, sur le rebond sec", zone=[47150, 47300], scenarios="auto", main_only=True,
       cut="clôture 1h sous 46 698", why_red="gain/risque : 0,23 R à la première cible (≥ 2) ; position : entrée à 32 % de la plage 1h",
       entry_why="Tentant : le rebond est sec, des shorts sortent, la foule penche long. Mais le cours est à 300 points du creek (47 525) et à 1 100 du creux de 16h.",
       stop_why="Le même que L1 : 45 940, sous le creux de 16h.", target_why="Creek (47 525) : 0,23 R.",
       body="[[fold.plain: L2 — pourquoi elle tente, pourquoi elle est rouge]]\n- Le rebond est sec et des shorts sortent : en A, c'est la montée vers le SOS. Mais en D, c'est le LPSY : les mêmes bougies servent les deux lectures jusqu'à 47 525.\n- Le stop structurel est 1 290 points plus bas pour 295 points de gain : 0,23 R.\n[[/fold]]"),
 setup(id="L2b", side="long", entry=45660, stop=45200, target=46133, verdict="ROUGE", score="8/9", target_label="N6", stop_level="N9",
       stop_rule="creux 45 391 − 0,5 ATR", name="Long sur le LPS de T3, après un second balayage", zone=[45575, 45744], cond="si spring repris", scenarios="auto",
       cut="clôture 1h sous 45 391", why_red="gain/risque : 1,03 R à la première cible (≥ 2)",
       entry_why="Zone du schéma de {A2} : T3 (45 649) et le haut de la base du 22/12, 45 450–45 750 ; la confluence la resserre à 45 575–45 744 ({C3} : les FVG haussiers 1h et 4h du jump). Entrée 45 660, sur T3.",
       stop_why="Creux du 21/12 (45 391) moins 0,5 ATR 1h : 45 207, arrondi à 45 200.",
       target_why="Creux de 16h (46 133) : premier niveau sur le chemin, à 1,03 R. Le gain viendrait au-delà (46 698, 47 525), sans niveau pour le garantir.",
       body="[[fold.plain: L2b — pourquoi elle tente, pourquoi elle est rouge]]\n- {A2} est le LPS le plus profond de A ; le prix serait au plus bas de la zone de demande du jump.\n- Mais le creux de 16h (46 133), cassé par en dessous, devient la première résistance : 1,03 R. Et {D1} / {D3} passent par là en allant plus bas.\n[[/fold]]"),
]

text = """### 1. Contexte macro (top-down)
[[fold: Tendance primaire et cadre 4h]]
[[macro]]
- **Tendance primaire** : baissière depuis l'ATH de 126 200 (octobre 2025) ; la grande plage 8h (40 833–51 460) suit le markdown. Par défaut, redistribution.
- **Plan 4h du 23/12 à 21h** : A 36 % (accumulation locale, SOS du 22/12), D 36 % (redistribution), B 28 % (Phase B). Biais neutre, conviction faible. Le plan 4h décide des familles ; cette page découpe chaque famille en sous-scénarios 1h.
- **Structure 1h** : la plage qui suit la hausse du 22/12, 46 133–49 588 ({N6}–{N1}), 9,4 ATR 1h, 2,6 ATR 8h. Une plage après une hausse est une réaccumulation (A) ou une distribution (D) : les deux grammaires ouvrent par le même BC, AR, ST ; c'est la Phase C qui tranche.
[[/fold]]
[[phase]]

### 2. Lecture événement par événement
[[events]]
[[fold: Lecture des mouvements (M1 à M5)]]
- {M1} : la hausse est honnête (OI, perp et spot en hausse), mais elle finit en squeeze : au BC, l'OI coin baisse et 593 BTC de shorts sont liquidés.
- {M2} : la réaction jusqu'à l'AR liquide 322 BTC de longs ; des shorts d'initiative entrent à 0h.
- {M3} : dix bougies sèches sous le creek, sommets plus bas, OI en hausse à prix plat, perp vendeur : de l'offre se pose sous 47 525.
- {M4} : la cassure de l'AR se fait au comptant (spot −1 217) ; à 16h, des longs neufs achètent le creux au perp.
- {M5} : le rebond est sec ; des shorts sortent au marché, le comptant vend, et la foule ajoute des longs.
[[/fold]]
####+ Tierces : CVD / absorption
- **SOS (22/12 21h)** : CVD attendu en forte hausse → spot +1 430, perp +5 793 : **confirme la demande**.
- **BC (23h)** : spot +528, perp +1 099, absorption par bougie +0,03, sur 3 bougies −1,74 : la demande agressive est encore là au sommet, le rejet vient du squeeze qui s'épuise : **rien d'exploitable**.
- **Compression (M3)** : spot −24, perp −819 sur dix bougies : **penche D** (offre au perp sans baisse du prix).
- **SOW / spring (15h–16h)** : spot −1 217 sur la cassure, puis perp +1 707 à 16h (absorption +0,21) : vente au comptant absorbée par des achats au perp. **Affaiblit D** (la cassure n'a pas de suite) sans confirmer A (le comptant ne revient pas).
- **Rebond (M5)** : prix +409, spot −453, perp +835 à OI −0,35 % : hausse sans comptant, portée par des shorts qui sortent. **Penche D** : c'est la signature d'un LPSY, pas d'un SOS.
####+ Tierces : positionnement
- **Sens commun** : funding neutre (0,01 %), shorts liquidés seulement sur la hausse du 22/12, longs liquidés sur l'AR et la cassure ; depuis 16h, presque rien de liquidé. La foule repasse de 67,2 à 71,8 % de comptes longs pendant le rebond : les longs à levier reviennent sous le creek.
- **Stock de shorts depuis le BC** : 859 BTC ouverts et non liquidés, 0,74 % de l'OI, sous le seuil de 1 % : peu de carburant pour un squeeze au-dessus de 47 525.
- **Lecture froide** : le positionnement penche contre A à court terme (longs encombrés, peu de shorts à liquider) ; il ne dit rien du sens de la cassure, seulement que le SOS devra venir du comptant.
####+ Note fractale
- **1h** : une plage complète après une hausse (BC, AR, ST, Phase C en cours).
- **4h** : la même plage est le repli de A1 (« LPS fait à 46 133 ») ou le LPSY de D1 (« sous 47 553 »).
- **8h** : un rebond au milieu de la grande plage, sous l'AR 8h (48 767).

### 3. Synthèse
[[double]]
[[local]]
[[maillons]]
- **Séquence** : SOS (22/12 21h) → BC 49 588 → AR 46 698 → ST plus bas (47 497) → cassure de l'AR jusqu'à 46 133 (SOW en D, spring en A) → test sec à 18h → rebond sec à 47 236 (provisoire).
- **Prochain maillon** : en A, le SOS, une clôture 1h au-dessus de 47 525 ({N4}) ; en D, le LPSY, un sommet sec sous 47 525, puis la cassure de 46 133. Le rebond en cours sert les deux jusqu'à 47 525.
- **Biais : neutre, conviction faible**, comme le plan 4h. A a un maillon de plus (le test de 18h) et la cassure de D n'a pas eu de suite ; mais le rebond se fait sans comptant, les sommets baissent depuis le BC et la foule recharge ses longs, ce qui va avec un LPSY.
- **Probabilités** : celles du plan 4h, A 36 %, D 36 %, B 28 %, inchangées (une bougie sèche depuis 21h). Dans A, {A1} prend 56 % (test validé, le SOS est le prochain maillon) ; dans D, {D1} prend 50 % (le LPSY est le prochain maillon) et {D3}, qui saute le LPSY, ne peut pas être en tête. Appréciation, non mesurée.
- **Séance** : veille de Noël et Noël, volumes minces : les cassures sans volume y sont fréquentes ; une clôture hors de la plage doit être confirmée par le volume avant d'y croire.

### 4. Scénarios Wyckoff
[[fold: Graphe des scénarios]]
[[forecast]]
[[/fold]]
- **Timing** : Phase A = 9 bougies (BC 22/12 23h → ST 23/12 8h) ; la Phase C est arrivée à 17 bougies, soit 2× la Phase A. Horizon : 48 bougies (jusqu'au 25/12 au soir).
- {#A}**A — réaccumulation 1h, 36 %** : le creux de 16h est un spring, le test est fait ; il reste le SOS au-dessus de 47 525 puis le BUEC.
[[fold.plain: A — schéma Wyckoff]]
- **Pour** : séquence complète BC → AR → ST → spring → test ; cassure de l'AR reprise en deux bougies ; test sec à creux plus haut (18h) ; plan 4h A1 (LPS fait à 46 133, sur le CP et l'EMA 50 4h).
- **Contre** : spring profond (1,54 ATR 1h, la théorie attend ≈ 0,1) ; repli de 74,5 % de la hausse, plus profond qu'une réaccumulation nette ; cadre 8h baissier.
[[/fold]]
[[fold.plain: A — comportement récent du cours]]
- **Pour** : à 16h, longs neufs agressifs au perp (+1 707, OI +0,28 %) sur le creux ; rebond porté par des shorts qui sortent (prix↑, OI↓ : constructif).
- **Contre** : le comptant vend à chaque bougie depuis 14h (−1 670 BTC) ; la foule recharge ses longs (71,8 %) ; peu de shorts à liquider (0,74 % de l'OI).
[[/fold]]
  - {#A1}**A1, 20 % (56 % de A) — SOS puis BUEC** : 47 450 vers 0h, clôture au-dessus de 47 525 vers 2h le 24/12, retour à 47 480 vers 5h (BUEC), 48 300 vers 13h, 48 650 vers 19h, 48 900 le 25/12 à 3h. **Signe attendu** : une clôture 1h au-dessus de 47 525 à ≥ ×1,3, spread ≥ 1,3 ATR, CLV ≥ 0,6, avec un spot acheteur.
[[fold.plain: A1 — pour / contre]]
- **Pour** : le test est validé ; le prochain maillon est le SOS, à 290 points.
- **Contre** : pas de comptant sur le rebond ; un SOS porté seulement par des shorts qui sortent serait un upthrust ({D2}).
[[/fold]]
  - {#A1b}**A1b, 9 % (25 % de A) — second test, puis SOS** : rejet sous 47 525, 46 650 vers 5h le 24/12, test à 46 380 vers 8h, SOS vers 21h. **Signe attendu** : un creux sec au-dessus de 46 133.
  - {#A2}**A2, 7 % (19 % de A) — second balayage, LPS sur T3** : cassure de 46 133 vers 10h le 24/12, LPS à 45 700 vers 13h, retour au-dessus de 46 698 le 25/12. **Signe attendu** : une cassure de 46 133 rachetée en une bougie, sous T3.
- {#D}**D — distribution 1h, 36 %** : la hausse du 22/12 finit en squeeze (BC), la plage pose de l'offre sous 47 525 ; le rebond en cours est le LPSY, puis la cassure de 46 133.
[[fold.plain: D — schéma Wyckoff]]
- **Pour** : BC de squeeze (OI en baisse au sommet) ; sommets plus bas depuis le BC (48 796, 48 147, 47 610, 47 525, 47 497, 47 414) ; SOW validé à 15h ; cadre 8h baissier.
- **Contre** : le SOW est repris en deux bougies ; le LPSY de 19h est dépassé.
[[/fold]]
[[fold.plain: D — comportement récent du cours]]
- **Pour** : rebond sans comptant (spot −453), porté par des shorts qui sortent ; la foule recharge ses longs ; OI +1,75 % à prix plat et perp vendeur sous le creek (M3).
- **Contre** : à 16h, des longs neufs achètent le creux ; aucune liquidation de longs depuis 17h.
[[/fold]]
  - {#D1}**D1, 18 % (50 % de D) — LPSY sous 47 525, puis cassure** : sommet sec vers 47 450 vers 1h le 24/12, retour à 46 600 vers 11h (SOW), cassure de 46 133 vers 18h, 45 650 le 25/12 vers 5h. **Signe attendu** : un sommet ≤ ×0,85 sous 47 525 à clôture basse, puis une clôture 1h sous 46 698 à ≥ ×1,3.
  - {#D2}**D2, 13 % (36 % de D) — upthrust au-dessus de 47 525** : 48 150 vers 5h le 24/12, UT à 48 500 vers 9h sous K2, retour dans la plage vers 18h. **Signe attendu** : une cassure de 47 525 sans comptant, OI coin en baisse, reprise en une ou deux bougies.
  - {#D3}**D3, 5 % (14 % de D) — cassure directe de 46 133** : saute le LPSY, donc pas en tête. **Signe attendu** : une clôture 1h sous 46 133 à ≥ ×1,3 avant tout retour vers 47 400.
- {#B}**B — Phase B, 28 %** : la plage 46 133–47 525 tient jusqu'à Noël ; un creux vers 46 350 le 24/12, un retour vers 47 400 le 25/12. **Signe attendu** : des bougies à ×0,5 qui ne clôturent pas hors de la plage.
- **Ce qui départagera** : la première clôture 1h hors de 46 698–47 525, et son volume. Au-dessus avec volume et spot acheteur : A1. Au-dessus sans comptant, OI en baisse : D2. Un sommet sec sous 47 525 puis une clôture sous 46 698 : D1.

### 5. Cœurs de confluence
[[cores]]

### 6. Entrées possibles
- **Pas d'entrée short** sur cette page, à ta demande ; D reste un scénario, il dit quand les longs échouent.
[[entries]]
[[space]]
[[alerts]]
[[fold.cell: Alertes TradingView]]
Code 1h : le SOS au-dessus de 47 525, le sommet sec sous 47 525 (LPSY de D1), la cassure de 46 698, les zones de L1 et L1b.
[[/fold]]

###+ 7. Bandes
[[bands]]

###+ 8. Niveaux (justifiés)
[[levels]]

###+ 9. Mouvements
[[zones]]
"""

bands = [b for b in M["alerts"]["bands"] if b["id"] in ("K2", "K3", "K4")]
notes = dict(
 page_title="BTC 1h Wyckoff", title="BTCUSDT 1h — plage après la hausse du 22/12 : BC 49 588, AR 46 698, cassure à 46 133 reprise, rebond sec (23/12 21h CET)",
 text=text, subtitle="", bias="distribution", label_family="A", local_scan={"frame": "distribution"},
 view={"from": "20/12 13:00", "to": "23/12 21:00"},
 macro=M["macro"], phase=M["phase"], levels=levels, zones=zones, events=E, chains=chains,
 footer="Le mémo théorie est joint : il sert ici à vérifier qu'un SOS au-dessus de 47 525 a bien ×1,3, spread 1,3 ATR et une clôture haute, et qu'un LPSY sous 47 525 est sec (×0,85).",
 forecast=dict(bars=60, fut=50, range=[45000, 49800], levels=["N1", "N2", "N4", "N5", "N6", "N8", "N10"], bands=[], marks=[{"at": 9, "label": "2× A"}, {"at": 18, "label": "3× A"}, {"at": 27, "label": "4× A"}],
               families={"A": "A 36 % réaccu.", "D": "D 36 % distrib."}, scenarios=scen, caption=""),
 entries=dict(bars=60, fut=50, levels=["N2", "N4", "N5", "N6", "N8"], atr=368, range=[45000, 49000], bands=[], setups=setups, caption=""),
 alerts=dict(levels=["N4", "N6"], bands=bands,
   rules=[{"name": "A : SOS (clôture au-dessus du creek)", "price": 47525, "dir": "above"}, {"name": "D : cassure de l'AR", "price": 46698, "dir": "below"}],
   signals=[{"name": "A1 SOS > 47 525", "price": 47525, "dir": "above", "checks": {"vol_min": 1.3, "spread_min": 1.3, "clv_min": 0.6}, "note": "spot acheteur à vérifier"},
            {"name": "D1 LPSY sec", "lo": 47236, "hi": 47525, "checks": {"vol_max": 0.85, "clv_max": 0.5}, "window": [1, 6], "note": "puis clôture sous 46 698"},
            {"name": "D1 SOW < 46 698", "price": 46698, "dir": "below", "checks": {"vol_min": 1.3, "clv_max": 0.3}, "note": "OI coin en hausse = shorts d'initiative"}],
   paths=["A1", "D1", "B", "A1b", "D2", "A2", "D3"]),
)
notes["forecast"]["families"] = {"A": "A 36 % réaccu.", "D": "D 36 % distrib."}
notes = SC.apply_cores(notes, cores)
# titres de cœurs et lien scénario
json.dump(notes, open(SP + "notes.json", "w"), ensure_ascii=False, indent=1)
print("ok", len(E), "événements", len(cores), "cœurs")
