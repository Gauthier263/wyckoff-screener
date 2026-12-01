# Les séquences de build d'Open Interest, mesurées — et ce qu'elles ne disent pas

Question posée : repérer une **séquence de plusieurs bougies d'OI haussières** qui amène
ensuite à un markup, ou au moins à un mouvement plus conséquent, et savoir distinguer les
séquences qui révèlent une **intention** de celles qui ne sont que du bruit.

Réponse courte : **la séquence d'OI, à elle seule, ne prédit rien.** Ce qui prédit
l'amplitude, c'est la **compression du prix** pendant la construction ; l'état de l'OI
*qualifie* cette compression, avec un effet réel mais modeste (+6 à +9 points), et son usage
le plus fiable est **négatif** (un OI qui se vide annonce de petits mouvements). La direction
se lit à la **position de la clôture dans la zone**, pas à l'OI. Et **aucun protocole de
trading mécanique testé n'a d'espérance positive** nette de frais.

Mesuré avec `screener/oi_build.py`, `screener/oi_backtest.py` et `screener/oi_scan.py`.

## Les données

L'API gratuite Coinalyze ne remonte qu'à ~10 jours, ce qui interdit tout backtest. Tout est
donc construit sur l'**archive publique `data.binance.vision`** (`screener/oi_history.py`),
non géo-bloquée et sans clé :

| source | contenu | profondeur |
|---|---|---|
| `daily/metrics/BTCUSDT` (pas 5 min) | `sum_open_interest` (**OI en COIN**), `sum_open_interest_value` (USD), L/S des comptes et des positions du **top 20 %**, L/S de **tous** les comptes, ratio taker | depuis **2020-09-01** (2020-08-31 → 404) |
| `monthly|daily/klines/BTCUSDT/<tf>` | prix **perp**, volume, `taker_buy_volume` (→ delta perp) | depuis 2020-01 |
| `monthly/fundingRate/BTCUSDT` | funding réalisé (8 h) | depuis 2020-01 |

Soit **54 035 barres 1 h** (2020-09-03 → 2026-11-30), OI présent sur 99.9 % d'entre elles.
L'OI est lu **en coin** : en USD il conflate positions et prix, et donne un faux signal
précisément quand le prix bouge. La croissance séculaire de l'OI (≈ 35 k BTC en 2021 →
≈ 95 k en 2026) interdit tout seuil absolu : tout est en pourcentage et normalisé par une
distribution glissante.

## Le cadre : ce qu'un ΔOI > 0 dit et ne dit pas

L'OI ne monte que si un acheteur **et** un vendeur ouvrent tous les deux. Un OI croissant est
donc **du risque net nouveau**, et strictement rien sur la direction : pour chaque long neuf
il y a un short neuf. Ce qui le rend exploitable est ailleurs.

**Chaque position à levier est un ordre au marché futur** — un TP, un stop ou une
liquidation. Un OI qui se construit dans une **zone de prix étroite** empile les positions à
un prix moyen connu, donc leurs liquidations aussi. La build charge le carburant ; la
direction est décidée par le camp dont le carburant s'allume. C'est pourquoi le bon
dénominateur de toute mesure n'est pas l'ATR mais la **hauteur de la zone de build** : c'est
le risque réel d'un trade, et « le mouvement part-il ? » se mesure en largeurs de zone.

Ce qui **n'est pas** de l'intention, et qu'il faut écarter :

- l'**OI en USD** (cf. ci-dessus) ;
- la **dérive d'OI à volume anémique** (week-end, fêtes) — ce n'est pas une campagne ;
- le ***basis trade* delta-neutre** : une part significative de l'OI est couverte, non
  directionnelle. Croissance lente, indifférente au prix. Sur Binance seul, on ne peut pas
  l'isoler proprement — **limite assumée de l'étude** ;
- le **churn** : autant d'ouvertures que de fermetures dans la fenêtre. D'où la mesure
  `giveback` = part du flux d'OI de la fenêtre qui a été rendue (0 = empilement tenu).

La littérature consultée va dans le même sens : l'OI de Binance est majoritairement du
positionnement spéculatif retail, celui du CME de la couverture et du basis ; et le funding
**suit** le prix plutôt qu'il ne le précède, donc il mesure l'encombrement, pas l'intention.

## Les corrections de méthode qui ont changé les résultats

Comme pour `research/structure_rules.md`, la première version de cette étude donnait des
chiffres flatteurs et faux. Dans l'ordre d'importance :

1. **Observations chevauchantes.** Les mesures échantillonnaient **chaque barre** avec un
   horizon de 24 : deux observations voisines partagent 23 barres de futur sur 24. Un
   « n = 8 314 » valait ~350 observations réelles. Le pas vaut désormais l'horizon, et chaque
   taux porte son intervalle de **Wilson** calculé sur le n réel. **C'est cette correction qui
   a tué l'effet du funding** (voir plus bas).
2. **Amplitude mesurée en ATR alors qu'on conditionnait sur la contraction de l'ATR.** Un ATR
   rapide déprimé gonfle mécaniquement toute excursion exprimée en ATR : le « ×1.25 » de la
   première version était un artefact. Tout est désormais en **largeurs de zone**.
3. **Table de direction calculée tous régimes confondus.** Elle donnait ~77 % « des deux
   côtés », parce que dans une zone large en tendance l'excursion adverse est **négative** (le
   prix ne revient jamais à la borne opposée) : de la continuation triviale, pas une
   information sur la résolution d'un coil. Les régimes sont maintenant séparés.
4. **Test annuel mal spécifié.** Je comparais « clôture haute » à « clôture basse » sur le
   taux de réussite *du camp qui contrôle* — deux quantités quasi égales par construction,
   d'où un « 4/7 » dénué de sens. Le bon test est : ce taux dépasse-t-il 50 % dans chaque
   bucket, chaque année ? (Réponse : 7/7.)
5. **Un paramètre décidait de l'existence d'une colonne.** `oi_hh` n'était calculée que si
   `oi_high_lb > 0` ; un backtest qui réutilisait des features calculées avec d'autres
   paramètres filtrait alors sur des `NaN` et renvoyait « 0 trade » **en silence**.

Trois bugs de données ont aussi été corrigés au passage :

- **Coinalyze ne sert pas le 8 h** (`8hour` → 400) et `data.py` faisait
  `.get(tf, "15min")` : la « queue 8 h » était en réalité composée de barres de **15 minutes**,
  silencieusement. Un TF non servi renvoie désormais `None`, et `oi_scan` resample depuis un
  intervalle fin.
- **Unités de funding incompatibles** : Coinalyze le donne en **pourcent**, l'archive en
  **fraction** (rapport mesuré : exactement 0.01). Mélanger les deux faussait tout percentile.
- **Dernière barre partielle** : à une minute d'une barre de 8 h, le volume relatif vaut ×0.07
  et le corps de la bougie d'OI ne veut rien dire. La lecture se fait sur barres **closes**.

## Ce qui ne marche pas

**La séquence d'OI brute ne prédit rien.** ΔOI dans le top 3 % sur 6, 12 ou 24 barres avec
≥ 60 % de bougies d'OI haussières : amplitude à venir **×1.00 à ×1.09** par rapport à la base,
sur tous les horizons testés (12, 24, 48 barres). C'est le point de départ, et il est nul.

**Le positionnement des « top traders » ne porte aucune information.** C'est pourtant la
donnée que tout le monde appelle *smart money*. Par tercile, pendant une build armée :

| discriminant | tercile bas | moyen | haut |
|---|---|---|---|
| positions L/S du top 20 % (`tt_pos_ls`) | 53 % | 52 % | 53 % |
| comptes L/S du top 20 % | 51 % | 54 % | 53 % |
| comptes L/S de **tous** (la foule) | 53 % | 53 % | 52 % |
| top traders / foule (divergence en niveau) | 49 % | 56 % | 54 % |

(P(le haut gagne) ; base 52.8 %.) Non monotone, sans effet, et **identique hors build**. La
configuration « piège » (foule extrême d'un côté, top traders de l'autre) donne 58-63 % sur
n = 118-171 **chevauchants**, soit ~5-7 observations réelles : rien de citable.

**Le funding contrarien : un effet qui disparaît.** Sur observations chevauchantes il était
spectaculaire — 60 % / 50 % / 48 % par tercile, funding extrême haut à 40 %, et un « 7 années
sur 7 » de même signe. En observations indépendantes, dans les builds armées à 1 h :

| funding | n indép. | P(le haut gagne) | IC95 Wilson |
|---|---|---|---|
| tercile bas | 73 | 61.6 % | [50.2 – 71.9] |
| moyen | 48 | 47.9 % | [34.5 – 61.7] |
| haut | 35 | 48.6 % | [33.0 – 64.4] |

Non monotone entre moyen et haut, intervalles largement recouvrants. **L'effet n'est pas
étayé.** Le paramètre de veto existe (`fund_veto_hi` / `fund_veto_lo`) mais il est
**désactivé par défaut**, et le funding n'est plus affiché que comme contexte factuel.

**Aucun protocole de trading mécanique n'a d'espérance positive.** ~70 configurations :
3 modes d'entrée (à l'armement, à la cassure, au retest), stops de 0.4 à 1.0 largeur de zone,
objectifs 1.5R / 2R / 3R, stop suiveur, sortie « carburant brûlé » (OI qui retombe de son
plus-haut), sur 1 h / 2 h / 4 h / 8 h / 12 h / 1 d, frais 5 bps par côté. Le meilleur candidat
(8 h, entrée à l'armement, stop suiveur) sortait à +0.25 R par trade, t = 2.40, IC95 excluant
zéro — mais **l'OOS tombait à +0.006** et un seul pli sur cinq portait tout le résultat
(+0.66 contre −0.23 à +0.26 ailleurs). Sur 8 variantes × 2 configurations, c'est du
cherry-picking.

Le test final, **un seul jeu de paramètres pré-spécifié depuis les mesures** (stop 0.75 zone
au-dessus de l'adverse médiane observée, objectif 1.0 zone = l'échappée médiane observée,
horizon 2·n), sur 4 timeframes × 5 plis chronologiques : **10 plis positifs sur 20**. Le
hasard en donne 10. 1 h est franchement négatif (−0.150 R, t = −2.81) ; 8 h positif
(+0.169 R, t = 1.54) mais encore porté par un seul pli.

Deux raisons de fond à cet échec, et elles sont instructives. D'abord l'entrée à la cassure
paie le stop plein alors qu'une partie du mouvement est déjà consommée : l'excursion
**adverse** médiane avant l'échappée ne vaut que 0.20-0.39 largeur de zone, donc chasser la
cassure est le pire choix. Ensuite les frais : à 1 h la hauteur de zone vaut ~1.1 % du prix,
10 bps d'aller-retour en mangent 0.06 à 0.16 R selon le stop — ce qui suffit à transformer un
quasi-équilibre en perte.

## Ce qui marche

Trois effets survivent à la correction d'indépendance, avec leurs intervalles de Wilson.

### 1. L'étroitesse de la zone domine (et n'a rien à voir avec l'OI)

P(échappée ≥ 1 largeur de zone sur l'horizon), 1 h, observations indépendantes :

| zone (quintile) | OI en build | OI neutre | OI en repli |
|---|---|---|---|
| très serrée | 61 % [51-70] | 63 % [57-69] | 55 % [44-65] |
| serrée | 51 % [42-60] | 47 % [40-53] | 43 % [34-51] |
| moyenne | 35 % [27-43] | 33 % [27-40] | 29 % [22-37] |
| large | 23 % [17-31] | 21 % [16-28] | 17 % [12-24] |
| très large | 15 % [10-23] | 15 % [10-22] | **8 % [5-12]** |

Du quintile le plus serré au plus large, le taux passe de ~61 % à ~8-15 %, intervalles
disjoints. Le seuil absolu « hauteur de zone ≤ 2 × ATR lent » est **stationnaire** (10.5 % à
19.9 % des barres selon l'année), donc utilisable sans quantile plein échantillon.

### 2. L'état de l'OI qualifie — et le repli est le signal le plus net

Écart build − repli sur ce même taux, **stratifié** par étroitesse (c'est sa consistance
inter-buckets qui est l'argument, pas un bucket isolé) :

| TF | écart stratifié (inverse-variance) | z | signe build > repli |
|---|---|---|---|
| 1 h | **+5.8 pts ± 5.3** | +2.16 | **5 buckets / 5** |
| 4 h | **+9.3 pts ± 8.6** | +2.12 | **5 buckets / 5** |

C'est la réponse mesurée à la question posée : la séquence d'OI compte, mais elle vaut
quelques points de probabilité, pas un signal autonome. Et c'est le **repli** qui décroche le
plus (8 % contre 15 % en zone très large) : *l'absence de carburant se lit mieux que sa
présence.*

### 3. La direction se lit à la position de la clôture dans la zone

Zone serrée, observations indépendantes, 1 h — P(le camp qui contrôle le prix gagne) :

| clôture dans la zone | n indép. | taux | IC95 | verdict |
|---|---|---|---|---|
| basse | 261 | 60.2 % | [54.1 – 65.9] | bat 50 % |
| milieu | 385 | 54.0 % | [49.0 – 58.9] | **ne bat pas 50 %** |
| haute | 300 | 67.7 % | [62.2 – 72.7] | bat 50 % |

Hors du milieu de zone, le taux dépasse 50 % **7 années sur 7** à 1 h (de 58.8 % en 2023 à
76.9 % en 2020) et 5 sur 5 à 4 h. Les autres candidats directionnels testés — dérive du prix
et agressivité taker nette — sont colinéaires avec cette position et n'ajoutent rien.

### 4. Un indice, non significatif : la cassure portée par un OI qui monte

Une cassure accompagnée d'une bougie d'OI haussière continue 0.83-0.91 largeur de zone contre
0.70-0.74 à OI baissier, et rétrocède moins (0.78-0.81 contre 0.87-0.92). Sur
P(continuation ≥ 1 zone) : **+4.4 pts ± 4.8 (z = 1.78, n = 1 621)** à 1 h, +7.1 ± 9.6
(z = 1.44) à 4 h. Bon signe dans les 4 cellules (2 sens × 2 TF) mais **non significatif à
5 %** : un indice cohérent avec la théorie (positions neuves qui rejoignent vs simple
débouclage), pas une preuve.

## Comment s'en servir

Pas comme une stratégie. Comme une **lecture d'état calibrée** :

```bash
python -m screener.oi_scan --timeframe 1h                 # état actuel + lecture calibrée
python -m screener.oi_scan --timeframe 8h --history 10     # les 10 dernières barres closes
python -m screener.oi_scan --timeframe 1h --calibrate      # les tables de référence
python -m screener.oi_history --timeframe 4h               # (re)construire le dataset
```

La sortie dit, pour la dernière barre close : la zone et son étroitesse, l'état de la séquence
d'OI, qui contrôle le prix, puis les **fréquences historiques du bucket correspondant avec
leur n indépendant et leur IC**, et des niveaux justifiés. Les avertissements se déclenchent
sur les cas où la mesure dit qu'il n'y a rien à lire : OI en repli, clôture au milieu de la
zone, volume anémique, flux d'OI rendu.

## Limites

- **Binance seul.** Le basis trade delta-neutre n'est pas isolable ; une part de l'OI mesuré
  n'est donc pas directionnelle.
- **Un seul actif.** Tout est mesuré sur BTC perp. Rien ne garantit la transposition.
- **Les tables de calibration sont descriptives, pas causales.** Elles sont calculées sur tout
  l'historique disponible : elles répondent « qu'a-t-il suivi, historiquement, un état comme
  celui-ci ? », pas « que va-t-il se passer ».
- **L'effet de l'état de l'OI est à z ≈ 2.1.** C'est au-dessus du seuil usuel, sur deux
  timeframes et avec un signe consistant 5/5, mais ce n'est pas écrasant. Il ne justifie pas
  de prendre un trade qu'on ne prendrait pas autrement.
