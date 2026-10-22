# Evaluation protocol: routing quality, total cost, and token use

## What must be demonstrated

The testable claim is deliberately narrower than “Relay always picks the best
model”:

> On a predefined task population, a reviewed routing policy can achieve
> non-inferior task outcomes at lower **total** cost or token use than an
> agreed baseline.

Total means the whole task: prompt and completion tokens, cached input effects,
local rewrite overhead, retries, follow-up turns, provider cost, time, and
human correction. A lower-tier first turn alone does not establish a saving.

No current repository fixture or unit test proves this claim. `relay evaluate`
only measures whether the deterministic router agrees with hand-authored labels
in `config/evaluation-fixtures.jsonl`.

## What Relay can measure today

Relay includes an opt-in, prompt-free measurement path:

```zsh
./bin/relay benchmark schema
mkdir -p .state/benchmark
./bin/relay run codex --headless --execute \
  --record .state/benchmark/results.jsonl --task-id opaque-task-001 \
  --condition relay --quality-passed \
  "Run the pre-defined harmless task."
./bin/relay benchmark report --runs .state/benchmark/results.jsonl
```

`--record` requires `--headless --execute`, an opaque `--task-id`, and a
`baseline` or `relay` condition. The command writes aggregate measurement
fields only; it does not save raw prompts or provider output. `--quality-passed`
is a user assertion after acceptance criteria have been checked—not an automated
quality score. The condition label does not create a baseline by itself: the
experimenter must freeze the baseline model/configuration and run the matched
task under both conditions.

For Codex, headless mode uses `codex exec --ephemeral --json`. For Claude,
headless mode uses print-mode JSON with no session persistence; it may also take
`--max-budget-usd <amount>`. Both modes make a real provider call and can
consume tokens or credits. Missing provider usage is recorded as missing, never
invented as zero.

## Pre-register the experiment

Before running provider tasks, record:

1. the provider, CLI version, model identifiers, account/organisation context,
   and date of model-catalogue verification;
2. the exact Relay commit, `router.toml`, local-model tag, hardware, and
   enhancer mode;
3. a hypothesis, minimum sample size, primary outcome, non-inferiority margin,
   cost or token threshold, and stopping rule;
4. the task population and exclusion rules;
5. whether raw prompts are available. Default to anonymised task IDs and
   metadata; raw prompts require documented consent.

Freeze a held-out evaluation set before changing routing rules or training any
model. Do not tune against that set.

## Build a representative corpus

Use consented, anonymised tasks across at least these classes:

- short explanation and navigation;
- focused bug fix and test repair;
- targeted feature and documentation;
- refactor and long technical context;
- migration, architecture, research, and multi-step planning;
- ambiguous request;
- security, authentication, production, or sensitive-data request.

For each task, define observable acceptance criteria: tests, build/lint checks,
review rubric, expected artefact, or human acceptance. Do not include private
code, secrets, or customer data without explicit approval.

## Compare matched conditions

For every task, run the same acceptance criteria under a randomized or
counterbalanced order:

| Condition | Purpose |
| --- | --- |
| Native CLI / normal chosen model | Baseline that represents the existing workflow. |
| Relay policy only | Isolates tier selection from prompt structuring. |
| Prompt structuring only | Isolates the rewrite effect from tier selection. |
| Relay policy + structuring | Tests the combined proposal. |
| Locked quality candidate | Useful upper reference; it is not automatically a ground truth. |

Use a fresh, comparable session for each condition or explicitly measure the
context-cache effect. Switching models inside a session can lose cache reuse;
do not hide that cost by measuring only the final call.

## Record outcomes without raw prompts by default

The current JSONL record format is available with `relay benchmark schema`.
One line represents one task condition and has this shape:

```json
{
  "task_id": "opaque-task-001",
  "condition": "baseline",
  "target": "codex",
  "model": "actual-provider-model-when-reported",
  "success": true,
  "quality_passed": true,
  "usage": {
    "input_tokens": 0,
    "cached_input_tokens": 0,
    "cache_creation_tokens": 0,
    "output_tokens": 0,
    "reasoning_output_tokens": 0,
    "total_tokens": 0
  },
  "cost_usd": 0.0,
  "latency_ms": 0
}
```

The zeroes above illustrate fields, not results. Record provider-reported token
values when available; preserve an unavailable usage object as missing rather
than zero. Keep the mapping from `task_id` to source material outside the
shared results set. Do not log prompt bodies, completions, credentials,
repository paths, or provider session IDs merely because token accounting is
enabled.

`relay benchmark report --runs PATH` pairs one `baseline` and one `relay`
record by `task_id`, excludes incomplete or target-mismatched pairs, and shows a
token delta only for quality-qualified pairs with complete reported usage. A
positive delta is descriptive evidence for that recorded set—not causal proof
or a promise for other tasks, users, models, or future versions.

## Analyse the result

Report, with confidence intervals where the sample permits:

- task success / acceptance rate and non-inferiority against baseline;
- median and distribution of total input, output, and cached tokens;
- provider cost and wall-clock latency per completed task;
- number of follow-up turns, retries, overrides, and rollbacks;
- routing confusion matrix against independently labelled task classes;
- local-model latency, memory, disk use, and any unexpected network egress.

Segment the analysis by task class and target. A win on simple explanations
does not justify applying the same policy to security or migration work.

## Deployment gates

1. **Shadow:** show recommendations only; record opt-in user overrides and
   reasons.
2. **Ask:** require explicit confirmation before every first-turn model choice.
3. **Limited automatic use:** permit only task classes that meet the
   pre-registered non-inferiority and total-cost thresholds, with an immediate
   manual override and fallback to the current model.
4. **Per-turn routing:** consider only after a persistent SDK/App Server client
   has measured cache, session, and availability behaviour. Native CLI hooks
   are not sufficient.

If any high-risk class regresses, suspend automatic routing for that class.
Never claim “always the right model” from aggregate accuracy, and never claim
token reduction without matched provider measurements.

## When to train a local router

Train or fine-tune only after the deterministic baseline and small local model
have been evaluated on held-out, consented data. Pre-register a minimum gain
that exceeds statistical noise and operational cost. If the gain is absent,
do not train: a versioned policy catalogue is simpler, safer, and easier to
audit.
