"""Recast: the window, and the bridge between the interface and the engine."""
import ctypes
import json
import logging
import logging.handlers
import os
import queue
import subprocess
import sys
import threading
import winreg
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import webview
from webview.dom import DOMEventHandler

from engine import formats
from engine.jobs import JobManager
from engine.probe import probe

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
DATA = Path(os.environ.get("RECAST_DATA") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Recast")
SETTINGS = DATA / "settings.json"
log = logging.getLogger("recast")


class Api:
    """Public methods are callable from the page."""

    def __init__(self):
        self._window = None
        self._events = queue.Queue()
        self._probes = ThreadPoolExecutor(4, thread_name_prefix="recast-probe")
        self._jobs = JobManager(self._job_update)
        self._outputs = set()
        self._ready = threading.Event()
        threading.Thread(target=self._deliver, daemon=True).start()

    # -- to the page --
    def _deliver(self):
        while True:
            event = self._events.get()
            try:
                self._window.evaluate_js(f"window.recast.receive({json.dumps(event)})")
            except Exception:
                log.debug("page not reachable", exc_info=True)

    def _job_update(self, update):
        self._outputs.update(update["outputs"])
        self._events.put({"type": "job", **update})

    def _probe(self, path):
        self._events.put({"type": "probe", **probe(path)})

    def _add(self, paths):
        files = []
        for path in map(Path, paths):
            files += sorted(p for p in path.iterdir() if p.is_file() and formats.kind(p)) if path.is_dir() else [path]
        if not files:
            return
        self._events.put({"type": "add", "items": [{"path": str(p), "name": p.name, "kind": formats.kind(p)} for p in files]})
        for p in files:
            self._probes.submit(self._probe, p)

    def _on_drop(self, event):
        dropped = event.get("dataTransfer", {}).get("files", [])
        self._add([f["pywebviewFullPath"] for f in dropped if f.get("pywebviewFullPath")])

    # -- from the page --
    def boot(self):
        self._ready.set()
        try:
            saved = json.loads(SETTINGS.read_text("utf-8"))
        except (OSError, ValueError):
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
        if saved.get("outDir") and not Path(saved["outDir"]).is_dir():
            saved["outDir"] = None
        return {"targets": formats.TARGETS, "settings": saved}

    def save_settings(self, settings):
        DATA.mkdir(parents=True, exist_ok=True)
        temp = SETTINGS.with_suffix(".tmp")
        temp.write_text(json.dumps(settings), "utf-8")
        temp.replace(SETTINGS)

    def pick_files(self):
        every = ";".join(f"*.{e}" for exts in formats.EXTENSIONS.values() for e in exts)
        picked = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True,
                                                 file_types=(f"Supported files ({every})", "All files (*.*)"))
        self._add(picked or [])

    def pick_folder(self):
        picked = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return picked[0] if picked else None

    def start(self, spec):
        return self._jobs.start(spec)

    def cancel(self, job_id):
        self._jobs.cancel(job_id)

    def open(self, path):
        """Open a converted file. Only files made in this session."""
        if path in self._outputs and Path(path).is_file():
            os.startfile(path)
            return True
        return False

    def reveal(self, path):
        if path in self._outputs and Path(path).exists():
            subprocess.Popen(f'explorer /select,"{path}"')  # Windows file names can't contain quotes
            return True
        return False

    def _watch_start(self):
        """A window that never loads must say so instead of staying blank."""
        if not self._ready.wait(40):
            log.error("the page never started")
            ctypes.windll.user32.MessageBoxW(None, "Converter's window didn't load. Restart the PC and try again.\n\n"
                                             f"If it keeps happening, this file has the details:\n{DATA / 'recast.log'}", "Converter", 0x30)

    # -- window events --
    def _on_loaded(self):
        self._window.dom.document.events.drop += DOMEventHandler(self._on_drop, prevent_default=True, stop_propagation=True)

    def _on_closing(self):
        if self._jobs.active() and not self._window.create_confirmation_dialog(
                "Files are still converting", "Close Converter and stop the conversions that haven't finished?"):
            return False
        return True


def dark_mode():
    """Matches the first paint to the page, so a dark desktop gets no white flash."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=[
        logging.handlers.RotatingFileHandler(DATA / "recast.log", maxBytes=500_000, backupCount=1, encoding="utf-8")])
    api = Api()
    window = webview.create_window("Converter", str(HERE / "ui" / "index.html"), js_api=api, width=1040, height=720,
                                   min_size=(760, 540), background_color="#151917" if dark_mode() else "#F4F6F5")
    api._window = window
    window.events.loaded += api._on_loaded
    window.events.closing += api._on_closing
    if os.environ.get("RECAST_DEBUG_PORT"):
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(os.environ["RECAST_DEBUG_PORT"])
    threading.Thread(target=api._watch_start, daemon=True).start()
    webview.start(icon=str(HERE / "ui" / "recast.ico"))
    api._jobs.shutdown()
    os._exit(0)  # a thumbnail still being read must not keep the process alive


if __name__ == "__main__":
    main()
