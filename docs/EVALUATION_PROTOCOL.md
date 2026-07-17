# Protocole d’évaluation scientifique

## Hypothèse testable

À qualité non inférieure, une politique locale + réécriture limitée réduit le coût total de réalisation d’une tâche, y compris les relances et le contexte perdu lors d’un changement de modèle.

## Corpus

Créer un corpus versionné et anonymisé de tâches : explication courte, bug, feature ciblée, tests, documentation, refactor, migration, architecture, recherche, prompt ambigu et sujet sensible. Ne jamais inclure de dépôt, code ou prompt privé sans consentement documenté.

## Conditions à comparer

1. CLI native, modèle par défaut;
2. règles de routage seules;
3. réécriture seule;
4. règles + réécriture;
5. modèle verrouillé qualité comme borne supérieure.

## Mesures

- réussite fonctionnelle et tests/lint/build;
- évaluation humaine à l’aveugle lorsque nécessaire;
- tokens d’entrée/sortie, cache lu/créé, coût fournisseur et coût total;
- nombre de tours, d’overrides et de rollbacks;
- latence froide/chaude, mémoire, disque et absence d’egress additionnel;
- taux de détection correcte des tâches à risque.

## Garde-fous de déploiement

Passer par `shadow` (recommandation non appliquée), puis `ask` (confirmation), puis seulement `auto` pour les classes dont la non-infériorité et le gain total sont démontrés. Documenter un seuil avant d’entraîner un LoRA; sans gain sur le jeu tenu à part, ne pas entraîner.
