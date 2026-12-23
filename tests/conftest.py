import subprocess
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from engine import media  # noqa: E402
from engine.jobs import FINAL, JobManager  # noqa: E402


def ff(*args):
    subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", *map(str, args)], check=True)


@pytest.fixture(scope="session")
def clips(tmp_path_factory):
    """Short real media files, in a folder whose name is awkward on purpose."""
    d = tmp_path_factory.mktemp("clips") / "été 100% -a"
    d.mkdir()
    v = ["-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=2"]
    a = ["-f", "lavfi", "-i", "sine=frequency=440:duration=2"]
    ff(*v, *a, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", d / "clip.mp4")
    ff(*v, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", d / "silent.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=size=321x241:rate=10:duration=1", d / "odd.gif")
    ff(*a, d / "tone.wav")
    return d


class Runner:
    def __init__(self):
        self.updates, self.final = {}, {}
        self.cond = threading.Condition()
        self.manager = JobManager(self._update)

    def _update(self, u):
        with self.cond:
            self.updates.setdefault(u["id"], []).append(u)
            if u["state"] in FINAL:
                self.final[u["id"]] = u
            self.cond.notify_all()

    def start(self, inputs, target, out=None, **options):
        inputs = inputs if isinstance(inputs, list) else [inputs]
        return self.manager.start({"inputs": [str(i) for i in inputs], "target": target,
                                   "options": options, "out_dir": str(out) if out else None})

    def wait(self, job, timeout=50):
        with self.cond:
            assert self.cond.wait_for(lambda: job in self.final, timeout), "job never finished"
            return self.final[job]

    def __call__(self, *args, **kw):
        return self.wait(self.start(*args, **kw))


@pytest.fixture
def convert():
    r = Runner()
    yield r
    r.manager.shutdown()
