#!/usr/bin/env python3
"""Install the bundled skill into one explicitly selected local skill directory."""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import sys
import uuid


REPOSITORY = Path(__file__).resolve().parents[1]
SOURCE = REPOSITORY / "skills" / "ai-relay"
TARGETS = {
    "codex": (".codex", "skills", "ai-relay"),
    "claude-code": (".claude", "skills", "ai-relay"),
    "workbuddy": (".workbuddy", "skills", "ai-relay"),
    "deepseek-harness": (".dsh", "skills", "ai-relay"),
}


class InstallError(Exception):
    pass


def absolute_path(value):
    return Path(os.path.abspath(os.path.expanduser(str(value))))


def within(path, parent):
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def validate_source():
    if not (SOURCE / "SKILL.md").is_file():
        raise InstallError("Bundled skills/ai-relay/SKILL.md is missing.")
    if not (REPOSITORY / "LICENSE").is_file():
        raise InstallError("The repository LICENSE file is missing.")
    if SOURCE.is_symlink():
        raise InstallError("The bundled skill must not be a symbolic link.")
    for item in SOURCE.rglob("*"):
        if item.is_symlink():
            raise InstallError("The bundled skill contains a symbolic link: " + str(item.relative_to(SOURCE)))


def destination(args):
    if args.dest is not None:
        dest = absolute_path(args.dest)
    elif args.target is not None:
        dest = Path.home().joinpath(*TARGETS[args.target])
    else:
        raise InstallError("Choose --target or --dest.")
    if dest.name != "ai-relay":
        raise InstallError("--dest is the final skill directory and must end in ai-relay.")
    if dest.is_symlink():
        raise InstallError("Refusing to replace a symbolic-link destination.")
    resolved_source = SOURCE.resolve()
    resolved_dest = dest.resolve()
    if within(resolved_dest, resolved_source) or within(resolved_source, resolved_dest):
        raise InstallError("The installation destination must be separate from the bundled source.")
    return dest


def install(args):
    validate_source()
    dest = destination(args)
    exists = dest.exists()
    if exists and not dest.is_dir():
        raise InstallError("The destination exists and is not a directory: " + str(dest))
    if exists and not args.replace:
        raise InstallError("The skill already exists. Use --replace to back it up before replacement: " + str(dest))
    token = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    backup = dest.parent / ".ai-relay-backups" / token / "ai-relay" if exists else None
    result = {
        "ok": True,
        "dry_run": args.dry_run,
        "target": args.target,
        "source": str(SOURCE),
        "destination": str(dest),
        "action": "replace_with_backup" if exists else "install",
        "backup": str(backup) if backup else None,
        "activation": "Files only; refresh the app and verify that ai-relay is enabled. No model was invoked.",
    }
    if args.dry_run:
        return result
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = dest.with_name(".ai-relay-install-" + token)
    moved_old = False
    try:
        shutil.copytree(SOURCE, staging, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
        shutil.copyfile(REPOSITORY / "LICENSE", staging / "LICENSE")
        if exists:
            backup.parent.mkdir(parents=True, exist_ok=False)
            os.replace(str(dest), str(backup))
            moved_old = True
        os.replace(str(staging), str(dest))
    except BaseException:
        if moved_old and not dest.exists():
            os.replace(str(backup), str(dest))
        raise
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return result


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--target", choices=sorted(TARGETS))
    result.add_argument("--dest", help="Final skill directory, ending in ai-relay; overrides --target's default path")
    result.add_argument("--dry-run", action="store_true", help="Show the plan without writing files")
    result.add_argument("--replace", action="store_true", help="Back up an existing skill before replacement")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = install(args)
    except (InstallError, OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
