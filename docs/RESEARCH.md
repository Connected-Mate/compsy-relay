# Notes de recherche et décisions — 17 juillet 2026

## Résultat central

Un hook ou plugin n’est pas le bon point d’extension pour promettre une réécriture du prompt et une sélection de modèle à chaque tour. Les surfaces officielles permettent surtout l’observation, le blocage ou l’ajout de contexte. Le produit complet doit donc posséder son propre composer, relié à Codex App Server/SDK et au Claude Agent SDK.

## Sources primaires consultées

| Sujet | Fait utile | Source |
| --- | --- | --- |
| Codex configuration | `--model`, profils, `CODEX_HOME`, fournisseurs et proxy local sont supportés | [Configuration avancée Codex](https://learn.chatgpt.com/docs/config-file/config-advanced) |
| Codex hooks | `UserPromptSubmit` peut ajouter du contexte; les hooks nécessitent une confiance explicite | [Hooks Codex](https://learn.chatgpt.com/docs/hooks) |
| Codex produit | App Server/SDK permet un client local et des overrides de modèle par tour | [Codex App Server](https://learn.chatgpt.com/docs/app-server), [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk) |
| Modèles OpenAI | `gpt-5.4-mini` est le candidat économie et `gpt-5.4` le candidat qualité; l’accès dépend de l’organisation | [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini), [GPT-5.4](https://developers.openai.com/api/docs/models/gpt-5.4) |
| Claude Code hooks | `UserPromptSubmit` reçoit le prompt et peut ajouter un contexte, sans surface documentée de mutation | [Hooks Claude Code](https://code.claude.com/docs/en/hooks) |
| Modèles Claude Code | `--model`, `--effort`, alias et limites de changement de modèle | [Configuration de modèle](https://code.claude.com/docs/en/model-config) |
| Vrai routage Claude | Le SDK streaming reçoit les messages et expose la sélection dynamique de modèle | [Streaming vs single mode](https://code.claude.com/docs/en/agent-sdk/streaming-vs-single-mode) |
| Modèles locaux | Qwen3 est ouvert, existe de 0.6B à 4B+ et convient à une politique locale | [Qwen3](https://github.com/QwenLM/Qwen3) |
| Alternative locale | Gemma 3 est une alternative à comparer, sous conditions Google distinctes | [Gemma 3 model card](https://ai.google.dev/gemma/docs/core/model_card_3) |
| Exécution cross-platform | llama.cpp propose un serveur local et du JSON contraint, utile hors Apple Silicon | [llama.cpp server](https://github.com/ggml-org/llama.cpp/tree/master/tools/server) |

## Vérifications locales non intrusives

- macOS arm64, Mac16,8, 24 Go de mémoire unifiée, 12 CPU;
- environ 37 Go libres seulement;
- Codex CLI `0.144.4`, Claude Code `2.1.198`, Ollama `0.24.0` présents;
- un modèle global `qwen3-coder:30b` de 18 Go existe déjà : il n’a pas été chargé ni réutilisé;
- `qwen3:4b` (2,5 Go) a été téléchargé dans `.state/ollama-models/` et a produit une réécriture locale structurée avec succès; le serveur local a ensuite été arrêté.

## Décisions dérivées

1. Qwen3 4B est le profil de réécriture recommandé pour cette machine, avec Qwen3 1.7B comme profil léger. « Jammer » est traité comme ambigu; il est probablement question de Gemma, à confirmer avant de l’adopter.
2. Le premier prototype est une politique déterministe et expliquable; le LLM local reste facultatif et consentement-explicite.
3. Le changement de modèle à chaque message peut invalider le cache de contexte (particulièrement côté Claude); une hystérésis de session est obligatoire dans la phase SDK.
4. Les économies doivent être mesurées au niveau de la tâche entière, pas déduites du seul prix d’un modèle ou de la taille d’un prompt.

## Vérifications de release 0.2.0

Ces vérifications démontrent le fonctionnement et les garde-fous, pas une
économie de tokens généralisable.

- 33 tests unitaires et d’intégration déterministes ont passé, y compris les
  options CLI placées avant le prompt, le masquage par défaut, les chemins
  d’état, les filtres de secrets et les hooks consultatifs.
- Le package `compsy-relay` se construit, installe son point d’entrée et vérifie
  une configuration externe sans écrire son cache pip hors de `.state/`.
- Le plugin Codex a passé le validateur et son hook a été exécuté depuis le
  cache du `CODEX_HOME` isolé.
- Le serveur Ollama isolé a démarré avec `OLLAMA_NO_CLOUD=true`; un test avec
  `HTTP_PROXY` et `HTTPS_PROXY` volontairement invalides a réussi contre
  `127.0.0.1:11435`. La requête locale a conservé le prompt original dans son
  enveloppe et le processus isolé n’avait que des connexions TCP locales au
  moment de l’observation.
- Un test de fumée Claude Code, limité à une demande bénigne et courte, a
  répondu avec le profil `haiku` en passant par `relay run claude --execute` et
  les réglages de hook locaux. Il valide la chaîne fournisseur, mais ne mesure
  ni qualité comparative ni économie de tokens.

Le document de réglages complet reste volontairement une action explicite :
`relay settings-document --target claude --execute`. Il peut sélectionner un
profil qualité et donc consommer davantage de crédits; la release ne l’exécute
pas automatiquement.
