# Codex CLI and Claude Code integrations

Relay is a **first-turn launcher**, not a transparent interceptor placed inside
either native CLI. Its supported integration is intentionally narrow: make a
local plan, show it to the user, and—only after `--execute`—start the selected
CLI with a configured `--model` candidate.

| Surface | What Relay controls | What Relay does not control |
| --- | --- | --- |
| `relay plan <target>` | Local classification, candidate selection, and optional local prompt structuring | Provider authentication, availability, billing, or a running session |
| `relay run <target> --execute` | The process arguments for the first launch, including `--model` | Later native interactive messages or an already-active model |
| Codex/Claude `UserPromptSubmit` hook | A short non-authoritative context recommendation | Replacing the prompt, changing the active model, or blocking a message |

The target CLI is the source of truth for accepted model identifiers. Relay does
not currently query a live model catalogue or retry another candidate when the
provider rejects one.

## First-turn controls shared by both targets

Every `plan` and `run` command accepts an explicit first-turn `--tier` or
`--model`:

```zsh
./bin/relay plan codex --tier quality "Review this migration."
./bin/relay plan claude --model sonnet "Explain this error."
```

`--tier` changes the policy tier only when it does not lower an already
`quality` route. `--model` is an explicit model identifier supplied by the
user; Relay does not validate its availability, so the provider may reject or
reroute it. Neither override changes a later native interactive turn.

The optional `--headless --execute` mode is for bounded smoke tests and
benchmarks, not a replacement for an interactive session. It uses a
machine-readable provider surface, captures usage only when the CLI reports it,
and can write an explicit prompt-free benchmark row with `--record`. See
[the evaluation protocol](EVALUATION_PROTOCOL.md) for the paired-run procedure.

## Codex CLI

### First-turn adapter

```zsh
./bin/relay plan codex "Rename total to subtotal in src/cart.py and run the focused test."
./bin/relay run codex --execute "Rename total to subtotal in src/cart.py and run the focused test."
```

The execution adapter passes the candidate from
`[targets.codex.models]` in `config/router.toml` as `codex --model <candidate>
<prompt>`. Before it starts Codex, it creates a project-local Codex state below
`.state/codex-home/` and sets `CODEX_HOME`, `CODEX_SQLITE_HOME`, and
`RELAY_PROJECT_ROOT`. With the default safety configuration, inherited provider
key and proxy environment variables are removed from that child process.

This can require a separate Codex sign-in on the first launch. It is an
isolation boundary for this launcher, not a claim that Codex itself has no other
machine-level behaviour. Relay does not intentionally edit `~/.codex`.

Authenticate the project-local Codex state explicitly when you are ready to
make provider calls:

```zsh
./bin/codex-with-relay login
```

`relay plan` is local and does not test authentication. A fresh isolated state
will reject a provider run until it has been authenticated through this native
Codex flow.

`./bin/codex-with-relay` is a convenience launcher for a raw Codex session with
the same project-local Codex state. By itself it does **not** classify a prompt
or select a model; use `relay plan` / `relay run` when a first-turn decision is
needed.

### Catalog discovery without a model turn

```zsh
./bin/relay provider-models codex --discover --json
```

This starts the official local Codex App Server, performs `initialize` and
`model/list`, then terminates it. It does **not** call `turn/start` or send a
user prompt. Relay reports whether its configured `luna`/`terra`/`sol`
candidates appear in that catalogue along with supported reasoning metadata.
The result is useful before proposing a candidate, but it is not an
authentication check, a guarantee of a later provider completion, or evidence
that the service will not reroute the request.

### Optional advisory plugin

The plugin at `plugins/relay-router` is deliberately advisory. It uses the
`UserPromptSubmit` hook to append a concise suggestion to the context. The
original prompt and the currently active model remain unchanged. Codex requires
the user to review and trust hooks; that review is intentional because a hook
is local code.

Install it only in Relay's isolated Codex state:

```zsh
cd /path/to/compsy-relay
mkdir -p .state/codex-home
chmod 700 .state .state/codex-home
CODEX_HOME="$PWD/.state/codex-home" CODEX_SQLITE_HOME="$PWD/.state/codex-home/sqlite" codex plugin marketplace add "$PWD"
CODEX_HOME="$PWD/.state/codex-home" CODEX_SQLITE_HOME="$PWD/.state/codex-home/sqlite" codex plugin add relay-router@personal
```

Then launch `./bin/codex-with-relay` and use Codex's hook UI to inspect and
approve the hook. If the lab cannot be found or the hook fails, it fails open:
the user prompt proceeds without Relay advice.

The plugin can advise on submitted prompts, but it is not a supported mechanism
for automatic model switching. Do not describe it as per-turn routing.

### Headless Codex measurement

```zsh
./bin/relay run codex --headless --execute \
  --record .state/benchmark/results.jsonl --task-id opaque-task-001 \
  --condition relay --quality-passed \
  "Perform the pre-defined harmless check."
```

For this mode Relay invokes `codex exec --ephemeral --json`, rather than the
normal interactive launch. It prints the provider output to the terminal and
may consume provider usage. When `--record` is supplied, Relay stores only the
aggregate record fields in the chosen JSONL file—not the prompt or provider
output. The `quality-passed` flag is a user assertion that pre-defined
acceptance criteria have already been checked; Relay does not judge quality.

## Claude Code

### First-turn adapter

```zsh
./bin/relay plan claude "Write a verifiable migration plan with rollback."
./bin/relay run claude --execute "Write a verifiable migration plan with rollback."
```

The execution adapter passes the candidate from
`[targets.claude.models]` as `claude --model <candidate> <prompt>`. It also
passes `--setting-sources project` and the project file
`integrations/claude-code/settings.json`, so the Relay advisory hook is loaded
for that invocation. This does not modify `~/.claude` and does not provide an
equivalent project-local replacement for Claude's native interactive
authentication state.

`./bin/claude-with-relay` starts a raw Claude Code session with those same
project settings. It does not itself choose a model. Use `relay run claude
--execute` for a reviewed first-turn launch.

### Advisory hook

The `UserPromptSubmit` hook reads the submitted text and emits only
`additionalContext` stating a suggested tier. It does not rewrite the prompt,
silently select a model, block a message, or store the prompt. If the hook or
the local lab is unavailable, it exits without blocking Claude Code.

The hook should not be treated as an authentication isolation mechanism. For a
product that must own authentication and select a model before **each** message,
build and test a separate persistent client with the documented Claude SDK/API
surface rather than relying on a hook.

### Headless Claude measurement

```zsh
./bin/relay run claude --headless --execute --max-budget-usd 0.25 \
  --record .state/benchmark/results.jsonl --task-id opaque-task-001 \
  --condition relay --quality-passed \
  "Perform the pre-defined harmless check."
```

For this mode Relay asks Claude Code for print-mode JSON with no session
persistence. `--max-budget-usd` is available only for a Claude headless run
and is a provider-side ceiling, not a promise of final cost. The same recording
rules apply: a record is explicit, does not include prompt or output text, and
does not establish a quality result by itself.

## Verify an integration responsibly

```zsh
./bin/relay doctor
./bin/relay plan codex --json "Explain this small error."
./bin/relay plan claude --json "Explain this small error."
```

Those commands do not call either provider. To test an actual target adapter,
use a real authenticated account and a harmless prompt with `--execute`.
Expect the target CLI to be the final authority on model access and to charge or
count usage according to its own rules. A successful local plan does not prove
that the candidate is available, that later turns use it, or that token use has
fallen.

`doctor` shows configured candidate strings and checks whether the local
helper-model runtime is reachable. It intentionally labels provider model
availability as unchecked. Use `relay models status` only to inspect the
loopback helper-model runtime; it does not inspect Codex or Claude account
entitlements.

For model-selection limits and product direction, see
[architecture](ARCHITECTURE.md). For the exact local state and privacy
boundaries, see [isolation](ISOLATION.md).
