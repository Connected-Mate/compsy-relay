# Security policy

Compsy Relay is experimental software. It is not a security control, a secret
manager, a data-loss-prevention system, or a guarantee that a provider request
remains local.

## Reporting a vulnerability

Do **not** open a public issue containing a private prompt, completion, token,
API key, cookie, provider session identifier, model file, or terminal log.

Use the repository’s private GitHub vulnerability-reporting flow when it is
available, or contact the maintainer through an agreed private channel. Include:

- a minimal reproduction that contains no sensitive data;
- the affected Relay version and operating-system/runtime versions;
- the impact and the prerequisites to reproduce it;
- a proposed mitigation, if you have one.

Do not expect a published response-time or bounty commitment from this
experimental project. A reporter should receive acknowledgement through the
chosen private channel when the report can be reproduced.

## Security boundaries supplied by Relay

Relay tries to keep the state it creates below the repository:

| Area | Safeguard implemented by Relay | Important remaining boundary |
| --- | --- | --- |
| Python environment and state | The bootstrap workflow creates .venv/ and .state/ below the project; managed state directories use private permissions. | Host permissions, full-disk encryption, backups, terminal scrollback, and repository location are outside Relay’s control. |
| Optional Ollama helper | The dedicated server binds to 127.0.0.1:11435, uses .state/ollama-models/, removes inherited proxy/API-key variables, sets OLLAMA_NO_CLOUD, constrains remotes to loopback, and refuses startup unless the server log confirms cloud features are disabled. | This is a workflow safeguard, not proof that every process on the machine is offline or that a model/runtime is free of supply-chain risk. |
| Local prompt enhancer | It accepts only a direct loopback HTTP endpoint, disables inherited proxies, rejects redirects, bounds response size, and skips local processing when a heuristic secret detector fires. | Secret detection is incomplete; local model software and the host still need their own security posture. |
| Codex launch | Relay sets project-local CODEX_HOME and CODEX_SQLITE_HOME for its launched process and removes inherited provider-key/proxy variables by default. | An isolated Codex state can require a separate sign-in. Relay does not control every behaviour of Codex outside the launched process. |
| Claude launch | Relay passes a project settings file and does not write .claude state. | Claude Code authentication, account state, and provider behaviour remain Claude Code’s responsibility. |
| Benchmark records | Explicit records are designed to contain only opaque task IDs, condition, selected model, result flags, aggregate usage/cost, and latency. | Provider output can still appear in a terminal, and users choose the record path. Never include prompt text or a provider session identifier. |

## Prompt and model-download handling

Relay redacts prompt text in planning output by default. The show-prompt option
is an explicit opt-in and can leave text in terminal scrollback or shell
history. Relay does not intentionally log raw prompts, but neither it nor this
policy can erase data already written by a terminal, target CLI, operating
system, or backup service.

Starting the dedicated Ollama server is local. **Pulling a model is not.** A
command such as the following explicitly downloads model weights from the
configured Ollama registry:

```zsh
./bin/relay models install qwen3:4b --execute
```

Review the tag, licence, disk space, source, and network policy before running
it. The isolation settings prevent Relay’s local inference path from using an
inherited HTTP proxy; they do not make downloads offline and do not verify the
integrity or safety of third-party weights beyond the underlying runtime.

Any execution command that starts Codex CLI or Claude Code can send data to the
selected provider and consume provider usage. It is intentionally gated behind
explicit execution. Review the provider’s account, data-handling, and billing
terms before use.

## Known limitations

- The classifier is deterministic and conservative, but it cannot guarantee the
  correct or cheapest model for a task.
- The helper-model catalogue is not a model-entitlement discovery service and
  does not guarantee that a local tag is suitable for a specific computer.
- The current launcher controls only an initial CLI turn. Later native
  interactive turns are not contractually routed by Relay.
- Codex and Claude hooks are advisory and fail open. They must not be relied on
  to block a sensitive prompt, replace user text, or enforce a model choice.
- Regex and marker-based secret checks are heuristic. Never paste credentials
  into prompts, source files, issue trackers, or terminal commands.
- The project does not replace provider, operating-system, repository, network,
  or organisation security controls.

For behaviour and privacy limits, also read
[docs/ISOLATION.md](docs/ISOLATION.md) and
[docs/INTEGRATIONS.md](docs/INTEGRATIONS.md).
