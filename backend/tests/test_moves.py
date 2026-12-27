import errno
import os
from pathlib import Path

import pytest

import consolidator
from consolidator import consolidate, plan
from filesystem import TRASH, scan_roots
from scanner import ScanJob


def scan(*roots):
    job = ScanJob(scan_roots([str(path) for path in roots]))
    job.run()
    assert job.status == "complete"
    return job


@pytest.fixture
def batch(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for folder in (a, b, b / "camera"):
        folder.mkdir()
        (folder / "same.jpg").write_bytes(b"photo bytes")
    (a / "untouched.mp4").write_bytes(b"clip")
    (b / "also untouched.mov").write_bytes(b"clip")
    os.utime(a / "same.jpg", (1400000000, 1400000000))
    job = scan(a, b)
    photos = job.results[0]
    assert photos[0].path == a / "same.jpg"
    return job, photos, plan(job, [photos[0].id])


def test_multiple_roots_collision_timestamps_skip_and_rescan(tmp_path, batch):
    job, photos, moves = batch
    trash = tmp_path / "b" / TRASH
    trash.mkdir()
    (trash / "same.jpg").write_bytes(b"existing")
    (trash / "same_1.jpg").symlink_to(tmp_path / "nonexistent.jpg")
    before = {f.path: f.path.stat() for f in photos}
    report = consolidate(moves)
    assert report["moved"] == 2 and report["bytes"] == 22 and not report["errors"]
    assert (trash / "same.jpg").read_bytes() == b"existing"
    assert (trash / "same_1.jpg").is_symlink()
    assert not (tmp_path / TRASH).exists()
    assert not (tmp_path / "a" / TRASH).exists()
    for record in report["moves"]:
        old, new = Path(record["source"]), Path(record["destination"])
        assert not old.exists() and new.parent == trash and new.read_bytes() == b"photo bytes"
        assert before[old].st_ino == new.stat().st_ino
        assert before[old].st_mtime_ns == new.stat().st_mtime_ns
        if hasattr(before[old], "st_birthtime"):
            assert before[old].st_birthtime == new.stat().st_birthtime
    assert photos[0].path.exists()
    again = scan(tmp_path)
    assert again.total == 3 and len(again.results) == 1
    assert all(f.path.exists() for f in job.results[1])


@pytest.mark.parametrize("which", [0, 1, 2])
@pytest.mark.parametrize("change", ["missing", "same_size", "symlink", "replacement"])
def test_stale_group_is_left_alone(tmp_path, batch, which, change):
    _, photos, moves = batch
    entry = photos[which]
    outside = tmp_path / "unrelated.jpg"
    outside.write_bytes(b"photo bytes")
    if change == "same_size":
        entry.path.write_bytes(b"other bytes")
    else:
        entry.path.rename(tmp_path / "saved.jpg")
        if change == "symlink":
            entry.path.symlink_to(outside)
        if change == "replacement":
            entry.path.write_bytes(b"photo bytes")
    if change in {"same_size", "replacement"}:
        os.utime(entry.path, ns=(entry.info.st_atime_ns, entry.info.st_mtime_ns))
    result = consolidate(moves)
    assert result["moved"] == 0 and result["errors"]
    assert not (tmp_path / "b" / TRASH).exists()
    assert outside.read_bytes() == b"photo bytes"


def test_rechecks_contents_even_if_metadata_matches(batch, monkeypatch):
    _, photos, moves = batch
    monkeypatch.setattr(consolidator, "hash_file", lambda file: "mismatch")
    assert consolidate(moves)["moved"] == 0
    assert all(f.path.exists() for f in photos)


@pytest.mark.parametrize("location", ["trash", "parent", "keeper-parent"])
def test_folder_link_swap(tmp_path, batch, location):
    _, photos, moves = batch
    if location == "trash":
        path = tmp_path / "b" / TRASH
        (tmp_path / "outside").mkdir()
    else:
        path = tmp_path / ("b/camera" if location == "parent" else "a")
        path.rename(tmp_path / "outside")
    path.symlink_to(tmp_path / "outside", target_is_directory=True)
    result = consolidate(moves)
    assert result["moved"] == 0 and result["errors"]
    assert all(f.path.exists() for f in photos)
    assert not (tmp_path / "outside" / TRASH).exists()


def test_unsupported_move_never_copies_or_unlinks(batch, monkeypatch):
    _, photos, moves = batch

    def cross_device(*args):
        raise OSError(errno.EXDEV, "Cross-volume move")

    monkeypatch.setattr(consolidator, "_rename_exclusive", cross_device)
    report = consolidate(moves)
    assert report["moved"] == 0 and len(report["errors"]) == 2
    assert all(f.path.read_bytes() == b"photo bytes" for f in photos)


def test_destination_created_during_rename(batch, monkeypatch):
    _, _, moves = batch
    original = consolidator._rename_exclusive

    def race(src, dst, src_fd, dst_fd):
        if dst.name == "same.jpg" and not dst.exists():
            dst.write_bytes(b"created after scan")
        return original(src, dst, src_fd, dst_fd)

    monkeypatch.setattr(consolidator, "_rename_exclusive", race)
    assert consolidate(moves)["moved"] == 2
    assert (moves[0][1][0].root.path / TRASH / "same.jpg").read_bytes() == b"created after scan"


def test_changed_group_does_not_invalidate_unrelated_group(batch):
    job, photos, _ = batch
    video = job.results[1]
    moves = plan(job, [photos[0].id, video[0].id])
    photos[0].path.write_bytes(b"edited")
    report = consolidate(moves)
    assert report["moved"] == 1 and len(report["errors"]) == 1
    assert all(f.path.exists() for f in photos)
    assert video[0].path.exists()
    assert not video[1].path.exists()
    assert Path(report["moves"][0]["destination"]).read_bytes() == b"clip"


def test_plan_only_allows_one_known_keeper_per_selected_group(batch):
    job, photos, _ = batch
    for invalid in [[], ["unknown"], [str(photos[0].path)], [photos[0].id] * 2, [f.id for f in photos]]:
        with pytest.raises(ValueError):
            plan(job, invalid)
    moves = plan(job, [photos[-1].id])
    assert moves[0][0] == photos[-1] and moves[0][1] == photos[:-1]
