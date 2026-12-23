# Converter

A clean Windows app that converts images, PDFs, video and audio. Everything happens on your own PC, and nothing is uploaded.

![Converter with images, a video and a recording in the list](docs/light.png)

## Download

1. Get [**Converter-windows.zip**](https://github.com/Fvrdreams/converter/releases/latest/download/Converter-windows.zip). The "Source code" and
   "Download ZIP" links on GitHub are only the code, without the app.
2. Right-click it and choose **Extract All**.
3. Open `Converter.exe` in the extracted folder. Keep it next to the `app` folder, and make a shortcut if you want it elsewhere.

It runs on 64-bit Windows 10 and 11. Windows may show "Windows protected your PC", because the app isn't signed with a paid
certificate. Choose **More info**, then **Run anyway**. If the PC lacks Microsoft's WebView2 component, Converter offers to
install it.

## What it converts

| From | To |
|---|---|
| Images (JPG, PNG, WebP, HEIC, BMP, TIFF) | PDF, JPG, PNG, WebP |
| PDF | JPG, PNG, WebP |
| Video (MP4, MOV, MKV, WebM, AVI, M4V, WMV, FLV, MPG) | MP4, GIF, WebM, MOV, MKV, AVI, or audio only |
| GIF | MP4, WebM, MOV, MKV, AVI, PDF, PNG, JPG |
| Audio (MP3, WAV, M4A, AAC, FLAC, OGG, Opus, WMA) | MP3, WAV, M4A, FLAC, OGG, Opus |

- Drop in files of any type together and pick a format for each.
- Combine several images into one PDF, in the order you choose.
- Set quality, video size, GIF width, PDF page size and sound quality.
- Your originals are never changed or overwritten.
- Light and dark mode follow Windows.

![Converter in dark mode with finished files](docs/dark.png)

## Build it yourself

You need Python 3.11 on Windows. In PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
powershell -ExecutionPolicy Bypass -File get-components.ps1
.venv\Scripts\python app.py
```

Run the tests with `.venv\Scripts\python -m pytest`. Build the app with
`powershell -ExecutionPolicy Bypass -File build.ps1 -Python .venv\Scripts\python.exe`, then add Start menu and desktop shortcuts
with `install.ps1`. Pushing a tag such as `v1.0.1` makes GitHub test, build and publish a release.

[ENGINE_SPEC.md](ENGINE_SPEC.md) describes how the conversion engine behaves.

## License

[GNU AGPL v3](LICENSE), as PyMuPDF requires. You can use, share and change Converter, and versions you distribute must stay open
source under the same license. [THIRD_PARTY.md](THIRD_PARTY.md) lists the components it includes.
