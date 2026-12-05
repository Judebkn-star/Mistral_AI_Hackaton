# Pitch · Sentinelle (5 minutes)

Version 1 du 5 décembre, 13h45. C'est le script de la démo du premier tour, au format demandé par le jury. Kevin parle, Jude pilote l'app et répond aux questions.

Les trous `[…]` se remplissent vers 15h00, avec les chiffres de `docs/RESULTATS.md` (Natalia) et de Langfuse (Jude). Voir « Chiffres à remplir » en bas.

## Déroulé

| Temps | Partie | À l'écran |
|---|---|---|
| 0:00 | Accroche | Salle de contrôle, courbes dans leur fourchette |
| 0:30 | Sentinelle en une phrase | Salle de contrôle |
| 0:45 | 1. La panne | La courbe sort de la fourchette |
| 1:15 | 2. Le plan et le débat | Plan de l'Orchestrateur, messages des agents |
| 2:05 | 3. Le SQL et Timestral | Clic sur l'Orchestrateur : la requête et la prévision |
| 2:35 | 4. La décision et le « oui » | Décision avec sa fourchette, QR code, téléphone |
| 3:20 | 5. La trace Langfuse | Trace du run : latence et coût |
| 3:50 | Les preuves | Tableau de bord : backtest et 4 chiffres |
| 4:35 | Fin | Salle de contrôle |

Le texte se dit en 4 minutes 40 environ. Les 20 secondes de marge absorbent l'attente des agents.

## Le script

### 0:00 · Accroche (30 s)
*Écran : la salle de contrôle. Toutes les courbes sont dans leur fourchette.*

> Il est 3 heures du matin. Les paiements échouent depuis 12 minutes. Personne ne le sait encore. *(pause)* Sauf vos clients.
>
> Aujourd'hui, une panne se découvre trop tard, et souvent par ceux qui paient. Chaque minute de paiement cassé, ce sont des ventes perdues.
>
> Cette panne n'est pas inventée. Elle est dans la télémétrie de la track 2 : le service de paiement de la boutique renvoie des erreurs 500.

### 0:30 · Sentinelle en une phrase (15 s)

> Voici Sentinelle, l'agent d'astreinte qui voit la panne venir. Timestral prévoit chaque service. Quand la réalité sort de la fourchette, nos agents enquêtent, débattent et proposent un correctif chiffré. Et c'est un humain qui décide.

### 0:45 · Étape 1 : la panne (30 s)
*Écran : la panne arrive, puis la courbe des erreurs du service `payment` sort de la fourchette.*

Si le jury a injecté sa propre panne :
> Vous venez de casser notre boutique. Regardons Sentinelle la trouver.

Sinon, Jude clique « Paiement cassé après la v2.3 » :
> Jude vient de casser le paiement, comme le ferait un mauvais déploiement.

Puis :
> La zone, c'est ce que Timestral attendait, avec sa fourchette. La courbe, c'est la réalité. Elle vient d'en sortir. Sentinelle lance l'enquête tout de suite, sans attendre qu'un seuil fixe soit franchi.

### 1:15 · Étape 2 : le plan et le débat (50 s)
*Écran : le plan de l'Orchestrateur, puis les messages des agents en direct.*

> L'Orchestrateur, c'est Mistral Large 4. Il écrit d'abord son plan : chaque étape, et qui la fait.
>
> Sa méthode est la même pour toutes les pannes. Quelle mesure sort de la fourchette ? Quel service ? Quelle version, quelle région, quelle machine ? Qu'est-ce qui a changé juste avant ? Puis il choisit dans un menu fixe : revenir en arrière, ajouter de la capacité, ou ne rien faire.
>
> Mais on ne le croit pas sur parole. Le Critique, Mistral Small, lui répond avec des chiffres : le résultat SQL et la fourchette. Deux tours au plus. S'ils restent en désaccord, le Juge tranche. Et l'humain garde toujours le dernier mot.

Si le Critique conteste pendant la démo, le montrer :
> Regardez : le Critique n'est pas d'accord. [Résumer son objection en une phrase.] C'est exactement ce qu'on veut : une cause sans preuve ne passe pas.

### 2:05 · Étape 3 : le SQL et Timestral (30 s)
*Écran : Jude clique sur l'Orchestrateur. On voit la requête SQL, l'appel à Timestral et la latence.*

> Chaque chiffre a une source. Voici la requête que l'agent a lancée dans ClickHouse : [100 %] des erreurs viennent de la version [v2.3], déployée [9] minutes avant la panne.
>
> Et voici l'appel à Timestral, directement depuis SQL. La prévision ne vient pas du LLM. Elle vient de Timestral, avec 21 quantiles à chaque pas de temps.

Si on est passés au plan B (Timestral en Python), dire à la place :
> Timestral tourne à côté, en Python, et écrit chaque prévision dans ClickHouse.

### 2:35 · Étape 4 : la décision et le « oui » (45 s)
*Écran : la décision, sa fourchette et le QR code. Puis le téléphone du juge.*

> La décision tient en une ligne : revenir de la [v2.3] à la [v2.2].
>
> Elle vient avec sa fourchette. Si on ne fait rien, [42 %] des paiements échouent dans les [30] prochaines minutes, et jusqu'à [55 %] au q90. Sentinelle dit aussi qui prévenir : l'équipe paiement et le support client.
>
> Rien ne part sans un humain. Cette nuit, c'est vous qui êtes d'astreinte : scannez ce code.

*Le juge scanne et voit une ligne et un bouton. Il valide.*

> Une ligne, un bouton. Le retour arrière part dans notre bac à sable, jamais dans le monde réel.

### 3:20 · Étape 5 : la trace Langfuse (30 s)
*Écran : la trace Langfuse de ce run précis.*

> Tout ce que vous venez de voir est tracé dans Langfuse. Pour ce run : [N] appels de modèle, [X] secondes, [Y] centimes.
>
> Et chaque enquête est notée. Le score « cause juste » est calculé par une règle, pas par une IA qui juge une autre IA.

### 3:50 · Les preuves (45 s)
*Écran : le tableau de bord, avec le backtest et les 4 chiffres.*

> Une démo ne prouve rien. Alors on a testé Sentinelle sur une fenêtre que Timestral n'avait jamais vue, contre deux méthodes simples : un seuil fixe, et la même heure la veille.
>
> Quatre chiffres.
> Sentinelle voit la panne [X] minutes avant le seuil fixe.
> Elle trouve la bonne cause dans [X] cas sur [Y].
> Une enquête coûte [Y] centimes et dure [Z] secondes.
> Sur la panne de paiement, elle sauve [N] paiements, et jusqu'à [M] au q90.
>
> Ce qu'on rate encore : [une phrase honnête, par exemple le type de panne détecté en retard, ou les fausses alertes].
>
> Chaque prévision est stockée dans ClickHouse, avec son heure et la taille du modèle : [N] séries, prévues toutes les [5] minutes.

### 4:35 · Fin (20 s)
*Écran : retour à la salle de contrôle. Les courbes sont revenues dans leur fourchette.*

> Aujourd'hui, on découvre une panne par ses clients. Avec Sentinelle, on la voit [X] minutes plus tôt, avec sa cause et son correctif.
>
> *(pause)* Timestral voit venir. Les agents débattent. L'humain décide.

## Si la démo plante

Ne jamais déboguer devant le jury. Kevin dit :
> Le réseau nous lâche. Voici la même enquête, enregistrée il y a une heure.

Jude lance la vidéo de secours à l'étape où on en était. Kevin continue le script par-dessus.

Si les agents sont lents, Kevin ne laisse pas de silence. Il développe la méthode de l'étape 2 (les cinq questions de l'Orchestrateur) jusqu'à l'arrivée de la décision.

## Questions probables du jury

Jude répond, mais Kevin doit connaître ces réponses.

| Question | Réponse courte |
|---|---|
| Et Datadog Bits AI SRE ? | Notre différence tient en deux mots. *Prévoir* : on dit ce qui arrive si on ne fait rien, avec une fourchette. Et *une ligne et un bouton* : l'astreinte n'a rien d'autre à lire pour décider. |
| Pourquoi pas un simple seuil ? | Le backtest répond : [X] minutes d'avance sur le seuil fixe, pour [N] fausses alertes. |
| Et si l'agent se trompe ? | Le Critique exige des preuves, le Juge tranche les désaccords, l'humain valide, et l'action part dans un bac à sable. On mesure aussi les erreurs : cause juste dans [X] cas sur [Y]. |
| Pourquoi plusieurs agents ? | Un agent seul peut affirmer une cause sans preuve. Le Critique l'oblige à montrer le résultat SQL et la fourchette. Le débat est limité à 2 tours, soit [moins de 30] secondes. |
| Et une panne que vous n'avez jamais vue ? | La méthode est la même pour toutes les pannes. Aucune réponse n'est écrite dans le code. C'est pour ça qu'on accepte la vôtre en direct. |
| Combien ça coûte ? | [Y] centimes par enquête. Langfuse suit le coût, et un plafond mensuel bloque les dérives. |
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
7. Le tableau de bord avec le backtest contre les 2 baselines et les 4 chiffres.

Le waouh, à garder si possible :
8. Le bouton de démo à 3 pannes.
9. Le QR code vers la page mobile : une ligne et un bouton. Sans lui, le juge clique « Oui » sur l'ordinateur.

## Où on marque les points

| Critère du jury | Points | Partie du pitch |
|---|---|---|
| Qualité de la prévision et de la prescription | 25 | Étape 4 et « Les preuves » |
| Design multi-agent | 25 | Étape 2 et le « oui » de l'étape 4 |
| Observabilité et évaluation | 20 | Étape 5 |
| ClickHouse à l'échelle | 15 | Étape 3 et la dernière phrase des preuves |
| Décision et impact | 15 | Étape 4 et la fin |

## Chiffres à remplir

| Trou | Ce que c'est | Qui le donne |
|---|---|---|
| Avance sur la panne | Minutes gagnées contre le seuil fixe, sur la fenêtre jamais vue | Natalia |
| Cause juste | X cas sur Y, score Langfuse | Jude |
| Coût et durée | Coût moyen et durée moyenne d'une enquête | Jude |
| Paiements sauvés | Médiane et q90 | Natalia |
| Ce qu'on rate | Une phrase sur les ratés du backtest | Natalia |
| Nombre de séries | Services × mesures prévus | Natalia |
| Chiffres de la décision | Version, délai du déploiement, taux d'erreurs sans action (q50, q90) | Écran du run de démo |
| Chiffres du run | Appels, secondes, centimes | Trace Langfuse du run de démo |

## Conseils pour le jour J

- Ne pas lire. Connaître les phrases d'accroche et de fin par cœur, le reste à peu près.
- Parler lentement et faire les pauses marquées. Un silence après « Sauf vos clients » vaut mieux qu'une phrase de plus.
- Montrer l'écran du doigt à chaque chiffre.
- Répéter au moins deux fois avec un chronomètre, dont une fois avec la vraie app.
