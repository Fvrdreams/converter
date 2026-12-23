"""Video, GIF and audio, with FFmpeg."""
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from .errors import ConversionError
from .files import discard, publish, temp_beside
from .formats import AUDIO_TARGETS

log = logging.getLogger("recast")
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOW_PRIORITY = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)  # keeps the PC responsive

X264_CRF = {"small": 28, "balanced": 23, "high": 18}
VP9_CRF = {"small": 40, "balanced": 33, "high": 26}
MPEG4_Q = {"small": 8, "balanced": 5, "high": 3}
VORBIS_Q = {128: 4, 192: 6, 256: 8, 320: 9}  # quality mode: fixed bitrates fail on mono or low sample rates
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
ON_WHITE = "format=rgba,split[a][b];[a]drawbox=c=white:t=fill:replace=1[w];[w][b]overlay=format=auto"


@lru_cache
def tool(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent))
    places = [base / "ffmpeg", Path(sys.executable).parent / "ffmpeg"]
    for place in places:
        if (place / f"{name}.exe").is_file():
            return str(place / f"{name}.exe")
    found = shutil.which(name)
    if found:
        return found
    winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
    for exe in winget.glob(f"Gyan.FFmpeg*/*/bin/{name}.exe"):
        return str(exe)
    raise ConversionError("FFmpeg is needed for video and audio, and it isn't installed.")


def _rate(text):
    try:
        return float(Fraction(text))
    except (ValueError, ZeroDivisionError):
        return 0.0


def inspect(path):
    """Basic facts about a media file. Width and height are as displayed."""
    done = subprocess.run(
        [tool("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        capture_output=True, stdin=subprocess.DEVNULL, creationflags=HIDDEN, timeout=120)
    data = json.loads(done.stdout or b"{}")
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video and not audio:
        log.warning("ffprobe %s: %s", path, done.stderr.decode(errors="replace"))
        raise ConversionError("This file can't be read. It may be damaged.")
    lengths = [data.get("format", {}).get("duration")] + [s.get("duration") for s in (video, audio) if s]
    info = {
        "duration": next((float(d) for d in lengths if d and d != "N/A"), None),
        "width": None, "height": None, "fps": 0.0, "hdr": False,
        "has_video": bool(video), "has_audio": bool(audio),
        "channels": int(audio.get("channels") or 2) if audio else 0,
    }
    if video:
        w, h = video.get("width"), video.get("height")
        turn = next((d["rotation"] for d in video.get("side_data_list", []) if "rotation" in d), 0)
        if round(float(turn)) % 180:
            w, h = h, w
        info.update(width=w, height=h, hdr=video.get("color_transfer") in ("smpte2084", "arib-std-b67"),
                    fps=_rate(video.get("avg_frame_rate", "0")) or _rate(video.get("r_frame_rate", "0")))
    return info


def frame_jpeg(path, at, side):
    """One frame as JPEG bytes, or None."""
    done = subprocess.run(
        [tool("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{at:.3f}", "-i", str(path), "-map", "0:V:0", "-frames:v", "1",
         "-vf", f"scale={side}:{side}:force_original_aspect_ratio=decrease", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"],
        capture_output=True, creationflags=HIDDEN, timeout=120)
    return done.stdout or None


def run(job, args, duration, start=0.0, end=1.0):
    """Run FFmpeg, mapping its progress onto start..end of the job."""
    cmd = [tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-nostats",
           "-progress", "pipe:1", "-y", *map(str, args)]
    log.info("%s", cmd)
    with tempfile.TemporaryFile() as err:  # a file, not a pipe, so a chatty FFmpeg can't block
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, stdin=subprocess.DEVNULL,
                                creationflags=HIDDEN | LOW_PRIORITY)
        job.attach(proc)
        try:
            for line in proc.stdout:
                key, _, value = line.decode(errors="replace").strip().partition("=")
                if key == "out_time_us" and duration and value.lstrip("-").isdigit():
                    done = min(max(int(value) / 1e6 / duration, 0), 1)
                    job.progress(start + (end - start) * done)
            code = proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
            job.attach(None)
        job.check()
        if code:
            err.seek(0)
            text = err.read().decode(errors="replace")
            log.error("ffmpeg exit %s: %s", code, text)
            if "No space left" in text:
                raise ConversionError("There isn't enough free disk space.")
            raise ConversionError("This file couldn't be converted. It may be damaged or use an unusual format.")


def _even(value):
    return max(2, int(value) // 2 * 2)


def _size(info, limit):
    """Output size. The limit applies to the short side, so a portrait 1080p clip stays 1080p."""
    w, h = info["width"], info["height"]
    factor = min(1, limit / min(w, h)) if limit else 1
    return _even(round(w * factor)), _even(round(h * factor))


def _audio_args(target, bitrate, channels):
    down = ["-ac", "2"] if channels > 2 and target in ("mp3", "ogg", "opus") else []
    codec = {
        "mp3": ["-c:a", "libmp3lame", "-b:a", f"{bitrate}k"],
        "m4a": ["-c:a", "aac", "-b:a", f"{bitrate}k", "-movflags", "+faststart"],
        "ogg": ["-c:a", "libvorbis", "-q:a", VORBIS_Q[bitrate]],
        "opus": ["-c:a", "libopus", "-b:a", f"{min(bitrate, 256) if channels == 1 else bitrate}k"],
        "wav": ["-c:a", "pcm_s16le"],
        "flac": ["-c:a", "flac"],
    }[target]
    return down + codec


def _video_args(target, options, info, source_kind):
    q = options["quality"]
    w, h = _size(info, options["height"])
    chain = [TONEMAP] if info["hdr"] else []
    chain.append(f"scale={w}:{h}")
    if source_kind == "gif":
        chain.insert(0, ON_WHITE)
    args = ["-vf", ",".join(chain), "-pix_fmt", "yuv420p"]
    stereo = ["-ac", "2"] if info["channels"] > 2 else []
    if target == "webm":
        return args + ["-c:v", "libvpx-vp9", "-crf", VP9_CRF[q], "-b:v", "0", "-deadline", "good", "-cpu-used", "5",
                       "-row-mt", "1", "-tile-columns", "2", *stereo, "-c:a", "libopus", "-b:a", "128k"]
    if target == "avi":
        # AVI has a constant frame rate, and MPEG-4 rejects the 1000 fps timebase some WebM files report.
        rate = ["-r", f"{min(info['fps'] or 30, 60):.3f}"]
        return args + rate + ["-c:v", "mpeg4", "-vtag", "xvid", "-q:v", MPEG4_Q[q], *stereo, "-c:a", "libmp3lame", "-b:a", "192k"]
    args += ["-c:v", "libx264", "-preset", "fast", "-crf", X264_CRF[q], "-c:a", "aac", "-b:a", "192k"]
    return args + (["-movflags", "+faststart"] if target in ("mp4", "mov") else [])


def _to_gif(job, src, info, temp):
    width = job.options["gif_width"]
    w = min(width, info["width"]) if width else info["width"]
    h = max(1, round(info["height"] * w / info["width"]))
    fps = min(job.options["gif_fps"], info["fps"] or 100)
    look = (TONEMAP + "," if info["hdr"] else "") + f"fps={fps:.3f},scale={w}:{h}:flags=lanczos"
    # Two passes: a single graph would hold every frame in memory until the palette is ready.
    fd, palette = tempfile.mkstemp(suffix=".png", prefix="recast-")
    os.close(fd)
    try:
        run(job, ["-i", src, "-map", "0:V:0", "-vf", look + ",palettegen=stats_mode=diff",
                  "-frames:v", "1", "-update", "1", palette], info["duration"], 0, 0.4)
        job.progress(0.4)
        run(job, ["-i", src, "-f", "png_pipe", "-i", palette,
                  "-filter_complex", f"[0:V:0]{look}[v];[v][1:v]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle",
                  "-loop", "0", temp], info["duration"], 0.4, 1)
    finally:
        discard(palette)


def convert_media(job, src, folder, source_kind):
    info = inspect(src)
    job.check()
    target = job.target
    to_audio = target in AUDIO_TARGETS
    if to_audio and not info["has_audio"]:
        raise ConversionError("This video has no sound to extract.")
    if not to_audio and not info["has_video"]:
        raise ConversionError("This file has no picture to convert.")
    temp = temp_beside(folder, "." + target)
    try:
        if target == "gif":
            _to_gif(job, src, info, temp)
        elif to_audio:
            run(job, ["-i", src, "-map", "0:a:0", "-vn", "-sn", "-dn",
                      *_audio_args(target, job.options["bitrate"], info["channels"]), temp], info["duration"])
        else:
            run(job, ["-i", src, "-map", "0:V:0", "-map", "0:a:0?", "-sn", "-dn",
                      *_video_args(target, job.options, info, source_kind), temp], info["duration"])
        if not temp.exists() or not temp.stat().st_size:
            raise ConversionError("Nothing could be converted from this file.")
        return [publish(temp, folder, src.stem, "." + target)]
    finally:
        discard(temp)
