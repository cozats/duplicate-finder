"""Read media by verified file descriptor. Never expose a filesystem endpoint."""

import io
import os
import re
import shutil
import subprocess
import sys
import threading
from typing import BinaryIO

from fastapi import HTTPException
from fastapi.responses import Response, StreamingResponse
from PIL import Image, ImageOps
from starlette.background import BackgroundTask

from filesystem import MediaFile, directory
from scanner import VIDEO_EXTENSIONS

TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".gif": "image/gif", ".webp": "image/webp", ".heic": "image/heic",
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime",
    ".avi": "video/x-msvideo", ".mkv": "video/x-matroska",
}
_decoders = threading.BoundedSemaphore(3)


def _stream(file: BinaryIO, size: int, mime: str, byte_range: str | None):
    start, end = 0, size - 1
    headers = {"Accept-Ranges": "bytes"}
    if byte_range:
        match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", byte_range)
        if not match or not any(match.groups()):
            raise HTTPException(416, headers={"Content-Range": f"bytes */{size}"})
        left, right = match.groups()
        if left:
            start = int(left)
            if right:
                end = min(end, int(right))
        else:
            start = max(0, size - int(right))
        if start > end:
            raise HTTPException(416, headers={"Content-Range": f"bytes */{size}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers["Content-Length"] = str(end - start + 1)

    def chunks():
        with file:
            file.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                data = file.read(min(remaining, 512 * 1024))
                if not data:
                    return
                remaining -= len(data)
                yield data

    return StreamingResponse(chunks(), status_code=206 if byte_range else 200,
                             media_type=mime, headers=headers, background=BackgroundTask(file.close))


def _poster(item: MediaFile, file: BinaryIO, video: bool, side: int) -> bytes:
    if getattr(sys, "frozen", False) and sys.platform == "darwin":
        from native import poster

        # AVFoundation and ImageIO consume a URL. Check its identity again
        # on both sides of decoding, including the parent directories.
        with directory(item.path.parent) as parent:
            item.check_path(parent)
            data = poster(item.path, video, side)
            item.check_path(parent)
            return data
    # In development ffmpeg is optional. Only allow the open input stream,
    # never URLs, local playlists, external references or a second file.
    executable = shutil.which("ffmpeg") if video else None
    if executable:
        # Buffered reads of the signature can leave the underlying descriptor
        # several kilobytes ahead of file.tell(). ffmpeg inherits that descriptor.
        for protocol, source in [("fd", "fd:"), ("pipe", "pipe:0")]:
            os.lseek(file.fileno(), 0, os.SEEK_SET)
            proc = subprocess.run(
                [executable, "-v", "error", "-protocol_whitelist", protocol,
                 "-i", source, "-frames:v", "1", "-vf",
                 f"scale={side}:{side}:force_original_aspect_ratio=decrease",
                 "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "3", "pipe:1"],
                stdin=file, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=12,
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout
    return b""


def _thumbnail(item: MediaFile, file: BinaryIO, side: int, ext: str) -> Response:
    with file, _decoders:
        try:
            if ext in VIDEO_EXTENSIONS or ext == ".heic":
                image = _poster(item, file, ext in VIDEO_EXTENSIONS, side)
                if image:
                    return Response(image, media_type="image/jpeg")
            else:
                with Image.open(file, formats=["JPEG", "PNG", "GIF", "WEBP"]) as img:
                    if img.width * img.height > Image.MAX_IMAGE_PIXELS:
                        raise ValueError("Too many pixels")
                    img.thumbnail((side, side), Image.Resampling.LANCZOS)
                    img = ImageOps.exif_transpose(img)
                    out = io.BytesIO()
                    if "A" in img.getbands() or "transparency" in img.info:
                        img.convert("RGBA").save(out, "PNG")
                        return Response(out.getvalue(), media_type="image/png")
                    img.convert("RGB").save(out, "JPEG", quality=90)
                    return Response(out.getvalue(), media_type="image/jpeg")
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, subprocess.TimeoutExpired):
            pass
    raise HTTPException(415, "Preview unavailable for this format.")


def media_response(item: MediaFile, variant: str, byte_range: str | None):
    try:
        file = item.open()
    except OSError as exc:
        raise HTTPException(409, "File moved or changed. Scan again.") from exc

    ext = item.path.suffix.lower()
    try:
        if ext in VIDEO_EXTENSIONS:
            # Do not pass a renamed text playlist to a video decoder.
            header = file.read(16)
            file.seek(0)
            if not (header[4:8] in (b"ftyp", b"wide", b"mdat", b"moov", b"free")
                    or header.startswith((b"RIFF", b"\x1a\x45\xdf\xa3"))):
                raise HTTPException(415, "Unsupported video.")
        if variant == "full":
            return _stream(file, item.info.st_size, TYPES[ext], byte_range)
        return _thumbnail(item, file, 256 if variant == "thumb" else 2048, ext)
    except BaseException:
        file.close()
        raise
