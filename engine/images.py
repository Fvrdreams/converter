"""Images and PDFs, with Pillow and PyMuPDF."""
import io
import threading

import pillow_heif
import pymupdf
from PIL import Image, ImageOps

from .errors import ConversionError
from .files import discard, publish, temp_beside

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = 400_000_000  # the user's own files; Pillow refuses above twice this
pymupdf.TOOLS.mupdf_display_errors(False)

MUPDF = threading.RLock()  # MuPDF is not thread-safe: hold this around every pymupdf call

JPG_QUALITY = {"small": 60, "balanced": 82, "high": 95}
WEBP_QUALITY = {"small": 55, "balanced": 80, "high": 94}
PAGES = {"a4": (595.28, 841.89), "letter": (612, 792)}
MARGIN = 24
MAX_RENDER_PIXELS = 120_000_000
WEBP_MAX_SIDE = 16383


def open_image(path):
    """First frame, upright."""
    im = Image.open(path)
    im.load()
    return ImageOps.exif_transpose(im)


def has_alpha(im):
    return im.mode in ("RGBA", "LA", "PA", "La", "RGBa") or "transparency" in im.info


def to_8bit(im):
    """RGB, RGBA or L, whatever the source mode."""
    if im.mode.startswith("I"):  # 16-bit greyscale: convert() would clip it to white
        return im.convert("I").point(lambda v: v * (1 / 256)).convert("L")
    if has_alpha(im):
        return im.convert("RGBA")
    return im if im.mode in ("RGB", "L") else im.convert("RGB")


def flatten(im):
    im = to_8bit(im)
    if im.mode != "RGBA":
        return im
    white = Image.new("RGB", im.size, "white")
    white.paste(im, mask=im.getchannel("A"))
    return white


def save_image(im, dest, target, quality):
    # An ICC profile only stays valid while the colour space does.
    icc = im.info.get("icc_profile") if im.mode in ("RGB", "RGBA", "L") else None
    extra = {"icc_profile": icc} if icc else {}
    if target == "jpg":
        flatten(im).save(dest, "JPEG", quality=JPG_QUALITY[quality], optimize=True, **extra)
    elif target == "webp":
        if max(im.size) > WEBP_MAX_SIDE:
            raise ConversionError("This image is too large for WebP. Try PNG or JPG.")
        to_8bit(im).save(dest, "WEBP", quality=WEBP_QUALITY[quality], **extra)
    else:
        keep = im.mode in ("1", "L", "LA", "P", "RGB", "RGBA", "I;16")
        (im if keep else to_8bit(im)).save(dest, "PNG", **extra)


def convert_image(job, src, folder):
    im = open_image(src)
    job.check()
    job.progress(0.4)
    temp = temp_beside(folder, "." + job.target)
    try:
        save_image(im, temp, job.target, job.options["quality"])
        job.check()
        return [publish(temp, folder, src.stem, "." + job.target)]
    finally:
        discard(temp)


def _pdf_pictures(path):
    """Yield (bytes, width, height, dpi) per page, reusing the original bytes where a PDF can hold them."""
    with Image.open(path) as im:
        dpi = im.info.get("dpi", (96, 96))[0]
        dpi = float(dpi) if 50 <= dpi <= 2400 else 96.0
        upright = im.getexif().get(0x0112, 1) in (0, 1)
        fmt = im.format
        if upright and ((fmt == "JPEG" and im.mode in ("RGB", "L")) or (fmt == "PNG" and im.mode in ("RGB", "RGBA", "L"))):
            im.load()  # fail here, with a clear error, on damaged data
            yield path.read_bytes(), *im.size, dpi
            return
        photo = fmt in ("JPEG", "MPO", "HEIF")
        for index in range(getattr(im, "n_frames", 1) if fmt == "TIFF" else 1):
            im.seek(index)
            frame = to_8bit(ImageOps.exif_transpose(im))
            buf = io.BytesIO()
            if photo and frame.mode != "RGBA":
                frame.save(buf, "JPEG", quality=95, subsampling=0)
            else:
                frame.save(buf, "PNG", compress_level=3)
            yield buf.getvalue(), *frame.size, dpi


def _place(page_option, w, h, dpi):
    """Page size and picture rectangle, in points."""
    if page_option == "fit":
        scale = min(72 / dpi, 841.89 / max(w, h))
        pw, ph = max(w * scale, 3), max(h * scale, 3)
        return pw, ph, pymupdf.Rect(0, 0, pw, ph)
    pw, ph = PAGES[page_option]
    if w > h:
        pw, ph = ph, pw
    scale = min((pw - 2 * MARGIN) / w, (ph - 2 * MARGIN) / h, 72 / dpi if max(w, h) < 600 else 1e9)
    dw, dh = w * scale, h * scale
    x, y = (pw - dw) / 2, (ph - dh) / 2
    return pw, ph, pymupdf.Rect(x, y, x + dw, y + dh)


def images_to_pdf(job, sources, folder):
    temp = temp_beside(folder, ".pdf")
    with MUPDF:
        doc = pymupdf.open()
    try:
        for i, src in enumerate(sources):
            try:
                for data, w, h, dpi in _pdf_pictures(src):
                    job.check()
                    pw, ph, rect = _place(job.options["page"], w, h, dpi)
                    with MUPDF:
                        doc.new_page(width=pw, height=ph).insert_image(rect, stream=data)
            except (OSError, SyntaxError, ValueError) as exc:
                raise ConversionError(f"{src.name} can't be read. It may be damaged.") from exc
            job.progress(0.9 * (i + 1) / len(sources))
        with MUPDF:
            doc.save(temp, garbage=3, deflate=True)
        job.check()
        return [publish(temp, folder, sources[0].stem, ".pdf")]
    finally:
        with MUPDF:
            doc.close()
        discard(temp)


def open_pdf(path):
    """Call with MUPDF held."""
    try:
        doc = pymupdf.open(path, filetype="pdf")
    except Exception as exc:
        raise ConversionError("This PDF can't be read. It may be damaged.") from exc
    if doc.needs_pass:
        doc.close()
        raise ConversionError("This PDF is password-protected.")
    if not doc.page_count:
        doc.close()
        raise ConversionError("This PDF has no pages.")
    return doc


def _render(doc, index, dpi, max_side=None):
    with MUPDF:
        page = doc[index]
        w, h = page.rect.width * dpi / 72, page.rect.height * dpi / 72
        shrink = min(1, (MAX_RENDER_PIXELS / max(w * h, 1)) ** 0.5, max_side / max(w, h, 1) if max_side else 1)
        zoom = dpi / 72 * shrink
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False, colorspace=pymupdf.csRGB)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def pdf_to_images(job, src, folder):
    ext = "." + job.target
    side = WEBP_MAX_SIDE - 1 if job.target == "webp" else None
    with MUPDF:
        doc = open_pdf(src)
    temp = None
    try:
        count = doc.page_count
        if count == 1:
            temp = temp_beside(folder, ext)
            save_image(_render(doc, 0, job.options["dpi"], side), temp, job.target, job.options["quality"])
            job.check()
            return [publish(temp, folder, src.stem, ext)]
        temp = temp_beside(folder, "")
        temp.mkdir()
        digits = max(2, len(str(count)))
        names = [f"{src.stem}-{i + 1:0{digits}d}{ext}" for i in range(count)]
        for i, name in enumerate(names):
            job.check()
            save_image(_render(doc, i, job.options["dpi"], side), temp / name, job.target, job.options["quality"])
            job.progress((i + 1) / count)
        job.check()
        final = publish(temp, folder, src.stem, "")
        return [final / name for name in names]
    finally:
        with MUPDF:
            doc.close()
        if temp:
            discard(temp)


def pdf_thumb(path, side):
    """(page count, first page as an image)"""
    with MUPDF:
        doc = open_pdf(path)
        try:
            rect = doc[0].rect
            return doc.page_count, _render(doc, 0, 72 * side / max(rect.width, rect.height, 1))
        finally:
            doc.close()
