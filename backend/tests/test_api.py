import os
import subprocess
import threading
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import main
from scanner import ScanJob

ORIGIN = "http://127.0.0.1:8000"


@pytest.fixture
def client():
    main.scans.clear()
    with TestClient(main.app, base_url=ORIGIN, client=("127.0.0.1", 40123),
                    headers={"X-Duplicate-Finder": "1"}) as http:
        yield http
    for job in main.scans.values():
        job.stop()


def scan(client, root, wait=True):
    response = client.post("/api/scans", json={"paths": [str(root)]})
    assert response.status_code == 200, response.text
    prefix = f"/api/scans/{response.json()['scan_id']}"
    if wait:
        for _ in range(200):
            state = client.get(prefix + "/status").json()
            if state["status"] != "scanning":
                break
            time.sleep(0.01)
        assert state["status"] == "complete", state
    return prefix


@pytest.fixture
def photos(client, tmp_path):
    a = tmp_path / "α #1 %2F.jpg"
    Image.new("RGB", (480, 360), "black").save(a)
    (tmp_path / "second.jpg").write_bytes(a.read_bytes())
    os.utime(a, (1400000000, 1400000000))
    p = scan(client, tmp_path)
    return p, client.get(p + "/results").json()["groups"][0], a


@pytest.mark.parametrize("headers", [
    {"origin": "http://example.org"},
    {"origin": "null"},
    {"origin": "http://127.0.0.1:5000"},
    {"host": "example.org"},
    {"sec-fetch-site": "cross-site"},
    {"sec-fetch-site": "same-site"},
    {"x-duplicate-finder": ""},
])
def test_local_checks(client, tmp_path, headers):
    response = client.post("/api/scans", headers=headers, json={"paths": [str(tmp_path)]})
    assert response.status_code == 403
    assert not main.scans


def test_reject_remote_client():
    with TestClient(main.app, base_url=ORIGIN, client=("192.0.2.1", 8080)) as remote:
        assert remote.get("/api/scans/unknown/status").status_code == 403


def test_empty_and_invalid(client, tmp_path):
    assert client.post("/api/scans", json={"paths": []}).status_code == 422
    assert client.post("/api/scans", json={"paths": ["relative"]}).status_code == 400
    assert client.get("/api/scans/unknown/status").status_code == 404
    prefix = scan(client, tmp_path)
    assert client.get(prefix + "/results").json() == {"scanned": 0, "groups": [], "unreadable": 0}


def test_stop_excludes_partial_results(client, tmp_path, monkeypatch):
    (tmp_path / "only.mp4").write_bytes(b"mp4")
    release = threading.Event()
    real = ScanJob._collect

    def slow(job):
        release.wait(5)
        return real(job)

    monkeypatch.setattr(ScanJob, "_collect", slow)
    prefix = scan(client, tmp_path, wait=False)
    try:
        assert client.get(prefix + "/results").status_code == 409
        assert client.post("/api/scans", json={"paths": [str(tmp_path)]}).status_code == 409
        assert client.post(prefix + "/stop").json()["ok"]
    finally:
        release.set()
    for _ in range(100):
        if client.get(prefix + "/status").json()["status"] == "stopped":
            break
        time.sleep(0.01)
    assert client.get(prefix + "/status").json()["status"] == "stopped"
    assert client.get(prefix + "/results").status_code == 409


def test_preview_reveal_and_stale(client, photos, monkeypatch):
    prefix, files, a = photos
    file_id = files[0]["id"]
    assert files[0]["name"] == a.name
    base = prefix + "/media/" + file_id
    for kind in ("thumb", "preview", "full"):
        response = client.get(base + "/" + kind)
        assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"
        if kind == "full":
            assert response.content == a.read_bytes()
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda command, **kwargs: calls.append(command))
    assert client.post(prefix + "/reveal/" + file_id).json()["ok"]
    assert len(calls) == 1 and calls[0][-1] in (str(a), str(a.parent))
    a.write_bytes(b"replaced")
    assert client.get(base + "/full").status_code == 409
    assert client.post(prefix + "/reveal/" + file_id).status_code == 409
    assert client.post(prefix + "/reveal/unknown").status_code == 404
    assert client.get(prefix + "/media/unknown/full").status_code == 404
    assert len(calls) == 1


def test_video_range(client, tmp_path):
    data = b"\0\0\0\x20ftyp" + b"0123456789" * 250
    for name in ("sample.mov", "copy.mov"):
        (tmp_path / name).write_bytes(data)
    prefix = scan(client, tmp_path)
    file_id = client.get(prefix + "/results").json()["groups"][0][0]["id"]
    url = f"{prefix}/media/{file_id}/full"
    for r, expected in [("0-1", data[:2]), ("10-", data[10:]), ("-5", data[-5:]),
                        ("100-9999", data[100:]), ("15-29", data[15:30])]:
        response = client.get(url, headers={"Range": "bytes=" + r})
        assert response.status_code == 206 and response.content == expected
        assert response.headers["accept-ranges"] == "bytes"
        assert int(response.headers["content-length"]) == len(expected)
    for r in ("bytes=9999-", "bytes=-0", "bytes=-", "bytes=1-0", "items=2-5", "bytes=1-4,9-20"):
        assert client.get(url, headers={"Range": r}).status_code == 416


def test_ffmpeg_receives_complete_stream(client, tmp_path, monkeypatch):
    import media

    data = b"\0\0\0\x20ftyp" + b"\0" * 8192
    for name in ("a.mp4", "b.mp4"):
        (tmp_path / name).write_bytes(data)
    prefix = scan(client, tmp_path)
    file_id = client.get(prefix + "/results").json()["groups"][0][0]["id"]
    monkeypatch.setattr(media.shutil, "which", lambda _: "ffmpeg")

    def decoder(args, stdin, **kwargs):
        assert os.read(stdin.fileno(), len(data)) == data
        assert args[args.index("-protocol_whitelist") + 1] in {"fd", "pipe"}
        if "fd:" in args:
            return subprocess.CompletedProcess(args, 1, b"")
        return subprocess.CompletedProcess(args, 0, b"poster")

    monkeypatch.setattr(media.subprocess, "run", decoder)
    assert client.get(f"{prefix}/media/{file_id}/thumb").content == b"poster"


def test_reject_renamed_video_playlist(client, tmp_path):
    for name in ("fake.mov", "copy.mov"):
        (tmp_path / name).write_bytes(b"#EXTM3U\n")
    prefix = scan(client, tmp_path)
    file_id = client.get(prefix + "/results").json()["groups"][0][0]["id"]
    for variant in ("thumb", "preview", "full"):
        assert client.get(f"{prefix}/media/{file_id}/{variant}").status_code == 415


def test_shutdown_waits_for_confirmed_move(photos, monkeypatch, tmp_path):
    prefix, files, _ = photos
    entered, finish = threading.Event(), threading.Event()

    def hold_move(moves):
        entered.set()
        assert finish.wait(5)
        return {"moved": 0}

    monkeypatch.setattr(main, "consolidate", hold_move)
    monkeypatch.setattr(main.app.state, "closing", False, raising=False)
    request = main.ConsolidateRequest(keepers=[files[0]["id"]])
    move = threading.Thread(target=main.do_consolidate, args=(prefix.split("/")[-1], request))
    close = threading.Thread(target=main.prepare_shutdown)
    move.start()
    try:
        assert entered.wait(3)
        close.start()
        for _ in range(100):
            if main.app.state.closing:
                break
            time.sleep(.01)
        assert main.app.state.closing and close.is_alive()
        with pytest.raises(main.HTTPException) as error:
            main.start_scan(main.ScanRequest(paths=[str(tmp_path)]))
        assert error.value.status_code == 503
    finally:
        finish.set()
        move.join(4)
        close.join(4)
    assert not move.is_alive() and not close.is_alive()


def test_scoped_consolidation_and_no_replay(client, photos, tmp_path):
    prefix, files, a = photos
    url = prefix + "/consolidate"
    assert client.post(url, json={"trash": [str(a)], "keep": []}).status_code == 422
    assert client.post(url, json={"keepers": [str(a)]}).status_code == 400
    second = scan(client, tmp_path)
    new_id = client.get(second + "/results").json()["groups"][0][0]["id"]
    assert client.post(url, json={"keepers": [new_id]}).status_code == 400
    selection = {"keepers": [files[1]["id"]]}
    assert client.post(url, json=selection).json()["moved"] == 1
    assert not a.exists() and (tmp_path / "second.jpg").exists()
    assert client.post(url, json=selection).status_code == 409
    assert client.get(prefix + "/results").status_code == 409
