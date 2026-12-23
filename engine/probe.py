"""Facts and a thumbnail for one file. Never raises."""
import base64
import io
import logging
import os
from pathlib import Path

from PIL import Image

from . import formats, images, media
from .errors import ConversionError

log = logging.getLogger("recast")
SIDE = 160


def _uri(data):
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def _jpeg(im):
    im = images.flatten(im)
    im.thumbnail((SIDE, SIDE))
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=80)
    return _uri(buf.getvalue())


def probe(path):
    path = Path(path)
    out = {"path": str(path), "name": path.name, "ext": path.suffix.lower().lstrip("."), "size": None,
           "kind": formats.kind(path), "duration": None, "width": None, "height": None, "pages": None,
           "has_audio": None, "thumb": None, "error": None}
    try:
        out["size"] = os.path.getsize(path)
        if not out["kind"]:
            raise ConversionError("This file type isn't supported.")
        if out["kind"] == "pdf":
            out["pages"], im = images.pdf_thumb(path, SIDE)
            out["thumb"] = _jpeg(im)
        elif out["kind"] in ("image", "gif"):
            with Image.open(path) as im:
                turned = im.getexif().get(0x0112, 1) in (5, 6, 7, 8)
                out["width"], out["height"] = im.size[::-1] if turned else im.size
                im.draft("RGB", (SIDE * 2, SIDE * 2))  # JPEG only: decode small, much faster
                out["thumb"] = _jpeg(images.ImageOps.exif_transpose(im))
        else:
            info = media.inspect(path)
            out.update({k: info[k] for k in ("duration", "width", "height", "has_audio")})
            if out["kind"] == "video" and info["has_video"]:
                frame = media.frame_jpeg(path, (info["duration"] or 0) * 0.1, SIDE)
                out["thumb"] = _uri(frame) if frame else None
    except ConversionError as exc:
        out["error"] = str(exc)
    except FileNotFoundError:
        out["error"] = "This file no longer exists."
    except PermissionError:
        out["error"] = "Windows won't allow this file to be opened."
    except Exception:
        log.exception("probe %s", path)
        out["error"] = "This file can't be read. It may be damaged."
    return out
