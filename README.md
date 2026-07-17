# Compsy Relay — routeur local pour Codex et Claude Code

[![CI](https://github.com/Connected-Mate/compsy-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/Connected-Mate/compsy-relay/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Compsy Relay choisit un **profil de modèle** avant le premier tour de Codex CLI
ou Claude Code et peut structurer une demande complexe. C’est une couche locale,
explicable et prudente — pas un proxy de clés, ni une promesse non mesurée de
réduction de tokens.

Le projet est conçu comme un laboratoire isolé : son environnement Python, son
état Codex et ses poids locaux vivent sous le dossier du dépôt. Il ne modifie ni
le shell, ni les réglages de Claude Code, ni le magasin de modèles Ollama global.

## Fonctionnalités actuelles

- Route déterministe `economy`, `balanced` ou `quality`, avec signaux et niveau
  de revue explicites.
- Mode heuristique sans LLM, ou réécriture optionnelle avec un modèle Ollama
  local limité à `http://127.0.0.1` / `[::1]`.
- Aperçu masqué par défaut : le texte du prompt ne va pas dans la sortie ou le
  JSON sans l’opt-in explicite `--show-prompt`.
- Réécriture locale encadrée : la demande originale reste la source de vérité;
  la proposition du modèle est un brouillon à vérifier.
- Exécution externe seulement après `--execute`.
- État Codex dans `.state/codex-home/`, permissions privées et environnement
  assaini par défaut.
- Hooks Codex et Claude Code uniquement consultatifs : ils n’altèrent jamais
  silencieusement le prompt ni le modèle.

## Démarrage

Prérequis : Python 3.11+, Codex CLI et/ou Claude Code pour les cibles que vous
voulez lancer. Ollama n’est nécessaire que pour la réécriture locale optionnelle.

```zsh
git clone https://github.com/Connected-Mate/compsy-relay.git
cd compsy-relay
./bin/bootstrap
./bin/test
./bin/relay doctor
```

Le paquet est aussi installable sans dépendance d’exécution : `python3 -m pip
install .`. Passez alors explicitement la configuration du laboratoire afin que
l’état reste dans ce projet : `relay --config ./config/router.toml doctor`.

### Prévisualiser une route

Les options peuvent être placées avant ou après le prompt.

```zsh
./bin/relay plan codex --json "Renomme total en subtotal dans src/cart.py et teste."
./bin/relay plan claude "Conçois une migration d’authentification avec rollback."
./bin/relay evaluate
```

Le résultat JSON masque le prompt. Pour le visualiser délibérément dans le
terminal, ajoutez `--show-prompt` :

```zsh
./bin/relay plan codex --show-prompt "Corrige le test ciblé et explique la cause."
```

### Envoyer réellement le premier tour

Cette action peut consommer des crédits du fournisseur et démarrer son CLI.

```zsh
./bin/relay run codex --execute "Corrige le test ciblé et explique la cause."
./bin/relay run claude --execute "Écris un plan de migration vérifiable."
```

Codex reçoit un `CODEX_HOME` et un `CODEX_SQLITE_HOME` privés dans le projet.
Le premier lancement peut donc demander une connexion Codex distincte. Claude
Code conserve son mécanisme d’authentification natif ; le lanceur ne réécrit pas
`~/.claude`. Voir les [limites d’isolation](docs/ISOLATION.md).

Pour ouvrir le TUI Codex avec l’extension consultative locale déjà installée
dans cet état, utilisez `./bin/codex-with-relay`.

## Modèle local facultatif

Le traitement local est désactivé par défaut. Activez-le explicitement dans
`config/router.toml` :

```toml
[policy]
enhancer = "local"
local_prompt_processing_allowed = true
```

Dans un autre terminal :

```zsh
./bin/serve-local-ollama
./bin/pull-local-model qwen3:4b
```

Le serveur dédié écoute uniquement sur `127.0.0.1:11435`, stocke les poids dans
`.state/ollama-models/`, désactive les fonctions cloud d’Ollama avec
`OLLAMA_NO_CLOUD=1`, refuse les proxies et crée l’état avec des permissions
privées. Le téléchargement des poids reste naturellement une action réseau
explicite. Seuls les profils évalués sont acceptés par défaut ; une étiquette
non répertoriée exige `--allow-unprofiled` après vérification du disque, de la
mémoire et de la licence.

Le catalogue [`config/local-model-profiles.toml`](config/local-model-profiles.toml)
recommande Qwen3 1.7B pour 8–16 Go et Qwen3 4B pour 24 Go de mémoire unifiée.
« Jammer » étant ambigu, Gemma est documenté comme variante à évaluer plutôt que
comme dépendance imposée.

## Limite importante du MVP

Un wrapper voit le premier prompt, pas les tours suivants du TUI natif. Les hooks
officiels ajoutent du contexte ou bloquent une action, mais ne remplacent pas un
prompt ni ne commutent de modèle de façon contractuelle. Pour une sélection à
chaque tour, la cible produit est une interface locale fondée sur Codex App
Server/SDK et le Claude Agent SDK. Voir [l’architecture](docs/ARCHITECTURE.md),
les [intégrations](docs/INTEGRATIONS.md) et le [protocole d’évaluation](docs/EVALUATION_PROTOCOL.md).

## Développement et sécurité

```zsh
./bin/test
./bin/test-package
python3 -m compileall -q src tests
python3 tools/audit_release.py
```

Le projet ne journalise aucun prompt brut par défaut. Le filtre de secrets est
une garde heuristique, pas une garantie DLP : ne collez jamais une clé dans un
terminal ou un dépôt. Consultez [SECURITY.md](SECURITY.md) avant de signaler une
vulnérabilité et [CONTRIBUTING.md](CONTRIBUTING.md) avant de proposer une
évolution de politique. La [checklist de release](docs/RELEASE_CHECKLIST.md)
résume la validation reproductible avant publication.
