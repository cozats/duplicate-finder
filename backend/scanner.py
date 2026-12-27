import hashlib
import os
import stat
import threading
import uuid
from collections import defaultdict
from typing import BinaryIO

from filesystem import POSIX, TRASH, MediaFile, Root, directory, fingerprint, identity, linked, read_regular

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".heic", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".m4v"}
ALL_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
CHUNK_SIZE = 8 * 1024 * 1024


class Cancelled(Exception):
    pass


def hash_file(file: BinaryIO, cancel: threading.Event | None = None) -> str:
    sha = hashlib.sha256()
    while True:
        if cancel is not None and cancel.is_set():
            raise Cancelled
        chunk = file.read(CHUNK_SIZE)
        if not chunk:
            return sha.hexdigest()
        sha.update(chunk)


class ScanJob:
    def __init__(self, roots: list[Root]):
        self.id = uuid.uuid4().hex
        self.roots = roots
        self.status = "scanning"
        self.phase = "collecting"
        self.total = self.scanned = self.unreadable = 0
        self.results: list[list[MediaFile]] = []
        self.files: dict[str, MediaFile] = {}
        self.error = None
        self._cancelled = threading.Event()

    def stop(self):
        self._cancelled.set()

    def _checkpoint(self):
        if self._cancelled.is_set():
            raise Cancelled

    def _collect(self):
        files = []
        seen = set()
        for root in self.roots:
            with root.open():
                pass
            todo = [root.path]
            while todo:
                self._checkpoint()
                folder = todo.pop()
                try:
                    with directory(folder) as fd, os.scandir(fd if fd is not None else folder) as entries:
                        for entry in entries:
                            self._checkpoint()
                            try:
                                # Windows DirEntry.stat() can report zero device and
                                # inode values. Use lstat there before deduplication.
                                info = entry.stat(follow_symlinks=False) if POSIX else os.lstat(entry.path)
                                if linked(info) or identity(info) in seen:
                                    continue
                                path = folder / entry.name
                                if stat.S_ISDIR(info.st_mode):
                                    if entry.name.casefold() != TRASH:
                                        seen.add(identity(info))
                                        todo.append(path)
                                elif stat.S_ISREG(info.st_mode) and path.suffix.lower() in ALL_EXTENSIONS:
                                    # Count hard links and overlapping scan roots only once.
                                    str(path).encode("utf-8")
                                    seen.add(identity(info))
                                    files.append((root, path, info))
                                    self.total += 1
                            except (OSError, UnicodeError):
                                self.unreadable += 1
                except OSError:
                    if folder == root.path:
                        raise
                    self.unreadable += 1
        return files

    def run(self):
        try:
            files = self._collect()
            self.phase = "hashing"
            groups = defaultdict(list)
            for root, path, before in files:
                self._checkpoint()
                try:
                    with directory(path.parent) as parent, read_regular(path, parent) as file:
                        if fingerprint(os.fstat(file.fileno())) != fingerprint(before):
                            raise OSError("File changed before reading")
                        digest = hash_file(file, self._cancelled)
                        if fingerprint(os.fstat(file.fileno())) != fingerprint(before):
                            raise OSError("File changed while reading")
                    groups[digest].append((root, path, before))
                except OSError:
                    self.unreadable += 1
                self.scanned += 1

            for digest, matches in groups.items():
                self._checkpoint()
                if len(matches) > 1:
                    matches.sort(key=lambda m: (m[2].st_mtime_ns, str(m[1])))
                    group = [MediaFile(*m, digest, uuid.uuid4().hex) for m in matches]
                    self.results.append(group)
                    self.files.update((item.id, item) for item in group)
            self.results.sort(key=lambda g: (-g[0].info.st_size * (len(g) - 1), str(g[0].path)))
            self._checkpoint()
            self.status = "complete"
        except Cancelled:
            self.results.clear()
            self.files.clear()
            self.status = "stopped"
        except OSError as exc:
            self.error = f"Could not read the scan folder. Check access and try again. {exc}"
            self.status = "error"
        except Exception:
            self.error = "The scan could not finish. Check your folders and try again."
            self.status = "error"

    def start(self):
        threading.Thread(target=self.run, name="scan", daemon=True).start()
