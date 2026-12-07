#!/usr/bin/env python3
"""Export exact Markdown snapshots and read the local inbox. Standard library only."""

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import unicodedata
import uuid
from relay_common import configure_stdio, inbox_path, local_now, local_timestamp, runtime_config


DEFAULT_INBOX = str(inbox_path())
MAX_BYTES = 1024 * 1024


class ReportError(Exception):
    pass


def absolute_path(value):
    # Keep symlinks visible, so O_NOFOLLOW can reject the directory itself.
    return Path(os.path.abspath(os.path.expanduser(value)))


def slug(value, fallback):
    value = unicodedata.normalize("NFKC", value)
    result = "".join(char if char.isalnum() or char in "-_" else "-" for char in value)
    result = "-".join(part for part in result.split("-") if part).strip("_")
    return result[:24] or fallback


def is_link_or_reparse(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def directory_fd(path, create=False):
    if create:
        path.mkdir(parents=True, exist_ok=True)
    info = path.lstat()
    if is_link_or_reparse(info) or not stat.S_ISDIR(info.st_mode):
        raise ReportError("Choose an ordinary directory, not a symlink or reparse point: " + str(path))
    if os.name == "nt":
        return None  # Windows does not support POSIX directory descriptors.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    return os.open(str(path), flags)


def entry_info(folder, path, name):
    return os.stat(name, dir_fd=folder, follow_symlinks=False) if folder is not None else (path / name).lstat()


def open_entry(folder, path, name, flags, mode=0o600):
    flags |= getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    if folder is not None:
        return os.open(name, flags, mode, dir_fd=folder)
    full = path / name
    # O_EXCL protects new files. Existing reads reject Windows reparse points.
    if not flags & os.O_CREAT:
        info = full.lstat()
        if is_link_or_reparse(info):
            raise ReportError("Refusing a linked report: " + str(full))
    return os.open(str(full), flags, mode)


def unlink_entry(folder, path, name):
    if folder is not None:
        os.unlink(name, dir_fd=folder)
    else:
        (path / name).unlink()


def timestamp(nanoseconds):
    return local_timestamp(nanoseconds / 1_000_000_000)


def export_report(args):
    if not args.app.strip() or not args.session.strip():
        raise ReportError("app 和 session 必须非空；未知信息可明确填‘未知’")
    data = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).expanduser().read_bytes()
    try:
        content = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ReportError("输入不是 UTF-8 Markdown: " + str(exc))
    if not content.strip():
        raise ReportError("不能导出空报告")
    if len(data) > MAX_BYTES:
        raise ReportError("报告超过 1 MiB；请精简快照后导出，以便收件箱可读取")
    output = absolute_path(args.out_dir or inbox_path())
    is_inbox = output == absolute_path(inbox_path())
    if is_inbox and not output.parent.is_dir():
        raise ReportError("本机共用账本目录不存在，未创建默认本机目录；请使用当前 App 附件能力或 --out-dir 导出文件")
    folder = directory_fd(output, create=True)
    name = None
    descriptor = None
    try:
        prefix = local_now().strftime("%Y%m%d-%H%M%S-%f")
        for _ in range(5):
            name = prefix + "_" + slug(args.app, "app") + "_" + slug(args.session, "session") + "_" + uuid.uuid4().hex[:10] + ".md"
            try:
                descriptor = open_entry(folder, output, name, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
                break
            except FileExistsError:
                continue
        if descriptor is None:
            raise ReportError("文件名连续冲突，未覆盖任何已有报告")
        try:
            with os.fdopen(descriptor, "wb") as handle:
                descriptor = None
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        except BaseException:
            unlink_entry(folder, output, name)
            raise
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if folder is not None:
            os.close(folder)
    return {
        "ok": True,
        "file": str(output / name),
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "destination_kind": "inbox" if is_inbox else "file_only",
        "status": "pending_import" if is_inbox else "exported_not_delivered",
        "ledger_imported": False,
        "message": "已保存到待汇总目录；Codex 读取并成功导入后才算入总账" if is_inbox else "已生成 Markdown 文件；尚未投递到默认收件箱或导入总账",
    }


def list_reports(args):
    inbox = absolute_path(args.inbox or inbox_path())
    try:
        folder = directory_fd(inbox)
    except FileNotFoundError:
        return {"ok": True, "inbox": str(inbox), "exists": False, "files": [], "summary": {"total": 0, "readable": 0, "skipped": 0, "errors": 0}, "mtime_note": "mtime 仅是文件修改时间，不代表报告日期或工作发生时间"}
    files = []
    try:
        for name in sorted(os.listdir(folder if folder is not None else inbox)):
            if not name.lower().endswith(".md"):
                continue
            try:
                info = entry_info(folder, inbox, name)
                if is_link_or_reparse(info) or not stat.S_ISREG(info.st_mode):
                    continue
                entry = {"path": str(inbox / name), "name": name, "size": info.st_size, "mtime": timestamp(info.st_mtime_ns), "mtime_ns": info.st_mtime_ns}
                if info.st_size > MAX_BYTES:
                    entry.update({"skipped": True, "reason": "文件超过 1 MiB，未读取内容或计算哈希"})
                    files.append(entry)
                    continue
                descriptor = open_entry(folder, inbox, name, os.O_RDONLY)
                with os.fdopen(descriptor, "rb") as handle:
                    current = os.fstat(handle.fileno())
                    if is_link_or_reparse(current) or not stat.S_ISREG(current.st_mode):
                        entry.update({"skipped": True, "reason": "读取前文件类型已改变"})
                        files.append(entry)
                        continue
                    data = handle.read(MAX_BYTES + 1)
                    after = os.fstat(handle.fileno())
                entry.update({"size": len(data), "mtime": timestamp(after.st_mtime_ns), "mtime_ns": after.st_mtime_ns})
                if len(data) > MAX_BYTES:
                    entry.update({"size": after.st_size, "skipped": True, "reason": "读取时文件增长到超过 1 MiB，未接受内容或计算哈希"})
                elif (current.st_size, current.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or len(data) != after.st_size:
                    entry.update({"skipped": True, "reason": "文件读取期间发生变化，下次收账再读"})
                else:
                    entry["sha256"] = hashlib.sha256(data).hexdigest()
                    try:
                        content = data.decode("utf-8")
                    except UnicodeDecodeError as exc:
                        entry["error"] = "不是 UTF-8 Markdown: " + str(exc)
                    else:
                        if args.include_content:
                            entry["content"] = content
                files.append(entry)
            except (OSError, ReportError) as exc:
                # A single raced/unreadable entry must not hide other ready reports.
                files.append({"path": str(inbox / name), "name": name, "error": str(exc)})
    finally:
        if folder is not None:
            os.close(folder)
    return {
        "ok": True,
        "inbox": str(inbox),
        "exists": True,
        "files": files,
        "summary": {"total": len(files), "readable": sum(not item.get("error") and not item.get("skipped") for item in files), "skipped": sum(bool(item.get("skipped")) for item in files), "errors": sum(bool(item.get("error")) for item in files)},
        "mtime_note": "mtime 仅是文件修改时间，不代表报告日期或工作发生时间",
    }


def parser():
    result = argparse.ArgumentParser(description="AI 接力 Markdown 文件导出和待汇总目录读取；不会自动发送消息或导入总账。")
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("config", help="Show default paths and timezone without creating files")
    export = commands.add_parser("export", help="原样导出 UTF-8 Markdown，防止覆盖已有报告")
    export.add_argument("--input", required=True, help="输入文件，或 - 从标准输入读取")
    export.add_argument("--app", required=True)
    export.add_argument("--session", required=True)
    export.add_argument("--out-dir", default=None, help="Default: AI_RELAY_HOME/inbox or ~/.ai-relay/inbox")
    listing = commands.add_parser("list", help="只读顶层普通 .md 文件，忽略符号链接和子目录")
    listing.add_argument("--inbox", default=None)
    listing.add_argument("--include-content", action="store_true")
    return result


def main(argv=None):
    configure_stdio()
    args = parser().parse_args(argv)
    try:
        result = runtime_config() if args.command == "config" else export_report(args) if args.command == "export" else list_reports(args)
    except (ReportError, OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
