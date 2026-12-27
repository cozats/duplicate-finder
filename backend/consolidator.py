"""Move only verified members of a completed scan, never overwrite a file."""

import ctypes
import os
import sys
from contextlib import contextmanager
from pathlib import Path

from filesystem import POSIX, TRASH, MediaFile, directory
from scanner import ScanJob, hash_file


def plan(job: ScanJob, keepers: list[str]) -> list[tuple[MediaFile, list[MediaFile]]]:
    """Omitting a whole group means skip. Never accept paths or a client move list."""
    selected = set(keepers)
    if not selected or len(keepers) != len(selected) or not selected.issubset(job.files):
        raise ValueError("Choose one keeper in each group to consolidate.")
    moves = []
    for group in job.results:
        chosen = [f for f in group if f.id in selected]
        if len(chosen) > 1:
            raise ValueError("A group can only have one keeper.")
        if chosen:
            moves.append((chosen[0], [f for f in group if f.id not in selected]))
    return moves


def _rename_exclusive(src: Path, dst: Path, src_fd: int | None, dst_fd: int | None):
    # Plain POSIX rename() can silently overwrite a racing file or dangling link.
    # Fail closed on filesystems without a no-replace operation (including EXDEV).
    if not POSIX:
        os.rename(src, dst)  # Windows refuses an existing destination.
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rename, flag = getattr(libc, "renameatx_np", None), 0x4  # RENAME_EXCL
    else:
        rename, flag = getattr(libc, "renameat2", None), 1  # Linux RENAME_NOREPLACE
    if rename is None:
        raise OSError("This system does not support safe, exclusive renaming.")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(src_fd, os.fsencode(src.name), dst_fd, os.fsencode(dst.name), flag):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


@contextmanager
def _destination(item: MediaFile):
    path = item.root.path / TRASH
    with item.root.open() as root_fd:
        try:
            os.mkdir(TRASH if POSIX else path, mode=0o700, dir_fd=root_fd)
        except FileExistsError:
            pass
        if POSIX:
            fd = os.open(TRASH, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
            try:
                yield path, fd
            finally:
                os.close(fd)
        else:
            with directory(path):
                yield path, None


def _verify(item: MediaFile):
    with item.open() as file:
        if hash_file(file) != item.digest:
            raise OSError("File contents changed. Scan again.")
        item.check(os.fstat(file.fileno()))


def _move(item: MediaFile, keeper: MediaFile) -> Path:
    source = item.path
    with directory(source.parent) as src_fd, _destination(item) as (folder, dst_fd):
        with directory(keeper.path.parent) as keep_fd:
            for index in range(10_000):
                name = source.name if index == 0 else f"{source.stem}_{index}{source.suffix}"
                dest = folder / name
                # Check both names after the expensive verification and immediately
                # before each attempt. A same-volume rename preserves file metadata.
                keeper.check_path(keep_fd)
                item.check_path(src_fd)
                try:
                    _rename_exclusive(source, dest, src_fd, dst_fd)
                    return dest
                except FileExistsError:
                    continue
    raise OSError("Too many files with the same name in the destination.")


def consolidate(moves: list[tuple[MediaFile, list[MediaFile]]]) -> dict:
    report = {"moved": 0, "bytes": 0, "moves": [], "errors": []}
    for keeper, copies in moves:
        # Validate the entire group before moving its first copy. A changed
        # keeper or duplicate leaves this group alone, independent of other groups.
        try:
            for file in [keeper, *copies]:
                _verify(file)
        except OSError as exc:
            report["errors"].append({"path": str(file.path), "error": f"Group skipped. {exc}"})
            continue
        for copy in copies:
            try:
                dest = _move(copy, keeper)
            except OSError as exc:
                report["errors"].append({"path": str(copy.path), "error": str(exc)})
                continue
            report["moves"].append({"source": str(copy.path), "destination": str(dest)})
            report["moved"] += 1
            report["bytes"] += copy.info.st_size
    return report
