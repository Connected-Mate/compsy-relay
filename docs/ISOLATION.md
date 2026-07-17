# Isolation et sécurité locale

## Ce que le setup a réellement modifié

Uniquement ce projet :

- `.venv/` : environnement Python sans dépendance tierce;
- `.state/` : état Codex isolé et magasin de modèles Ollama, créés avec des
  permissions `0700`;
- `integrations/` : marketplace et réglages de démonstration locaux;
- fichiers source, documentation et tests de ce dépôt.

Il a téléchargé **uniquement** `qwen3:4b` (2,5 Go) dans `.state/ollama-models/`, puis validé une réécriture locale. Il n’a pas modifié des aliases, ni écrit dans `~/.codex`, `~/.claude`, `~/.ollama`, Homebrew, `launchd` ou les applications existantes. Le modèle Ollama global de 18 Go n’a pas été utilisé.

## Limites précises

| Composant | Isolation mise en place | Point à connaître |
| --- | --- | --- |
| Relay | Tous les fichiers sont sous ce dépôt | Aucun prompt n’est journalisé par défaut |
| Ollama local | Port `127.0.0.1:11435`, `OLLAMA_MODELS=.state/ollama-models`, `OLLAMA_NO_CLOUD=1` | Lancer manuellement; ne jamais exposer ce port au réseau |
| Codex via `relay run` | `CODEX_HOME` et `CODEX_SQLITE_HOME` sous `.state/codex-home` | Première utilisation : connexion Codex locale distincte; variables de clés/proxy retirées par défaut |
| Claude hook | Fichier `--settings` dans ce dépôt | L’auth interactive Claude Code reste son propre mécanisme documenté |

Le launcher Claude passe seulement `--setting-sources project` et un fichier `--settings` local; il ne modifie pas la configuration utilisateur. Si une isolation d’authentification Claude absolue est indispensable, utiliser le mode `--bare` avec une clé fournie au processus et une session non persistante est un workflow séparé, incompatible avec les hooks de confort. Il faut le valider avant de l’automatiser.

## Règles de sécurité du routeur

- Seules les URL HTTP littérales `127.0.0.1` ou `[::1]` sont acceptées pour le
  modèle local. Les proxies et redirections HTTP sont désactivés, et la réponse
  est bornée en taille.
- Les motifs probables de clé API OpenAI/Anthropic, token GitHub/GitLab/Slack,
  clé AWS, JWT ou clé privée bloquent le traitement par LLM local et reviennent
  au mode heuristique. Cette détection reste non exhaustive.
- Une réécriture locale ne remplace jamais le texte utilisateur : le texte
  original est inclus comme source de vérité et la proposition reste consultative.
- Les aperçus de route et leur JSON masquent le prompt par défaut. Il faut
  demander `--show-prompt` pour l’imprimer.
- L’exécution externe exige `--execute`.
- Les commandes sont passées avec `subprocess.run([...])`, jamais via un shell.
- La politique ne peut sélectionner que les valeurs déclarées dans `config/router.toml`; les commandes de cible sont limitées à `codex` et `claude`, et le répertoire d’état ne peut pas sortir du projet.
- Les hooks échouent ouverts : ils n’empêchent jamais un prompt de partir parce que Relay est indisponible.

`./bin/pull-local-model` télécharge explicitement des poids depuis le registre
Ollama : c’est la seule étape réseau du workflow de modèle local. Le serveur
d’inférence lancé par `./bin/serve-local-ollama` désactive les fonctions cloud
d’Ollama; il ne transforme pas un modèle local en service sans réseau.
