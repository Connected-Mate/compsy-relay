# Changelog

All notable changes to Compsy Relay are documented here.

## 0.3.0 — 2026-07-17

### Added

- A versioned local helper-model catalogue with explicit, project-local install
  previews and a required --execute download step.
- A prompt-free paired benchmark record and report format. It only summarises
  real recorded runs; it does not invent token or cost results.
- Bounded headless launcher paths intended for explicit smoke tests and
  benchmarks.
- An opt-in Codex App Server `model/list` discovery command that checks whether
  configured candidates appear in the local catalogue without starting a model
  turn.

### Changed

- The main documentation and CLI guidance are in English.
- The sample Codex candidate policy uses gpt-5.6-luna, gpt-5.6-terra, and
  gpt-5.6-sol; they remain account-dependent candidates, not a live entitlement
  lookup.
- Local Ollama documentation now distinguishes loopback inference safeguards
  from the explicit network download required to pull model weights.
- Product claims now explicitly distinguish deterministic fixture agreement,
  local smoke tests, provider smoke tests, and measured provider-token results.

## 0.2.0 — 2026-07-17

- First public release of Compsy Relay.
- Deterministic first-turn router for Codex CLI and Claude Code.
- Optional, consent-based local prompt structuring without a proxy or redirect;
  the original prompt is retained as the source of truth.
- Isolated Codex state, private project state directories, and a sanitised
  child-process environment by default.
- Redacted previews by default, cross-platform CI, and a local release audit.

## 0.1.0 — local prototype

- Research prototype with advisory Codex and Claude Code integrations.
