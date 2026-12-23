import shutil
import subprocess
import time

import pytest
from PIL import Image

from conftest import ff
from engine import formats, media
from engine.probe import probe


def ok(result):
    assert result["state"] == "done", result
    return result["outputs"][0]


@pytest.mark.parametrize("target", formats.TARGETS["video"])
def test_video_to_everything(convert, clips, tmp_path, target):
    out = ok(convert(clips / "clip.mp4", target, tmp_path))
    info = media.inspect(out)
    assert info["duration"] == pytest.approx(2, abs=0.2)
    if target in formats.AUDIO_TARGETS:
        assert info["has_audio"] and not info["has_video"]
    elif target != "gif":
        assert (info["width"], info["height"], info["has_audio"]) == (640, 360, True)
    assert [p.name for p in tmp_path.iterdir()] == [f"clip.{target}"]


@pytest.mark.parametrize("source", ["webm", "mov", "mkv", "avi", "wmv", "flv", "mpg", "m4v"])
def test_other_video_to_mp4_and_gif(convert, clips, tmp_path, source):
    src = tmp_path / f"in.{source}"
    ff("-i", clips / "clip.mp4", *(["-c", "copy"] if source in ("mov", "mkv", "m4v") else []), src)
    assert media.inspect(ok(convert(src, "mp4")))["width"] == 640
    ok(convert(src, "gif"))


def test_webm_to_avi(convert, clips, tmp_path):
    ff("-i", clips / "clip.mp4", "-t", "1", tmp_path / "a.webm")
    assert media.inspect(ok(convert(tmp_path / "a.webm", "avi")))["fps"] == pytest.approx(25, abs=0.5)


@pytest.mark.parametrize("target", formats.TARGETS["gif"])
def test_gif_to_everything(convert, clips, tmp_path, target):
    out = ok(convert(clips / "odd.gif", target, tmp_path))
    if target in formats.VIDEO_TARGETS:
        info = media.inspect(out)
        assert (info["width"], info["height"]) == (320, 240)


@pytest.mark.parametrize("source", ["mp3", "m4a", "flac", "ogg", "opus", "wma", "aac", "wav"])
def test_audio_to_everything(convert, clips, tmp_path, source):
    src = tmp_path / f"in.{source}"
    ff("-i", clips / "tone.wav", src)
    for target in formats.TARGETS["audio"]:
        assert media.inspect(ok(convert(src, target, bitrate=320)))["has_audio"]


def test_gif_options(convert, clips, tmp_path):
    with Image.open(ok(convert(clips / "clip.mp4", "gif", tmp_path, gif_width=320, gif_fps=10))) as im:
        assert im.size == (320, 180) and im.n_frames == 20 and im.info["loop"] == 0
    with Image.open(ok(convert(clips / "clip.mp4", "gif", tmp_path, gif_width=720))) as im:
        assert im.width == 640  # never enlarged


def test_height_and_quality(convert, clips, tmp_path):
    big = tmp_path / "big.mp4"
    ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25:duration=1", "-pix_fmt", "yuv420p", big)
    info = media.inspect(ok(convert(big, "mp4", height=480)))
    assert (info["width"], info["height"]) == (852, 480)
    small, high = (media.Path(ok(convert(big, "mp4", quality=q))).stat().st_size for q in ("small", "high"))
    assert small < high
    assert media.inspect(ok(convert(clips / "clip.mp4", "mp4", tmp_path, height=1080)))["height"] == 360


def test_phone_video_stays_upright(convert, clips, tmp_path):
    src = tmp_path / "phone.mp4"
    ff("-display_rotation", "90", "-i", clips / "clip.mp4", "-c", "copy", src)
    assert (probe(src)["width"], probe(src)["height"]) == (360, 640)
    info = media.inspect(ok(convert(src, "mp4")))
    assert (info["width"], info["height"]) == (360, 640)


def test_hdr_video(convert, tmp_path):
    src = tmp_path / "hdr.mp4"
    ff("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=10:duration=1", "-vf",
       "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc:range=tv,format=yuv420p10le", "-c:v", "libx265", "-x265-params",
       "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc", src)
    assert media.inspect(src)["hdr"]
    assert not media.inspect(ok(convert(src, "mp4")))["hdr"]
    ok(convert(src, "gif"))


def test_surround_sound(convert, tmp_path):
    src = tmp_path / "surround.mkv"
    ff("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=10:duration=1", "-f", "lavfi", "-i",
       "anullsrc=channel_layout=5.1(side):sample_rate=48000", "-t", "1", "-c:a", "flac", src)
    for target in ("mp4", "webm", "avi", "opus", "ogg", "mp3", "m4a"):
        ok(convert(src, target))


def test_song_with_cover_art(convert, clips, tmp_path):
    Image.new("RGB", (64, 64), "red").save(tmp_path / "c.png")
    src = tmp_path / "song.mp3"
    ff("-i", clips / "tone.wav", "-i", tmp_path / "c.png", "-map", "0", "-map", "1", "-disposition:v", "attached_pic", src)
    for target in ("wav", "ogg", "m4a"):
        ok(convert(src, target))


def test_transparent_gif_goes_on_white(convert, tmp_path):
    src = tmp_path / "clear.gif"
    frames = [Image.new("RGBA", (64, 64), (0, 0, 0, 0)) for _ in range(3)]
    for i, f in enumerate(frames):
        f.paste((255, 0, 0, 255), (i * 4, 0, i * 4 + 10, 10))
    frames[0].save(src, save_all=True, append_images=frames[1:], duration=100, disposal=2)
    out = ok(convert(src, "mp4"))
    ff("-i", out, "-frames:v", "1", tmp_path / "f.png")
    assert min(Image.open(tmp_path / "f.png").convert("RGB").getpixel((50, 50))) > 235


def test_silent_video_has_no_audio_to_extract(convert, clips, tmp_path):
    r = convert(clips / "silent.mp4", "mp3", tmp_path)
    assert (r["state"], r["error"]) == ("error", "This video has no sound to extract.")
    ok(convert(clips / "silent.mp4", "webm", tmp_path))
    assert probe(clips / "silent.mp4")["has_audio"] is False


def test_damaged_video(convert, tmp_path):
    (tmp_path / "bad.mp4").write_bytes(b"not a video" * 100)
    r = convert(tmp_path / "bad.mp4", "gif")
    assert r["state"] == "error" and "damaged" in r["error"]
    assert probe(tmp_path / "bad.mp4")["error"]
    assert len(list(tmp_path.iterdir())) == 1


def test_cancel_kills_ffmpeg_and_cleans_up(convert, tmp_path):
    src = tmp_path / "long.mp4"
    ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=40", "-c:v", "libx264", "-preset", "ultrafast", src)
    jobs = [convert.start(src, "webm", quality="high") for _ in range(3)]
    deadline = time.time() + 30
    while convert.updates[jobs[0]][-1]["progress"] == 0 and time.time() < deadline:
        time.sleep(0.05)
    assert convert.updates[jobs[2]][-1]["state"] == "queued"
    began = time.time()
    for j in jobs:
        convert.manager.cancel(j)
    assert [convert.wait(j)["state"] for j in jobs] == ["cancelled"] * 3
    assert time.time() - began < 5
    assert [p.name for p in tmp_path.iterdir()] == ["long.mp4"]


def test_progress_only_goes_up_and_ends_once(convert, clips, tmp_path):
    job = convert.start(clips / "clip.mp4", "gif", tmp_path)
    convert.wait(job)
    seen = convert.updates[job]
    values = [u["progress"] for u in seen]
    assert values == sorted(values) and values[-1] == 1
    assert [u["state"] for u in seen].count("done") == 1


def test_missing_ffmpeg_message(convert, clips, tmp_path, monkeypatch):
    def gone(name):
        raise media.ConversionError("FFmpeg is needed for video and audio, and it isn't installed.")
    monkeypatch.setattr(media, "tool", gone)
    assert "FFmpeg" in convert(clips / "clip.mp4", "mp3", tmp_path)["error"]
    Image.new("RGB", (9, 9)).save(tmp_path / "a.png")
    ok(convert(tmp_path / "a.png", "pdf"))
