# Contributing to Compsy Relay

Thank you for contributing. Relay changes routing policy, model selection, and
prompt handling, so they are product and security decisions as well as code
changes. Start a short issue or discussion before making a material change to
provider integration, local-model behaviour, privacy, or automatic execution.

## Contribution principles

1. Keep all work project-local. Do not add shell aliases, modify a user’s
   global Codex, Claude, or Ollama configuration, or introduce a background
   service without an explicitly reviewed design.
2. Never commit raw prompts, completions, credentials, cookies, provider session
   identifiers, local model weights, terminal logs, .state/ content, or .venv/
   content.
3. Treat model identifiers as account-dependent candidates. Do not present a
   configured candidate as available until the target account and CLI have been
   explicitly tested.
4. Do not claim a routing improvement, a quality improvement, lower cost, or
   fewer tokens without a reproducible, paired evaluation that includes
   acceptance criteria and reported usage.
5. Preserve user intent. A local helper model may draft structure, but the
   original user request must remain authoritative.
6. Keep automatic behaviour conservative. New downloads, provider calls,
   network changes, and local prompt processing must require clear, explicit
   user consent.

## Prepare a change

1. Fork the repository and create a focused branch.
2. Describe the motivation, expected user-visible behaviour, failure mode, and
   privacy/security impact in the pull request.
3. Add deterministic tests for every routing decision, boundary, or safety
   guard that changes.
4. Update user-facing English documentation alongside implementation changes.
5. Run the local verification suite:

```zsh
./bin/bootstrap
./bin/test
./bin/test-package
python3 -m compileall -q src tests
python3 tools/audit_release.py
git diff --check
./bin/relay evaluate
```

The commands above are intended to be local. Do not include a provider call in
an ordinary test suite. If a change needs a live smoke test, make it benign,
short, explicit, and separately documented.

## Changes to routing policy or model catalogues

For a change to the classifier, model candidates, local helper catalogue, or
prompt structuring:

- state which tasks the policy should affect and which it must not affect;
- add or revise labelled fixtures, including counterexamples and a failure case;
- explain why the rule is interpretable and how a user can override it;
- record provider/model version, account assumptions, cache assumptions, and
  quality criteria for any live experiment;
- keep a local helper model separate from the provider model it assists;
- use an explicit installer and licence review for any new local model tag.

The test fixture score is a policy-regression metric. It must not be described
as universal routing accuracy or proof that the selected model is optimal.

## Changes to integrations or privacy boundaries

Routing integrations must keep their declared scope. A first-turn launcher is
not a per-message router, and an advisory hook is not a prompt interceptor.
Changes that alter these boundaries need an explicit architecture and security
review.

In particular:

- a local prompt processor must use a literal loopback endpoint, disable
  inherited proxies, reject redirects, and retain the original request;
- model downloads must remain explicit network operations and must not happen
  during bootstrap;
- provider execution must require explicit acknowledgement;
- any benchmark record must remain prompt-free and must not store a provider
  session ID, repository path, or completion text;
- isolation claims must name the boundary that remains outside Relay’s control.

Read [SECURITY.md](SECURITY.md), [the integration guide](docs/INTEGRATIONS.md),
and [the evaluation protocol](docs/EVALUATION_PROTOCOL.md) before proposing
such a change.

## Pull-request review

Reviewers should be able to answer:

1. What exact behaviour changed?
2. Does it preserve project-local isolation and explicit consent?
3. Are its limits documented without overstating model quality or savings?
4. Which tests ran, and which provider checks were intentionally not run?
5. Could it expose a prompt, secret, account state, or global configuration?

If the change needs an authority, account, model licence, or measurement that is
not available, leave the behaviour disabled by default and document the
remaining work rather than guessing.
