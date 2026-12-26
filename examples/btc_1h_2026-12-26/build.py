"""BTC 1h depuis le 24/12, analyse du 26/12 à 11h CET (bougie 1h close : 10h), intention short."""
import json
from screener import scenario_cores as SC
SP = "/tmp/claude-0/s/267260271212/scratchpad/b1h/"
M = json.load(open("analyses/btc_4h/2026-12-25_0700.json", encoding="utf-8"))
scen = json.load(open(SP + "scen.json")); cores = json.load(open(SP + "cores.json"))
L = lambda i, tag, p, lab, reason, kind, rank="minor", frm=None: dict(id=i, tag=tag, price=p, label=lab, reason=reason, kind=kind, rank=rank, **({"from": frm} if frm else {}))
levels = [
 L("N1", "UTAD", 50705, "UTAD 1h", "high du 25/12 11h : 740 points au-dessus du BC, dans la zone de l'UT 4h (50 642–51 100) ; repris sous le BC dès 14h. Sommet de la plage 1h.", "trap", "major"),
 L("N2", "LPSY 25/12", 50299, "LPSY du 25/12", "high du 25/12 23h : sommet plus bas sous l'UTAD, ×1,20 (pas sec), porté par des shorts qui sortent ; borne du stop de S1a.", "supply", "major"),
 L("N3", "BC", 49965, "BC 1h", "high du 24/12 17h (bougie de climax à 16h, ×3,49) : climax de la hausse du 24/12.", "supply", "major"),
 L("N4", "Sommet SOW", 49621, "départ du second SOW", "high du 26/12 4h, bougie du second SOW : borne du stop de S1 et S2 (+ 0,5 ATR).", "supply", "minor"),
 L("N5", "Support cassé", 49359, "creux du 25/12", "low du 25/12 15h ; avec 49 126 (16h), le bas de la plage du 25/12, cassé par le SOW de 3h : zone du LPSY de D2.", "supply", "major"),
 L("N6", "LPSY 9h", 49319, "LPSY de 9h", "high du 26/12 9h : sommet sec (×0,49, CLV 0,24) sous le support cassé.", "supply", "minor"),
 L("N7", "AR 4h", 48767, "AR 4h", "AR de la grande plage (07/12 9h), au milieu de la bande K2 : le plan 4h y attend le back-up de A1.", "range", "major", "07/12 09:00"),
 L("N8", "K2 bas", 48533, "bas de K2", "bas de la bande K2 (AR 4h + Fibonacci 0,786) : une reprise au-dessus défait la cassure ; invalidation de S1b.", "range", "minor", "07/12 09:00"),
 L("N9", "Glace", 48201, "AR 1h, la glace", "low du 24/12 21h : AR, borne basse de la plage 1h. Une clôture 1h dessous à volume ferait gagner la distribution 1h.", "demand", "major"),
 L("N10", "K3", 47478, "sommet du jump", "sommet du jump du 19/12 et sommets égaux (bande K3 47 427–47 478) : première cible sous la glace.", "demand", "major", "19/12 09:00"),
]
zones = [
 dict(id="M1", label="hausse du 24/12", **{"from": "24/12 06:00", "to": "24/12 17:00"}, kind="demand", reason="47 199 → 49 794 (sommet 49 965), volume ×1,65 de moyenne, OI coin +0,85 %, perp +4 632, spot +796, 671 BTC de shorts liquidés ; la foule longue passe de 70,7 à 60,3 % : des comptes longs prennent leurs gains."),
 dict(id="M2", label="réaction jusqu'à l'AR", **{"from": "24/12 18:00", "to": "24/12 21:00"}, kind="supply", reason="49 794 → 48 593 (creux 48 201), OI coin −1,38 %, perp −4 131, 186 BTC de longs liquidés : à 19h des shorts d'initiative (perp −2 914, OI +0,50 %), à 20h des longs qui sortent (OI −1,11 %)."),
 dict(id="M3", label="retour vers le BC", **{"from": "24/12 22:00", "to": "25/12 07:00"}, kind="demand", reason="48 593 → 49 742 sur volume ×0,70, OI coin +0,87 %, perp +4 074, spot +1 183, 187 BTC de shorts liquidés : longs neufs et comptant acheteur."),
 dict(id="M4", label="poussée au-dessus du BC", **{"from": "25/12 08:00", "to": "25/12 11:00"}, kind="trap", reason="49 742 → 50 419 (sommet 50 705), ×1,31, OI coin +0,11 %, perp +2 931, spot +622, 386 BTC de shorts liquidés : la hausse est faite de shorts liquidés, sans longs neufs nets."),
 dict(id="M5", label="premier SOW", **{"from": "25/12 12:00", "to": "25/12 15:00"}, kind="supply", reason="50 419 → 49 480, perp −4 470, spot −471, OI coin +0,27 %, 279 BTC de longs liquidés : des longs sont liquidés, des shorts entrent."),
 dict(id="M6", label="plage du 25/12", **{"from": "25/12 16:00", "to": "25/12 21:00"}, kind="range", reason="49 126–49 600, volume ×0,43, OI coin −0,80 % : des positions se ferment des deux côtés, Noël."),
 dict(id="M7", label="LPSY du 25/12", **{"from": "25/12 22:00", "to": "26/12 02:00"}, kind="supply", reason="49 400 → 50 013 (sommet 50 299), ×0,81, OI coin −0,38 %, perp +825, 154 BTC de shorts liquidés : des shorts sortent, pas de longs neufs."),
 dict(id="M8", label="second SOW", **{"from": "26/12 03:00", "to": "26/12 05:00"}, kind="supply", reason="50 013 → 49 088 (creux 48 741), ×1,32, OI coin +1,52 %, perp −2 615, spot −723, 157 BTC de longs liquidés : shorts d'initiative et comptant vendeur ; à 5h, des longs neufs achètent le creux (OI +1,18 %, perp +845)."),
 dict(id="M9", label="LPSY de 9h", **{"from": "26/12 06:00", "to": "26/12 09:00"}, kind="supply", reason="49 088 → 49 142 (sommet 49 319), ×0,70, OI coin −0,05 %, perp +2 843, spot +107 : des shorts sortent au marché sans comptant ; Rvol de séance 0,36–0,50 (samedi)."),
]
E = []
def ev(**k): E.append(k)
ev(id="SOS", name="SOS", time="24/12 06:00", where="high", kind="demand", verdict="validé", theory_of="SOS", bias="accumulation",
   sense="Sortie de la plage du 23/12 au-dessus de 47 525 : spread 2,34 ATR, perp +3 608, 95 BTC de shorts liquidés, OI coin +0,05 % : des shorts sont liquidés.")
ev(id="BC", name="BC", time="24/12 16:00", where="high", kind="supply", verdict="validé", theory_of="BC", alt={"D": "BC", "A": "BC"},
   alt_why="Une plage après une hausse s'ouvre par un climax dans les deux grammaires.",
   sense="49 908 (49 965 à 17h), spread 2,09 ATR, CLV 0,40, 214 BTC de shorts liquidés ; à 17h, OI coin +0,97 % : des longs neufs au sommet.")
ev(id="AR", name="AR", time="24/12 21:00", where="low", kind="range", verdict="validé", theory_of="AR", bias="distribution",
   sense="Creux 48 201 après quatre bougies de baisse (OI coin −1,38 %, 186 BTC de longs liquidés) ; clôture haute (CLV 0,89), des shorts sortent (perp +869, OI −0,79 %).")
ev(id="ST", name="ST", time="25/12 06:00", where="high", kind="supply", verdict="D ambigu · A validé", theory_of="ST", bias="distribution",
   alt={"D": "ST", "A": "ST"}, alt_why="Dans les deux lectures, le retour vers le BC ; il dit qui porte la plage.",
   alt_verdict={"D": "ambigu (sec, clôture haute)", "A": "validé (comptant acheteur)"},
   alt_theory={"D": "ST : sommet sous le BC → 49 860 sous 49 965, oui ; volume sec → ×0,83, oui ; clôture basse → CLV 0,70, non ; longs neufs qui échouent → OI +0,87 % sur le retour, oui, mais l'échec vient après.",
               "A": "ST : retour vers la résistance porté par le comptant (spot +1 183 sur M3) → oui."},
   sense="Retour à 49 860 sur volume ×0,70 (M3), OI coin +0,87 %, spot +1 183.")
ev(id="UTAD", name="UTAD", time="25/12 10:00", where="high", kind="trap", verdict="D validé · A perdu", theory_of="UTAD", bias="distribution",
   alt={"D": "UTAD", "A": "SOS"}, alt_why="En A, la cassure du BC est un SOS ; elle est perdue dès 14h.",
   alt_verdict={"D": "validé en résultat", "A": "validé sur la bougie, perdu"},
   alt_theory={"D": "UTAD : passage au-dessus du BC → 50 705, 740 points (1,85 ATR), oui ; retour sous le BC → clôture 14h à 49 769, oui ; longs piégés → OI +0,11 % seulement, la hausse est faite de 386 BTC de shorts liquidés, non.",
               "A": "SOS : volume ≥ ×1,3 → ×1,71, oui ; spread ≥ 1,3 ATR → 1,43, oui ; CLV ≥ 0,6 → 0,69, oui ; tenue au-dessus du BC → non, perdu en quatre bougies."},
   sense="10h : ×1,71, perp +2 209, 163 BTC de shorts liquidés ; 11h : sommet 50 705, CLV 0,36, 122 BTC de shorts liquidés. Le sommet entre dans la zone de l'UT 4h (50 642–51 100).")
ev(id="SOW1", name="SOW", time="25/12 14:00", where="low", kind="supply", verdict="D validé · A back-up volumique", theory_of="SOW", bias="distribution",
   alt={"D": "SOW", "A": "BU"}, alt_why="En A, un back-up sur le BC cassé, mais à volume : pas un LPS.",
   alt_verdict={"D": "validé", "A": "non validé (pas sec)"},
   sense="50 274 → 49 769 (creux 49 419), perp −2 274, 211 BTC de longs liquidés, OI coin −0,19 % : des longs sont liquidés.")
ev(id="LPSY1", name="LPSY", time="25/12 23:00", where="high", kind="supply", verdict="D ambigu (pas sec)", theory_of="LPSY", bias="distribution",
   alt={"D": "LPSY", "A": "T23"}, alt_why="En A, une seconde tentative au-dessus du BC, qui échoue sous l'UTAD.",
   alt_verdict={"D": "ambigu (pas sec)", "A": "échec"},
   sense="Sommet 50 299 sous 50 705 ; 22h ×0,99, 23h ×1,20 ; OI coin −0,33 % puis −0,56 %, 140 BTC de shorts liquidés : des shorts sortent.")
ev(id="SOW2", name="SOW", time="26/12 04:00", where="low", kind="supply", verdict="D validé · A LPS non validé", theory_of="SOW", bias="distribution",
   alt={"D": "SOW", "A": "LPS ?"}, alt_why="En A, le back-up sur l'AR 4h (48 767) que le plan 4h attendait ; il est volumique, donc pas un LPS sec.",
   alt_verdict={"D": "validé", "A": "non validé (pas sec)"},
   alt_theory={"D": "SOW : volume ≥ ×1,3 → ×1,36 à 3h, ×1,57 à 4h, oui ; spread ≥ 1,3 ATR → 1,66 et 1,84, oui ; clôture basse → CLV 0,11 et 0,21, oui ; offre réelle → OI coin +0,33 %, perp −3 461 : shorts d'initiative, oui.",
               "A": "LPS : volume sec → ×1,57, non ; creux au-dessus du support (AR 4h 48 767) → 48 741, de peu non ; demande sur le creux → 5h, OI +1,18 %, perp +845, oui."},
   sense="50 143 → 48 868 en deux bougies, spot −596, 132 BTC de longs liquidés.")
ev(id="T5", name="T5", full="T5 : creux de 5h, racheté", time="26/12 05:00", where="low", kind="demand", verdict="ambigu",
   alt={"D": "T5", "A": "LPS ?"}, alt_why="En A, l'achat du creux sur l'AR 4h.",
   alt_verdict={"D": "creux du SOW", "A": "ambigu (pas sec)"},
   naming="Ni ST ni spring : le creux (48 741) reste au-dessus de la glace (48 201). Un rachat dans la bougie, avec des longs neufs.",
   theory="Creux racheté : des longs neufs au perp (OI↑, perp +) contre un comptant vendeur ne font pas encore une demande ; il faut un test sec ensuite.",
   sense="48 741 → 49 088 (CLV 0,94), ×1,05, OI coin +1,18 %, perp +845, spot −127 : longs neufs agressifs au perp, comptant vendeur.")
ev(id="LPSY2", name="LPSY", time="26/12 09:00", where="high", kind="supply", verdict="D validé · A pause", theory_of="LPSY", bias="distribution",
   alt={"D": "LPSY", "A": "T9"}, alt_why="En A, une pause sèche dans le back-up.",
   alt_verdict={"D": "validé", "A": "pause"},
   sense="Sommet 49 319 sous le support cassé (49 359), ×0,49, CLV 0,24 ; Rvol de séance 0,50 (samedi, liquidité mince). Le rebond de 6h à 9h est porté par des shorts qui sortent (perp +2 843, OI −0,05 %), sans comptant.")
chains = {
 "D": [{"step": "BC", "ref": "BC"}, {"step": "AR", "ref": "AR"}, {"step": "ST", "ref": "ST"}, {"step": "UTAD", "ref": "UTAD"},
       {"step": "SOW", "ref": "SOW1"}, {"step": "LPSY", "ref": "LPSY1"}, {"step": "Second SOW", "ref": "SOW2"}, {"step": "LPSY sous le support cassé", "ref": "LPSY2"},
       {"step": "Cassure de la glace (48 201)", "verdict": "à venir"}, {"step": "LPSY sous la glace", "verdict": "à venir"}],
 "A": [{"step": "Climax", "ref": "BC"}, {"step": "AR", "ref": "AR"}, {"step": "ST", "ref": "ST"}, {"step": "SOS", "ref": "UTAD"},
       {"step": "LPS / back-up", "ref": "SOW2"}, {"step": "Test sec au-dessus de la glace", "verdict": "à venir"}, {"step": "SOS au-dessus de 50 299", "verdict": "à venir"}],
}
def S(**k):
    k.setdefault("frame", "bear"); k.setdefault("side", "short"); return k
setups = [
 S(id="S1", entry=49340, stop=49830, target=48201, verdict="ORANGE", score="7/9", target_label="N9", stop_level="N4", stop_rule="départ du second SOW + 0,5 ATR",
   name="Short sur un second LPSY dans le support cassé", zone=[49319, 49359], cond="si sommet sec", scenarios="auto", cut="clôture 1h au-dessus de 49 621",
   why_red="position : entrée à 45 % de la plage 1h (quart haut attendu) ; séance : samedi, taille réduite et stop plus large",
   entry_why="Zone du schéma de {D2} : le support cassé du 25/12, 49 126–49 359, retesté par en dessous. La confluence la resserre à 49 319–49 359 ({C2} : FVG baissier 1h du second SOW, retracé jusqu'au LPSY de 9h ; score 1, sans avantage mesuré). Entrée 49 340.",
   stop_why="Départ du second SOW (49 621, high de 4h) + 0,5 ATR 1h (200 points) : 49 821, arrondi à 49 830. Plus serré, au-dessus de la zone (49 560), un samedi : trop près.",
   target_why="La glace (48 201, AR 1h) : borne basse de la plage, premier niveau sur le chemin.",
   body="[[fold.plain: S1 — pourquoi cette entrée]]\n- **Scénario porteur** : {D2} (12 %, 29 % de D), le second LPSY sous le support cassé.\n- **Ce qui la fait échouer** : {D3} (LPSY plus haut, vers 50k), {A1}, {A2}, et {B} une fois sur deux.\n- **Ce qui ne la prend pas** : {D1}, qui casse la glace sans revenir.\n[[/fold]]\n[[fold.plain: S1 — conditions de validation et d'invalidation]]\n- **Valider** : un sommet à ×0,85 au plus dans 49 319–49 359, clôture dans la moitié basse, OI coin qui monte (shorts d'initiative) ou des longs neufs qui calent.\n- **Annuler** : une clôture 1h au-dessus de 49 621, ou un passage au-dessus de 49 359 à ≥ ×1,3 avec un spot acheteur.\n[[/fold]]"),
 S(id="S1a", entry=49960, stop=50500, target=48201, verdict="ORANGE", score="7/9", target_label="N9", stop_level="N2", stop_rule="LPSY du 25/12 + 0,5 ATR",
   name="Short sur un LPSY haut, sous 50 143", zone=[49915, 50005], cond="si sommet sec", scenarios="auto", cut="clôture 1h au-dessus de 50 299",
   why_red="position : entrée à 70 % de la plage 1h (quart haut attendu) ; séance : samedi",
   entry_why="Zone du schéma de {D3} : sous le départ de la baisse de 3h (50 143) et le LPSY du 25/12 (50 299), 49 700–50 143. La confluence la resserre à 49 915–50 005 ({C3}, score 2 : bearish order block 1h du 26/12 2h, cassure du creux 49 277 ; Fibonacci 0,75–0,786 de la jambe 50 299 → 48 741). Entrée au milieu, 49 960.",
   stop_why="LPSY du 25/12 (50 299) + 0,5 ATR 1h : 50 499, arrondi à 50 500.",
   target_why="La glace (48 201).",
   body="[[fold.plain: S1a — pourquoi cette entrée]]\n- **Scénario porteur** : {D3} (8 %, 19 % de D).\n- **Ce qui la fait échouer** : {A1} et {A2}, qui repassent 50 299.\n- **Ce qui ne la prend pas** : {D1}, {D2}, {B}.\n[[/fold]]"),
 S(id="S1b", entry=48350, stop=48740, target=47478, verdict="ORANGE", score="7/9", target_label="N10", stop_level="N8", stop_rule="bas de K2 + 0,5 ATR",
   name="Short sur le LPSY sous la glace, après une clôture 1h sous 48 201", zone=[48201, 48420], cond="si clôture 1h sous 48 201",
   scenarios={"D1": "ok", "D2": "ok", "D3": "na", "A2": ["stop", 0.5], "A1": "na", "B": "na"},
   scen_notes={"D3": "la cassure vient sans retour sur la glace : l'entrée ne se prend pas", "A2": "une fois sur deux, le spring sous 48 201 clôture dessous à volume, puis reprend : stop"},
   cut="clôture 1h au-dessus de 48 533",
   why_red="position : sous la plage 1h (entrée de continuation) ; séance : samedi",
   entry_why="C'est l'entrée de la distribution 1h gagnée : {D1} (22 %, 52 % de D) et {D2}. Zone du schéma : le retour par en dessous sur la glace, 48 201–48 420 ({C1}) ; aucune confluence ne tombe dedans (le FVG haussier 4h du 24/12 9h est juste à côté), le cœur est la zone entière. Entrée 48 350, dans le haut de la zone.",
   stop_why="Bas de K2 (48 533) + 0,5 ATR 1h : 48 733, arrondi à 48 740. Une reprise au-dessus de K2 remet le cours dans le back-up du plan 4h.",
   target_why="Sommet du jump (47 478, bande K3) : première cible de structure sous la glace.",
   body="[[fold.plain: S1b — pourquoi cette entrée]]\n- **Scénario porteur** : {D1}, la cassure de la glace après le LPSY de 9h, puis {D2}.\n- **Ce qui la fait échouer** : {A2}, un spring sous 48 201 repris.\n- **La condition fait l'entrée** : la distribution 1h n'est gagnée que par la clôture sous 48 201 ; avant, c'est une hypothèse.\n[[/fold]]\n[[fold.plain: S1b — conditions de validation et d'invalidation]]\n- **Valider la cassure** : une clôture 1h sous 48 201 à ≥ ×1,3, CLV ≤ 0,3, OI coin en hausse (shorts d'initiative) ou des longs liquidés ; spot vendeur.\n- **Valider le LPSY** : un retour sec (≤ ×0,85) dans 48 201–48 420, clôture basse.\n- **Annuler** : une clôture 1h au-dessus de 48 533 ; ou une cassure sèche, sans volume, un samedi (souvent un spring).\n[[/fold]]"),
 S(id="S2", entry=48940, stop=49830, target=48201, verdict="ROUGE", score="6/9", target_label="N9", stop_level="N4", stop_rule="départ du second SOW + 0,5 ATR",
   name="Short au cours, après le LPSY de 9h", zone=[48850, 49000], scenarios="auto", main_only=True, cut="clôture 1h au-dessus de 49 621",
   why_red="gain/risque : 0,83 R à la première cible (≥ 2) ; position : entrée à 30 % de la plage 1h ; séance : samedi",
   entry_why="Tentant : le LPSY de 9h est validé et le cours repart vers la glace. Mais il reste 740 points jusqu'à 48 201 pour un stop 890 points plus haut.",
   stop_why="Le même que S1 : 49 830.", target_why="La glace (48 201) : 0,83 R.",
   body="[[fold.plain: S2 — pourquoi elle tente, pourquoi elle est rouge]]\n- Le LPSY est fait : en D, la cassure de la glace est le prochain maillon. Mais la glace est à 740 points et le stop structurel 890 points plus haut : 0,83 R.\n- Avec le stop serré au-dessus de la zone (49 560), le R passe à 1,19 : toujours rouge, et trop près un samedi.\n[[/fold]]"),
]
text = """### 1. Contexte macro (top-down)
[[fold: Tendance primaire et cadre 4h]]
[[macro]]
- **Tendance primaire** : baissière ; grande plage 8h 40 833–51 460. Par défaut, redistribution.
- **Plan 4h du 25/12 à 7h** : A 47 %, D 30 %, B 23 % ; biais haussier à court terme, conviction faible. Son A1 attendait un back-up sec sur l'AR 4h (48 767) avant la cassure du plafond. Depuis : un sommet à 50 705 dans la zone de l'UT 4h ({N1}), repoussé, puis deux SOW 1h jusqu'à 48 741. Le plan 4h est à mettre à niveau.
- **Structure 1h** : la plage qui suit la hausse du 24/12, 48 201–50 705 ({N9}–{N1}), 6,3 ATR 1h, 43 bougies. Elle est sous la plage de structure 8h (1,6 ATR 8h).
- **Séance** : samedi 26/12, lendemain de Noël : Rvol de séance 0,36 à 0,50 sur les dernières bougies. Un volume sec y dit moins qu'en semaine, et les cassures sans volume y sont fréquentes.
[[/fold]]
[[phase]]

### 2. Lecture événement par événement
[[events]]
[[fold: Lecture des mouvements (M1 à M9)]]
- {M1} : hausse honnête jusqu'au BC (OI, perp et spot en hausse, shorts liquidés).
- {M2} : la réaction jusqu'à l'AR (48 201) mêle shorts d'initiative et longs qui sortent.
- {M3} : le retour vers le BC est porté par le comptant (+1 183) et des longs neufs.
- {M4} : la poussée au-dessus du BC est faite de shorts liquidés (386 BTC), sans longs neufs nets.
- {M5} : premier SOW, 279 BTC de longs liquidés.
- {M6} : plage de Noël, positions fermées des deux côtés.
- {M7} : le LPSY du 25/12 est porté par des shorts qui sortent, sans longs neufs.
- {M8} : second SOW, shorts d'initiative et comptant vendeur ; à 5h, des longs neufs achètent le creux.
- {M9} : rebond sec, des shorts sortent, pas de comptant.
[[/fold]]
####+ Tierces : CVD / absorption
- **BC** : spot +177, perp −235 à 16h ; absorption sur 3 bougies −2,34 à 17h : la demande agressive est là au sommet. **Rien d'exploitable** seul.
- **UTAD (M4)** : spot +622, perp +2 931, mais la hausse vient des shorts liquidés. **Confirme D** : pas de demande nouvelle au-dessus du BC.
- **SOW2 (M8)** : spot −723, perp −2 615, prix en phase. **Confirme D** : offre agressive réelle.
- **T5 (5h)** : perp +845 et absorption +0,84 contre un spot −127 : achat au perp du creux. **Affaiblit D** à court terme.
- **LPSY2 (M9)** : prix plat, perp +2 843, spot +107 : des shorts sortent sans que le prix monte. **Confirme D** : effort sans résultat à la hausse.
####+ Tierces : positionnement
- **Sens commun** : funding faible et positif (≈ 0,009 %) ; la foule longue est tombée de 70,7 % (24/12) à 59 % des comptes, elle n'est plus encombrée. Les liquidations vont aux shorts sur les hausses, aux longs sur les baisses, sans flush.
- **Stock de shorts depuis l'UTAD** : 998 BTC ouverts et non liquidés, 0,86 % de l'OI, sous le seuil de 1 %.
- **Lecture froide** : rien ne contredit D ; mais la foule n'étant plus longue, il y a peu de longs à purger sous 48 201 : une cassure peut manquer de carburant, surtout un samedi.
####+ Note fractale
- **1h** : une distribution presque complète (BC, AR, ST, UTAD, deux SOW, LPSY), qui attend la cassure de 48 201.
- **4h** : la même suite est le back-up de A1 sur l'AR 4h (48 767) ; un back-up à volume, pas sec. Une cassure de 48 201 ferait sortir le cours de la bande K2 (48 533–48 903) : elle casserait aussi le back-up 4h. C'est la confluence la plus forte.
- **8h** : un sommet dans la zone de l'UT, sous le plafond de la grande plage.

### 3. Synthèse
[[double]]
[[local]]
[[maillons]]
- **Détecteur automatique** : il ne lit pas de distribution 1h (fenêtres 20 à 60 neutres ; la fenêtre 15 lit une petite accumulation dont le plancher est déjà enfoncé). La lecture en distribution est la mienne, faite à la main ; le détecteur ne la confirme pas.
- **Prochain maillon** : en D, la cassure de la glace (48 201) ; en A, un test sec au-dessus de 48 201, puis un SOS au-dessus de 50 299.
- **Biais 1h : baissier, conviction faible.** D a 6 maillons validés (BC, AR, UTAD, deux SOW, LPSY de 9h), A en a 3. Mais la distribution n'est pas gagnée tant que 48 201 tient, le détecteur ne la voit pas, et le samedi assèche le volume.
- **Probabilités 1h** : D 42 %, A 32 %, B 26 %. Elles s'écartent du plan 4h (A 47 %) : depuis le plan, l'UTAD de 50 705 et le second SOW ajoutent deux maillons à D, et le back-up de A1 est volumique. Appréciation, non mesurée.
- **Mise à niveau 4h proposée** : le sommet de 50 705 est entré dans la zone de l'UT 4h, ce qui est le D1 du plan du 25/12.

### 4. Scénarios Wyckoff
[[fold: Graphe des scénarios]]
[[forecast]]
[[/fold]]
- **Timing** : Phase A = 14 bougies (BC 24/12 16h → ST 25/12 6h) ; l'UTAD arrive 4 bougies plus tard, la plage a 43 bougies (3× la Phase A). Horizon : 48 bougies (jusqu'au 28/12 vers 11h).
- {#D}**D — distribution 1h, 42 %** : la plage après la hausse du 24/12 distribue ; il reste la cassure de 48 201, puis un LPSY sous la glace.
[[fold.plain: D — schéma Wyckoff]]
- **Pour** : BC, AR, UTAD repris, deux SOW et un LPSY sec : la suite est complète jusqu'à la Phase D ; sommets plus bas (50 705, 50 299, 49 319) ; cadre 8h baissier.
- **Contre** : 48 201 tient ; le détecteur ne lit pas la distribution ; le plan 4h lit un back-up haussier.
[[/fold]]
[[fold.plain: D — comportement récent du cours]]
- **Pour** : UTAD sans longs neufs ; second SOW à shorts d'initiative et comptant vendeur ; LPSY de 9h sec, porté par des shorts qui sortent.
- **Contre** : à 5h, des longs neufs achètent le creux ; la foule n'est plus longue, il y a peu de carburant sous 48 201 ; samedi.
[[/fold]]
  - {#D1}**D1, 22 % (52 % de D) — cassure de la glace** : 48 550 vers 13h, clôture sous 48 201 vers 16h (SOW), retour à 48 360 vers 19h (LPSY), 47 800 le 27/12 vers 0h, 47 450 vers 6h (K3). **Signe attendu** : une clôture 1h sous 48 201 à ≥ ×1,3, OI coin en hausse.
  - {#D2}**D2, 12 % (29 % de D) — second LPSY dans le support cassé** : 49 350 vers 15h, retour sous 48 201 le 27/12 vers 3h. **Signe attendu** : un sommet sec dans 49 319–49 359.
  - {#D3}**D3, 8 % (19 % de D) — LPSY haut, vers 50k** : 50 000 vers 21h, puis cassure le 27/12. **Signe attendu** : un sommet sec sous 50 143, OI en hausse et perp vendeur.
- {#A}**A — réaccumulation / back-up 4h, 32 %** : le second SOW est le back-up sur l'AR 4h ; 48 201 tient, un test sec suit, puis le cours repasse 50 299.
[[fold.plain: A — schéma Wyckoff]]
- **Pour** : le plan 4h attendait ce back-up sur l'AR 4h ; 48 201 tient ; creux racheté à 5h.
- **Contre** : le back-up est volumique (×1,57), le SOS du 25/12 a été perdu en quatre bougies.
[[/fold]]
[[fold.plain: A — comportement récent du cours]]
- **Pour** : longs neufs au perp sur le creux de 5h ; foule moins longue.
- **Contre** : comptant vendeur sur les baisses et absent des rebonds depuis le 25/12.
[[/fold]]
  - {#A1}**A1, 18 % (56 % de A) — le back-up tient** : test vers 48 800 vers 13h, 49 600 vers 21h, SOS au-dessus de 50 299 le 27/12 vers 9h. **Signe attendu** : un creux sec au-dessus de 48 533, clôture haute, spot acheteur.
  - {#A2}**A2, 14 % (44 % de A) — spring sous 48 201** : 48 100 vers 17h, repris dans l'heure, 49 600 le 27/12 vers 7h. **Signe attendu** : une cassure de 48 201 reprise en une ou deux bougies, avec des longs neufs.
- {#B}**B — Phase B, 26 %** : la plage 48 201–50 705 tient tout le week-end, entre 48 700 et 49 800. **Signe attendu** : des bougies à Rvol de séance sous 0,6 qui ne clôturent pas hors de la plage.
- **Ce qui départagera** : la clôture 1h sous 48 201 et son volume. À ≥ ×1,3, OI coin en hausse et comptant vendeur : D1. Reprise en une ou deux bougies : A2. Pas de cassure et un creux sec au-dessus de 48 533 : A1.

### 5. Cœurs de confluence
[[cores]]

### 6. Entrées possibles
- **Garde-fou** : aucune entrée short n'est verte. Les meilleures sont ORANGE (7/9) : position hors du quart haut et séance du samedi (taille réduite, stop plus large).
[[entries]]
[[space]]
[[alerts]]
[[fold.cell: Alertes TradingView]]
Code 1h : la cassure de la glace (48 201) à volume, le LPSY sec dans le support cassé et vers 50k, les zones de S1, S1a et S1b.
[[/fold]]

###+ 7. Bandes
[[bands]]

###+ 8. Niveaux (justifiés)
[[levels]]

###+ 9. Mouvements
[[zones]]
"""
bands = [b for b in M["alerts"]["bands"] if b["id"] in ("K1", "K2", "K3")]
notes = dict(
 page_title="BTC 1h Wyckoff", title="BTCUSDT 1h — depuis le 24/12 : BC 49 965, AR 48 201, UTAD 50 705, deux SOW, LPSY de 9h (26/12 11h CET)",
 text=text, subtitle="", bias="distribution", label_family="D", local_scan={"frame": "distribution"},
 view={"from": "23/12 02:00", "to": "26/12 11:00"}, macro=M["macro"], phase=M["phase"], levels=levels, zones=zones, events=E, chains=chains,
 footer="Le mémo théorie est joint : il sert ici à vérifier qu'une clôture sous 48 201 est un vrai SOW (×1,3, spread 1,3 ATR, clôture basse, OI en hausse) et que le LPSY qui suit est sec (×0,85).",
 forecast=dict(bars=60, fut=50, range=[46500, 51200], levels=["N1", "N2", "N3", "N5", "N7", "N9", "N10"], bands=[],
               marks=[{"at": 14, "label": "2× A"}, {"at": 28, "label": "3× A"}, {"at": 42, "label": "4× A"}],
               families={"D": "D 42 % distrib.", "A": "A 32 % réaccu."}, scenarios=scen, caption=""),
 entries=dict(bars=60, fut=50, levels=["N1", "N2", "N4", "N5", "N8", "N9", "N10"], atr=399, range=[47000, 51000], bands=[], setups=setups, caption=""),
 alerts=dict(levels=["N9", "N2"], bands=bands,
   rules=[{"name": "D : cassure de la glace", "price": 48201, "dir": "below"}, {"name": "A : SOS au-dessus du LPSY", "price": 50299, "dir": "above"}],
   signals=[{"name": "D1 SOW < 48 201", "price": 48201, "dir": "below", "checks": {"vol_min": 1.3, "spread_min": 1.3, "clv_max": 0.3, "oi": "up"}, "note": "puis LPSY sec sous la glace (S1b)"},
            {"name": "D2 LPSY sec", "lo": 49319, "hi": 49359, "checks": {"vol_max": 0.85, "clv_max": 0.5}, "window": [2, 8], "note": "S1"},
            {"name": "A1 test sec", "lo": 48533, "hi": 48900, "checks": {"vol_max": 0.85, "clv_min": 0.5}, "window": [1, 6], "note": "annule les shorts S1b"}],
   paths=["D1", "A1", "B", "D2", "A2", "D3"]),
)
notes = SC.apply_cores(notes, cores)
json.dump(notes, open(SP + "notes.json", "w"), ensure_ascii=False, indent=1)
print("ok")
