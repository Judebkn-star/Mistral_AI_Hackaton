# Pitch · Sentinelle (5 minutes)

Version 2 du 5 décembre, 14h15. C'est le script de la démo du premier tour, au format demandé par le jury. Kevin parle, Jude pilote l'app et répond aux questions.

Les chiffres réels viennent de `docs/RESULTATS.md` (branche de Natalia, 14h00) : à revérifier à 15h00. Les trous `[…]` restants viennent de Langfuse (Jude) et du run de démo. Voir « Chiffres à remplir » en bas.

## Le message en une phrase

Une panne brutale, personne ne la voit avant qu'elle commence, pas même un seuil. Sentinelle voit dès la 5e minute ce qu'elle va coûter, trouve la cause, et ne réveille l'astreinte que quand ça compte.

On ne promet pas d'avance sur la panne : le backtest montre 0 minute d'avance. Notre force, ce sont les fausses alertes en moins, la prévision du coût et la décision.

## Déroulé

| Temps | Partie | À l'écran |
|---|---|---|
| 0:00 | Accroche : la vraie panne | Salle de contrôle, courbes dans leur fourchette |
| 0:35 | Sentinelle en une phrase | Salle de contrôle |
| 0:55 | 1. La panne | La courbe sort de la fourchette |
| 1:20 | 2. Le plan et le débat | Plan de l'Orchestrateur, messages des agents |
| 2:05 | 3. Le SQL et Timestral | Clic sur l'Orchestrateur : la requête et la prévision |
| 2:35 | 4. La décision et le « oui » | Décision avec sa fourchette, QR code, téléphone |
| 3:15 | 5. La trace Langfuse | Trace du run : latence et coût |
| 3:40 | Les preuves | Tableau de bord : backtest et 4 chiffres |
| 4:35 | Fin | Salle de contrôle |

## Le script

### 0:00 · Accroche : la vraie panne (35 s)
*Écran : la salle de contrôle. Toutes les courbes sont dans leur fourchette.*

> Il est 23h30. Dans une boutique en ligne, le paiement se met à échouer. Quatre paiements sur dix. *(pause)* Ça va durer quatre heures.
>
> Cette panne a vraiment eu lieu. Elle est dans la télémétrie de la track 2. Au total, près de 48 000 paiements ont échoué.
>
> Une panne comme celle-là, personne ne la voit venir avant qu'elle commence. Ni un humain, ni un seuil, ni nous. Mais dès la 5e minute, on peut savoir ce qu'elle va coûter.

### 0:35 · Sentinelle en une phrase (20 s)

> Voici Sentinelle, l'agent d'astreinte. Timestral prévoit chaque service. Quand la réalité sort de la fourchette, nos agents enquêtent, débattent et proposent un correctif chiffré, avec ce qui arrive si on ne fait rien. Et c'est un humain qui décide.

### 0:55 · Étape 1 : la panne (25 s)
*Écran : la panne arrive, puis la courbe des erreurs du service `payment` sort de la fourchette.*

Si le jury a injecté sa propre panne :
> Vous venez de casser notre boutique. Regardons Sentinelle la trouver.

Sinon, Jude clique « Paiement cassé après la v2.3 » :
> Pour la démo, on rejoue quatre jours de trafic d'une boutique, et Jude y injecte une panne : un mauvais déploiement du paiement.

Puis :
> La zone, c'est ce que Timestral attendait. La courbe, c'est la réalité. Elle vient d'en sortir : l'enquête démarre.

### 1:20 · Étape 2 : le plan et le débat (45 s)
*Écran : le plan de l'Orchestrateur, puis les messages des agents en direct.*

> L'Orchestrateur, c'est Mistral Large 4. Il écrit d'abord son plan : chaque étape, et qui la fait.
>
> Sa méthode est la même pour toutes les pannes. Quelle mesure sort de la fourchette ? Quel service ? Quelle version, quelle région, quelle machine ? Qu'est-ce qui a changé juste avant ? Puis il choisit dans un menu fixe : revenir en arrière, ajouter de la capacité, ou ne rien faire.
>
> Mais on ne le croit pas sur parole. Le Critique, Mistral Small, lui répond avec des chiffres. Deux tours au plus. S'ils restent en désaccord, le Juge tranche. Et l'humain garde toujours le dernier mot.

Si le Critique conteste pendant la démo, le montrer :
> Regardez : le Critique n'est pas d'accord. [Résumer son objection en une phrase.] Une cause sans preuve ne passe pas.

### 2:05 · Étape 3 : le SQL et Timestral (30 s)
*Écran : Jude clique sur l'Orchestrateur. On voit la requête SQL, l'appel à Timestral et la latence.*

> Chaque chiffre a une source. Voici la requête que l'agent a lancée dans ClickHouse : [100 %] des erreurs viennent de la version [v2.3], déployée [9] minutes avant la panne.
>
> Et voici l'appel à Timestral, depuis SQL. La prévision ne vient pas du LLM. Elle vient de Timestral, avec 21 quantiles à chaque pas de temps.

Si on est passés au plan B (Timestral en Python), dire à la place :
> Timestral tourne à côté, en Python, et écrit chaque prévision dans ClickHouse.

### 2:35 · Étape 4 : la décision et le « oui » (40 s)
*Écran : la décision, sa fourchette et le QR code. Puis le téléphone du juge.*

> La décision tient en une ligne : revenir de la [v2.3] à la [v2.2].
>
> Avec ce qui arrive si on ne fait rien : [N] paiements en échec dans l'heure, et jusqu'à [M] au q90. Sentinelle dit aussi qui prévenir : l'équipe paiement et le support client.
>
> Rien ne part sans un humain. Cette nuit, c'est vous qui êtes d'astreinte : scannez ce code.

*Le juge scanne et voit une ligne et un bouton. Il valide.*

> Une ligne, un bouton. Chaque minute d'hésitation coûte des paiements. Le retour arrière part dans notre bac à sable, jamais dans le monde réel.

### 3:15 · Étape 5 : la trace Langfuse (25 s)
*Écran : la trace Langfuse de ce run précis.*

> Tout ce que vous venez de voir est tracé dans Langfuse. Pour ce run : [N] appels de modèle, [X] secondes, [Y] centimes.
>
> Et chaque enquête est notée. Le score « cause juste » est calculé par une règle, pas par une IA qui juge une autre IA.

### 3:40 · Les preuves (55 s)
*Écran : le tableau de bord, avec le backtest et les 4 chiffres.*

> Une démo ne prouve rien. Alors on a testé Timestral sur la vraie panne, contre un seuil fixe et la même heure la veille.
>
> Quatre chiffres.
> Un : pas d'avance sur une panne brutale, tout le monde alerte à la 5e minute. Mais Timestral donne 4 fausses alertes, le seuil 11. Près de trois fois moins d'alertes pour rien.
> Deux : sur nos 3 pannes, le bon service et la bonne action 3 fois sur 3. La cause exacte, 2 fois sur 3.
> Trois : une enquête coûte 4 centimes et dure 47 secondes en moyenne.
> Quatre : avec un retour arrière dès l'alerte, près de 48 000 échecs de paiement évités.
>
> Ce qu'on rate : notre fourchette a sous-estimé la panne. 10 045 échecs prévus au plus dans l'heure, 12 046 réels. Après cinq minutes, Timestral ne sait pas encore qu'elle va durer.
>
> Tout vit dans ClickHouse : 48 séries, chaque prévision avec son heure et son modèle.

### 4:35 · Fin (20 s)
*Écran : retour à la salle de contrôle. Les courbes sont revenues dans leur fourchette.*

> Une panne brutale, personne ne la voit avant qu'elle commence. Sentinelle, elle, voit dès la 5e minute ce qu'elle va coûter, trouve la cause, et ne réveille l'astreinte que quand ça compte.
>
> *(pause)* Timestral voit venir. Les agents débattent. L'humain décide.

## Si la démo plante

Ne jamais déboguer devant le jury. Kevin dit :
> Le réseau nous lâche. Voici la même enquête, enregistrée il y a une heure.

Jude lance la vidéo de secours à l'étape où on en était. Kevin continue le script par-dessus.

Si les agents sont lents, Kevin ne laisse pas de silence. Il développe la méthode de l'étape 2 (les questions de l'Orchestrateur) jusqu'à l'arrivée de la décision.

## Questions probables du jury

Jude répond, mais Kevin doit connaître ces réponses.

| Question | Réponse courte |
|---|---|
| Vous n'êtes pas plus rapides qu'un seuil ? | Non, et on le dit. Sur une panne brutale, personne ne peut alerter avant qu'elle commence : tout le monde alerte à la 5e minute. Notre gain, ce sont les fausses alertes (4 contre 11) et la prévision de ce que la panne va coûter. Une avance ne se mesurerait que sur une panne qui monte progressivement, qu'on n'a pas testée. |
| Et Datadog Bits AI SRE ? | Notre différence tient en deux mots. *Prévoir* : on dit ce qui arrive si on ne fait rien, avec une fourchette. Et *une ligne et un bouton* : l'astreinte n'a rien d'autre à lire pour décider. |
| Votre démo utilise de vraies données ? | L'accroche et le backtest, oui : la vraie télémétrie de la track 2. La démo rejoue un historique de 4 jours qu'on a généré, plus riche (versions, régions, machines), dans lequel on injecte la panne. La vraie table n'a ni version ni machine. |
| Timestral prévoit-il mieux ? | Oui, sur la vraie télémétrie après la panne : erreur moyenne de 0,71 sur le trafic, contre 1,14 pour le seuil fixe et 1,87 pour la même heure la veille. Et 15 ms d'erreur sur la durée, contre 40 ms pour le seuil. |
| Et le délai du « oui » humain ? | Les 48 000 échecs évités supposent un retour arrière immédiat. Chaque minute d'attente en coûte. C'est pour ça que le « oui » tient en une ligne et un bouton. |
| Et si l'agent se trompe ? | Le Critique exige des preuves, le Juge tranche les désaccords, l'humain valide, et l'action part dans un bac à sable. On mesure aussi les erreurs : bonne action 3 fois sur 3, cause exacte 2 fois sur 3 (la version n'était pas exacte sur la panne de paiement). |
| Pourquoi plusieurs agents ? | Un agent seul peut affirmer une cause sans preuve. Le Critique l'oblige à montrer le résultat SQL et la fourchette. Le débat est limité à 2 tours. |
| Et une panne que vous n'avez jamais vue ? | La méthode est la même pour toutes les pannes. Aucune réponse n'est écrite dans le code. C'est pour ça qu'on accepte la vôtre en direct. |
| Combien ça coûte ? | 4 centimes et 47 secondes par enquête en moyenne (0,0404 $). Langfuse suit le coût, et un plafond mensuel bloque les dérives. |
| Et les données personnelles ? | Les IP, e-mails et identifiants sont masqués avant d'aller au LLM. |
| Comment l'installer chez nous ? | Si vous envoyez déjà votre télémétrie en OpenTelemetry vers ClickHouse, Sentinelle se branche sans toucher à votre code. |
| Qu'avez-vous construit aujourd'hui ? | Tout le code de Sentinelle, écrit aujourd'hui à partir de 11h35. |

## Ce que l'écran doit montrer (pour Jude)

Indispensable pour le script :
1. La courbe d'une série avec la fourchette de Timestral, et le moment où la réalité en sort.
2. Le plan de l'Orchestrateur, avec l'acteur de chaque étape.
3. Les messages des agents en direct, avec le verdict du Critique.
4. Un clic sur un agent qui ouvre son SQL, l'appel à Timestral, la latence et le coût.
5. La décision : l'action, la fourchette « si on ne fait rien », et qui prévenir.
6. Le lien vers la trace Langfuse du run.
7. Le tableau de bord avec le backtest contre les 2 baselines, les fausses alertes (4 contre 11) et les 4 chiffres.

Le waouh, à garder si possible :
8. Le bouton de démo à 3 pannes.
9. Le QR code vers la page mobile : une ligne et un bouton. Sans lui, le juge clique « Oui » sur l'ordinateur.

## Où on marque les points

| Critère du jury | Points | Partie du pitch |
|---|---|---|
| Qualité de la prévision et de la prescription | 25 | Étape 4 et « Les preuves », ratés compris |
| Design multi-agent | 25 | Étape 2 et le « oui » de l'étape 4 |
| Observabilité et évaluation | 20 | Étape 5 |
| ClickHouse à l'échelle | 15 | Étape 3 et la dernière phrase des preuves |
| Décision et impact | 15 | Étape 4 et la fin |

## Chiffres à remplir

Déjà dans le script (source : `docs/RESULTATS.md`, vraie télémétrie de la track 2) :

| Chiffre | Valeur | À revérifier avec |
|---|---|---|
| La vraie panne | `payment` à ~39 % d'erreurs, de 23h30 à 3h30 | Natalia |
| Avance sur la panne | 0 min : Timestral et le seuil fixe alertent à la 5e minute | Natalia |
| Fausses alertes avant la panne | Timestral 4, seuil fixe 11 | Natalia |
| Échecs évités | ~47 800 avec un retour arrière dès l'alerte | Natalia |
| Le raté | Heure après l'alerte : q90 prévu 10 045, réel 12 046 | Natalia |
| Séries | 48 : 16 services × 3 mesures, pas de 5 min | Natalia |
| Cause juste | Bon service et bonne action 3/3, cause exacte 2/3 | README (évaluation) |
| Coût et durée | 0,0404 $ et 46,7 s par enquête en moyenne | README (évaluation) |

Encore à remplir :

| Trou | Ce que c'est | Qui le donne |
|---|---|---|
| Chiffres de la décision | Version, délai du déploiement, paiements en échec sans action (q50, q90) | Écran du run de démo |
| Chiffres du run | Appels, secondes, centimes | Trace Langfuse du run de démo |

## Conseils pour le jour J

- Ne pas lire. Connaître l'accroche et la fin par cœur, le reste à peu près.
- Parler lentement et faire les pauses marquées. Un silence après « Ça va durer quatre heures » vaut mieux qu'une phrase de plus.
- Dire « 0 minute d'avance » sans s'excuser. C'est une preuve d'honnêteté, et le jury la note.
- Montrer l'écran du doigt à chaque chiffre.
- Répéter au moins deux fois avec un chronomètre, dont une fois avec la vraie app.
