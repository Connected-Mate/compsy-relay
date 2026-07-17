# Intégrations CLI locales

## Codex

Codex offre un flag `--model`, des profils, des hooks et un App Server/SDK. Le MVP utilise `bin/relay run codex --execute` pour sélectionner le modèle avant le premier prompt. Il isole son état en définissant `CODEX_HOME` dans le projet.

Le plugin `plugins/relay-router` est valide et ne fournit qu’un conseil dans `UserPromptSubmit`. Codex demande de revoir/truster les hooks avant qu’ils s’exécutent : c’est souhaité, car un hook est du code local.

Pour installer ce plugin **dans le seul état Codex du laboratoire** :

```zsh
cd /path/to/compsy-relay
mkdir -p .state/codex-home
chmod 700 .state .state/codex-home
CODEX_HOME="$PWD/.state/codex-home" CODEX_SQLITE_HOME="$PWD/.state/codex-home/sqlite" codex plugin marketplace add "$PWD"
CODEX_HOME="$PWD/.state/codex-home" CODEX_SQLITE_HOME="$PWD/.state/codex-home/sqlite" codex plugin add relay-router@personal
```

Ensuite, démarrez Codex via `./bin/codex-with-relay` (ou avec les trois variables `CODEX_HOME`, `CODEX_SQLITE_HOME` et `RELAY_PROJECT_ROOT` équivalentes); utilisez `/hooks` pour inspecter et approuver explicitement le hook. Le plugin n’est pas un mécanisme de commutation automatique de modèle : les hooks supportés enrichissent le contexte, mais ne remplacent pas un prompt utilisateur.

## Claude Code

Le launcher suivant ajoute un réglage de hook temporaire et local :

```zsh
./bin/claude-with-relay
```

Il peut être utilisé avec les options ordinaires de Claude Code. `relay run claude
--execute` charge le même fichier de réglages à l’exécution. Le hook
`UserPromptSubmit` produit un `additionalContext` concis qui indique le profil
conseillé, sans réécrire le prompt ni choisir le modèle silencieusement.

Le launcher n’essaie pas de réécrire le répertoire d’authentification de Claude
Code : il ne crée ni ne modifie `~/.claude`. L’isolation totale de
l’authentification Claude est donc hors du périmètre de ce MVP et doit être
conçue avec une session SDK dédiée avant toute automatisation.

Claude Code accepte `--model` et `--effort` au lancement. Pour un produit qui change réellement de modèle à chaque tour, préférer le Claude Agent SDK en mode streaming, où l’application peut recevoir le message, appeler Relay et utiliser le mécanisme de changement de modèle documenté. Le changement de modèle à chaque message peut casser la réutilisation du cache de contexte : prévoir une hystérésis et mesurer le gain global avant d’automatiser.
