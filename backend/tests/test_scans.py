import hashlib
import os
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

import scanner
from filesystem import TRASH, scan_roots
from scanner import ScanJob


def run(*paths):
    job = ScanJob(scan_roots([str(p) for p in paths]))
    job.run()
    assert job.status == "complete", job.error
    return job


def test_exact_bytes_and_deterministic_oldest(tmp_path):
    a = tmp_path / "α #1.jpg"
    b = tmp_path / "β %20.JPG"
    c = tmp_path / "γ.jpeg"
    image = Image.new("RGB", (240, 160), "teal")
    image.save(a, quality=92)
    b.write_bytes(a.read_bytes())
    image.save(c, quality=85)
    for f in (a, b):
        os.utime(f, (1400000000, 1400000000))
    job = run(tmp_path)
    assert job.total == job.scanned == 3
    assert len(job.results) == 1
    assert [f.path for f in job.results[0]] == [a, b]
    assert job.results[0][0].digest == hashlib.sha256(a.read_bytes()).hexdigest()


def test_overlap_aliases_hard_links_and_old_trash(tmp_path):
    nested = tmp_path / "camera"
    nested.mkdir()
    original = nested / "01.mov"
    original.write_bytes(b"clip")
    (nested / "02.mp4").write_bytes(b"clip")
    (nested / "ignore.txt").write_bytes(b"clip")
    (nested / "alias.mov").symlink_to(original)
    (nested / "loop").symlink_to(tmp_path, target_is_directory=True)
    os.link(original, nested / "hard.mov")
    (tmp_path / TRASH).mkdir()
    (tmp_path / TRASH / "moved.mov").write_bytes(b"clip")
    if hasattr(os, "mkfifo"):
        os.mkfifo(nested / "pipe.jpg")
    job = run(nested, tmp_path, tmp_path)
    assert job.total == job.scanned == 2
    assert len(job.files) == 2
    assert all(f.root.path == tmp_path for f in job.files.values())


@pytest.mark.parametrize("value", ["", "relative", "\0", "folder/..", "missing", TRASH, "link", "file.jpg"])
def test_invalid_root_rejects_whole_request(tmp_path, value):
    (tmp_path / TRASH).mkdir()
    (tmp_path / "file.jpg").touch()
    (tmp_path / "link").symlink_to(tmp_path, target_is_directory=True)
    if value not in ("", "relative", "\0"):
        value = str(tmp_path / value)
    with pytest.raises(ValueError):
        scan_roots([str(tmp_path), value])


def test_stop_before_collection(tmp_path):
    (tmp_path / "01.jpg").touch()
    job = ScanJob(scan_roots([str(tmp_path)]))
    job.stop()
    job.run()
    assert job.status == "stopped" and not job.total and not job.files


def test_stop_inside_a_single_large_file(tmp_path, monkeypatch):
    (tmp_path / "movie.mov").write_bytes(b"a" * 100000)
    began = threading.Event()
    release = threading.Event()
    sha = hashlib.sha256

    class SlowDigest:
        def update(self, block):
            began.set()
            assert release.wait(5)
            sha(block)

        def hexdigest(self):
            pytest.fail("A cancelled digest should not be finalized")

    monkeypatch.setattr(scanner, "CHUNK_SIZE", 1024)
    monkeypatch.setattr(scanner.hashlib, "sha256", SlowDigest)
    job = ScanJob(scan_roots([str(tmp_path)]))
    job.start()
    try:
        assert began.wait(4)
        job.stop()
    finally:
        release.set()
    for _ in range(100):
        if job.status != "scanning":
            break
        time.sleep(0.01)
    assert job.status == "stopped" and not job.scanned
    assert (tmp_path / "movie.mov").stat().st_size == 100000


def test_file_changes_during_read(tmp_path, monkeypatch):
    for name in ("a.png", "b.png"):
        (tmp_path / name).write_bytes(b"copied")
    hash_file = scanner.hash_file

    def change(file, cancel):
        digest = hash_file(file, cancel)
        (tmp_path / "a.png").write_bytes(b"changed")
        return digest

    monkeypatch.setattr(scanner, "hash_file", change)
    job = run(tmp_path)
    assert not job.results and job.unreadable == 1
