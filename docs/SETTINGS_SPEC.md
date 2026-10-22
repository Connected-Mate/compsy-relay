# Product settings specification

This document is the intended contract between a future settings interface, the
routing policy, and the target adapters. It describes product behaviour; the
current CLI implements only the first-turn subset. `bin/relay settings-document`
prints a draft prompt for Codex or Claude Code and requires `--execute` before
it sends that prompt to a provider.

The current CLI already exposes first-turn `--tier` and `--model` overrides,
`relay models` for local helper-model discovery/installation, and `relay
benchmark` for prompt-free paired-run reporting. It still does not provide a
persistent per-message router or live provider model-availability discovery.

## 1. User intent and scope

- **Goal:** reduce unnecessary spend and back-and-forth without silently
  reducing the quality the user expects.
- **Target:** Codex CLI, Claude Code, or ask for each first turn.
- **Preference:** `Economy`, `Balanced`, or `Quality`.
- **Application mode:** advice only, ask before sending, or limited automatic
  use after a completed evaluation gate.
- **Scope indicator:** clearly show whether the setting affects the first turn
  only or a future persistent session client.

The UI must never claim a guaranteed best model, guaranteed token saving, or
per-turn control where the active surface cannot provide it.

## 2. Decision table

| Task class | Typical signals | Default tier | Required UX |
| --- | --- | --- | --- |
| Bounded | Short question, rename, formatting, small explanation | `economy` | Show candidate and allow an override. |
| Standard | Focused fix or feature | `balanced` | Show a redacted preview and selected candidate. |
| Complex | Architecture, migration, research, long context, dependent steps | `quality` | Ask for confirmation and show the reason. |
| High-risk | Security, auth, production, secrets, sensitive data | `quality` | Require confirmation; explain that routing is advisory. |

Signals are evidence for a policy, not proof of task difficulty. Low confidence
or unavailable model information must lead to review or fallback, never a
silent down-route.

## 3. Target model settings

For each target, expose:

- a candidate for `economy`, `balanced`, and `quality`;
- the date and source of provider-catalogue verification;
- an availability state: `verified`, `unverified`, `unavailable`, or
  `unknown`;
- a session model lock and a manual model override;
- a fallback: keep the target's current/native model when a candidate is
  unavailable or the policy confidence is insufficient.

The current CLI configuration stores candidate strings only. It does not yet
perform live availability verification, so all candidates should be presented
as **unverified** unless the user has checked the active account and CLI.
`--model` is a user override for the initial invocation; it must visibly carry
the same unverified state. A `--tier` override cannot lower a policy route that
is already `quality`.

## 4. Prompt-structuring settings

Offer exactly these modes:

| Mode | Behaviour |
| --- | --- |
| Off | Send the original prompt unchanged. |
| Heuristic | Add a short deterministic delivery discipline for non-trivial tasks; no local model runs. |
| Local model | After explicit consent, ask a loopback-only local model for a structured draft. Preserve the original prompt as the source of truth. |

Expose the selected local tag, endpoint, timeout, maximum input length, and
secret-detection warning. The UI must make clear that a local rewrite can add
tokens and latency, can be wrong, and must not invent requirements. A diff or
original-versus-draft review should be available before provider execution.

The current `relay models list/status/recommend` commands can populate an
initial local catalogue view. They inspect the project catalogue and direct
loopback runtime only; their RAM recommendation and installed-tag status must
not be presented as model-quality or provider-availability evidence.

## 5. Privacy and security settings

- Local processing is off by default and requires explicit consent.
- Accept only a direct loopback model endpoint; never expose an inference port
  to the LAN through a convenience setting.
- When a possible secret is detected, bypass local-model processing and show a
  concise warning. Do not claim complete secret detection.
- Redact prompt text in previews and telemetry by default. Showing raw text or
  retaining it must be a separate, informed opt-in.
- Require an explicit execution confirmation when a command can call a
  provider.
- Distinguish provider authentication from Relay's project-local state; the
  Claude Code native auth flow is not isolated by the current MVP.

## 6. Measurement and governance

Show, when known, the target, candidate model, reason, route tier, confidence
signal, local-model use, and fallback state. Treat estimated cost as an estimate
and provider-reported token/cost values as measurements only when they are
actually available.

Opt-in evaluation telemetry should record only what is needed for the protocol:
anonymised task ID, route, model, token/cost fields, elapsed time, overrides,
retries, and acceptance outcome. It must not record raw prompts by default.

The current headless `--record` workflow uses an explicit destination and
stores aggregate JSONL fields only. The interface must state that it does not
score quality automatically and that a `baseline` / `relay` condition label
does not itself make the runs comparable.

Version the model catalogue and policy. Require a pre-registered, held-out
evaluation showing non-inferior outcomes and lower total cost before enabling
automatic routing for any task class. See
[EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md) for the full gate.

## 7. Acceptance criteria for the future interface

1. A user can see and override the candidate before a provider call.
2. The UI labels first-turn-only behaviour accurately.
3. An unavailable or unverified candidate cannot be represented as a guarantee.
4. Original prompt text remains recoverable and authoritative after any local
   rewrite.
5. The privacy defaults survive restart and do not depend on global CLI config.
6. A measurement view distinguishes policy-fixture agreement from real provider
   task outcomes, token usage, and total cost.
