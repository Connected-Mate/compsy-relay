# Release checklist

Run these checks from the repository root before publishing a release:

```zsh
./bin/bootstrap
./bin/test
./bin/test-package
python3 -m compileall -q src tests tools
python3 tools/audit_release.py
git diff --check
./bin/relay evaluate
```

If the release changes local-model catalogues, benchmark code, or launchers,
also run the relevant safe inspections:

```zsh
./bin/relay models list
./bin/relay models recommend --memory-gib 24
./bin/relay benchmark schema
```

These are local checks. None contacts a provider or downloads model weights.

## Release gates

Before creating a tag, verify all of the following:

1. No private prompt, completion, API key, token, session ID, model weight,
   .state/ file, or virtual-environment file is staged. Confirm that .state/
   and .venv/ remain ignored.
2. The configured Codex and Claude strings are documented as **candidates**,
   not as an execution entitlement list. A Codex App Server `model/list`
   result may be reported as catalogue evidence, but it must still be
   distinguished from a successful authenticated completion. Check the target
   CLI and release test account for any candidate the release documentation
   presents as tested.
3. The local-helper catalogue says which tag is recommended for each memory
   range, but does not promise hardware fit, quality, price, or performance.
   An installer must still require explicit --execute before downloading
   weights.
4. The optional local path stays direct loopback only, with proxy/API-key
   removal and OLLAMA_NO_CLOUD startup verification. Its documentation must
   still state that pulling a model is a network download and that these
   safeguards are not a whole-machine offline guarantee.
5. Routing-policy, local-model, provider-launcher, and privacy changes receive
   a security review and deterministic regression tests.
6. CI is green on the supported macOS and Linux matrix.
7. Any real provider smoke test is short, benign, explicitly approved, and
   records the target, selected candidate, authentication scope, outcome, and
   whether usage may have been consumed. Do not publish a “works with Codex” or
   “works with Claude” claim that exceeds this evidence.
8. The release notes distinguish first-turn routing from later native
   interactive turns. Hooks must be called advisory, not interceptors.

## Claims gate

Do not claim that Relay “always selects the right model,” “reduces tokens,”
“reduces cost,” or “improves quality” unless a versioned, reproducible
evaluation supports that exact claim.

For a token or cost claim, retain the paired benchmark input and report:

- task identifiers and pre-defined acceptance criteria;
- baseline and Relay conditions, provider/model versions, and cache assumptions;
- provider-reported usage, cost when available, latency, failures, and
  exclusions;
- quality outcomes before aggregating token totals;
- the benchmark report and the date of measurement.

Use [EVALUATION_PROTOCOL.md](EVALUATION_PROTOCOL.md) and the explicit
prompt-free benchmark records. A lower model price or a shorter rewritten prompt
is not evidence of lower whole-task provider usage.

## Publish

Publication is deliberately separate from local verification:

1. Review the final diff and the generated package.
2. Merge only after the required CI run is green on main.
3. Create an annotated version tag and attach the release notes.
4. Link measured evaluation evidence where a performance claim is made; leave
   the claim out if the evidence is absent.
5. After publishing, re-run the install instructions in a clean, disposable
   checkout and record any provider smoke test separately from local tests.
