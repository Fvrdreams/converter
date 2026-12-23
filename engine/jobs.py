"""Runs conversions in the background and reports on them."""
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import formats, images, media
from .errors import Cancelled, ConversionError

log = logging.getLogger("recast")
CHOICES = {  # the first value is the default
    "page": ("fit", "a4", "letter"),
    "dpi": (150, 72, 300),
    "quality": ("balanced", "small", "high"),
    "height": (0, 1080, 720, 480),
    "gif_width": (480, 320, 720, 0),
    "gif_fps": (15, 10, 24),
    "bitrate": (192, 128, 256, 320),
}
FINAL = ("done", "error", "cancelled")


def clean_options(raw):
    raw = raw if isinstance(raw, dict) else {}
    return {key: raw[key] if key in raw and type(raw[key]) is type(ok[0]) and raw[key] in ok else ok[0]
            for key, ok in CHOICES.items()}


class Job:
    def __init__(self, spec, on_update):
        self.id = str(spec.get("id") or uuid.uuid4().hex)
        self.inputs = [Path(p).absolute() for p in spec.get("inputs") or []]
        self.target = str(spec.get("target") or "").lower()
        self.options = clean_options(spec.get("options"))
        self.out_dir = Path(spec["out_dir"]) if spec.get("out_dir") else None
        self._on_update = on_update
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._proc = None
        self._state, self._progress, self._sent = "queued", 0.0, 0.0

    def _send(self, outputs=(), error=None):
        self._sent = time.monotonic()
        try:
            self._on_update({"id": self.id, "state": self._state, "progress": self._progress,
                             "outputs": [str(p) for p in outputs], "error": error})
        except Exception:
            log.exception("update callback")

    def set(self, state, outputs=(), error=None):
        with self._lock:
            if self._state in FINAL:
                return False
            self._state = state
            if state == "done":
                self._progress = 1.0
            self._send(outputs, error)
            return True

    def progress(self, value):
        with self._lock:
            if self._state != "running" or value <= self._progress:
                return
            self._progress = min(value, 1.0)
            if time.monotonic() - self._sent >= 0.1:
                self._send()

    def check(self):
        if self._stop.is_set():
            raise Cancelled

    def attach(self, proc):
        with self._lock:
            self._proc = proc
            if proc and self._stop.is_set():
                proc.kill()

    def cancel(self):
        with self._lock:
            self._stop.set()
            if self._proc:
                self._proc.kill()
            if self._state == "queued":
                self.set("cancelled")

    def run(self):
        if self._stop.is_set() or not self.set("running"):
            return self.set("cancelled")
        try:
            self.set("done", self._convert())
        except Cancelled:
            self.set("cancelled")
        except ConversionError as exc:
            self.set("error", error=str(exc))
        except FileNotFoundError:
            log.exception("job %s", self.id)
            self.set("error", error="This file no longer exists.")
        except PermissionError:
            log.exception("job %s", self.id)
            self.set("error", error="Windows won't allow saving in this folder. Choose another one.")
        except Exception as exc:
            log.exception("job %s", self.id)
            full = getattr(exc, "errno", None) == 28 or getattr(exc, "winerror", None) == 112
            self.set("error", error="There isn't enough free disk space." if full
                     else "This file couldn't be converted. It may be damaged.")

    def _convert(self):
        if not self.inputs:
            raise ConversionError("Choose a file to convert.")
        kinds = [formats.kind(p) for p in self.inputs]
        for path, kind in zip(self.inputs, kinds):
            if self.target not in formats.TARGETS.get(kind, []):
                raise ConversionError(f"{path.name} can't be converted to {self.target.upper() or 'that format'}.")
            if not path.is_file():
                raise ConversionError(f"{path.name} no longer exists.")
        if len(kinds) > 1 and self.target != "pdf":
            raise ConversionError("Only images can be combined, and only into a PDF.")
        folder = self.out_dir or self.inputs[0].parent
        if not folder.is_dir():
            raise ConversionError("The save folder no longer exists. Choose another one.")
        self.check()
        src, kind = self.inputs[0], kinds[0]
        if self.target == "pdf":
            return images.images_to_pdf(self, self.inputs, folder)
        if kind == "pdf":
            return images.pdf_to_images(self, src, folder)
        if self.target in formats.TARGETS["image"]:
            return images.convert_image(self, src, folder)
        return media.convert_media(self, src, folder, kind)


class JobManager:
    def __init__(self, on_update, max_workers=2):
        self._on_update = on_update
        self._pool = ThreadPoolExecutor(max_workers, thread_name_prefix="recast-job")
        self._jobs = {}

    def start(self, spec):
        job = Job(spec, self._on_update)
        self._jobs[job.id] = job
        job.set("queued")
        self._pool.submit(self._run, job)
        return job.id

    def _run(self, job):
        try:
            job.run()
        finally:
            self._jobs.pop(job.id, None)

    def active(self):
        return len(self._jobs)

    def cancel(self, job_id):
        job = self._jobs.get(job_id)
        if job:
            job.cancel()

    def shutdown(self):
        for job in list(self._jobs.values()):
            job.cancel()
        self._pool.shutdown(wait=True)
