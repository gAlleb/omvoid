"""Review an explicit project selection. All file operations stay local."""

import difflib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

# Limit the index to likely source files. Check content only after selection.
_TYPES = set("""py rs go c cc cpp h hpp cs js jsx ts tsx java kt lua rb php swift
    sh bash fish zsh html css scss vue svelte qml sql xml toml yaml yml json
    md rst txt conf ini rasi nix zig ex exs dart""".split())
_SKIP = re.compile(r"secret|credential|token|password|(?:private|api)[-_]?key|service[-_]?account|"
                   r"(^|/)(id_[^/]+|auth|passwd|shadow)(\.|$)", re.I)
_LIMIT = 96_000


def allowed(name):
    if not isinstance(name, str) or not name.isprintable() or not name or len(name) > 240:
        return False
    path = Path(name)
    if (path.is_absolute() or str(path) != name or "\\" in name or _SKIP.search(name)
            or any(p.startswith(".") or p in ("node_modules", "vendor", "dist", "target", "build")
                   for p in path.parts)):
        return False
    return (path.suffix[1:].lower() in _TYPES or path.name in ("Makefile", "Dockerfile", "README", "CMakeLists.txt")
            or (path.parent.name == "bin" and path.name.startswith("omvoid-") and not path.suffix))


def inventory(root):
    if (not root.is_dir() or root.resolve() != root
            or root in (Path.home().resolve(), Path("/"))):
        raise RuntimeError("Choose a project subfolder")
    files = []
    # Honor ignore files even when the selected folder is outside a Git checkout.
    cmd = ["rg", "--no-config", "--no-require-git", "--files", "--null", "--max-filesize", str(_LIMIT)]
    with subprocess.Popen(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        data = process.stdout.read(2_000_001)
        if len(data) > 2_000_000:
            process.kill()
            raise RuntimeError("Too many files. Choose a smaller folder.")
    if process.returncode not in (0, 1):
        raise RuntimeError("Cannot list the selected project")
    for item in data.split(b"\0"):
        name = os.fsdecode(item)
        if allowed(name):
            files.append(name)
    return sorted(files, key=lambda name: (name.count("/"), name))


def _path(root, name):
    if not allowed(name):
        raise RuntimeError("Invalid project path")
    path = root / name
    if path.parent.resolve(strict=True) != path.parent or path.is_symlink():
        raise RuntimeError("Linked project paths are excluded")
    return path


def read(root, name):
    path = _path(root, name)
    with open(path, "rb", opener=lambda f, flags: os.open(f, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as src:
        meta = os.fstat(src.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_size > _LIMIT:
            raise RuntimeError("Choose a small, regular text file")
        raw = src.read(_LIMIT + 1)
    if len(raw) > _LIMIT or b"\x00" in raw:
        raise RuntimeError("Unsupported project file")
    return raw.decode("utf-8")


def _check(name, contents):
    name = name.lower()
    if not contents.strip() or "\x00" in contents or len(contents.encode()) > _LIMIT:
        raise RuntimeError("Invalid or oversized edit")
    try:
        if name.endswith(".py"):
            compile(contents, name, "exec", dont_inherit=True)
        elif name.endswith(".json"):
            json.loads(contents)
        elif name.endswith((".sh", ".bash")) or contents.startswith(("#!/bin/bash\n", "#!/usr/bin/env bash\n")):
            subprocess.run(["/bin/bash", "--noprofile", "--norc", "-n"], text=True, input=contents,
                           env={"PATH": os.defpath}, timeout=5, check=True, stderr=subprocess.DEVNULL)
    except (SyntaxError, ValueError, subprocess.SubprocessError):
        raise RuntimeError(f"Syntax check failed for {name}") from None


def edits(root, originals, changes):
    """Accept only exact replacements in reviewed files or a new source file."""
    if not isinstance(changes, list) or not 1 <= len(changes) <= 12:
        raise RuntimeError("No valid edits were proposed")
    result = {}
    for change in changes:
        if not isinstance(change, dict) or set(change) != {"path", "old", "new"}:
            raise RuntimeError("Invalid edit format")
        name, old, new = change["path"], change["old"], change["new"]
        path = _path(root, name)
        if not isinstance(old, str) or not isinstance(new, str):
            raise RuntimeError("Invalid replacement")
        if name not in originals:
            if old or path.exists() or name in result:
                raise RuntimeError("Cannot replace an unreviewed file")
            result[name] = new
        else:
            source = result.get(name, originals[name])
            if not old or old not in source or source.find(old) != source.rfind(old):
                raise RuntimeError(f"Expected one exact match in {name}")
            result[name] = source.replace(old, new, 1)
    result = {name: content for name, content in result.items() if originals.get(name) != content}
    if not result:
        raise RuntimeError("No changes proposed")
    for name, content in result.items():
        _check(name, content)
    return result


def diff(originals, changes):
    lines = []
    for name, new in changes.items():
        old = originals.get(name, "")
        for line in difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                         fromfile="a/" + name if name in originals else "/dev/null",
                                         tofile="b/" + name):
            lines.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
    return "".join(lines)


def apply(root, originals, changes):
    # Reject the entire proposal if anything changed while the user was reading.
    staged = {}
    try:
        for name, content in changes.items():
            path = _path(root, name)
            if name in originals:
                if read(root, name) != originals[name]:
                    raise RuntimeError(f"{name} changed since review")
            elif path.exists():
                raise RuntimeError(f"{name} already exists")
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                staged[name] = Path(f.name)
                f.write(content.encode())
                if name in originals:
                    os.fchmod(f.fileno(), path.stat().st_mode & 0o777)
        for name, tmp in staged.items():
            path = _path(root, name)
            if name in originals:
                if read(root, name) != originals[name]:
                    raise RuntimeError(f"{name} changed since review")
                tmp.replace(path)
            else:
                os.link(tmp, path)
    finally:
        for tmp in staged.values():
            tmp.unlink(missing_ok=True)
