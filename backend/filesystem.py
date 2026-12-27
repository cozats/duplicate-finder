"""Path and file identity checks shared by scanning, previews and moves."""

import os
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterator

TRASH = "_duplicates_trash"
POSIX = os.name == "posix"


def linked(info: os.stat_result) -> bool:
    # A Windows junction is a reparse point, but is not necessarily a symlink.
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def identity(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


def fingerprint(info: os.stat_result) -> tuple[int, ...]:
    return (*identity(info), info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@contextmanager
def directory(path: Path) -> Iterator[int | None]:
    """Open each component without following links. Windows has no dir_fd."""
    if not POSIX:
        for folder in (*reversed(path.parents), path):
            info = folder.lstat()
            if linked(info) or not stat.S_ISDIR(info.st_mode):
                raise OSError("Choose a real folder, not a link or junction.")
        yield None
        return

    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:]:
            next_fd = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        yield fd
    finally:
        os.close(fd)


@dataclass(frozen=True, slots=True)
class Root:
    path: Path
    key: tuple[int, int]

    @contextmanager
    def open(self):
        with directory(self.path) as fd:
            info = os.fstat(fd) if POSIX else self.path.lstat()
            if identity(info) != self.key:
                raise OSError("The scan folder changed. Scan again.")
            yield fd


def scan_roots(paths: list[str]) -> list[Root]:
    """Reject invalid inputs together so a partial scan cannot look complete."""
    if not paths:
        raise ValueError("Add at least one folder.")
    candidates = []
    for value in paths:
        if not value.strip() or "\0" in value or not Path(value).is_absolute():
            raise ValueError("Use a full folder path, one per line.")
        path = Path(value)
        if ".." in path.parts or any(p.casefold() == TRASH for p in path.parts):
            raise ValueError(f"Choose a folder outside {TRASH} without '..' in its path.")
        try:
            with directory(path) as fd:
                info = os.fstat(fd) if POSIX else path.lstat()
                if not os.access(path, os.R_OK | os.X_OK):
                    raise PermissionError
                candidates.append(Root(path, identity(info)))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Cannot open “{path}”. Check the path, permissions and any links.") from exc

    roots = []
    for root in sorted(candidates, key=lambda r: len(r.path.parts)):
        if not any(root.key == r.key or root.path.is_relative_to(r.path) for r in roots):
            roots.append(root)
    return roots


def read_regular(path: Path, parent: int | None) -> BinaryIO:
    """Open without blocking on a FIFO or following a substituted symlink."""
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if POSIX:
        flags |= os.O_NOFOLLOW | os.O_NONBLOCK
    elif linked(path.lstat()):
        raise OSError("The file is now a link.")
    fd = os.open(path.name if POSIX else path, flags, dir_fd=parent)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("Expected a regular file.")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


@dataclass(frozen=True, slots=True)
class MediaFile:
    root: Root
    path: Path
    info: os.stat_result
    digest: str
    id: str

    def public(self) -> dict:
        return {
            "id": self.id,
            "name": self.path.name,
            "path": str(self.path),
            "root": str(self.root.path),
            "folder": str(self.path.parent.relative_to(self.root.path)),
            "size": self.info.st_size,
            "modified": self.info.st_mtime,
            "extension": self.path.suffix.lower(),
        }

    def check(self, current: os.stat_result):
        if linked(current) or fingerprint(current) != fingerprint(self.info):
            raise OSError("The file changed since scanning. Scan again.")

    def check_path(self, parent: int | None):
        self.check(os.stat(self.path.name if POSIX else self.path,
                           dir_fd=parent, follow_symlinks=False))

    def open(self) -> BinaryIO:
        with directory(self.path.parent) as parent:
            file = read_regular(self.path, parent)
            try:
                self.check(os.fstat(file.fileno()))
                return file
            except BaseException:
                file.close()
                raise
