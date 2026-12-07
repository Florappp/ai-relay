#!/usr/bin/env python3
"""Build a deterministic skill ZIP from an explicit code-and-template allowlist."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile


REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = REPOSITORY / "skills" / "ai-relay"
ALLOWED_ROOT_FILES = {"SKILL.md"}
ALLOWED_SUFFIXES = {"scripts": {".py"}, "references": {".md"}, "agents": {".yaml", ".yml"}}
PRIVATE_PATH = re.compile(r"(?:/Users/[^/\s]+/|/home/[^/\s]+/|[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s]+[\\/])")
TOKEN_PATTERN = re.compile(r"(?:gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{24,})")


class PackageError(Exception):
    pass


def ignored(path):
    return "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}


def payloads(source):
    if source.is_symlink() or not source.is_dir() or not (source / "SKILL.md").is_file():
        raise PackageError("--source must be a real skill directory containing SKILL.md.")
    result = []
    for item in sorted(source.rglob("*")):
        relative = item.relative_to(source)
        if ignored(relative):
            continue
        if item.is_symlink():
            raise PackageError("Symbolic links are not allowed in the package: " + relative.as_posix())
        if item.is_dir():
            if relative.parts[0] not in ALLOWED_SUFFIXES:
                raise PackageError("Unexpected skill directory: " + relative.as_posix())
            continue
        if not item.is_file():
            raise PackageError("Not a regular source file: " + relative.as_posix())
        allowed = relative.as_posix() in ALLOWED_ROOT_FILES
        if len(relative.parts) > 1:
            allowed = relative.parts[0] in ALLOWED_SUFFIXES and item.suffix in ALLOWED_SUFFIXES[relative.parts[0]]
        if not allowed:
            raise PackageError("File is outside the code-and-template allowlist: " + relative.as_posix())
        data = item.read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise PackageError("Source files must be UTF-8 text: " + relative.as_posix())
        if PRIVATE_PATH.search(text):
            raise PackageError("A personal absolute home path was found in: " + relative.as_posix())
        if TOKEN_PATTERN.search(text):
            raise PackageError("A credential-like value was found in: " + relative.as_posix())
        result.append(("ai-relay/" + relative.as_posix(), data))
    license_file = REPOSITORY / "LICENSE"
    if not license_file.is_file():
        raise PackageError("The repository LICENSE file is missing.")
    result.append(("ai-relay/LICENSE", license_file.read_bytes()))
    return sorted(result)


def package(args):
    source = Path(args.source).expanduser().resolve()
    output = Path(args.output).expanduser().absolute()
    entries = payloads(source)
    if output.suffix.lower() != ".zip":
        raise PackageError("--output must name a .zip file.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in entries:
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise PackageError("Generated ZIP integrity check failed.")
        for name, data in entries:
            if archive.read(name) != data:
                raise PackageError("Generated ZIP content differs from source: " + name)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    checksum = output.parent / "SHA256SUMS"
    checksum.write_text(digest + "  " + output.name + "\n", encoding="utf-8")
    return {"ok": True, "package": str(output), "files": len(entries), "sha256": digest, "checksums": str(checksum)}


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--source", default=str(DEFAULT_SOURCE), help="Skill directory to validate and package")
    result.add_argument("--output", default=str(REPOSITORY / "dist" / "ai-relay.zip"))
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = package(args)
    except (PackageError, OSError, ValueError, zipfile.BadZipFile) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=True), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
