# Recast engine contract

Recast is an offline Windows desktop converter. `engine/` is a pure Python package with no UI imports.
The UI (`app.py`, `ui/`) depends only on what is written here.

## Formats (`engine/formats.py`)

`kind(path) -> "image" | "gif" | "pdf" | "video" | "audio" | None`, by extension, case-insensitive.

| kind  | input extensions | targets |
|-------|------------------|---------|
| image | jpg jpeg png webp bmp tif tiff heic heif | pdf jpg png webp |
| gif   | gif | mp4 webm mov mkv avi pdf png jpg |
| pdf   | pdf | jpg png webp |
| video | mp4 mov mkv webm avi m4v wmv flv mpg mpeg | mp4 gif webm mov mkv avi mp3 wav m4a flac ogg opus |
| audio | mp3 wav m4a aac flac ogg opus wma | mp3 wav m4a flac ogg opus |

`TARGETS: dict[str, list[str]]` exposes the last column in that order.

## Probe (`engine/probe.py`)

`probe(path) -> dict` with keys `path, name, ext, size, kind, duration, width, height, pages, has_audio, thumb, error`.
Values that do not apply are `None`. `thumb` is a `data:image/jpeg;base64,` URI at most 160 px on the long side
(first PDF page, a frame near 10% of a video, the image itself with EXIF orientation applied).
It never raises: an unreadable, encrypted, missing or unsupported file gets a short plain-English `error`.

## Jobs (`engine/jobs.py`)

`JobManager(on_update, max_workers=2)`

- `start(spec) -> job_id`, where spec is `{"id": optional, "inputs": [paths], "target": "mp4", "options": {...}, "out_dir": path or None}`.
  `out_dir` None means the folder of the first input.
- `cancel(job_id)` stops queued or running work quickly, including killing FFmpeg.
- `shutdown()` cancels everything and leaves no FFmpeg process behind.
- `on_update(dict)` receives `{"id", "state", "progress", "outputs", "error"}`. State is one of
  `queued running done error cancelled`. Progress is 0 to 1 and never goes down; updates at most about 10 a second,
  and the final state is always sent exactly once.

Several inputs are allowed only when every input is an image or gif and the target is pdf: they become one PDF in the given order.
Any other multi-input spec, or a target not allowed for the kind, is an `error` job with a plain message.

### Options (all optional; bad values fall back to the default)

| option | values | default | used by |
|--------|--------|---------|---------|
| `page` | `fit`, `a4`, `letter` | `fit` | to pdf. a4/letter pick portrait or landscape per image, centred, with a small margin, never cropped |
| `dpi` | 72, 150, 300 | 150 | pdf to image |
| `quality` | `small`, `balanced`, `high` | `balanced` | video, jpg, webp |
| `height` | 0 (original), 1080, 720, 480 | 0 | video to video, never upscales |
| `gif_width` | 320, 480, 720, 0 (original) | 480 | to gif, never upscales |
| `gif_fps` | 10, 15, 24 | 15 | to gif |
| `bitrate` | 128, 192, 256, 320 | 192 | mp3 m4a ogg opus |

### Output rules

- The name is the input stem plus the new extension. A multi-image PDF uses the first image's stem.
- Never overwrite or modify an existing file, including the input: use `name (1).ext`, `name (2).ext`. Two jobs running at once must not collide.
- PDF to image: one page gives `stem.jpg`. More pages give a new folder `stem` holding `stem-01.jpg`, zero-padded to the page count.
  `outputs` then lists the page files.
- Write to a temporary file beside the destination, then rename. Failure or cancel removes every partial file and any folder created for it.
- Transparent images go onto white for jpg. EXIF orientation is applied. Images go into PDFs without needless recompression or downscaling.
- An animated gif to png/jpg/pdf uses the first frame.

### Media details

- FFmpeg lookup: `ffmpeg/ffmpeg.exe` and `ffprobe.exe` beside the app (`sys._MEIPASS` when frozen, the project root otherwise), then PATH.
  A missing FFmpeg gives a plain error, and image and PDF work still runs.
- No console windows (`CREATE_NO_WINDOW`). Pass argument lists, never a shell string. Paths may hold spaces, accents, `%` or a leading `-`.
- Progress comes from `-progress pipe:1` against the duration. Drain stderr so FFmpeg cannot block.
- MP4, MOV, MKV: H.264 (libx264) yuv420p with even dimensions, and AAC audio. MP4 and MOV get `+faststart`. WebM: VP9 with settings that keep
  encoding reasonably fast, and Opus. AVI: MPEG-4 and MP3.
- GIF: two passes (`palettegen` to a temporary file, then `paletteuse`), looping forever. One combined graph would hold every frame in memory.
- Audio output drops video. A video with no audio track converted to audio gives the error "This video has no sound to extract."
- Errors shown to the user are short sentences, never raw FFmpeg output or tracebacks. Log details with `logging`.
