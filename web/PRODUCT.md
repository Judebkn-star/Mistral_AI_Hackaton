# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Ingénieur d'astreinte, la nuit, alerté par une anomalie sur un service. Il doit comprendre la cause vite et valider ou refuser une action correctrice depuis son téléphone. Le jury du hackathon Mistral × ClickHouse (track 2) évalue le même parcours en démo.

Responsable d'équipe ou manager : relit les enquêtes passées, les décisions prises et les résultats du backtest (tableau). Il ne valide pas en direct ; il juge si l'outil mérite confiance.

## Product Purpose

Sentinelle surveille la télémétrie de services (débit, latence p95, taux d'erreurs). Timestral, appelé depuis SQL dans ClickHouse, prévoit une fourchette par série. Quand la mesure en sort deux fois de suite, des agents Mistral enquêtent en SQL, débattent, chiffrent le correctif, et un humain valide sur son téléphone. Réussi : moins de fausses alertes qu'un seuil fixe, une cause juste, une décision en un geste.

## Positioning

La prévision Timestral dans ClickHouse et le débat d'agents avec validation humaine forment un seul mécanisme : la fourchette déclenche l'enquête, le SQL en donne la preuve, l'humain décide. Un outil à seuil fixe n'a ni fourchette ni preuve.

## Operating Context

Salle de contrôle (services, courbe avec fourchette, pannes de démo, plan, fil des agents, carte de décision), tableau des résultats et du backtest, écran mobile de validation ouvert par QR code. Deux modes : En direct (back FastAPI sur le port 8000, flux SSE) et Démo hors ligne (moteur local). Wi-Fi d'école restrictif.

## Capabilities and Constraints

- Métriques `rps`, `p95_ms`, `error_rate` (fraction). Actions `rollback`, `scale_up`, `do_nothing`. Scénarios `payment_v23`, `cart_slow`, `spike_after_deploy`.
- Contrat avec le back : `docs/CONTRATS.md` §7. Types miroirs dans `src/lib/types.ts`.
- Rien ne part sans un oui humain ; les actions partent dans un bac à sable.
- Polices auto-hébergées, pas de Google Fonts. `prefers-reduced-motion` respecté.
- Le partage d'enquête entre onglets en démo ne marche que dans un même navigateur.

## Brand Commitments

Nom : Sentinelle. Voix : concrète, sans jargon marketing. Le site est en anglais (décision du 2026-12-05) ; les badges d'en-tête disent toujours ce qui est réel : Live ou Offline demo, le LLM et le modèle de prévision utilisés. Le rouge est réservé à ce qui sort de la fourchette.

## Evidence on Hand

Chiffres de `docs/RESULTATS.md` : 4 fausses alertes contre 11 pour un seuil fixe (48 séries), environ 47 800 échecs de paiement évitables, environ 1,5 ct par enquête. Sur la vraie panne de la track 2, Timestral alerte en même temps que le seuil fixe : il gagne en fausses alertes, pas en vitesse. Aucun témoignage ni client réel.

## Product Principles

1. Aucune fausse donnée : un chiffre vient de RESULTATS.md ou n'apparaît pas.
2. Dire ce qui est réel : mode, LLM et prévision toujours visibles.
3. L'humain décide : chaque écran d'action mène à un oui ou un non explicite.
4. La preuve avant l'affirmation : SQL, fourchette et chiffres accompagnent chaque conclusion.

## Accessibility & Inclusion

Mouvement réduit respecté. Contraste lisible en clair et en sombre. Textes en anglais.
