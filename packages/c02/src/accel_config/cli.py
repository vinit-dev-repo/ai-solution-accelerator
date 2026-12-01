"""Command line: ``python -m accel_config`` (installed script name: ``accel``).

Exit codes: ``0`` ok, ``1`` a check failed, ``2`` usage or file error.
Every command accepts ``--json``. Output never contains secret values.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence, TextIO

from accel_contracts import ContractError

from .assembly import assemble, plan_assembly
from .config import Config, ConfigSnapshot
from .errors import ConfigError
from .lock import DependencyLock, create_lock, verify_lock
from .scaffold import SAMPLE_MODULE_ID, scaffold_module, scaffold_solution

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
USAGE_KINDS = frozenset({"unreadable", "invalid_argument", "target_not_empty"})


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="accel", description="C02 configuration and composition.")
    commands = parser.add_subparsers(dest="command", required=True)

    def common(sub: argparse.ArgumentParser, *, solution: bool = True,
               config: bool = False) -> None:
        if solution:
            sub.add_argument("solution", help="solution manifest (YAML or JSON)")
            sub.add_argument("-m", "--modules", nargs="+", required=True, metavar="PATH",
                             help="module directories or manifest files")
        if config:
            sub.add_argument("-c", "--config", metavar="FILE", help="project config file")
        sub.add_argument("--json", action="store_true", help="print a JSON report")

    config = commands.add_parser("config", help="validate or show configuration")
    config_commands = config.add_subparsers(dest="action", required=True)
    common(config_commands.add_parser("validate", help="resolve and validate configuration"),
           config=True)
    common(config_commands.add_parser("show", help="print the resolved configuration, redacted"),
           config=True)

    lock = commands.add_parser("lock", help="create or verify the lockfile")
    lock_commands = lock.add_subparsers(dest="action", required=True)
    create = lock_commands.add_parser("create", help="resolve the solution and write the lock")
    common(create)
    create.add_argument("-o", "--output", metavar="FILE", help="write the lock to FILE")
    create.add_argument("--strict", action="store_true",
                        help="fail when a needed module is not listed in the solution")
    verify = lock_commands.add_parser("verify", help="fail when the lock has drifted")
    verify.add_argument("lock", help="lockfile written by 'lock create'")
    common(verify)

    assemble_parser = commands.add_parser("assemble", help="assemble the solution")
    common(assemble_parser, config=True)
    assemble_parser.add_argument("--check", action="store_true",
                                 help="check only; instantiate nothing")

    scaffold = commands.add_parser("scaffold", help="generate a module or solution skeleton")
    scaffold_commands = scaffold.add_subparsers(dest="action", required=True)
    module = scaffold_commands.add_parser("module", help="create a module skeleton")
    module.add_argument("id", help="module id, for example K07")
    module.add_argument("dir", help="target directory (must be empty or absent)")
    module.add_argument("--capability", help="capability the module provides")
    common(module, solution=False)
    solution = scaffold_commands.add_parser("solution", help="create a solution on mocks")
    solution.add_argument("id", help="solution id")
    solution.add_argument("dir", help="target directory (must be empty or absent)")
    solution.add_argument("--module-id", default=SAMPLE_MODULE_ID,
                          help=f"id of the sample module (default {SAMPLE_MODULE_ID})")
    common(solution, solution=False)
    return parser


def _flatten(value: Any, prefix: str, out: dict[str, Any]) -> None:
    if isinstance(value, Mapping) and value:
        for key in sorted(value):
            _flatten(value[key], f"{prefix}.{key}" if prefix else str(key), out)
    else:
        out[prefix] = value


def _show_lines(snapshot: ConfigSnapshot) -> list[str]:
    safe = snapshot.to_safe_dict()
    flat: dict[str, Any] = {}
    _flatten(safe["policies"], "policies", flat)
    _flatten(safe["credentials"], "credentials", flat)
    for name in sorted(safe["modules"]):
        _flatten(safe["modules"][name], name, flat)
    lines = [f"Configuration: {snapshot.solution_id} {snapshot.solution_version} "
             f"({snapshot.environment})"]
    for key, value in flat.items():
        origin = snapshot.provenance(key)
        source = f"  [{origin.layer}: {origin.source}]" if origin else ""
        lines.append(f"  {key} = {json.dumps(value)}{source}")
    return lines


def _run(args: argparse.Namespace, env: Mapping[str, str]) -> tuple[int, list[str], dict[str, Any]]:
    """Execute one command; return ``(exit code, text lines, JSON report)``."""
    command = (args.command, getattr(args, "action", None))
    if command[0] == "config":
        snapshot = Config.resolve(args.solution, args.modules, config_file=args.config, env=env)
        if command[1] == "validate":
            return EXIT_OK, [
                f"Configuration: {snapshot.solution_id} {snapshot.solution_version} "
                f"({snapshot.environment})",
                f"Sections: {', '.join(sorted(snapshot.sections))}",
                "Result: OK"], {"sections": sorted(snapshot.sections)}
        return EXIT_OK, _show_lines(snapshot), {"config": snapshot.to_safe_dict(),
                                                "provenance": snapshot.provenance_map()}
    if command == ("lock", "create"):
        lock = create_lock(args.solution, args.modules, strict=args.strict)
        report: dict[str, Any] = {"lock": lock.to_dict()}
        if args.output:
            lock.write(args.output)
            report["written"] = Path(args.output).as_posix()
            return EXIT_OK, [f"Lock written: {report['written']} ({len(lock.modules)} module(s))",
                             "Result: OK"], report
        return EXIT_OK, [lock.to_json().rstrip("\n")], report
    if command == ("lock", "verify"):
        verify_lock(args.lock, args.solution, args.modules)
        lock = DependencyLock.load(args.lock)
        return EXIT_OK, [f"Lock verified: {Path(args.lock).as_posix()} "
                         f"({len(lock.modules)} module(s))", "Result: OK"], {
            "modules": {m.module_id: m.version for m in lock.modules}}
    if command[0] == "assemble":
        if args.check:
            plan = plan_assembly(args.solution, args.modules, config_file=args.config, env=env)
            health = None
        else:
            assembly = assemble(args.solution, args.modules, config_file=args.config, env=env)
            plan, health = assembly.plan, assembly.health()
        lines = [f"Assembly: {plan.config.solution_id} {plan.config.solution_version}"]
        lines += [f"  warning: {warning}" for warning in plan.resolution.warnings]
        lines.append("  baseline: " + ", ".join(r.capability for r in plan.baseline))
        for module in plan.modules:
            state = f"provider {module.provider}" if module.enabled else "disabled"
            if health is not None:
                state += f", health {health['modules'][module.module_id]['status']}"
            lines.append(f"  {module.module_id} {module.version}  {state}  "
                         f"provides {', '.join(module.provides)}")
        report = plan.to_dict()
        if health is None:
            return EXIT_OK, lines + ["Result: OK (checked; nothing instantiated)"], report
        report["health"] = health
        ok = health["status"] == "ok"
        return (EXIT_OK if ok else EXIT_FAILED), lines + [
            "Result: OK" if ok else "Result: FAILED (health degraded)"], report
    if command == ("scaffold", "module"):
        written = scaffold_module(args.id, args.dir, args.capability)
    else:
        written = scaffold_solution(args.id, args.dir, args.module_id)
    target = Path(args.dir).as_posix()
    return EXIT_OK, [f"Scaffolded {command[1]} {args.id} in {target} ({len(written)} file(s))",
                     "Result: OK"], {"directory": target, "files": written}


def main(argv: Sequence[str] | None = None, *, env: Mapping[str, str] | None = None,
         stdout: TextIO | None = None) -> int:
    """Run the CLI and return the exit code. ``env`` defaults to ``os.environ``."""
    out = sys.stdout if stdout is None else stdout
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:  # argparse reports usage errors itself
        return EXIT_OK if exc.code in (0, None) else EXIT_USAGE
    try:
        code, lines, report = _run(args, os.environ if env is None else env)
    except ContractError as exc:
        # Exit 2 for usage and file errors: unreadable files, bad arguments, a target that
        # cannot be scaffolded into. Everything else is a failed check (exit 1).
        kinds = set(exc.kinds()) if isinstance(exc, ConfigError) else set()
        usage = bool(kinds) and kinds <= USAGE_KINDS
        if args.json:
            problems = [p.to_dict() for p in exc.problems] if isinstance(exc, ConfigError) else []
            print(json.dumps({"ok": False, "error": exc.error, "problems": problems},
                             indent=2, sort_keys=True), file=out)
        else:
            if isinstance(exc, ConfigError):
                print(f"{exc.summary} ({exc.code})", file=out)
                print(f"Errors ({len(exc.problems)}):", file=out)
                for problem in exc.problems:
                    print(f"  {problem}", file=out)
            else:
                print(str(exc), file=out)
            print("Result: FAILED", file=out)
        return EXIT_USAGE if usage else EXIT_FAILED
    except OSError as exc:
        print(f"error: {exc.strerror or type(exc).__name__}: {exc.filename}", file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        print(json.dumps({"ok": code == EXIT_OK, **report}, indent=2, sort_keys=True), file=out)
    else:
        print("\n".join(lines), file=out)
    return code
