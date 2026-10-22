# Local isolation and security boundary

## Scope of the laboratory

Relay is designed to keep its own files under this repository:

- `.venv/` is the project Python environment;
- `.state/` holds the isolated Codex state plus the optional Ollama model
  store and server audit log;
- `integrations/` and `plugins/` hold project-local demonstration settings and
  hook code;
- source, documentation, and tests remain in the repository.

The bootstrap and launcher scripts do not install shell aliases, modify
`~/.codex`, modify `~/.claude`, modify `~/.ollama`, change Homebrew, configure
`launchd`, or alter other applications. They are designed to avoid the global
Ollama model store by setting `OLLAMA_MODELS` to `.state/ollama-models/` for
the dedicated server and pull command.

No model is downloaded during bootstrap. `./bin/pull-local-model` is an
explicit network operation that downloads the chosen model weights into the
project store. Check disk space, memory, licence terms, and the exact tag before
running it.

Benchmark output is also explicit. `relay run --record PATH` never creates a
parent directory and does not constrain `PATH` to this project. To preserve the
laboratory boundary, create and use a project path such as
`.state/benchmark/results.jsonl`; do not put raw prompts, completions,
credentials, repository paths, or provider session IDs in a benchmark record.

## Current boundaries

| Component | Isolation supplied by Relay | Boundary that remains |
| --- | --- | --- |
| Relay code and virtual environment | Files are under this project | Terminal history and any user-selected `--show-prompt` output remain outside Relay's control. |
| Optional Ollama server | `127.0.0.1:11435`, `.state/ollama-models/`, private directories, proxy/API-key removal, and verified `OLLAMA_NO_CLOUD=true` startup | The server must be started manually; never expose its port to a LAN or the internet. Pulling weights is still a network download. |
| Codex through `relay run` | `CODEX_HOME` and `CODEX_SQLITE_HOME` below `.state/codex-home/`; provider-key and proxy variables are removed by default | A separate native sign-in may be required. This applies to the launched process, not every possible Codex behaviour outside Relay. |
| Claude through `relay run` | A project settings file is passed on the command line; Relay does not write `~/.claude` | Native Claude authentication and account state remain Claude Code's responsibility. No equivalent isolated interactive auth home is created. |

The scripts create the relevant `.state` directories with mode `0700`. Existing
files and the host operating system ultimately determine the effective access
control; use a normal encrypted user account and keep the repository in a
private location if prompts or local weights are sensitive.

## Local model safeguards

- The enhancer accepts only literal `http://127.0.0.1:<port>` or
  `http://[::1]:<port>` endpoints. It rejects hostnames, credentials, paths,
  query strings, proxies, and redirects.
- The HTTP client disables inherited proxy settings and bounds the local-model
  response size.
- Candidate OpenAI/Anthropic keys, GitHub/GitLab/Slack tokens, AWS keys, JWTs,
  and private-key material cause local enhancement to be skipped. This is a
  heuristic detector, not a complete DLP system.
- The local rewrite cannot silently replace the user request: Relay sends the
  original text as the source of truth and labels the generated restatement as
  a draft to verify.
- Planning output and JSON redact prompt text by default. `--show-prompt` is an
  explicit opt-in and can leave text in terminal scrollback or shell history.
- Provider execution requires `--execute` and is performed with an argument
  array, not a shell command string.
- A headless `--record` run saves only its explicit JSONL aggregate record:
  opaque task ID, condition, target, model, success/quality flags, reported
  usage, optional cost, and latency. It does not persist the raw prompt or
  provider output, but that output can still be printed to the terminal.

`OLLAMA_NO_CLOUD=true` is set for the dedicated Ollama process and the launcher
refuses to continue unless the server log confirms that cloud features are
disabled. No Ollama API key or proxy is supplied to the process. These settings
restrict this workflow; they do not independently prove that all software on the
machine is offline or that a downloaded model has no supply-chain risk.

## Important non-goals

- Relay does not guarantee that every provider request remains local. Codex and
  Claude Code are provider CLIs; use them only under the provider account and
  data-handling terms you have approved.
- Relay does not make Claude Code authentication fully isolated. A `--bare` or
  SDK-based workflow would need its own threat model and validation before it
  is automated.
- Relay does not treat a hook as an enforcement point. Both hooks fail open, so
  an unavailable local lab cannot prevent a user prompt from being sent.
- Relay does not guarantee secret detection. Do not paste credentials into
  prompts, source files, issue trackers, or terminal output.

Read [SECURITY.md](../SECURITY.md) for reporting guidance and
[INTEGRATIONS.md](INTEGRATIONS.md) for the exact CLI behaviour.
