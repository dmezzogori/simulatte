"""Publish already-fsynced local files before acknowledging their visibility, and remove read-only trees."""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def replace_durable(source: Path, destination: Path) -> None:
    """Same-filesystem replacement; no copy/delete fallback or network-FS promise."""
    if os.name == "nt":
        import ctypes

        api = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)
        move = api.MoveFileExW
        move.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
        move.restype = ctypes.c_int32

        def extended(path):
            name = str(path.resolve())
            return "\\\\?\\UNC\\" + name[2:] if name.startswith("\\\\") else "\\\\?\\" + name

        if not move(extended(source), extended(destination), 0x1 | 0x8):
            raise OSError(getattr(ctypes, "get_last_error")(), "Durable file replacement failed")
        return
    os.replace(source, destination)
    sync_directory(destination.parent)


def sync_directory(path: Path) -> None:
    """Sync directory entries where supported; Windows uses write-through rename."""
    if os.name == "nt":
        return
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def remove_tree(path: Path) -> None:
    """Remove a file, a symlink or a possibly read-only tree, if it is there; symlinks are never followed."""
    if path.is_symlink() or not path.is_dir():
        path.unlink(missing_ok=True)
        return
    path.chmod(0o700)
    for directory, directories, files in os.walk(path, followlinks=False):
        for name in directories + files:
            item = Path(directory) / name
            if not item.is_symlink():
                item.chmod(0o700 if item.is_dir() else 0o600)
    shutil.rmtree(path)
