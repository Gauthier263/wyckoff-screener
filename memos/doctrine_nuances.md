# Doctrine — nuances de lecture (complément à CLAUDE.md)

Nuances, corrections et règles implicites accumulées au fil des analyses, **non déjà écrites**
dans `CLAUDE.md` ni dans les mémos (`memos/memo_theorie.html`, `memo_comportement_resistance.html`,
`memo_tests_co.html`). Quand un point recoupe un document existant, on y renvoie plutôt que de le
répéter. Format : la règle, puis un exemple daté tiré d'une analyse réelle quand il existe. Aucun
emoji, aucune pastille de couleur (cf. CLAUDE.md).

Dates au format de la session (horizon sim 2026). Les niveaux cités sont ceux des analyses faites
dans la conversation.

## 1 · Lecture du contexte macro

- **La TF supérieure fixe le défaut directionnel, pas seulement le biais.** CLAUDE.md pose « plage
  en downtrend = redistribution par défaut ». Symétrique à retenir : **une plage/pause en UPTREND =
  re-accumulation par défaut** (la continuation prime), tant que la distribution n'est pas *prouvée*
  par la cassure du plancher. Ex. BTC H4 03/10 (range 82,9-87,4k au sommet d'un markup) : défaut
  re-accumulation, mais double-top + rejets climactiques = avertissement distribution, non confirmé
  tant que 82,9k tient.
- **Le détecteur auto (`detect_window_structure`) raisonne bottom-up : le rejeter quand le top-down
  le contredit.** Ex. BTC H4 29/07 : le détecteur sortait « accumulation » (SC→ST→SOS→LPS) alors que
  depuis le pic 66 956 la structure faisait lower highs + lower lows = réaction/redistribution. On
  garde la lecture top-down et on note explicitement le désaccord.
- **Higher-lows en escalier = colonne vertébrale de l'uptrend macro ; nommer le higher-low qui, s'il
  casse, brise la structure.** Ex. BTC 3D 03/11 : higher lows 57 800 → 62 275 → 74 968 → 76 326 ;
  tant que ~74 968 (bas de sept) tient, l'uptrend survit ; en dessous, correction vers le creek 67k.
- **Un SOS/jump across the creek existe à l'échelle hebdo.** Ex. BTC 1W semaine du 17/08 : +23 %
  (62,9k→77,7k), spread ×2.74 = cassure de la base 57,8-67k sur expansion volume+spread = SOS macro.
- **Vérifier la fraîcheur de la donnée à chaque fetch HTF.** L'horloge/les données peuvent sauter
  ou retarder entre deux requêtes (resets de conteneur, lag d'archive). Toujours relire la date de
  la dernière bougie et ne pas supposer la continuité. Observé plusieurs fois (saut 30/07→07/08).

## 2 · Volume / spread

- **Volume relatif (RVOL = vol/vol_ma) à étiqueter par barre sur les cas de lecture fine.** Pour
  illustrer un BUEC, afficher le RVOL de la barre de cassure (élevé) et du back-up (sec) : la
  lecture saute aux yeux. Ex. mémo résistance, F2 : cassure RVOL ×1.67 puis back-up RVOL ×0.81.
- **Sur une bougie HTF, « climax + pas de suivi » suffit à conclure, sans clôture-sur-le-bas
  parfaite.** Un Buying Climax hebdo/3D se lit par le volume ultra + l'absence de continuation (le
  prix ne repart pas), même si la clôture n'est pas au plancher. Ex. BTC 14/07 (64 744, vol ×3.1) :
  climax validé par l'échec à suivre, pas par le CLV.

### Séance : week-end et reprise du lundi (étude 16/11/2026, `memos/weekend_btc.md`)
- **Quand utile uniquement** : dernière bougie, position ou événement clé entre samedi 01h et
  lundi 07h CET (02h → 08h CEST l'été). Sinon, ne rien écrire.
- Week-end typique : volume ≈ 0,5× et range ≈ 0,55× la même heure en semaine ; mouvement ≥ 3 %
  deux fois moins probable que sur deux jours de semaine ; **76 % des cassures reviennent dans la
  plage sous 12 h** (66 % en semaine) → une cassure de week-end est une *tentative*.
- **Le Rvol(20) masque le creux** (0,91 affiché pour 0,47 réel le dimanche) : citer le **Rvol
  séance** (`session.session_rvol`, volume ÷ même heure en semaine) pour les barres de week-end.
- Reprise dimanche 21h → lundi 07h CET (22h → 08h CEST l'été) : volume revenu à 1×, cassures les mieux suivies (53 %
  de suite ≥ 2 ATR).
- Après un markdown de week-end ≥ 3 %, le lundi prolonge seulement 40 % du temps (lundi moyen
  +1 %) ; après un markup ≥ 3 %, 54 %.
- **Lecture froide** : un week-end de crash peut avoir un volume de semaine (14–15/11/2026 : Rvol
  séance ×1 à ×2,3). Vérifier avant d'appliquer la décote.

## 3 · OI (en coin)

- **Limites d'interprétation : tout est dans `memos/memo_oi.html`** (mesures
  `research/oi_study.py`, résultats et limites `research/oi_limits.md`). Les quatre faits à
  avoir en tête avant toute lecture d'OI, mesurés sur BTC H1, 2 008 barres (12/09 → 05/12/2026) :
  (a) **Σ|ΔOI| = 4,11 % du volume perp** — le net ignore 96 % de l'activité ; en découpant une
  barre H1 en segments de 5 min, 99 % des barres à OI net en hausse contiennent au moins un
  segment en baisse (100 % dans l'autre sens), et le net ne vaut que 45 % du brut interne ;
  (b) **aucun état de l'OI ne prédit la direction** (27 tests, 4 cellules marginales incohérentes
  d'un horizon à l'autre, ordre de grandeur ±0,06 % contre 0,54 % d'écart-type horaire) ;
  (c) c'est le **NIVEAU** d'OI, pas sa variation, qui informe sur le potentiel —
  ρ(niveau, liquidations 24 h) = +0,205 contre +0,043 pour la variation, et quintile haut
  1 882 BTC liquidés contre 548 ; l'effet sur l'amplitude est le **seul** résultat significatif
  de l'étude (+2,05 pts, IC95 [+0,21 ; +2,65]) mais il est porté par la 2ᵉ moitié de la période ;
  (d) **décidabilité : plat > baisse > hausse** — un OI plat est à 68 % du vrai calme et à 8 %
  une rotation masquée (erreur rare et détectable par le volume) ; un OI en baisse laisse une
  seule binaire que les liquidations tranchent dans ~2/3 des cas ; un OI en hausse n'a un côté
  agresseur identifiable que dans 22 % des barres (75 % indécidables). **La hausse d'OI est
  l'état le plus commenté et le moins concluant.**
- **La théorie classique de l'OI vise une autre échelle que la nôtre — ne pas l'invoquer à
  tort.** Les règles canoniques (prix↑ + volume↑ + OI↑ = marché fort, etc.) ont été écrites pour
  une donnée **quotidienne publiée en J+1** et qualifient une *tendance*, pas une bougie ; la
  source canonique dit elle-même que l'OI seul « ne montre que la liquidité d'un contrat ou d'un
  marché ». Le seul résultat académique solide en faveur de l'OI (Hong & Yogo, *JFE* 2012) porte
  sur un OI **agrégé, en dollars, en taux de croissance lissé sur 12 mois**, à horizon
  **mensuel**, R² 2,58 % → 4,96 %, par un mécanisme de **sous-réaction macro** — rien à voir avec
  l'attribution barre par barre. Et la table « prix × OI » en quatre cases n'a **aucune source
  primaire** : c'est du folklore consolidé (sa première moitié est vraie par identité, la
  conclusion directionnelle accrochée dessus n'a pas de source). Inverse à retenir aussi : sur
  les futures classiques un OI élevé **réduit** la volatilité (Bessembinder & Seguin 1993, l'OI
  y mesurant la profondeur apportée par les hedgers) alors qu'en crypto il l'augmente — ne jamais
  transposer une régularité d'OI d'un marché à l'autre sans se demander **qui porte les
  positions**. Détail et sources : `research/oi_limits.md`, mémo §3.
- **Le chiffre d'OI publié n'est pas toujours exact.** Giagkiozis & Said (*Ledger* 9, 2024)
  testent |ΔOI| ≤ volume échangé tick par tick sur 7 plateformes : sur la pire, l'OI viole
  l'identité 100 % des journées et > 70 % des minutes ; **Binance** (notre source) est dans le
  groupe intermédiaire, avec ~40 % d'incohérence à la minute sur un marché. Des liquidations
  peuvent être retardées, voire jamais publiées. Conséquence : nos liquidations sont une borne
  basse (déjà noté) **et** l'OI lui-même porte une erreur de source — une raison de plus de ne
  pas faire dire à de petits écarts plus qu'ils ne valent.
- **« OI plat sur un test » est un critère de QUALIFICATION, pas une prévision.** Il sert à
  *refuser* l'étiquette « test » quand le niveau a réveillé de l'engagement neuf (OI↑ = prise de
  position, pas test) ou quand le débouclage court encore (OI↓ = purge inachevée). Vérifié :
  les tests à OI plat ont bien le volume perp le plus bas (×0,62) et les liquidations les plus
  faibles ; l'avantage directionnel, lui, n'est pas démontré (n = 13 à 38, signes contradictoires
  entre support et résistance). Et **le seuil de platitude dépend de la TF** (1ᵉʳ tercile de
  |ΔOI| : 0,049 % en 15 m, 0,113 % en H1, 0,300 % en 4 h) — un seuil fixe inverse la lecture.
- **Formulation bilatérale obligatoire.** Un ΔOI ne décrit jamais un seul camp : +N contrats =
  N longs neufs ET N shorts neufs. Énoncer les deux côtés, puis **nommer ce qui reste à
  trancher** (qui agresse → delta ; qui est fragile → funding/liq/niveau ; qui gagne → le prix).
  Et « il y a plus de longs que de shorts » est sans signification : 50/50 en contrats par
  construction (seuls les *comptes*, la *taille* et le *levier* se déséquilibrent).
- **Limite structurelle à accepter : le système est sous-déterminé.** Quatre types de transaction
  (ouverture nette, fermeture nette, transfert de long, transfert de short) pour deux équations
  (volume, ΔOI) ; le delta découpe selon une dimension orthogonale (qui est preneur) et les
  liquidations n'ajoutent qu'une borne basse. Deux degrés de liberté restent indéterminés,
  définitivement. **« Indécidable » est une conclusion valide** — chercher plus d'indicateurs
  pour la lever produit du biais de confirmation, pas de l'information.

- **Seuil de TF où l'OI redevient exploitable événement par événement : ~15m→H4 (cœur), 5m avec
  lissage, Daily seulement sur une journée directionnelle franche, ≥3D non.** Principe sous-jacent :
  l'attribution (prix↑+OI↑ = longs neufs, etc.) ne marche que si **1 bougie ≈ 1 événement cohérent** ;
  au-delà, le ΔOI net mélange des flux opposés. Caler la TF de l'OI sur la durée du mouvement à
  attribuer. (Développé dans la conversation ; non dans CLAUDE.md.)
- **Une liquidation short NE fait PAS monter l'OI.** C'est une fermeture forcée (buy-to-close) → OI
  en baisse ou inchangé. Si l'OI monte pendant un squeeze, la hausse vient des **positions neuves qui
  s'ouvrent par-dessus**, pas des liquidations (qui sont un frein à l'OI). Discriminant : prix↑ + OI↓
  + short liq = covering pur (fragile) ; prix↑ + OI↑ + short liq = longs neufs qui remplacent les
  shorts rincés (plus durable).
- **Pattern « OI qui gonfle puis se flush à chaque test d'un plafond » = longs piégés à répétition =
  signature de distribution.** Ex. BTC H4 02/10 : à chaque poussée vers 87k l'OI monte (longs neufs)
  puis se flush sur le rejet (−2.79 % le 02/10 14:00) ; répété = l'offre distribue au plafond.
- **Disponibilité OI Coinalyze à connaître :** (a) couverture **fine aux basses TF** — en 2h,
  `fetch_open_interest` ne remonte que ~3 jours ; `fetch_open_interest_ohlc` couvre davantage
  (ex. 84/150 barres le 03/11). (b) **Coinalyze couvre certains alts hors Binance** via perps
  agrégés (ex. VELVET : `VELVETUSDT_PERP.A`, `.6`, `.4`, `.S`) → OI dispo pour des alts où le prix
  vient de gate/mexc. Sommer les perps pour un OI agrégé.

- **Prix↓ + OI↑ = des positions s'ouvrent des DEUX côtés** (chaque contrat a un long et un short).
  Ne jamais écrire seulement « longs piégés » ni seulement « shorts qui ouvrent » : la question est
  *qui agresse et qui perd*, à trancher avec CVD + ratio L/S + liquidations. Ex. BTC 2h 02/11 06h →
  03/11 08h : prix −2,3 %, OI coin +4,6 %, CVD plat (−158), delta_z +2.54 sur le SOW, comptes 68 → 73 %
  long, 442 BTC de longs liquidés → **shorts posés (offre passive) face à des longs qui achètent la
  baisse et perdent** (liquidés ensuite : 250 BTC le 04/11, 1 216 le 05/11). Limites : le ratio compte
  des comptes, pas des montants ; le CVD est spot.
- **Squeeze ≠ SOS.** Volume et spread hors norme au-dessus d'une borne avec OI coin↓ + gros short liq
  = débouclage forcé, pas de demande neuve → « tentative », possible upthrust. Ex. BTC 2h 04/11 16h :
  ×4.00, 3.42 ATR, OI −1.86 %, 976 BTC de shorts liquidés → upthrust / LPSY 3D confirmé le 05/11.

### « Honnête » ne veut pas dire « nouvelle demande » (Gauthier, 20 et 22/11/2026)
- « Honnête » (absorption < 0) dit seulement que le prix a suivi l'effort agressif **sur le spot**.
  Ça ne dit pas *qui* achète. **Ne jamais écrire « honnête » seul** : l'accoler à l'OI coin de la
  même barre (ou de la barre 5 min qui la contient) :
  · CVD↑ + OI↓ ou plat = achats spot + **shorts qui ferment** : pas de nouveaux longs, la hausse
    s'épuise quand les sorties de shorts s'arrêtent ;
  · CVD↑ + OI↑ = **nouveaux longs** qui entrent : seule vraie demande nouvelle.
- Formulation imposée : « achat agressif non absorbé, OI plat : sortie de shorts / achats spot,
  pas de nouveaux longs » plutôt que « rebond honnête ».
- **Vocabulaire** : jamais « les shorts rachètent » ; écrire « des shorts sortent », « des shorts
  sortent ou sont liquidés » ou « des shorts sont liquidés » (Gauthier, 22/11/2026).
- **Achat spot ≠ nouveau long.** Le spot est sans levier et sans OI : un achat spot n'ouvre aucune
  position mesurée par l'OI. Il peut être (1) une **vraie demande** d'investisseurs (sans levier, non
  liquidable : la plus saine), (2) un **arbitrage / couverture** (achat spot + short perp, souvent
  quand le funding est positif) : neutre, et qui fait *monter* l'OI perp sans demande directionnelle,
  (3) des teneurs de marché. Nos données ne les séparent pas : le dire, et regarder funding + OI
  avant de parler de « demande ».

## 4 · Tierces (CVD, funding, L/S, liquidations)

- **Lire ensemble `absorption` + `delta_z` + `clv` quand ils se contredisent** : le signe d'`absorption`
  dit qui gagne, le signe de `delta_z` dit quel côté était agressif. Cas utiles :
  - `delta_z < 0` (vente agressive) + `clv` haut + `absorption > 0` = **la demande absorbe l'offre**
    (haussier). Ex. BTC H2 03/11 04:00 : dz −3.53, abs +1.28, clôture mid-haute à 76,5k = support
    défendu par absorption.
  - `delta_z > 0` (achat agressif) + `clv` bas + `absorption > 0` = **l'offre absorbe la demande**
    (baissier). Ex. BTC H2 02/11 16:00 : dz +2.54, abs +1.22, clôture basse à ~78k = offre au plafond
    du rebond.
- **Le % long de la foule est un tell de RISQUE à seuils :** ~55 % long = équilibré/neutre
  (BTC 03/10) ; **70-73 % long = encombré** → risque baissier latent même quand l'absorption est
  constructive (VELVET 73 % le 23/08 ; BTC 71 % le 03/11). Un book très long au-dessus d'un support
  = carburant d'un flush si le support casse. À relater comme fragilité, jamais à gommer.
- **CVD indisponible hors Binance (delta taker = klines Binance).** Pour un alt pris sur gate/mexc
  (VELVET) ou pour l'or : pas de CVD → VSA pur côté flux, même si l'OI Coinalyze, lui, existe pour
  certains alts. Ne pas confondre « OI dispo » et « CVD dispo ».
- **Quand une tierce ne revient pas (funding vide, OI partiel), le dire, ne pas inventer.** Observé
  (funding vide sur un fetch BTC) : on note l'indisponibilité et on s'appuie sur le reste.

## 5 · Étiquetage des événements

- **« Back-up profond » est un abus de langage.** Un back-up (BUEC) est **peu profond par
  construction** et **présuppose un SOS/JAC accompli** : il teste une cassure *qui a eu lieu*. Sans
  franchissement tenu, parler de « back-up » est prématuré — c'est une simple réaction. Un repli qui
  ré-entre dans la plage = cassure échouée (upthrust), pas un back-up. (Corrigé en séance ; détaillé
  dans `memo_tests_co.html` §3.2 LPS vs BUEC.)
- **Distinguer trois comportements au même niveau de résistance** (grille MECE complète dans
  `memo_comportement_resistance.html`) : rejet actif (offre agressive, pas de dépassement), absorption
  passive (mur/iceberg, gros volume spread étroit), faux franchissement/upthrust (dépasse puis
  clôture dessous). Ne pas les appeler tous « rejet ».
- **Un événement local (H1/15m) a son propre schéma complet qui n'est qu'un point sur la TF
  supérieure** (fractal, déjà dans CLAUDE.md). Nuance pratique vérifiée : le « rejet 87k » lu en H4
  le 02/10 était, en 15m/H1, une **micro-distribution entière** (micro-BC/upthrust + SOW). Toujours
  pouvoir descendre d'une TF pour confirmer la micro-structure d'un événement HTF.

## 6 · Niveaux

- **Un niveau n'est pas une ligne mais une bande** (étagère de clôtures/opens + lows de réaction
  répétés). Ex. BTC 62 272 : défini par la shelf 08/07 (clôture/open 62 278) + clôtures répétées
  62 210/62 288/62 300, confirmé par un low exact 62 272 qui rebondit. Citer l'origine (quel
  événement/shelf) et traiter comme une zone ±30 pts.
- **Critère de confirmation = clôture de la TF d'analyse, pas la mèche.** Exiger la clôture H4 (ou la
  TF analysée) sous/au-dessus d'un niveau filtre les chasses de stops ; une mèche qui perce puis
  reclôture du bon côté = balayage, pas cassure. Compromis assumé : robustesse contre réactivité
  (pour une gestion serrée, surveiller la clôture d'une TF inférieure). Ex. BTC 62 272 percé en mèche
  (low 62 164) puis reclôturé au-dessus = niveau tenu en clôture.

## 7 · Format de sortie

- **Analyses macro HTF (3D, hebdo) = VSA pur, 2 panneaux `figsize=(17,12.5)`, marqueurs sur les
  événements de CYCLE** (top de cycle, SC/crash, spring du bas, SOS breakout, markup high, lower
  high). Niveaux = bornes de cycle (top, zone de distribution précédente, base/bas de cycle, creek).
  OI/CVD omis à ces TF (cf. §3). Modèle suivi pour BTC 3D et 1W.
- **Marqueurs d'événements : heure de Paris étiquetée UTC** (`clock.wall_index`, CET l'hiver, CEST
  l'été), jamais `+01:00`/`+02:00`. Rappel critique de CLAUDE.md, source de bug récurrent dans les
  scripts ad hoc — vérifié à chaque graphe.
- **Suivi vs analyse de séquence :** une mise à jour (« mets à jour analyse btc ») = graphe rafraîchi
  + lecture focalisée (ce qui a changé, niveaux, biais), **sans dérouler les 5 sections ni re-livrer
  le mémo**. Le format lourd est réservé aux analyses de séquence. (CLAUDE.md distingue les deux ;
  nuance : une « mise à jour » mérite quand même un graphe à jour, pas qu'un paragraphe.)
- **Index cliquable des mémos ≠ les mémos eux-mêmes.** Les Artifacts publiés sont des instantanés
  figés : modifier le repo ne les met pas à jour. Pour synchroniser, republier l'Artifact (même
  chemin de fichier dans la même session = URL conservée ; sinon passer l'URL existante). Préférence
  Gauthier : garder l'URL stable.

## 8 · Erreurs passées à ne pas refaire

- **Vérifier l'ISSUE d'un exemple Wyckoff, pas seulement la forme de la barre.** Les premiers
  exemples du mémo résistance étaient faux parce que la détection validait la forme mais pas le
  résultat. Corrections (séance mémo V8) : un **BUEC** doit être une séquence continue
  cassure→back-up immédiat→continuation (le retest de 06/07 appariait un *autre* markup plus tard —
  faux) ; un **sommet d'épuisement** doit *réellement se retourner* (le HH du 19/07 est reparti à la
  hausse — faux, remplacé par 01/07 06:00) ; une **cassure ratée** doit *réellement échouer*
  (12/07 16:00 repasse sous le niveau — bon) ; une **distribution étalée** doit avoir des hauts
  *déclinants* (14-17/07 faisait un higher high le 15/07 — faux ; vrai triple-lower-high = 06→13/07) ;
  une **absorption** doit être *au plafond*, pas en milieu de baisse (corrigé vers 14/07 18:00).
- **Ne pas importer la grammaire d'accumulation dans un cadre classé distribution** (SC/AR vs
  BC/AR — détaillé dans CLAUDE.md « AR/ST ancrés sur le climax »). Rappel car facile à refaire sous
  pression.
- **Ne pas affirmer une « asymétrie structurelle » de la formule d'absorption :** elle est prouvée
  symétrique (test miroir 1e-13) ; un désaccord per-barre vs `absorption_w` vient du *contexte de
  marché* (rallyes plus directionnels que les baisses), pas d'un bug de signe. (Déjà dans CLAUDE.md ;
  listé ici car c'était une affirmation fausse corrigée en séance.)
- **Ne pas étiqueter l'accumulation sans la gagner.** Une base sur apathie (volume ET OI qui
  drainent) n'est PAS une accumulation tant qu'aucune demande fraîche ne se construit. Ex. VELVET
  23/08 : SC + higher lows mais OI −25 % (26,5M→20M) + 73 % long = base ambiguë à biais baissier, pas
  une accumulation propre.

## 9 · Questions restées ouvertes

- **« Hausse menée par le spot = plus durable » : non confirmé par la mesure.** `CLAUDE.md` pose
  cette règle ; l'étude OI (BTC H1, 84 jours, `research/oi_limits.md` §4) ne sépare pas les
  hausses menées par le spot (n = 110) de celles menées par le perp (n = 126) sur la continuation
  à 12 h, et ni l'un ni l'autre delta ne corrèle au rendement futur (|r| ≤ 0,06). Le mécanisme
  reste valable (une position spot n'est pas liquidable, donc elle ne se rétracte pas pour une
  raison mécanique) : la règle est conservée comme **qualification de l'engagement**, pas comme
  signal de durée. À rejouer sur un régime haussier et sur un second actif avant de trancher.

- **Seuil de filtrage week-end pour les perps d'actifs non-24/7.** Pour l'or, CLAUDE.md impose de
  filtrer Sam/Dim (volume week-end ~11 % de la semaine). Pour le perp pétrole MEXC (UKOIL), le volume
  week-end était ~58 % de la semaine → choix fait de **ne pas** filtrer (instrument réellement actif
  24/7) mais caveat posé (le Brent sous-jacent ferme → gap possible au lundi). Seuil exact à partir
  duquel on filtre : non tranché.
- **Ré-vérification des exemples datés du `memo_tests_co.html` §7** (ex. BTC shakeout 57 800 du
  01/07) : repris de la version uploadée par Gauthier, **non re-vérifiés sur données** — à croiser si
  on veut les durcir.
- **CVD pour les alts/or :** proxy spot indisponible hors Binance. Piste ouverte : un CVD agrégé
  multi-exchange via une autre source, non implémenté.
