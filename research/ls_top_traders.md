# Le ratio long/short des « top traders » — ce qu'il dit, ce qu'il ne dit pas

Rejouer : `python -m screener.ls_study --what all`
Code : `screener/ls_study.py` (mesures), `screener/positioning.py` (lecture),
`data.fetch_binance_ls_archive` / `data.fetch_okx_top_trader_ratio` (données).

**Question posée** (Gauthier, 05/12/2026) : comment les baleines se positionnent-elles au
cours d'une accumulation, et peut-on en tirer un tell directionnel ?

**Réponse courte.** Le ratio des top traders ne montre **aucune baleine en train d'accumuler
au creux** : sa part nette longue est à son **minimum** au plancher et se reconstruit *pendant*
le markup — il est pro-cyclique, pas anticipateur. Le seul tell directionnel qui survive à un
protocole sévère ne vient pas des baleines mais de la **foule**, et seulement **dans une plage** :
la variation du ratio de comptes *corrigée du mouvement du prix*, sur un horizon de ~3 jours
(écart +2,0 % entre tercile haut et tercile bas, 6 actifs sur 6, p < 0,001). Les trois quarts
de la valeur de cette étude sont dans les « ce que ça ne dit pas » (§6).

## Méthode

- **Données** : archive publique Binance `data.binance.vision`, fichiers *metrics* (1 ligne /
  5 min) et bougies perp USDⓂ. Du 01/12/2023 au 04/12/2026 : 316 000 lignes 5 min et 26 390
  bougies 1h **par actif**, sur **BTC, ETH, SOL, XRP, BNB, DOGE**. Aucune clé API.
- **Protocole** : échantillons **non chevauchants** (une barre tous les `h`), bootstrap par
  **blocs de dates partagés par les 6 actifs** (6 cryptos ne sont pas 6 échantillons
  indépendants : le bootstrap retire des dates, pas des lignes), cohérence exigée **actif par
  actif** et **sous-période par sous-période**. Les β de correction du prix sont estimés sur
  une fenêtre **passée** de 90 jours puis **décalés** de 24 barres : aucun lookahead.
- **Multiplicité** : une cinquantaine de combinaisons (variable × régime × horizon) ont été
  essayées. Un p = 0,03 isolé dans ce lot ne vaut rien ; seules sont rapportées comme tells
  les lignes qui tiennent aussi en cohérence 6/6 et 4/4 sous-périodes.

## 0. Le piège d'entrée : ce que le repo appelait « le ratio L/S »

Quatre séries distinctes existent côté Binance, dans le même fichier d'archive :

| série (archive) | nom maison | ce qu'elle compte |
|---|---|---|
| `count_long_short_ratio` | `all_accounts` | **comptes** nets longs / nets shorts, **tout le monde**, 1 compte = 1 voix |
| `count_toptrader_long_short_ratio` | `top_accounts` | idem, mais **top 20 % par solde de marge** |
| `sum_toptrader_long_short_ratio` | `top_positions` | **positions** du top 20 %, pondérées par le **notionnel** |
| `sum_taker_long_short_vol_ratio` | `taker_ratio` | volume **taker** acheteur / vendeur (flux, pas positionnement) |

Deux vérifications ont changé la lecture :

- **`fetch_long_short_ratio` (Coinalyze) = `all_accounts`, c'est-à-dire la FOULE.** Sur 378
  barres 1h communes, écart moyen absolu **0,0004** avec le relevé d'archive, contre 0,07 pour
  tout autre alignement. Ce n'était donc jamais une donnée de baleines, et le ratio de comptes
  du top 20 % n'en est pas une non plus (§1).
- **L'horodatage est un instantané pris à l'OUVERTURE de la barre.** Écart moyen entre
  Coinalyze[T] et le relevé 5 min d'archive : **0,00040 à T**, 0,0103 à T−5 min, 0,0152 à
  T+5 min, 0,0717 à T+55 min. Conséquence pratique : le Δ *pendant* la barre T s'écrit
  `ratio[T+1] − ratio[T]`, pas `ratio[T] − ratio[T−1]`. Lire « le ratio de la bougie du spring »
  sans ce décalage, c'est lire l'état **avant** le spring.

Les top traders ne sont **pas disponibles en live** ici : `fapi.binance.com` répond 451
(géo-blocage) et l'archive a ~1 jour de retard. Il reste OKX (`fetch_okx_top_trader_ratio`,
~100 points) — mais voir §6 sur ce que cette substitution coûte.

## 1. Il n'y a que **deux** axes indépendants, pas quatre

Corrélations sur 3 ans, barres 1h (`--what axes`) :

| actif | niveau topA~allA | variation topA~allA | niveau topP~allA | variation topP~allA |
|---|---|---|---|---|
| BTC | 0,980 | 0,892 | 0,289 | 0,091 |
| ETH | 0,898 | 0,875 | 0,329 | 0,011 |
| SOL | 0,961 | 0,882 | 0,129 | −0,023 |
| XRP | 0,932 | 0,886 | 0,464 | 0,095 |
| BNB | 0,826 | 0,845 | 0,257 | −0,011 |
| DOGE | 0,852 | 0,900 | 0,494 | 0,202 |

**Le ratio de comptes du top 20 % est la même série que celui de la foule** (0,83 à 0,98 en
niveau, 0,85 à 0,90 en variation). Regarder « les comptes des top traders » plutôt que le ratio
global n'apprend rien : les gros comptes sont, *en nombre*, positionnés comme tout le monde.
La seule série réellement distincte est **`top_positions`** (le notionnel), avec 0,00–0,20 de
corrélation en variation. D'où : un seul axe « comptes », un seul axe « positions ».

## 2. Le ratio de comptes est en grande partie un **miroir du prix récent**

β et R² de la variation 24 h du ratio sur la variation 24 h du prix (`--what miroir`) :

| actif | β comptes (tous) | R² | β comptes (top 20 %) | R² | β positions (top 20 %) | R² |
|---|---|---|---|---|---|---|
| BTC | −6,01 | 0,484 | −5,69 | 0,512 | −0,49 | 0,034 |
| ETH | −3,49 | 0,379 | −3,79 | 0,414 | +0,14 | 0,004 |
| SOL | −3,02 | 0,409 | −2,56 | 0,391 | +0,20 | 0,013 |
| XRP | −1,45 | 0,224 | −1,36 | 0,168 | +0,35 | 0,020 |
| BNB | −2,68 | 0,305 | −2,59 | 0,291 | +0,40 | 0,030 |
| DOGE | −1,22 | 0,163 | −1,06 | 0,097 | +0,23 | 0,009 |

Jusqu'à **la moitié de la variance** du ratio de comptes est le prix des 24 dernières heures,
avec le signe négatif partout : **les comptes achètent les replis et vendent les hausses,
mécaniquement.** Dire « le ratio L/S monte » revient donc le plus souvent à dire « le prix vient
de baisser » — ce n'est pas un vote, c'est un reflet. Toute lecture doit d'abord retirer cette
part (`positioning.price_adjusted_change`).

`top_positions`, au contraire, est **orthogonal au prix** (R² ≤ 0,034) et de signe **positif**
sur 5 actifs sur 6 : le notionnel des gros comptes **suit** la tendance au lieu de la contrarier.

## 3. Aucun pouvoir directionnel inconditionnel

IC de Spearman du niveau (z glissant 30 j) contre le rendement futur, échantillons non
chevauchants (`--what ic`) : |IC| reste sous 0,05 presque partout, et **le signe change d'un
actif à l'autre** — `top_positions` à 168 h : −0,034 (BTC), −0,110 (ETH), **+0,082** (SOL),
−0,027 (XRP), +0,014 (BNB), −0,000 (DOGE). Il n'y a pas de « ratio haut = baissier » stable.
Toute lecture directionnelle du ratio **nu** est du bruit.

## 4. Comment les baleines se positionnent autour d'un creux — la réponse mesurée

Profil moyen en z (fenêtre 30 j), **101 creux majeurs** et **98 sommets majeurs** (extrême d'une
fenêtre centrée de ±21 jours, espacés d'au moins 21 jours), 6 actifs (`--what pivots`) :

| jour vs creux | prix | z positions top 20 % | z comptes (foule) | z OI coin | z taker |
|---|---|---|---|---|---|
| −14 | 1,221 | +0,229 | +0,168 | +0,100 | −0,129 |
| −7 | 1,196 | −0,007 | +0,482 | +0,030 | −0,039 |
| −3 | 1,165 | +0,003 | +0,424 | +0,163 | −0,013 |
| −1 | 1,115 | −0,245 | **+0,820** | +0,163 | −0,340 |
| **0 (creux)** | 1,000 | **−0,611** | +0,656 | +0,281 | **−0,688** |
| +1 | 1,074 | −0,780 | −0,269 | −0,338 | −0,169 |
| +3 | 1,108 | −0,455 | −0,591 | −0,209 | +0,093 |
| +7 | 1,137 | −0,102 | −0,517 | +0,094 | −0,155 |
| +14 | 1,175 | +0,115 | −0,573 | +0,507 | +0,015 |

| jour vs sommet | prix | z positions top 20 % | z comptes (foule) | z OI coin |
|---|---|---|---|---|
| −7 | 0,856 | +0,139 | −0,100 | +0,085 |
| −3 | 0,897 | +0,607 | −0,497 | +0,689 |
| −1 | 0,934 | +0,338 | −0,824 | +1,028 |
| **0 (sommet)** | 1,000 | +0,428 | **−1,486** | **+1,724** |
| +3 | 0,922 | +0,401 | +0,542 | +0,051 |
| +14 | 0,867 | −0,351 | +0,537 | −0,265 |

Lecture, et c'est le cœur de la réponse :

- **Les positions des top traders sont PRO-CYCLIQUES.** Leur part nette longue est au plus
  **bas au creux** (−0,61 σ, minimum à +1 jour) et au plus **haut au sommet** (+0,43 à +0,63 σ,
  pic 3 jours avant). En agrégat, le top 20 % de Binance **se déleste dans le markdown et se
  recharge pendant le markup** : la « baleine qui accumule discrètement dans la plage » n'est
  pas visible dans cette mesure. Chercher l'accumulation en regardant monter ce ratio, c'est
  regarder un indicateur qui monte **après** que le prix est parti.
- **La foule est CONTRA-CYCLIQUE et à contretemps.** Son ratio de comptes culmine **juste avant
  le creux** (+0,82 σ à J−1 : un maximum de comptes longs *au plancher*) puis s'effondre pendant
  la hausse (−0,52 à −0,57 σ) ; au sommet il est à **−1,49 σ** (un maximum de comptes shorts
  *au plafond*) avant de remonter dans la baisse. C'est l'image de manuel — et c'est elle, pas
  le ratio des baleines, qui marque les extrêmes.
- **L'OI coin et le taker signent le climax**, comme attendu en VSA : OI au plus haut au sommet
  (+1,72 σ) et taker nettement vendeur au creux (−0,69 σ) — vente agressive dans le plancher.

**Mais ce profil moyen ne se transforme pas en filtre.** Comparaison des 57 creux suivis d'un
markup > 15 % en 21 jours aux 44 creux mous, sur des variables lues **avant** le creux
(variation du z sur 7 jours), permutation groupée par semaine de date :

| variable (7 j avant le creux) | creux → markup | creux mou | écart | p | cohérence |
|---|---|---|---|---|---|
| comptes (foule) | +0,572 | +0,020 | +0,552 | 0,183 | 5/6 |
| positions top 20 % | −0,263 | −0,816 | +0,553 | 0,117 | 4/6 |
| OI coin | +0,067 | +0,557 | −0,490 | 0,358 | 1/6 (signe −) |
| taker | −0,869 | −0,447 | −0,422 | 0,108 | **6/6** |

Les quatre pointent dans le sens attendu — un bon creux est un creux où **la foule s'allonge
beaucoup**, où **les baleines coupent peu**, où **l'OI n'a pas gonflé** (moins de levier à
dénouer) et où **la vente agressive est la plus forte** (capitulation). Aucune n'est
significative sur 101 épisodes. À citer comme **faisceau**, jamais comme règle.

## 5. Le seul tell qui survit au protocole

Horizon 72 h (3 jours en 1h), tercile haut − tercile bas du rendement futur (`--what tell`).
« Plage » = (haut − bas)/milieu ≤ 8 % sur 120 barres.

| régime | variable | n | écart | IC 95 % | p | haut (hit) | bas (hit) | cohérence |
|---|---|---|---|---|---|---|---|---|
| plage | **comptes corrigés du prix** | 626 | **+2,04 %** | [+0,74 ; +3,52] | **0,000** | +1,22 % (53,5 %) | −0,82 % (39,6 %) | **6/6** |
| plage | comptes, variation brute | 626 | +1,85 % | [+0,61 ; +3,31] | 0,001 | +1,00 % (55,9 %) | −0,85 % (41,1 %) | 6/6 |
| plage | positions top 20 %, corrigées | 626 | +0,12 % | [−0,55 ; +0,95] | 0,663 | — | — | 4/6 |
| plage | positions top 20 %, brutes | 626 | +0,17 % | [−0,50 ; +1,03] | 0,556 | — | — | 4/6 |
| plage | momentum nu (prix 24 h) | 626 | −1,45 % | [−3,18 ; −0,19] | 0,030 | −0,52 % (42,7 %) | +0,93 % (56,0 %) | 6/6 |
| hors plage | comptes corrigés du prix | 1516 | +0,41 % | [−0,92 ; +1,80] | 0,540 | — | — | 4/6 |
| hors plage | positions top 20 % | 1516 | +0,74 % | [−0,24 ; +1,70] | 0,130 | — | — | 4/6 |

Contrôle croisé du momentum, **dans la plage** :

| variable | écart | IC 95 % | p | cohérence |
|---|---|---|---|---|
| comptes corrigés **à momentum retiré** | +1,74 % | [+0,38 ; +3,30] | 0,013 | **6/6** |
| momentum **à ratio retiré** | −0,13 % | [−1,44 ; +1,06] | 0,764 | 4/6 |

Le ratio **absorbe** le signal de retour à la moyenne du prix et en ajoute : une fois le ratio
pris en compte, le momentum nu ne dit plus rien ; l'inverse est faux. Stabilité par
sous-période (variation brute des comptes, plages, 72 h) : **+1,10 % / +1,93 % / +1,81 % /
+1,53 %** sur 2023-12→2024-11, 2024-12→2025-07, 2025-08→2026-05, 2026-06→2026-12 — même signe
partout.

**Énoncé du tell, tel qu'il doit être lu :**

> Dans une plage, quand le ratio de comptes s'est allongé **plus** que la baisse du prix ne
> l'explique (résidu dans le tercile haut), les 3 jours suivants ont penché à la hausse
> (+1,2 % en moyenne, 54 % de barres positives) ; quand les comptes se sont délestés ou
> retournés short **plus** que le prix ne l'explique, ils ont penché à la baisse (−0,8 %,
> 40 % de barres positives). Hors plage : rien. Côté baleines : rien.

Deux précisions qui en limitent l'usage : (a) l'amplitude (±1 % sur 3 jours) est **petite devant
la volatilité** de ces actifs — c'est un poids dans la balance, pas un déclencheur ; (b) le tell
porte sur le **rendement à 3 jours**, pas sur le sens de la **cassure** de la plage : testé sur
157 plages BTC, le même résidu prédisait la borne cassée la première dans le sens *inverse*
(52,9 % de sorties par le haut dans le tercile « foule qui vend » contre 43,1 % dans le tercile
« foule qui achète ») tout en gardant le bon signe sur le rendement. Ne jamais le présenter
comme un pronostic de résolution de plage.

### 5 bis. Le tell en 4h, et ce qui ne se reproduit pas

Même protocole sur des barres **4h**, avec la porte de plage ramenée à la **même fenêtre
calendaire** (30 barres = 5 jours ; avec 120 barres 4h, soit 20 jours, il ne reste que 14
épisodes non chevauchants — la porte ne sélectionne plus rien) :

| 4h, plage, horizon 72 h | n | écart | IC 95 % | p | cohérence |
|---|---|---|---|---|---|
| comptes, variation brute | 628 | +1,59 % | [+0,45 ; +3,16] | 0,004 | **6/6** |
| comptes corrigés du prix | 628 | +1,36 % | [+0,18 ; +2,79] | 0,018 | **6/6** |
| positions top 20 % | 628 | −0,02 % | [−0,92 ; +0,92] | 0,913 | 4/6 |
| momentum nu | 628 | −1,48 % | [−3,11 ; −0,21] | 0,020 | 6/6 |

Le tell **se reproduit** à une deuxième TF, et les baleines n'y disent toujours rien. En
revanche le **contrôle du momentum ne se reproduit pas** : en 4h, `comptes | momentum` donne
+0,79 % (p = 0,216, mais 6/6 actifs) et `momentum | comptes` −0,85 % (p = 0,171, 5/6) — les deux
survivent à moitié, aucun n'écrase l'autre. Autrement dit, la part du tell qui est **vraiment
distincte du retour à la moyenne du prix** n'est démontrée **qu'en 1h**. À 4h, on peut
raisonnablement considérer que l'on lit la même chose sous deux habillages.

**Une piste qui revient sans jamais conclure** : la variation du ratio de **positions** du top
20 % contre le rendement à **7 jours** est négative (contrarienne) dans toutes les coupes
essayées — 4h en plage −1,70 % (p = 0,19, 5/6), 4h hors plage −2,06 % (p = 0,19, 5/6), 1h
unconditionnel −2,32 % (p = 0,085, 4/4 sous-périodes de même signe). Même signe partout, jamais
significatif. Soit l'effet est réel et petit, soit c'est la même coupe recomptée. À ne pas
utiliser en l'état ; à re-tester si l'échantillon s'allonge.

## 6. Ce que ça ne dit pas

1. **Ce ne sont pas « les baleines du marché », c'est la cohorte d'une bourse.** Sur 94 barres
   4h communes, le ratio de **positions** des top traders OKX et celui de Binance sont
   corrélés **−0,33 en niveau et +0,06 en variation**, avec les deux cohortes **du côté
   opposé** : OKX 0,91 (net short) contre Binance 1,93 (net long) sur la même quinzaine.
   OKX n'est donc **pas** un substitut live de Binance, et « les baleines sont longues » est
   une phrase qui n'a pas de sens sans nommer la bourse.
2. **Ce n'est pas un montant.** `top_positions` est un rapport de pourcentages : si les deux
   côtés doublent, il ne bouge pas. Pour raisonner en exposition, multiplier la part nette par
   l'OI **en coin** (`positioning.net_exposure`) — et même là, la part de l'OI détenue par le
   top 20 % est inconnue, donc c'est un proxy de *variation*, pas un niveau.
3. **L'écart « positions vs comptes » du top 20 % ne porte pas ce qu'on lui prête.** La lecture
   courante (p. ex. CoinStats) veut qu'un écart entre les deux signale que *les plus gros* du top
   tier ne pensent pas comme les autres. Testé (`top_gap` = log positions − log comptes, niveau et
   variation, tous régimes et horizons) : rien de significatif, et cet écart est lui aussi à ~50 %
   un miroir du prix (β +5,2 de sa variation 24 h sur celle du prix, R² 0,49) — puisque le terme
   « comptes » l'est et que le terme « positions » ne l'est pas, la différence hérite du miroir.
4. **Ce n'est pas du pari directionnel pur.** Rien ne sépare, dans la donnée, un directionnel
   d'une couverture, d'un cash-and-carry (spot long + perp short, fréquent quand le funding est
   positif) ou d'un teneur de marché. Un « top trader » peut être net short parce qu'il est long
   spot ailleurs. Les documents de Binance définissent la cohorte (top 20 % par solde de marge)
   et la formule, rien de plus.
5. **Le niveau n'est pas comparable d'un régime à l'autre.** Moyenne trimestrielle du ratio de
   comptes BTC : de **0,88 (47 % long)** à **2,28 (69 % long)** selon le trimestre. Un seuil
   absolu type « 70 % long = encombré » se déclenche en permanence dans un régime et jamais dans
   l'autre → percentile glissant obligatoire.
6. **Les comptes ne disent pas qui agresse.** Le ratio est un état de positions ; le flux
   agressif est le CVD / `taker_ratio`, et le *volume ouvert* est l'OI. Trois mesures
   différentes : ne pas faire dire à l'une ce que mesure l'autre.
7. **Le croisement avec l'OI ne départage pas** le canal du tell : dans la plage, « comptes plus
   longs / OI en repli » (des shorts sortent, +0,56 %) et « comptes plus longs / OI en hausse »
   (longs neufs, +0,85 %) donnent le même signe. L'explication par la sortie de shorts est donc
   séduisante mais **non prouvée** par ces données.
8. **Aucune littérature vérifiable** n'a été trouvée sur le pouvoir prédictif de ces séries
   (recherches du 05/12/2026) : les pages trouvées citent le ratio sans jamais le tester. Ce qui
   s'y dit et qui est **compatible** avec la mesure : la cohorte est bien le top 20 % par solde de
   marge, le ratio de comptes compte une voix par compte, le ratio de positions pondère par la
   taille ouverte (donc quelques gros livres peuvent le déplacer), et « les ratios montrent où sont
   les positions à levier, pas qui aura raison ». Ce qui s'y dit et que la mesure **ne soutient
   pas** : l'écart positions/comptes comme désaccord des plus gros (§6.3), et la lecture
   contrarienne des extrêmes comme outil de *timing* (§3 : IC < 0,05 et de signe instable). Les
   chiffres ci-dessus ne s'appuient donc sur aucun travail externe — ils sont à prendre pour ce
   qu'ils sont : une mesure maison, sur 3 ans et 6 actifs.

## 7. Ce qui a changé dans le code

- `data._metrics_archive_frame` / `fetch_binance_ls_archive` — les 4 séries de l'archive
  (un seul téléchargement sert l'OI *et* les ratios ; cache inchangé).
- `data.fetch_binance_klines_archive` — bougies perp historiques + `taker_buy_base`
  (profondeur que ccxt ne donne pas, et delta perp sans quota Coinalyze).
- `data.fetch_okx_top_trader_ratio` — seule source live de top traders, avec sa limite (§6.1)
  écrite dans la docstring.
- `data.fetch_long_short_ratio` — docstring corrigée : c'est **la foule**, horodatée à
  **l'ouverture** de la barre, niveau non comparable entre régimes.
- `screener/positioning.py` — `net_share`, `net_exposure`, `crowding` (percentile glissant au
  lieu du seuil absolu), `price_adjusted_change` (β passé, décalé), `range_gate`,
  `read_positioning` (verdict froid : confirme / affaiblit / rien d'exploitable).
- `screener/ls_study.py` — l'étude rejouable ; `tests/test_positioning.py` — tests synthétiques.

## 8. Limites de l'étude

- **3 ans, 6 actifs très corrélés.** Le bootstrap par blocs de dates en tient compte, mais
  l'échantillon effectif reste de l'ordre de 2 à 3 fois BTC seul, pas de 6.
- **L'archive a ~1 jour de retard** : tout ce qui concerne `top_positions` est de la donnée
  d'étude. En live il n'y a que la foule (Coinalyze) et une autre cohorte (OKX).
- **Les pivots du §4 sont définis sur fenêtre centrée** (donc avec le futur) : le profil est
  **descriptif**. Seul le §4ter, qui n'utilise que l'avant-creux, est un test — et il n'est pas
  significatif.
- **Deux TF testées (1h, 4h), un seul horizon retenu (72 h).** Les horizons 4 h à 24 h ne donnent
  rien, 168 h non plus (tout s'évanouit : p > 0,2). La **séparation du momentum** n'est démontrée
  qu'en 1h (§5 bis).
- **La porte de plage est un paramètre, pas une loi** : « ≤ 8 % de largeur sur ~5 jours ». Elle
  doit être exprimée en jours et traduite en barres selon la TF (120 en 1h, 30 en 4h, 15 en 8h) ;
  mal calibrée, elle ne sélectionne plus rien.
