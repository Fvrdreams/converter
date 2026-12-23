"""Which files Recast reads and what each can become."""
from pathlib import Path

EXTENSIONS = {
    "image": ["jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff", "heic", "heif"],
    "gif": ["gif"],
    "pdf": ["pdf"],
    "video": ["mp4", "mov", "mkv", "webm", "avi", "m4v", "wmv", "flv", "mpg", "mpeg"],
    "audio": ["mp3", "wav", "m4a", "aac", "flac", "ogg", "opus", "wma"],
}
VIDEO_TARGETS = ["mp4", "webm", "mov", "mkv", "avi"]
AUDIO_TARGETS = ["mp3", "wav", "m4a", "flac", "ogg", "opus"]
TARGETS = {
    "image": ["pdf", "jpg", "png", "webp"],
    "gif": VIDEO_TARGETS + ["pdf", "png", "jpg"],
    "pdf": ["jpg", "png", "webp"],
    "video": ["mp4", "gif", "webm", "mov", "mkv", "avi"] + AUDIO_TARGETS,
    "audio": AUDIO_TARGETS,
}
_KIND = {ext: kind for kind, exts in EXTENSIONS.items() for ext in exts}


def kind(path):
    return _KIND.get(Path(path).suffix.lower().lstrip("."))
