# Research notes and evidence — 17 July 2026

## Decision summary

Compsy Relay is currently a **reviewed first-turn launcher**, not a transparent
interceptor inside Codex CLI or Claude Code. It can classify one prompt, map it
to a configured candidate, optionally structure that prompt locally, and start
one target CLI after explicit confirmation.

That is useful for a controlled experiment, but it does **not** establish any
of the following product claims:

- that Relay chooses the best model for every task;
- that a configured model is available to every account;
- that it controls later messages in a native interactive session;
- that it reduces provider tokens, cost, or latency.

A persistent client built on a documented Codex App Server/SDK and Claude
SDK/API surface is required before the project can responsibly offer
per-message routing. It must then be evaluated against a fixed baseline, with
cache effects and task quality measured rather than assumed.

## Primary sources reviewed

These sources describe provider capabilities, not guarantees made by Relay. The
target CLI and the active account remain the authority on model availability,
usage, billing, and behaviour.

| Area | Relevant finding | Primary source |
| --- | --- | --- |
| Codex model candidates | Codex documents the gpt-5.6-luna, gpt-5.6-terra, and gpt-5.6-sol families used as the current example candidates in this repository. Access depends on the user’s plan, organisation, and client version. | [Codex models](https://learn.chatgpt.com/docs/models) |
| Persistent Codex control | App Server exposes a model list, per-turn model/effort input, token-usage information, and reroute events. It is the relevant future surface for a client that owns a conversation. | [Codex App Server](https://learn.chatgpt.com/docs/app-server) |
| Bounded Codex execution | The non-interactive codex exec JSON surface can emit structured events, including usage when the provider reports it. It is useful for bounded tests, not for taking over an interactive session. | [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode) |
| Codex hooks | Hooks can supply local, user-trusted automation or context. They are not a contractual mechanism for replacing a submitted prompt or changing the active model. | [Codex hooks](https://learn.chatgpt.com/docs/hooks) |
| Claude model selection | Claude Code accepts model configuration and aliases, but the active account/provider resolves them and can change the available set. | [Claude Code model configuration](https://code.claude.com/docs/en/model-config) |
| Claude hooks | UserPromptSubmit is an advisory hook surface. It can add context but should not be described as a reliable prompt-mutation or model-switching API. | [Claude Code hooks](https://code.claude.com/docs/en/hooks) |
| Claude bounded execution | Claude Code’s headless mode offers a bounded, machine-readable execution surface suitable for an explicit smoke test or benchmark. | [Claude Code headless mode](https://code.claude.com/docs/en/headless) |
| Claude measurement | The Claude Agent SDK documents usage/cost tracking concepts that a persistent client would need to collect consistently. | [Claude Agent SDK cost tracking](https://code.claude.com/docs/en/agent-sdk/cost-tracking) |
| Local runtime privacy controls | Ollama documents OLLAMA_NO_CLOUD; Relay verifies that its dedicated server reports this setting before using it. This does not make an intentional model pull an offline operation. | [Ollama FAQ](https://docs.ollama.com/faq) |
| Local model options | Qwen3 is the supported starting family for the local helper catalogue; Gemma 3 is an alternative that needs a separate licence and quality review. | [Qwen3](https://github.com/QwenLM/Qwen3), [Gemma 3 model card](https://ai.google.dev/gemma/docs/core/model_card_3) |

## Current model policy

The two model layers must not be conflated:

1. The **provider candidate** is passed to Codex CLI or Claude Code for the
   initial launch. The current sample Codex candidates are gpt-5.6-luna
   (economy), gpt-5.6-terra (balanced), and gpt-5.6-sol (quality); Claude
   candidates are haiku, sonnet, and opus. They are configuration strings, not
   a live per-account catalogue. Codex can additionally expose a current local
   App Server catalogue through `relay provider-models codex --discover`, but
   that discovery is still not a later execution entitlement guarantee.
2. The **local helper model** is optional. It only assists local classification
   and prompt structuring; it never replaces a provider model.

No local helper model is downloaded by bootstrap. The versioned catalogue is in
[config/local-model-profiles.toml](../config/local-model-profiles.toml), and
installation requires an explicit command and a running project-local Ollama
server:

```zsh
./bin/serve-local-ollama
./bin/relay models list
./bin/relay models recommend --memory-gib 24
./bin/relay models install qwen3:4b           # preview only
./bin/relay models install qwen3:4b --execute # explicit model download
```

The catalogue is deliberately conservative:

| Illustrative machine memory | Helper-model starting point | Intended use | Status in this laboratory |
| --- | --- | --- | --- |
| 8 GiB | qwen3:0.6b | Classification experiments; retain heuristic rewriting | Not evaluated here |
| 12–16 GiB | qwen3:1.7b | Classification and short structured drafts | Not evaluated here |
| 24 GiB | qwen3:4b | Classification and structured drafts with the original prompt preserved | Downloaded and locally smoke-tested |
| 32 GiB+ | qwen3:8b | Explicit A/B comparison only | Not evaluated here |
| 24 GiB alternative | gemma3:4b | Separate evaluation, including licence review | Not evaluated here |

“Jammer” is not an unambiguous, verifiable model tag in this project. Relay
does not silently interpret it or install a model under that name.

The RAM ranges above are starting points, not speed, quality, thermal, disk, or
compatibility guarantees. The installer checks that its dedicated loopback
server is already running, accepts catalogue tags by default, and keeps its
weights below .state/ollama-models/. A pull remains an explicit network download
from the configured Ollama registry.

## Evidence actually collected

The following observations are deliberately narrow. They separate local
implementation evidence from a provider-quality or token-saving result.

| Check | Result observed | What it establishes | What it does not establish |
| --- | --- | --- | --- |
| Current Relay 0.3 local suite | 63 deterministic unit/integration tests passed, along with compilation, format checks, and a 20-case policy-fixture run. | The current catalogue, App Server discovery client, benchmark parsing/reporting, local privacy guards, CLI construction, and regression cases are exercised without a provider completion. | Real-world model quality, account entitlement, whole-task success, or a token/cost result. Fixture agreement is not universal routing accuracy. |
| Local deterministic suite for release 0.2.0 | 33 unit/integration tests passed, along with package-build, compilation, and release-audit checks. | The released local policy, redaction, configuration, hooks, command construction, and isolation boundaries were exercised. | Provider model availability, answer quality, token use, or current uncommitted changes. Re-run the suite before a later release. |
| Optional local Qwen test | qwen3:4b was pulled into .state/ollama-models/ and returned a structured local rewrite. The original request stayed in the advisory envelope. | The optional local enhancer can complete one constrained loopback request on this 24 GiB Apple-silicon laboratory. | Superiority over heuristic structuring, behaviour on other hardware/models, or safety of arbitrary input. |
| Local-runtime safeguards | The dedicated Ollama process reported “Ollama cloud disabled: true”; the test also succeeded with deliberately invalid HTTP(S) proxy values. The observed Relay request used 127.0.0.1:11435, and the process inspection during that test showed only loopback TCP connections. | The tested launcher and enhancer respected their intended loopback/no-proxy path in that run. | A proof that every component on the host is offline, that a model pull is offline, or that future runtime versions have identical behaviour. |
| Codex App Server model discovery | `provider-models codex --discover` completed `initialize` and `model/list` against the installed Codex 0.144.4 App Server. It returned seven catalogue entries and listed the configured luna/terra/sol candidates; no `turn/start` was sent. | The current local App Server supports safe catalogue discovery and can be used before proposing a Codex candidate. | Provider authentication, a later completion, provider rerouting, or token savings. |
| Claude Code first-turn smoke test | A short, benign headless Relay run returned exactly `RELAY_SMOKE_OK` through the `haiku` candidate and project-local advisory settings. Claude reported 10 direct input tokens, cache fields, 83 output tokens, and $0.0255771 for that one run. | One authenticated first-launch/headless path reached Claude Code successfully and its documented JSON result can be parsed without saving raw output. | A baseline comparison, a cost or token saving, general model availability, later-turn routing, or benchmark quality. |
| Codex local adapter and isolated state | Planning, command construction, and the advisory plugin were exercised locally. A fresh isolated Codex headless execution then stopped at a 401 authentication response before provider model execution because its project-local CODEX_HOME did not have a separate sign-in. | Relay keeps the launched Codex state separate and fails before silently using normal Codex state. | A successful authenticated Codex provider run. No Codex provider tokens were intentionally consumed in that failed check. |

The Codex result is important: the current repository should say that its
**first-turn adapter is implemented and locally tested**, not that an
authenticated Codex provider run has been proven in every isolated setup. A
user who wants that test must sign in to the project-local Codex state and run a
short, approved request.

## What is not measured yet

No provider-token saving, cost saving, latency improvement, task-completion
rate, or universal routing-accuracy result is bundled with the repository.

The deterministic relay evaluate command measures agreement with hand-authored
expected tiers in the fixture file. It is a regression check for the
repository’s policy; it is not evidence that a tier is optimal. A high fixture
score can coexist with a poor real-world model choice if the labels or policy
are wrong.

The local helper model can also increase total usage. A structured draft adds
text; changing models can lose context-cache reuse; retries or a weaker answer
can consume more tokens than a stronger initial choice. These are reasons to
measure whole-task outcomes rather than infer savings from a lower-priced model
or a shorter user prompt.

## Required evaluation before any savings claim

Use the paired-run protocol in
[EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md). At a minimum:

1. Define harmless, representative tasks and acceptance criteria before
   execution. Keep raw prompts and repository paths out of benchmark records.
2. Run the same task under a fixed baseline and Relay condition, with the same
   relevant provider, model family, tool permissions, effort, and environment.
3. Record the provider-reported usage, cost when available, latency, selected
   model, and an opaque task identifier using the explicit headless record
   path.
4. Assess task quality blind to condition where practical. Do not compare token
   totals when one condition failed the acceptance criteria.
5. Report the paired sample, exclusions, cache assumptions, model/version
   dates, and uncertainty. The benchmark report is descriptive; it does not
   establish causality or future savings by itself.

The safe wording until such a study passes is: **“Relay proposes a reviewable
first-turn tier.”** It is not: “Relay always chooses the right model” or “Relay
lowers token consumption.”

## Product implications

The appropriate next milestones are:

1. Run in shadow mode and record user overrides without automatic switching.
2. Establish a held-out task set and quality rubric for the deterministic
   policy, Qwen helper candidates, and a no-rewrite baseline.
3. Authenticate an isolated Codex state and perform an explicit, bounded
   end-to-end smoke test. Repeat the same discipline for Claude Code.
4. Build a persistent client only on documented provider surfaces, with live
   availability lookup, session hysteresis, cache-aware switching limits, and a
   safe fallback to the current model.
5. Consider automatic switching only after non-inferior quality and total-cost
   evidence on held-out tasks.

Fine-tuning a local router is premature. It would require a consented,
anonymised, versioned training corpus and demonstrated improvement over the
transparent deterministic baseline and small local-model comparison. Private
prompts must not become a training set by default.
