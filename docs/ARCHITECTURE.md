# Architecture retenue

## Principe

Relay n’est ni un proxy de clés API ni un modèle de remplacement pour Codex ou Claude Code. C’est une couche de décision locale, bornée à un catalogue de modèles autorisés et à une transformation de prompt consentie.

```mermaid
flowchart LR
    U["Prompt utilisateur"] --> R["Relay local\nclassifieur + politique"]
    R --> P{"Réécriture utile\net consentie ?"}
    P -- "non" --> A["Adaptateur Codex / Claude"]
    P -- "oui, boucle locale" --> L["LLM local\n127.0.0.1 seulement"]
    L --> A
    A --> C["Codex App Server / CLI"]
    A --> H["Claude Agent SDK / CLI"]
    R --> V["Aperçu, confiance,\noverride manuel"]
```

## Trois surfaces, trois promesses

| Surface | Fonction | Limite assumée |
| --- | --- | --- |
| `bin/relay` | MVP utilisable : route et améliore le premier tour | Ne voit pas les tours ultérieurs du TUI natif |
| Hooks / plugins | Affiche une recommandation, ajoute du contexte court | Ne remplace pas le prompt et ne commute pas le modèle |
| Interface compagnon SDK | Produit cible : intercepte chaque tour et choisit `model`/`effort` avant l’envoi | À construire après les évaluations et tests de session |

## Moteur de décision

1. Un classifieur déterministe détecte le risque, la portée, la longueur et les indices de complexité.
2. La politique applique un plafond choisi par l’utilisateur : `economy`, `balanced` ou `quality`. Elle ne dégrade jamais une tâche à risque.
3. Le catalogue cible associe le profil à un modèle disponible : `gpt-5.4-mini`/`gpt-5.4` pour Codex et `haiku`/`sonnet`/`opus` pour Claude.
4. Les prompts courts restent inchangés. Les demandes complexes reçoivent une structure compacte, sans inventer d’exigence.
5. Un LLM local ne peut intervenir qu’après consentement, uniquement via une
   URL HTTP littérale de boucle locale, sans proxy ni redirection et après un
   filtrage de motifs de secrets.
6. Sa sortie est une proposition encadrée : la demande originale est conservée
   verbatim comme source de vérité, afin qu’une réécriture ne puisse pas effacer
   une contrainte utilisateur.
7. L’utilisateur reçoit un aperçu masqué par défaut, la confiance et les
   avertissements avant une invocation externe.

Les identifiants de modèle sont **des candidats**, pas des garanties. L’accès dépend du compte, de l’organisation et de la version de chaque CLI. Le produit complet doit interroger les catalogues disponibles au démarrage (notamment `model/list` côté Codex App Server) avant de les proposer.

## Pourquoi ne pas réentraîner dès maintenant

La connaissance des modèles distants change plus vite qu’un jeu de poids. Elle doit vivre dans un catalogue versionné et une politique mesurable. Le réentraînement n’est justifié qu’après avoir démontré, sur un jeu tenu à part, qu’un LoRA apporte une amélioration stable face aux règles + petit modèle local. Avant cela, il ferait surtout augmenter le coût, la dette de maintenance et le risque de surapprentissage aux prompts internes.

## Chemin produit

1. **Shadow mode** : proposer le modèle et mesurer les overrides, sans changer automatiquement quoi que ce soit.
2. **Wrapper premier tour** : déjà implémenté ici, avec confirmation explicite.
3. **Client SDK local** : session persistante, hystérésis de modèle et budget de cache; c’est la voie recommandée pour la sélection par tour.
4. **Proxy Codex optionnel** : `openai_base_url` supporte le cas d’un router, mais un proxy Responses/SSE complet est une surface de sécurité et de compatibilité importante; il ne doit pas précéder les mesures du MVP.
