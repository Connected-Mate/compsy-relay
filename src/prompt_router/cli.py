from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .config import DEFAULT_CONFIG_PATH, ConfigError, load_config, project_root_for_config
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
        sub.add_argument("--json", action="store_true", help="Write the route plan as JSON")
        sub.add_argument(
            "--show-prompt",
            action="store_true",
            help="Include prompt text in the preview or JSON output (it may remain in terminal history).",
        )
        if action == "run":
            sub.add_argument("--execute", action="store_true", help="Required: may consume provider tokens and start a CLI session")

    doctor = subcommands.add_parser("doctor", help="Inspect only project-local prerequisites and target binaries.")
    doctor.add_argument("--json", action="store_true")

    evaluate = subcommands.add_parser("evaluate", help="Evaluate deterministic routing fixtures; does not call a model.")
    evaluate.add_argument("--fixtures", type=Path, help="Routing fixture JSONL; defaults beside the selected config")
    evaluate.add_argument("--json", action="store_true")

    scaffold = subcommands.add_parser("settings-document", help="Print a high-quality Claude/Codex prompt to draft the user-settings document.")
    scaffold.add_argument("--target", choices=("codex", "claude"), default="claude")
    scaffold.add_argument("--json", action="store_true")
    scaffold.add_argument("--show-prompt", action="store_true", help="Include the generated settings prompt in output.")
    scaffold.add_argument("--execute", action="store_true", help="Required to send the settings-document prompt to the selected CLI")
    return parser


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

The router sits in front of Codex CLI and Claude Code for the initial user turn. It classifies a task locally, proposes a model tier, and may improve a prompt using a loopback-only local model. The document must be in French and include:
1. user goals and non-goals;
2. privacy defaults and informed-consent copy;
3. settings schema (cost/quality preference, target-specific models, local-model opt-in, redaction, confirmation thresholds);
4. decision table for task complexity versus model tier;
5. UX text for preview, review, fallback, and error states;
6. telemetry policy: opt-in, local-only by default, never store raw prompts without consent;
7. acceptance criteria and a small evaluation plan.

Do not invent provider guarantees or claim exact token savings. Clearly distinguish an MVP wrapper (first turn only) from a future full-session integration."""


def _print_plan(plan: Any, as_json: bool, show_prompt: bool) -> None:
    if as_json:
        print(json.dumps(plan.to_dict(include_prompt=show_prompt), ensure_ascii=False, indent=2))
        return
    print(f"Target: {plan.target}")
    print(f"Task class: {plan.classification.task_kind} (confidence {plan.classification.confidence:.0%})")
    print(f"Selected model: {plan.selected_model}")
    print(f"Prompt enhancer: {plan.prompt.method}")
    if plan.classification.signals:
        print("Signals: " + "; ".join(plan.classification.signals))
    print("\nInvocation preview:")
    print(command_preview(plan, include_prompt=show_prompt))
    if not show_prompt:
        print("Prompt text is redacted from output. Re-run with --show-prompt to inspect it explicitly.")
    if plan.target == "claude":
        print("Claude execution also loads this project's advisory hook settings; it does not modify ~/.claude.")
    if plan.warnings:
        print("\nWarnings:")
        for warning in plan.warnings:
            print(f"- {warning}")


def _doctor(config: dict[str, Any], root: Path) -> dict[str, Any]:
    return {
        "project_root": str(root),
        "venv_present": (root / ".venv" / "bin" / "python").exists(),
        "isolated_model_store": str(root / ".state" / "ollama-models"),
        "targets": {
            target: {"command": entry["command"], "found": shutil.which(entry["command"]) is not None}
            for target, entry in config["targets"].items()
        },
        "local_enhancement": {
            "configured": config["policy"]["enhancer"],
            "consented": config["policy"]["local_prompt_processing_allowed"],
            "endpoint": config["local_model"]["base_url"],
            "model": config["local_model"]["model"],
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


def _invocation_for_execution(plan: Any, root: Path) -> list[str]:
    """Attach target-local integration settings without changing user config."""
    if plan.target != "claude":
        return plan.invocation
    settings = root / "integrations" / "claude-code" / "settings.json"
    if not settings.is_file():
        raise RuntimeError(f"Claude Code integration settings not found: {settings}")
    return [
        plan.command,
        "--setting-sources",
        "project",
        "--settings",
        str(settings),
        *plan.invocation[1:],
    ]


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        config = load_config(args.config)
        project_root = project_root_for_config(args.config)
        if args.action in {"plan", "run"}:
            plan = build_plan(args.target, _read_prompt(args), config)
            _print_plan(plan, args.json, args.show_prompt)
            if args.action == "run":
                if not args.execute:
                    print("\nNot executed. Re-run with --execute after reviewing the plan.", file=sys.stderr)
                    return 3
                # A child CLI can write immediately in non-interactive mode;
                # make the consent preview visible before it receives a prompt.
                sys.stdout.flush()
                if shutil.which(plan.command) is None:
                    raise RuntimeError(f"Target command not found: {plan.command}")
                return subprocess.run(
                    _invocation_for_execution(plan, project_root),
                    check=False,
                    env=_execution_environment(args.target, config, project_root),
                ).returncode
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
    except (ConfigError, OSError, RuntimeError, ValueError) as exc:
        print(f"relay: {exc}", file=sys.stderr)
        return 2
    raise AssertionError(f"Unhandled action {args.action}")
