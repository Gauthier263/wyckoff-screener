# Les amas de liquidations attirent-ils le prix ?

Question de Gauthier (23/12/2026) : une grosse poche de liquidations proche au-dessus du cours
favorise-t-elle la hausse à moyen terme ? Rejouer : `python -m screener.htf.magnet_study`.

**Réponse : pas d'attraction mesurable.** Un amas est touché à peu près aussi souvent qu'un niveau
quelconque à la même distance. Il sert à placer une cible ou un stop, pas à pondérer un scénario.

## Témoin

Un prix proche est souvent touché, amas ou pas. Dire « 57 % des amas ont été touchés » ne prouve donc
rien. Le témoin est le **niveau miroir** : même distance, de l'autre côté du prix. Si l'amas aimante,
il est touché avant son miroir nettement plus d'une fois sur deux.

## Test 1 : cartes Hyblock publiées par CrypNuevo (2026)

Amas « pending » hors du prix, bord le plus proche, horizon 30 jours.

| Groupe | Amas touché avant son miroir | IC 95 % | Touché en 30 j : amas / miroir |
|---|---|---|---|
| Tous | 19 / 43 = 44 % | 30–59 % | 57 % / 68 % |
| Le plus dense de sa carte | 9 / 24 = 38 % | 21–57 % | 56 % / 80 % |
| Au-dessus du prix | 8 / 24 = 33 % | 18–53 % | 58 % / 81 % |
| Au-dessous du prix | 11 / 19 = 58 % | 36–77 % | 57 % / 52 % |
| Le plus dense, au-dessus | 5 / 14 = 36 % | 16–61 % | 60 % / 87 % |

## Test 2 : notre carte reconstruite, chaque jour

304 dates depuis fin février 2026, asymétrie de carburant entre le dessus et le dessous (portée 8 %),
puis premier mouvement touché. IC par bootstrap de blocs de 14 jours.

| Mouvement | Le côté le plus chargé d'abord | IC 95 % |
|---|---|---|
| ± 2 % | 49 % | 42–56 % |
| ± 3 % | 46 % | 40–54 % |
| ± 5 % | 52 % | 42–61 % |

Portées 5 % et 12 %, et moitié la plus asymétrique des dates : de 41 à 54 %. Sur 18 combinaisons, une
seule exclut 50 %, et dans le sens contraire à l'aimant (portée 5 %, ± 2 % : 43 %, IC 37–49 %) ; sur
18 essais, c'est attendu par hasard.

## Test 3 : la poche proche avant la poche éloignée ?

Objection de Gauthier (23/12) : une poche proche et dense a plus de chances d'être touchée d'abord qu'une
poche plus éloignée. Une poche de chaque côté du prix ; laquelle est touchée d'abord (horizon 30 jours) ?
« Hasard » = marche aléatoire : chance de toucher la proche d'abord = distance de l'éloignée / somme des
deux distances.

| Groupe | Poche proche d'abord | IC 95 % | Hasard, aux mêmes distances |
|---|---|---|---|
| Carte reconstruite, toutes les dates | 188 / 288 = 65 % | 57–74 % | 64 % |
| … la proche est la plus dense | 127 / 190 = 67 % | 57–77 % | 65 % |
| … l'éloignée est la plus dense | 61 / 98 = 62 % | 45–79 % | 63 % |
| Cartes Hyblock (2026) | 6 / 11 = 55 % | 28–79 % | 66 % |

**L'affirmation est vraie, et c'est la distance qui l'explique** : le taux mesuré est celui du hasard à ces
distances. La densité n'ajoute rien de visible (+2 et −1 point, très en deçà des intervalles). Les onze
cartes Hyblock sont trop peu nombreuses pour trancher.

## Ce que disent les autres

- [CoinGlass](https://www.coinglass.com/liquidation-levels/BTC), qui vend ces cartes : « In backtesting,
  price reached a zone about as often as a random price the same distance away » ; « a risk map, not a
  forecast ». Pas de chiffres publiés, mais l'aveu va contre son intérêt.
- [Osler, Fed de New York, n° 150](https://www.newyorkfed.org/research/staff_reports/sr150.html) (changes) :
  une fois un amas de stops **atteint**, le mouvement s'accélère ; effet de quelques heures, pas de
  quelques jours. C'est une accélération au contact, pas une attraction à distance.
- [arXiv 2608.03616](https://arxiv.org/abs/2608.03616) (prépublication) : pendant la cascade d'octobre 2025,
  chaque liquidation en entraîne peu d'autres (ratio ≈ 0,1–0,2) ; la cascade ne s'entretient pas seule.
- Aucune étude indépendante trouvée qui établisse l'effet d'aimant.

## Limites

- 43 amas sur 25 cartes : plusieurs partagent la même carte et la même issue, l'intervalle réel est plus
  large. Cartes choisies par CrypNuevo, niveaux relevés à l'œil.
- 2026 est une année de baisse : elle défavorise les amas du dessus et favorise ceux du dessous.
- La carte du test 2 place mal les amas (`liqmap_validation.md`) : ce test seul ne vaudrait pas grand-chose.
- Les deux tests excluent un effet **fort**, pas un effet faible.
- Cas du 20/12 : l'amas 47,5–49,6k a bien été atteint (pic 49 588 le 22/12), mais après son miroir
  (≈ 45 270) le 21/12. Un cas ne départage rien.

## Règle d'usage

Aucun point de probabilité pour la **densité** d'un amas. Sa **proximité** compte, par la distance seule : la
part des scénarios qui touchent d'abord la poche du haut se compare à `p_near` (écart de plus de 10 points = à
justifier par la structure). L'amas sert aussi à trois choses : cible d'un trajet, lieu d'un piège
(UTAD, spring), zone où un stop risque d'être balayé.
