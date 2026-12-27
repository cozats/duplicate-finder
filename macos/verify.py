"""Verify the disk image, then exercise the frozen app without opening a window."""

import contextlib
import http.client
import json
import os
import plistlib
import selectors
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from ds_store import DSStore
from macholib.MachO import MachO
from PIL import Image

WORK = Path(__file__).resolve().parents[2] / "Tmp"
NAME = "Duplicate Finder"


def inspect_app(bundle: Path):
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(bundle)], check=True)
    identity = subprocess.run(["/usr/bin/codesign", "-dv", str(bundle)], capture_output=True, check=True)
    assert b"Signature=adhoc" in identity.stderr
    contents = bundle / "Contents"
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == "io.haveablast.DuplicateFinder"
    assert (contents / "Resources" / info["CFBundleIconFile"]).is_file()
    assert (contents / "Resources/web/index.html").is_file()
    assert (contents / "Resources/Third-Party Notices.txt").is_file()
    assert (contents / "Frameworks/libpython3.12.dylib").is_file()
    declared = tuple(map(int, info["LSMinimumSystemVersion"].split(".")))
    versions = []
    for path in contents.rglob("*"):
        if path.is_symlink():
            assert path.resolve(strict=True).is_relative_to(contents.resolve()), path.name
            continue
        if not path.is_file():
            continue
        with path.open("rb") as file:
            if file.read(4) not in {b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"}:
                continue
        binary = MachO(str(path))
        arm = [h for h in binary.headers if h.header.cputype == 0x0100000C]
        assert len(arm) == 1, path.name
        header = arm[0]
        for _, _, dep in header.walkRelocatables():
            assert dep.startswith(("@rpath/", "@loader_path/", "@executable_path/",
                                   "/usr/lib/", "/System/Library/")), (path.name, dep)
        for command, version, data in header.commands:
            if command.cmd in {0x32, 0x24}:
                raw = version.minos if command.cmd == 0x32 else version.version
                versions.append((raw >> 16, (raw >> 8) & 255))
                assert versions[-1] <= declared, (path.name, versions[-1])
    assert len(versions) > 3
    print(f"Strict signature OK, {len(versions)} arm64 binaries, highest minimum macOS {max(versions)}")
    return contents / "MacOS" / NAME


@contextlib.contextmanager
def process(binary, workspace):
    env = {"PATH": "/usr/bin:/bin", "HOME": str(workspace), "TMPDIR": str(workspace) + "/",
           "CFFIXED_USER_HOME": str(workspace), "LANG": "en_US.UTF-8"}
    with subprocess.Popen([binary, "--headless"], cwd=workspace, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                assert selector.select(20), "Startup timed out"
                url = urlsplit(proc.stdout.readline().decode().strip())
            assert url.hostname == "127.0.0.1" and url.port and len(url.path) >= 40
            yield url
        finally:
            proc.stdin.close()
            try:
                assert proc.wait(12) == 0
            except subprocess.TimeoutExpired:
                proc.terminate()
                raise
    with socket.socket() as test:
        assert test.connect_ex((url.hostname, url.port)) != 0, "Listener survived shutdown"


def request(url, path="", body=None, headers=None, status=200, raw=False):
    conn = http.client.HTTPConnection("127.0.0.1", url.port, timeout=10)
    default = {"X-Duplicate-Finder": "1", "Content-Type": "application/json"}
    try:
        conn.request("GET" if body is None else "POST", path if path.startswith("/") else url.path + path,
                     None if body is None else json.dumps(body), {**default, **(headers or {})})
        response = conn.getresponse()
        data = response.read()
        assert response.status == status, (status, response.status)
        if raw or status != 200:
            return data
        return json.loads(data)
    finally:
        conn.close()


def smoke(binary: Path):
    with contextlib.ExitStack() as stack:
        for port in (8000, 5173):
            hold = stack.enter_context(socket.socket())
            try:
                hold.bind(("127.0.0.1", port))
                hold.listen()
            except OSError:
                # A pre-existing listener already reserves this port. Never contact it.
                pass
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=WORK)))
        media = folder / "Samples"
        media.mkdir()
        original = media / "Αθήνα #1 %.jpg"
        Image.new("RGB", (900, 600), "#2648aa").save(original)
        copies = [media / "Export.jpg", media / "Backup.jpg"]
        for file in copies:
            file.write_bytes(original.read_bytes())
        os.utime(original, (1400000000, 1400000000))
        before = {f.name: f.stat() for f in copies}
        with process(binary, folder) as url:
            assert url.port not in (8000, 5173)
            assert b"Duplicate Finder" in request(url, raw=True)
            assert b"svg" in request(url, "mark.svg", raw=True)
            request(url, "/", status=404)
            request(url, "api/scans", {}, {"Origin": "https://example.invalid"}, 403)
            request(url, "api/scans", {}, {"Host": "example.invalid"}, 403)
            request(url, "api/scans", {}, {"X-Duplicate-Finder": ""}, 403)
            with process(binary, folder) as another:
                assert url.port != another.port and url.path != another.path
                request(another, url.path, status=404)
            scan_id = request(url, "api/scans", {"paths": [str(media)]})["scan_id"]
            prefix = "api/scans/" + scan_id
            for _ in range(100):
                info = request(url, prefix + "/status")
                if info["status"] != "scanning":
                    break
                time.sleep(0.05)
            assert info["status"] == "complete"
            group, = request(url, prefix + "/results")["groups"]
            assert len(group) == 3 and group[0]["name"] == original.name
            url_media = prefix + "/media/" + group[0]["id"]
            assert request(url, url_media + "/thumb", raw=True).startswith(b"\xff\xd8")
            assert request(url, url_media + "/full", raw=True) == original.read_bytes()
            # No implicit moves. Unknown IDs and old, arbitrary path lists fail.
            assert len(list(media.iterdir())) == 3
            dest = prefix + "/consolidate"
            request(url, dest, {"trash": [str(original)]}, status=422)
            request(url, dest, {"keepers": ["unknown"]}, status=400)
            choice = {"keepers": [group[0]["id"]]}
            report = request(url, dest, choice)
            assert report["moved"] == 2 and not report["errors"]
            request(url, dest, choice, status=409)
            assert original.is_file()
            for item in copies:
                moved = media / "_duplicates_trash" / item.name
                assert moved.read_bytes() == original.read_bytes() and not item.exists()
                for attr in ("st_mtime_ns", "st_birthtime", "st_ino"):
                    assert getattr(moved.stat(), attr) == getattr(before[item.name], attr)
        with process(binary, folder) as relaunched:
            assert relaunched.path != url.path
            request(relaunched, url.path, status=404)
            assert b"Duplicate Finder" in request(relaunched, raw=True)
    print("Headless launch, occupied ports, session isolation, media, safe moves, replay rejection, quit and relaunch OK")


def verify(image):
    subprocess.run(["/usr/bin/hdiutil", "verify", "-quiet", str(image)], check=True)
    mount = Path(tempfile.mkdtemp(prefix="mount-", dir=WORK))
    subprocess.run(["/usr/bin/hdiutil", "attach", str(image), "-quiet", "-readonly",
                    "-nobrowse", "-noautoopen", "-mountpoint", str(mount)], check=True)
    try:
        assert os.readlink(mount / "Applications") == "/Applications"
        assert sorted(p.name for p in mount.iterdir() if not p.name.startswith(".")) == [
            "Applications", NAME + ".app"]
        with DSStore.open(str(mount / ".DS_Store"), "r") as store:
            assert store[NAME + ".app"]["Iloc"][0] < store["Applications"]["Iloc"][0]
        executable = inspect_app(mount / (NAME + ".app"))
        smoke(executable)
    finally:
        subprocess.run(["/usr/bin/hdiutil", "detach", "-quiet", str(mount)], check=True)
        mount.rmdir()
    print("DMG checksum, Finder layout and Applications symlink OK. Image detached.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve(strict=True))
