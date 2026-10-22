# Architecture and product boundary

## Core idea

Relay is neither an API-key proxy nor a substitute model for Codex CLI or
Claude Code. It is a local decision layer with a small, versioned policy: it
classifies one user prompt, maps it to a configured model candidate, and may add
an advisory structure before a target CLI is launched.

```mermaid
flowchart LR
    U["User prompt"] --> R["Relay local policy\nclassifier + selected tier"]
    R --> E{"Local structuring\nallowed and useful?"}
    E -- "No" --> P["Redacted plan preview\nmanual override / review"]
    E -- "Yes" --> L["Optional local model\nliteral loopback HTTP only"]
    L --> P
    P --> X{"Explicit --execute?"}
    X -- "No" --> S["No provider call"]
    X -- "Yes" --> C["Codex CLI first turn\n--model candidate"]
    X -- "Yes" --> H["Claude Code first turn\n--model candidate"]
    C -. "advisory hook only" .-> A["Later native turns"]
    H -. "advisory hook only" .-> A
```

## Three surfaces, three promises

| Surface | Current function | Explicit limitation |
| --- | --- | --- |
| `bin/relay` | Plans and optionally launches the first Codex/Claude turn | It does not see later native interactive turns. |
| Codex plugin / Claude hook | Adds a short route recommendation to `UserPromptSubmit` | It cannot contractually replace a prompt or change the active model. |
| Persistent SDK/App Server client | Intended future product: receive each message before it is sent | Not implemented in this repository; it must be evaluated as a separate session client. |

Calling the hooks “interception” would be misleading. They are advisory context
mechanisms. The only model selection performed by the current MVP is the
`--model` argument on a reviewed initial launch.

Relay 0.3 also uses Codex App Server `model/list` as an explicit discovery
command. That verifies the current local catalogue before the policy proposes a
Codex candidate; it does not yet turn Relay into a persistent App Server client
or allow it to control every native TUI turn.

## Decision path

1. A deterministic classifier inspects explicit policy keywords, prompt length,
   technical-context markers, and simple-task signals.
2. It assigns `economy`, `balanced`, or `quality`, with a review flag and a
   policy confidence signal. High-risk and complex cases remain `quality`; a
   user economy preference cannot lower them.
3. The target catalogue maps that tier to a string in
   `config/router.toml`. Those strings are candidates, not verified provider
   availability. The target account, organisation, and CLI version decide
   whether a candidate can run.
   A user can explicitly request `--tier` or `--model` for the first launch;
   the former still cannot lower an already-`quality` route and the latter is
   not availability-checked by Relay.
4. For non-trivial prompts, the heuristic enhancer adds compact delivery
   discipline without inventing requirements. Short bounded requests stay
   unchanged.
5. A local model can be used only after explicit consent. It can call only a
   literal loopback HTTP endpoint, without a proxy or redirects, and is skipped
   when a possible secret or a size limit is detected.
6. A local rewrite is wrapped with the original prompt as the source of truth.
   It is a proposed structure, not an instruction with higher authority.
7. The user sees a redacted preview by default. Provider execution requires
   `--execute`.

The classifier is not trained on provider outcomes, does not predict token
counts, and does not model context-cache effects. Its confidence must not be
presented as the probability that a selected model is optimal.

## Evidence surfaces in the current CLI

Relay separates three different questions that are often incorrectly combined:

| Command | What it can establish | What it cannot establish |
| --- | --- | --- |
| `relay models list/status/recommend` | The versioned local-helper catalogue, a conservative RAM recommendation, and tags visible to the direct loopback runtime | Provider model access, local-model quality, or the best model for a task |
| `relay evaluate` | Agreement between the deterministic policy and the repository's labelled routing fixtures | Provider task success, tokens, cost, or universal routing correctness |
| `relay benchmark schema/report` | The format and descriptive comparison of paired, recorded provider runs | A result without real matched runs, quality judgement, or a general token-saving guarantee |

Headless `relay run ... --headless --execute --record ...` runs a bounded
provider surface and stores aggregate measurement fields only when explicitly
requested. It does not collect raw prompt text or turn an initial-turn launcher
into a persistent per-message router.

## Why a local model is optional

Model knowledge changes more quickly than local weights. The durable components
are a transparent catalogue, explicit policy, overrides, and measurable
evaluation. A small local model may help turn a complex request into a clearer
draft, but it also adds latency and text. It can make total token use worse.

Training or fine-tuning a router is not justified until a held-out evaluation
shows a stable improvement over the deterministic baseline and a small local
model. Any future training corpus must be consented, anonymised, versioned, and
kept separate from private prompts.

## Product path

1. **Shadow mode:** make a recommendation and record an opt-in human override;
   do not apply it automatically.
2. **Reviewed first-turn launcher:** the current implementation. It requires
   `--execute` after a preview, has explicit first-turn overrides, and offers
   a bounded headless measurement surface.
3. **Persistent local session client:** use the appropriate documented Codex
   App Server/SDK and Claude SDK/API surface to receive every message before it
   is sent. Include a model-availability check, hysteresis, cache-aware
   switching budget, and a safe fallback to the current model.
4. **Only then consider automatic switching:** enable it per task class after
   non-inferiority and total-cost evidence on held-out tasks. A proxy is a
   separate security and compatibility project, not a shortcut around this
   evaluation.

The correct near-term objective is not “the right model every time.” It is a
reviewable policy whose errors, overrides, task outcomes, and total cost can be
measured and improved.
