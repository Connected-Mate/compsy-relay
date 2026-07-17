# Structure du document de réglages produit

Cette structure est le contrat entre l’interface de réglages, le moteur de politique et les adaptateurs CLI. La commande `bin/relay settings-document --target claude --execute` demande à Claude Code de produire une version rédactionnelle en français de ce document.

## 1. Intention utilisateur

- Objectif principal : réduire le coût et les allers-retours **sans** diminuer la qualité attendue.
- Priorité : `Économie`, `Équilibré`, `Qualité`.
- Cible : Codex, Claude Code, ou demander à chaque premier tour.
- Mode : conseil seulement, demander avant envoi, ou automatisation après une période d’évaluation validée.

## 2. Tableau de décision

| Classe | Signaux | Profil par défaut | Action UX |
| --- | --- | --- | --- |
| Bornée | question courte, renommage, explication | economy | envoyer / modifier |
| Standard | correction, fonctionnalité ciblée | balanced | afficher l’aperçu |
| Complexe | architecture, migration, recherche, gros contexte | quality | demander confirmation |
| Risquée | sécurité, auth, production, secret | quality | confirmation obligatoire |

## 3. Choix de modèles par cible

- Codex : modèle économie, équilibré, qualité; ne montrer que ceux disponibles au compte détecté.
- Claude Code : `haiku`, `sonnet`, `opus` ou alias équivalents disponibles; régler également l’effort lorsque la CLI le permet.
- Fallback : conserver le modèle natif actuel si le candidat n’est pas disponible ou si la confiance est insuffisante.
- Override : l’utilisateur peut verrouiller un modèle pour une session.

## 4. Amélioration de prompt

- Désactivée, heuristique locale, ou LLM local consentie.
- Prévisualisation diff : original toujours récupérable et envoyable.
- Budget maximal de caractères/tokens ajouté; aucune réécriture de question simple.
- Aucune invention d’exigence; les ambiguïtés deviennent des questions visibles.

## 5. Confidentialité et sécurité

- Traitement local désactivé par défaut, consentement explicite obligatoire.
- Endpoint boucle locale seulement; aucun serveur de modèle exposé au LAN.
- Détection de secrets, blocage du LLM local et avertissement clair.
- Pas de log de prompt brut par défaut; télémétrie et corpus d’évaluation strictement opt-in.

## 6. Mesure et gouvernance

- Afficher le modèle, la raison, la confiance, le coût estimé si disponible et la décision de fallback.
- Mesurer le taux d’override, les relances, les tests passés, le temps et le coût total de tâche — pas seulement les tokens du premier appel.
- Versionner le catalogue de modèles et sa date de vérification.
- Réentraîner seulement après un seuil de gain pré-enregistré sur un jeu tenu à part.
