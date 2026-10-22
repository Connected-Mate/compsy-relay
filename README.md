# Compsy Relay — local first-turn routing for Codex CLI and Claude Code

[![CI](https://github.com/Connected-Mate/compsy-relay/actions/workflows/ci.yml/badge.svg)](https://github.com/Connected-Mate/compsy-relay/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Compsy Relay is a project-local, conservative router for the **first prompt**
sent to Codex CLI or Claude Code. It classifies that prompt, selects a configured
model candidate, and can add a small amount of structure before it starts the
target CLI. It is not an API-key proxy, a replacement for either provider CLI,
or a promise of lower token use.

The project is intentionally a laboratory: its Python environment, isolated
Codex state, and optional local-model store live below this repository. It does
not install shell aliases, edit `~/.codex`, edit `~/.claude`, or use the global
Ollama model store.

## What this release does — and does not do

| Question | Accurate answer for the current MVP |
| --- | --- |
| Does it choose a model? | It deterministically maps a first prompt to `economy`, `balanced`, or `quality`, then passes the corresponding candidate from `config/router.toml` as `--model`. |
| Does it always choose the best model? | No. The classifier uses explicit lexical and size signals; its confidence is a policy signal, not a guarantee of task success. Provider availability is not queried in real time. |
| Does it lower token consumption? | Not demonstrated. A lower-cost candidate may reduce cost for some tasks, but prompt expansion, retries, lost cache reuse, or a weaker answer can erase any gain. No provider-token result is bundled yet. |
| Does it work with Codex CLI? | `plan` and the first-turn `run` adapter are implemented. A project-local advisory Codex hook can add context after explicit installation and trust, but it cannot change a prompt or active model. |
| Does it work with Claude Code? | `plan` and the first-turn `run` adapter are implemented. A project-local advisory hook can add context when launched with Relay settings, but it cannot change a prompt or active model. |
| Does it route every native interactive turn? | No. Once Codex CLI or Claude Code owns a session, Relay does not contractually intercept later messages. A persistent SDK/App Server client is required for that product goal. |

Use this release for reviewable first-turn recommendations and controlled
evaluation. Do not enable unattended model switching based on its output.

## Install the isolated laboratory

Prerequisites: Python 3.11 or newer, plus the Codex CLI and/or Claude Code only
for the target you plan to launch. Ollama is optional and is needed only for
local prompt structuring.

```zsh
git clone https://github.com/Connected-Mate/compsy-relay.git
cd compsy-relay
./bin/bootstrap
./bin/test
./bin/relay doctor
```

`bootstrap` creates the project virtual environment. It does **not** download a
local model or contact either provider. `doctor` verifies the local project
setup, target binaries, configured candidates, and (read-only) loopback model
status. It does not start Ollama or verify provider authentication, model
entitlement, or a live provider request.

The package can also be installed with `python3 -m pip install .`. When using
the installed command, explicitly point it back at this laboratory so state
remains project-local:

```zsh
relay --config ./config/router.toml doctor
```

## Choose and install an optional local model

The local model is used only for **classification assistance and prompt
structuring**. It never replaces the Codex or Claude model selected for the
provider call. With the default `heuristic` enhancer, no local model is needed.

[`config/local-model-profiles.toml`](config/local-model-profiles.toml) contains
the current guidance. These are profile labels, not hardware detection or a
performance guarantee:

| Profile | Local tag | Intended use |
| --- | --- | --- |
| Apple Silicon 8 GB | `qwen3:0.6b` | Classification only; keep the heuristic enhancer. |
| Apple Silicon 16 GB | `qwen3:1.7b` | Classification and brief local rewrite. |
| Apple Silicon 24 GB | `qwen3:4b` | Classification and structured local rewrite. This is the configuration default. |
| Apple Silicon 32 GB+ | `qwen3:8b` | Optional higher-capacity rewrite after evaluation. |
| Alternative | `gemma3:4b` | Evaluate separately and review its licence before redistribution. |

The word “Jammer” is not an unambiguous model identifier in this repository, so
Relay never installs a model under that name. Qwen is the supported starting
catalogue; Gemma is an explicitly separate alternative. The catalogue describes
macOS Apple Silicon, Linux, and Windows as candidate platforms, but the shipped
runtime scripts start Ollama and must still be installed and tested on each host.

Ask Relay what it can see before downloading anything:

```zsh
./bin/relay models list
./bin/relay models status
./bin/relay models recommend
./bin/relay models recommend --memory-gib 24
```

`list` shows the versioned helper-model catalogue and any tags reported by the
loopback runtime. `status` performs only that loopback check. `recommend`
uses a conservative RAM-based starting point; it is not a speed, quality, or
hardware-fit guarantee. None of these commands contacts a provider or downloads
weights. If the dedicated server is stopped, its installed-tag status is
unknown—not evidence that the project model store is empty.

To enable a selected local model, set the model tag and explicit consent in
[`config/router.toml`](config/router.toml):

```toml
[policy]
enhancer = "local"
local_prompt_processing_allowed = true

[local_model]
model = "qwen3:4b"
```

Then start the dedicated loopback server in one terminal and explicitly pull
the matching tag in another. The first install command below is a dry-run
preview; the second is the explicit download:

```zsh
./bin/serve-local-ollama
./bin/relay models install qwen3:4b
./bin/relay models install qwen3:4b --execute
```

Passing no tag to `models install` uses Relay's current conservative
recommendation; pass a tag such as `qwen3:4b` when you want a reproducible
choice. The installer accepts only catalogued tags, refuses to run unless the
dedicated server is already listening, and requires at least 12 GiB free on the
project volume by default. Pulling weights is a deliberate network download
from the configured Ollama registry; the weights are stored at
`.state/ollama-models/`, not in the global Ollama store. The server binds to
`127.0.0.1:11435` and refuses startup unless its log confirms
`OLLAMA_NO_CLOUD=true`. Those safeguards do not make the explicit model
download offline. Installing a helper model does not change
`config/router.toml` or enable local prompt processing; that remains an
explicit configuration and consent choice.

## Preview before sending anything

Planning is local and does not call Codex, Claude, or Ollama.

```zsh
./bin/relay plan codex --json "Rename total to subtotal in src/cart.py and run the focused test."
./bin/relay plan claude "Design an authentication migration with rollback."
./bin/relay evaluate
```

Plans redact prompt text by default, including JSON output. Add `--show-prompt`
only when it is safe for that text to appear in the terminal and its history.

```zsh
./bin/relay plan codex --show-prompt "Fix the focused test and explain the cause."

# A user may request a first-turn tier or model, but Relay still warns that
# provider availability is not checked.
./bin/relay plan codex --tier quality "Review this migration plan."
./bin/relay plan codex --model gpt-5.6-terra "Explain this small error."
```

An explicit `--tier` cannot lower a route already classified as `quality`.
An explicit `--model` is passed as a first-turn candidate, not validated by
Relay; the provider can reject or reroute it.

The configured target candidates are deliberately visible in
[`config/router.toml`](config/router.toml): currently `gpt-5.6-luna` /
`gpt-5.6-terra` / `gpt-5.6-sol` for Codex and `haiku` / `sonnet` /
`opus` for Claude. They are examples from the project policy, **not** a
detected account catalogue. Check the target CLI and your account before relying
on a candidate; access and exact model names vary by provider, account,
organisation, and CLI version.

For Codex, Relay can also ask the local official App Server for its current
`model/list` metadata without starting a model turn:

```zsh
./bin/relay provider-models codex --discover
```

On this lab's installed Codex CLI, that discovery lists the three configured
GPT-5.6 candidates. It is a live catalogue signal, not proof that a later
authenticated provider request will succeed, stay on that model, or use fewer
tokens. Claude Code has no equivalent safe native CLI list operation in this
wrapper; a future Agent SDK client must use its documented model catalogue.

## Run a reviewed first turn

`--execute` is an explicit acknowledgement because it starts a provider CLI and
may consume provider tokens or credits.

```zsh
./bin/relay run codex --execute "Fix the focused test and explain the cause."
./bin/relay run claude --execute "Write a verifiable migration plan."
```

For Codex, Relay creates `CODEX_HOME` and `CODEX_SQLITE_HOME` below
`.state/codex-home/`. The first launch can therefore require a separate Codex
sign-in. Authenticate that isolated state deliberately before trying a provider
run:

```zsh
./bin/codex-with-relay login
```

For Claude, Relay passes a project settings file and leaves the native
Claude authentication flow in charge; it does not create or rewrite `~/.claude`.
See [CLI integrations](docs/INTEGRATIONS.md) and [isolation](docs/ISOLATION.md)
for the exact boundaries.

To generate a settings-specification prompt without sending it, run:

```zsh
./bin/relay settings-document --target claude
```

Add `--execute` only after reviewing the plan. The normative settings structure
is in [docs/SETTINGS_SPEC.md](docs/SETTINGS_SPEC.md).

## What the included tests establish

```zsh
./bin/test
./bin/test-package
python3 -m compileall -q src tests
python3 tools/audit_release.py
./bin/relay evaluate
```

These checks cover the local implementation: configuration validation,
deterministic routing fixtures, privacy guards, command construction, hooks,
and project-boundary rules. `relay evaluate` reports agreement with the
repository's hand-authored expected tiers. It is **not** an evaluation of model
quality, task completion, token usage, or cost.

An end-to-end target check must be run with a real authenticated account and a
benign prompt. Review the selected candidate and any provider-side billing
impact first. A provider can reject a configured candidate even when Relay's
local tests pass.

To establish a token or cost claim, follow the controlled matched-task protocol
in [docs/EVALUATION_PROTOCOL.md](docs/EVALUATION_PROTOCOL.md). Until that
protocol records non-inferior task outcomes and lower total cost, the correct
claim is simply that Relay *proposes* a tier—it does not prove savings.

Relay includes prompt-free measurement tooling, but it does not manufacture a
result:

```zsh
./bin/relay benchmark schema
./bin/relay benchmark report --runs .state/benchmark/results.jsonl
```

For a real, bounded provider run, use `--headless --execute`; add
`--record`, an opaque `--task-id`, and `--condition baseline|relay` only
after defining the task's acceptance criteria. Use `--quality-passed` only
after those criteria have actually passed. The exact paired-run workflow is in
[docs/EVALUATION_PROTOCOL.md](docs/EVALUATION_PROTOCOL.md). Headless execution
still calls a provider and may consume tokens or credits.

## Security and contribution

Relay does not log raw prompts by default. Its secret detector is a heuristic,
not a data-loss-prevention guarantee: never paste credentials into a terminal
or repository. Read [SECURITY.md](SECURITY.md) before reporting a security
issue and [CONTRIBUTING.md](CONTRIBUTING.md) before changing policy. The
[release checklist](docs/RELEASE_CHECKLIST.md) records the reproducible checks
required before publication.
