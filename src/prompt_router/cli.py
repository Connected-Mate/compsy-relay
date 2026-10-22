from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from .benchmark import BenchmarkError, append_headless_record, benchmark_report, benchmark_schema
from .catalog import CatalogError, load_local_catalog, local_model_overview, profile_for_id
from .config import DEFAULT_CONFIG_PATH, ConfigError, load_config, project_root_for_config
from .codex_app_server import AppServerError, discover_models
from .engine import build_plan, command_preview
from .evaluation import run_fixture_evaluation


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="relay",
        description="Local, conservative prompt routing for the first turn of Codex or Claude Code.",
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="Project-local router TOML file")
    subcommands = parser.add_subparsers(dest="action", required=True)

    for action, help_text in (
        ("plan", "Classify and preview a route without calling an external model."),
        ("run", "Run the chosen CLI after an explicit --execute acknowledgement."),
    ):
        sub = subcommands.add_parser(action, help=help_text)
        sub.add_argument("target", choices=("codex", "claude"))
        sub.add_argument("prompt", nargs="*", help="Prompt, or pipe it through stdin")
        sub.add_argument("--prompt-file", type=Path, help="Read prompt from a UTF-8 text file")
        sub.add_argument("--tier", choices=("economy", "balanced", "quality"), help="Explicit tier preference; a lower tier cannot replace a quality safety route.")
        sub.add_argument("--model", dest="model_override", help="Explicit provider-model identifier; availability is not verified by Relay.")
        sub.add_argument("--json", action="store_true", help="Write the route plan as JSON")
        sub.add_argument(
            "--show-prompt",
            action="store_true",
            help="Include prompt text in the preview or JSON output (it may remain in terminal history).",
        )
        if action == "run":
            sub.add_argument("--execute", action="store_true", help="Required: may consume provider tokens and start a CLI session")
            sub.add_argument("--headless", action="store_true", help="Use Codex exec JSONL or Claude print JSON; intended for bounded smoke tests and benchmarks.")
            sub.add_argument("--max-budget-usd", type=_positive_float, help="Claude headless only: provider budget ceiling in USD.")
            sub.add_argument("--record", type=Path, help="Append a prompt-free benchmark record; requires --headless and --execute.")
            sub.add_argument("--task-id", help="Opaque benchmark task ID used with --record; never include prompt text or a repository path.")
            sub.add_argument("--condition", choices=("baseline", "relay"), help="Benchmark condition used with --record.")
            sub.add_argument("--quality-passed", action="store_true", help="With --record, assert that pre-defined acceptance criteria were checked and passed.")

    doctor = subcommands.add_parser("doctor", help="Inspect only project-local prerequisites and target binaries.")
    doctor.add_argument("--json", action="store_true")

    evaluate = subcommands.add_parser("evaluate", help="Evaluate deterministic routing fixtures; does not call a model.")
    evaluate.add_argument("--fixtures", type=Path, help="Routing fixture JSONL; defaults beside the selected config")
    evaluate.add_argument("--json", action="store_true")

    models = subcommands.add_parser("models", help="Inspect, recommend, or explicitly install a project-local helper model.")
    models.add_argument("operation", nargs="?", choices=("list", "status", "recommend", "install"), default="list")
    models.add_argument("model", nargs="?", help="Catalogued local model tag; install defaults to the conservative recommendation.")
    models.add_argument("--memory-gib", type=_positive_int, help="Override detected RAM for a portable recommendation check.")
    models.add_argument("--json", action="store_true")
    models.add_argument("--execute", action="store_true", help="Required for models install because it can download model weights.")

    providers = subcommands.add_parser("provider-models", help="Show configured provider candidates; optionally discover Codex App Server model metadata.")
    providers.add_argument("target", choices=("codex", "claude"))
    providers.add_argument("--discover", action="store_true", help="For Codex only, start the local App Server and call model/list without a model turn.")
    providers.add_argument("--json", action="store_true")

    benchmark = subcommands.add_parser("benchmark", help="Generate a prompt-free benchmark schema or report paired A/B results.")
    benchmark.add_argument("operation", nargs="?", choices=("schema", "report"), default="schema")
    benchmark.add_argument("--runs", type=Path, help="JSONL benchmark record file; required for benchmark report.")
    benchmark.add_argument("--json", action="store_true")

    scaffold = subcommands.add_parser("settings-document", help="Print a high-quality Claude/Codex prompt to draft the user-settings document.")
    scaffold.add_argument("--target", choices=("codex", "claude"), default="claude")
    scaffold.add_argument("--json", action="store_true")
    scaffold.add_argument("--show-prompt", action="store_true", help="Include the generated settings prompt in output.")
    scaffold.add_argument("--execute", action="store_true", help="Required to send the settings-document prompt to the selected CLI")
    return parser


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def _positive_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive number") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive number")
    return parsed


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Support a natural `relay run codex --execute "prompt"` ordering.

    `argparse` cannot intermix a `nargs="*"` positional prompt with subcommand
    options.  Treat only non-flag trailing arguments as additional prompt words;
    unknown flags still fail fast instead of being smuggled into a prompt.
    """
    parser = _parser()
    args, trailing = parser.parse_known_args(argv)
    if args.action in {"plan", "run"}:
        unknown_flags = [value for value in trailing if value.startswith("-")]
        if unknown_flags:
            parser.error("unrecognized arguments: " + " ".join(unknown_flags))
        args.prompt.extend(trailing)
    elif trailing:
        parser.error("unrecognized arguments: " + " ".join(trailing))
    return args


def _read_prompt(args: argparse.Namespace) -> str:
    if args.prompt_file:
        return args.prompt_file.read_text(encoding="utf-8")
    if args.prompt:
        return " ".join(args.prompt)
    if not sys.stdin.isatty():
        return sys.stdin.read()
    raise ValueError("Provide a prompt as an argument, through --prompt-file, or on stdin.")


def _settings_document_prompt() -> str:
    return """Draft a concise, implementation-ready settings specification for a local CLI prompt router.

The router sits in front of Codex CLI and Claude Code for the initial user turn. It classifies a task locally, proposes a model tier, and may improve a prompt using a loopback-only local model. The document must be in English and include:
1. user goals and non-goals;
2. privacy defaults and informed-consent copy;
3. settings schema (cost/quality preference, target-specific models, local-model opt-in, redaction, confirmation thresholds);
4. decision table for task complexity versus model tier;
5. UX text for preview, review, fallback, and error states;
6. telemetry policy: opt-in, local-only by default, never store raw prompts without consent;
7. acceptance criteria and a small evaluation plan.

Do not invent provider guarantees or claim exact token savings. Clearly distinguish an MVP wrapper (first turn only) from a future full-session integration. State that hooks are advisory and that a full per-turn product requires Codex App Server and the Claude Agent SDK."""


def _print_plan(plan: Any, as_json: bool, show_prompt: bool) -> None:
    if as_json:
        print(json.dumps(plan.to_dict(include_prompt=show_prompt), ensure_ascii=False, indent=2))
        return
    print(f"Target: {plan.target}")
    print(f"Task class: {plan.classification.task_kind} (confidence {plan.classification.confidence:.0%})")
    print(f"Requested provider model: {plan.selected_model} ({plan.model_source})")
    print(f"Prompt enhancer: {plan.prompt.method}")
    if plan.classification.signals:
        print("Signals: " + "; ".join(plan.classification.signals))
    print("\nInvocation preview:")
    print(command_preview(plan, include_prompt=show_prompt))
    if not show_prompt:
        print("Prompt text is redacted from output. Re-run with --show-prompt to inspect it explicitly.")
    if plan.target == "claude":
        print("Claude execution also loads this project's advisory hook settings; it does not modify ~/.claude.")
    print("Scope: the wrapper selects the initial CLI invocation only. Native TUI follow-up turns can change model independently.")
    if plan.warnings:
        print("\nWarnings:")
        for warning in plan.warnings:
            print(f"- {warning}")


def _doctor(config: dict[str, Any], root: Path) -> dict[str, Any]:
    local_models = local_model_overview(config, catalog_path=root / "config" / "local-model-profiles.toml")
    return {
        "project_root": str(root),
        "venv_present": (root / ".venv" / "bin" / "python").exists(),
        "isolated_model_store": str(root / ".state" / "ollama-models"),
        "targets": {
            target: {
                "command": entry["command"],
                "found": shutil.which(entry["command"]) is not None,
                "configured_candidates": entry["models"],
                "availability": "not checked: provider access varies by account, authentication, and CLI version",
            }
            for target, entry in config["targets"].items()
        },
        "local_enhancement": {
            "configured": config["policy"]["enhancer"],
            "consented": config["policy"]["local_prompt_processing_allowed"],
            "endpoint": config["local_model"]["base_url"],
            "model": config["local_model"]["model"],
        },
        "local_models": {
            "runtime_reachable": local_models["runtime"]["reachable"],
            "installed_models": local_models["runtime"]["installed_models"],
            "configured_model_installed": next(
                (model["installed"] for model in local_models["models"] if model["configured"]),
                False,
            ),
            "runtime_error": local_models["runtime"]["error"],
        },
    }


def _execution_environment(target: str, config: dict[str, Any], root: Path | None = None) -> dict[str, str] | None:
    """Prepare target-specific process state without changing user configuration.

    Claude Code does not expose an equivalently documented project-local state
    root for its normal interactive authentication flow. Its advisory launcher
    therefore adds only a project settings file and never writes ~/.claude.
    """
    execution = config.get("execution", {})
    root_resolved = (root or DEFAULT_CONFIG_PATH.parents[1]).resolve()
    if target == "claude":
        # Claude Code has no documented equivalent of CODEX_HOME for this
        # interactive flow.  Supplying only the project path lets its explicit
        # local settings file locate the advisory hook without writing ~/.claude.
        environment = os.environ.copy()
        environment.pop("CODEX_HOME", None)
        environment.pop("CODEX_SQLITE_HOME", None)
        environment["RELAY_PROJECT_ROOT"] = str(root_resolved)
        return environment
    if target != "codex" or not execution.get("isolate_codex_state", False):
        return None
    state_dir = (root_resolved / str(execution.get("codex_state_dir", ".state/codex-home"))).resolve()
    try:
        state_dir.relative_to(root_resolved)
    except ValueError as exc:
        raise RuntimeError("codex_state_dir must resolve inside the Relay project") from exc
    state_root = root_resolved / ".state"
    state_root.mkdir(mode=0o700, exist_ok=True)
    state_root.chmod(0o700)
    state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    state_dir.chmod(0o700)
    sqlite_dir = state_dir / "sqlite"
    sqlite_dir.mkdir(mode=0o700, exist_ok=True)
    sqlite_dir.chmod(0o700)
    environment = os.environ.copy()
    if execution.get("sanitize_environment", True):
        # The isolated state must not silently inherit provider credentials or
        # proxy settings from an unrelated terminal session.  A user who needs
        # such an integration can opt out explicitly in the project config.
        for name in (
            "OPENAI_API_KEY",
            "OPENAI_ORG_ID",
            "OPENAI_PROJECT_ID",
            "ANTHROPIC_API_KEY",
            "OLLAMA_API_KEY",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "http_proxy",
            "https_proxy",
            "all_proxy",
            "NO_PROXY",
            "no_proxy",
        ):
            environment.pop(name, None)
    environment["CODEX_HOME"] = str(state_dir)
    environment["CODEX_SQLITE_HOME"] = str(sqlite_dir)
    environment["RELAY_PROJECT_ROOT"] = str(root_resolved)
    return environment


def _invocation_for_execution(
    plan: Any,
    root: Path,
    *,
    headless: bool = False,
    max_budget_usd: float | None = None,
) -> list[str]:
    """Attach target-local settings and an optional bounded headless surface."""
    if plan.target == "codex":
        if max_budget_usd is not None:
            raise ValueError("--max-budget-usd is currently supported only by Claude headless runs")
        if not headless:
            return plan.invocation
        # `exec --json` exposes a final usage event. `--ephemeral` avoids
        # retaining a benchmark session in the already project-local state.
        return [plan.command, "exec", "--ephemeral", "--json", *plan.invocation[1:]]

    settings = root / "integrations" / "claude-code" / "settings.json"
    if not settings.is_file():
        raise RuntimeError(f"Claude Code integration settings not found: {settings}")
    if headless:
        invocation = [
            plan.command,
            "--setting-sources",
            "project",
            "--settings",
            str(settings),
            "--print",
            "--no-session-persistence",
            "--output-format",
            "json",
        ]
        if max_budget_usd is not None:
            invocation.extend(["--max-budget-usd", str(max_budget_usd)])
        return [*invocation, *plan.invocation[1:]]
    return [
        plan.command,
        "--setting-sources",
        "project",
        "--settings",
        str(settings),
        *plan.invocation[1:],
    ]


def _render_models(payload: dict[str, Any], *, operation: str, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if operation == "recommend":
        recommendation = payload["recommendation"]
        host = recommendation["host"]
        print(f"Detected host: {host['system']} {host['machine']}, memory: {host['memory_gib'] or 'unknown'} GiB")
        print(f"Conservative starting profile: {recommendation['selected']['id']}")
        print(recommendation["selected"]["recommendation"])
        print(f"Note: {recommendation['warning']}")
        return

    runtime = payload["runtime"]
    print(f"Local helper runtime: {payload['catalog']['runtime']}")
    if runtime["reachable"]:
        installed = ", ".join(runtime["installed_models"]) or "none"
        print(f"Loopback runtime reachable; installed tags: {installed}")
    else:
        print("Loopback runtime is not reachable. Start bin/serve-local-ollama before checking installed tags.")
        if runtime["error"]:
            print(f"Runtime detail: {runtime['error']}")
    if operation == "status":
        return
    print("\nCatalogued helper models:")
    for profile in payload["models"]:
        markers = []
        if profile["configured"]:
            markers.append("configured")
        if profile["installed"]:
            markers.append("installed")
        state = f" ({', '.join(markers)})" if markers else ""
        print(
            f"- {profile['id']}{state}: {profile['role']} "
            f"[recommended memory: {profile['recommended_memory_gib']} GiB]"
        )
    print("\n" + payload["important_limit"])


def _models_action(args: argparse.Namespace, config: dict[str, Any], root: Path) -> int:
    catalog_path = root / "config" / "local-model-profiles.toml"
    overview = local_model_overview(config, args.memory_gib, catalog_path=catalog_path)
    if args.operation in {"list", "status", "recommend"}:
        if args.model:
            raise ValueError("A model tag is only accepted with `relay models install`")
        _render_models(overview, operation=args.operation, as_json=args.json)
        return 0

    catalog = load_local_catalog(catalog_path)
    selected = profile_for_id(catalog, args.model) if args.model else overview["recommendation"]["selected"]
    if selected is None:
        known = ", ".join(profile["id"] for profile in catalog["models"])
        raise ValueError(f"Unknown local model tag {args.model!r}. Choose one of: {known}")
    installed = selected["id"] in set(overview["runtime"]["installed_models"])
    payload = {
        "operation": "install",
        "selected": selected,
        "installed": installed,
        "will_execute": bool(args.execute and not installed),
        "warning": "Installing downloads model weights from the Ollama registry. It is an explicit network action; local inference remains loopback-only after verified startup.",
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Selected local helper model: {selected['id']}")
        print(selected["recommendation"])
        print(payload["warning"])
        if installed:
            print("It is already installed in the reachable isolated runtime; no download will run.")
        elif not args.execute:
            print("Preview only. Re-run with --execute to download after starting bin/serve-local-ollama.")
    if installed or not args.execute:
        return 0
    installer = root / "bin" / "pull-local-model"
    if not installer.is_file() or not os.access(installer, os.X_OK):
        raise RuntimeError(f"Project-local model installer not found or not executable: {installer}")
    return subprocess.run([str(installer), selected["id"]], cwd=root, check=False).returncode


def _benchmark_action(args: argparse.Namespace) -> int:
    if args.operation == "schema":
        payload = benchmark_schema()
    else:
        if args.runs is None:
            raise ValueError("`relay benchmark report` requires --runs PATH")
        payload = benchmark_report(args.runs)
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif args.operation == "schema":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Benchmark records: {payload['records']}; paired tasks: {payload['paired_tasks']}; quality-qualified pairs: {payload['quality_qualified_pairs']}")
        print(payload["conclusion"])
        print(payload["quality_conclusion"])
        if payload["token_savings"]:
            savings = payload["token_savings"]
            change = f"{savings['percent_change']:.1%}" if savings["percent_change"] is not None else "n/a"
            print(f"Reported token delta: {savings['delta_tokens']} ({change} relative to baseline).")
    return 0


def _provider_models_action(args: argparse.Namespace, config: dict[str, Any], root: Path) -> int:
    target_config = config["targets"][args.target]
    candidates = target_config["models"]
    payload: dict[str, Any] = {
        "target": args.target,
        "command": target_config["command"],
        "configured_candidates": candidates,
        "discovery": {
            "status": "not-run",
            "limitation": "Configured candidates are a local policy. Their availability varies by account, authentication, provider, and CLI version.",
        },
    }
    if args.discover:
        if args.target == "codex":
            discovery = discover_models(
                target_config["command"],
                _execution_environment("codex", config, root),
            )
            listed_ids = {item["id"] for item in discovery["models"]} | {item["model"] for item in discovery["models"]}
            payload["discovery"] = {
                "status": "completed",
                **discovery,
                "candidate_listed": {tier: candidate in listed_ids for tier, candidate in candidates.items()},
            }
        else:
            payload["discovery"] = {
                "status": "not-implemented",
                "limitation": "Claude Code's native CLI has no equivalent safe local model-list command in this wrapper. A future Claude Agent SDK streaming client should use supportedModels() before per-turn routing; Relay will not spend a provider request merely to probe aliases.",
            }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Target: {payload['target']}")
        print("Configured candidates:")
        for tier, candidate in candidates.items():
            print(f"- {tier}: {candidate}")
        discovery = payload["discovery"]
        print(f"Discovery: {discovery['status']}")
        if discovery["status"] == "completed":
            print(f"Codex App Server returned {len(discovery['models'])} model entries without starting a model turn.")
            for tier, listed in discovery["candidate_listed"].items():
                print(f"- candidate {tier}: {'listed' if listed else 'not listed'}")
        print(discovery["limitation"])
    return 0


def _recorded_execution(
    invocation: list[str],
    environment: dict[str, str] | None,
    args: argparse.Namespace,
    plan: Any,
) -> int:
    """Run a bounded CLI surface and persist aggregate telemetry only."""
    started = time.monotonic()
    completed = subprocess.run(
        invocation,
        check=False,
        env=environment,
        capture_output=True,
        text=True,
        errors="replace",
    )
    elapsed_ms = round((time.monotonic() - started) * 1000)
    if completed.stdout:
        sys.stdout.write(completed.stdout)
    if completed.stderr:
        sys.stderr.write(completed.stderr)
    record = append_headless_record(
        args.record,
        task_id=args.task_id,
        condition=args.condition,
        target=plan.target,
        selected_model=plan.selected_model,
        returncode=completed.returncode,
        output=completed.stdout,
        latency_ms=elapsed_ms,
        quality_passed=args.quality_passed,
    )
    usage_state = "parsed usage" if record["usage"] else "no usage parsed"
    print(f"Benchmark record written to {args.record} ({usage_state}; raw prompt and provider output were not saved).", file=sys.stderr)
    return completed.returncode


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        config = load_config(args.config)
        project_root = project_root_for_config(args.config)
        if args.action in {"plan", "run"}:
            plan = build_plan(
                args.target,
                _read_prompt(args),
                config,
                tier_override=args.tier,
                model_override=args.model_override,
            )
            _print_plan(plan, args.json, args.show_prompt)
            if args.action == "run":
                if not args.execute:
                    print("\nNot executed. Re-run with --execute after reviewing the plan.", file=sys.stderr)
                    return 3
                if args.record and not args.headless:
                    raise ValueError("--record requires --headless so Relay can parse a bounded JSON result")
                if args.record and (not args.task_id or not args.condition):
                    raise ValueError("--record requires both --task-id and --condition baseline|relay")
                if args.quality_passed and not args.record:
                    raise ValueError("--quality-passed is meaningful only with --record")
                if args.max_budget_usd is not None and not args.headless:
                    raise ValueError("--max-budget-usd requires --headless")
                # A child CLI can write immediately in non-interactive mode;
                # make the consent preview visible before it receives a prompt.
                sys.stdout.flush()
                if shutil.which(plan.command) is None:
                    raise RuntimeError(f"Target command not found: {plan.command}")
                invocation = _invocation_for_execution(
                    plan,
                    project_root,
                    headless=args.headless,
                    max_budget_usd=args.max_budget_usd,
                )
                environment = _execution_environment(args.target, config, project_root)
                if args.record:
                    return _recorded_execution(invocation, environment, args, plan)
                return subprocess.run(invocation, check=False, env=environment).returncode
            return 0

        if args.action == "doctor":
            diagnosis = _doctor(config, project_root)
            if args.json:
                print(json.dumps(diagnosis, ensure_ascii=False, indent=2))
            else:
                print(json.dumps(diagnosis, ensure_ascii=False, indent=2))
            return 0

        if args.action == "evaluate":
            fixtures = args.fixtures or Path(args.config).resolve().parent / "evaluation-fixtures.jsonl"
            result = run_fixture_evaluation(fixtures, config)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(f"Routing fixtures: {result['passed']}/{result['total']} passed ({result['accuracy']:.0%})")
                for case in result["cases"]:
                    print(f"- {case['target']}: expected {case['expected_tier']}, got {case['actual_tier']} {'✓' if case['passed'] else '✗'}")
            return 0 if result["passed"] == result["total"] else 1

        if args.action == "models":
            return _models_action(args, config, project_root)

        if args.action == "provider-models":
            return _provider_models_action(args, config, project_root)

        if args.action == "benchmark":
            return _benchmark_action(args)

        if args.action == "settings-document":
            plan = build_plan(args.target, _settings_document_prompt(), config)
            _print_plan(plan, args.json, args.show_prompt)
            if args.execute:
                sys.stdout.flush()
                if shutil.which(plan.command) is None:
                    raise RuntimeError(f"Target command not found: {plan.command}")
                return subprocess.run(
                    _invocation_for_execution(plan, project_root),
                    check=False,
                    env=_execution_environment(args.target, config, project_root),
                ).returncode
            print("\nNot executed. Re-run with --execute after reviewing the plan.", file=sys.stderr)
            return 0
    except (AppServerError, BenchmarkError, CatalogError, ConfigError, OSError, RuntimeError, ValueError) as exc:
        print(f"relay: {exc}", file=sys.stderr)
        return 2
    raise AssertionError(f"Unhandled action {args.action}")
