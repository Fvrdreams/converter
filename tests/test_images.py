import hashlib

import pillow_heif
import pymupdf
import pytest
from PIL import Image

from engine import formats
from engine.probe import probe


def ok(result):
    assert result["state"] == "done", result
    return result["outputs"][0]


def picture(path, size=(400, 300), mode="RGB", **save):
    im = Image.linear_gradient("L").resize(size).convert(mode)
    im.save(path, **save)
    return path


@pytest.mark.parametrize("source", ["jpg", "png", "webp", "bmp", "tiff", "heic"])
@pytest.mark.parametrize("target", formats.TARGETS["image"])
def test_every_image_pair(convert, tmp_path, source, target):
    src = picture(tmp_path / f"é a.{source}")
    before = hashlib.md5(src.read_bytes()).digest()
    out = ok(convert(src, target))
    assert hashlib.md5(src.read_bytes()).digest() == before
    if target == "pdf":
        with pymupdf.open(out) as doc:
            assert doc.page_count == 1 and doc[0].rect.width / doc[0].rect.height == pytest.approx(4 / 3, abs=0.01)
    else:
        with Image.open(out) as im:
            assert im.size == (400, 300)
            assert abs(im.convert("L").getpixel((200, 290)) - 245) < 12


@pytest.mark.parametrize("target", ["jpg", "png", "webp"])
def test_pdf_pages(convert, tmp_path, target):
    doc = pymupdf.open()
    for n in range(12):
        doc.new_page(width=200, height=100).insert_text((20, 50), f"page {n + 1}")
    doc.save(tmp_path / "doc.pdf")
    r = convert(tmp_path / "doc.pdf", target, dpi=72)
    ok(r)
    assert len(r["outputs"]) == 12 and r["outputs"][0].endswith(f"doc-01.{target}")
    assert Image.open(r["outputs"][11]).size == (200, 100)
    assert (tmp_path / "doc").is_dir() and len(list(tmp_path.iterdir())) == 2
    assert "doc (1)" in ok(convert(tmp_path / "doc.pdf", target))


def test_round_trip_single_page(convert, tmp_path):
    pdf = ok(convert(picture(tmp_path / "a.png"), "pdf"))
    out = ok(convert(pdf, "png", dpi=300))
    assert out.endswith("a (1).png")
    im = Image.open(out)
    assert im.width / im.height == pytest.approx(4 / 3, abs=0.01)


def test_combine_keeps_order(convert, tmp_path):
    sizes = [(300, 100), (100, 300), (200, 200)]
    files = [picture(tmp_path / f"{i}.{e}", s) for i, (s, e) in enumerate(zip(sizes, ["png", "jpg", "webp"]))]
    out = ok(convert(files[::-1], "pdf"))
    assert out.endswith("2.pdf")
    with pymupdf.open(out) as doc:
        assert [round(p.rect.width / p.rect.height, 1) for p in doc] == [1.0, 0.3, 3.0]


@pytest.mark.parametrize("page,size", [("a4", (842, 595)), ("letter", (792, 612))])
def test_page_sizes(convert, tmp_path, page, size):
    with pymupdf.open(ok(convert(picture(tmp_path / "w.jpg", (2000, 1000)), "pdf", page=page))) as doc:
        assert (round(doc[0].rect.width), round(doc[0].rect.height)) == size
        assert doc[0].rect.contains(doc[0].get_image_rects(doc[0].get_images()[0][0])[0])


def test_jpeg_is_embedded_unchanged(convert, tmp_path):
    src = picture(tmp_path / "p.jpg")
    with pymupdf.open(ok(convert(src, "pdf"))) as doc:
        assert doc.extract_image(doc[0].get_images()[0][0])["image"] == src.read_bytes()


def test_rotated_phone_photo(convert, tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6
    im = Image.new("RGB", (400, 200), "blue")
    im.paste("red", (0, 0, 200, 200))
    im.save(tmp_path / "phone.jpg", exif=exif)
    out = Image.open(ok(convert(tmp_path / "phone.jpg", "png")))
    assert out.size == (200, 400) and out.convert("RGB").getpixel((100, 50))[0] > 200
    pdf = ok(convert(tmp_path / "phone.jpg", "pdf"))
    page = Image.open(ok(convert(pdf, "png"))).convert("RGB")
    assert page.height > page.width and page.getpixel((page.width // 2, page.height // 8))[0] > 200
    info = probe(tmp_path / "phone.jpg")
    assert (info["width"], info["height"]) == (200, 400) and info["thumb"]


def test_transparency(convert, tmp_path):
    Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(tmp_path / "clear.png")
    assert min(Image.open(ok(convert(tmp_path / "clear.png", "jpg"))).getpixel((25, 25))) > 250
    assert Image.open(ok(convert(tmp_path / "clear.png", "webp"))).convert("RGBA").getpixel((25, 25))[3] == 0
    pdf = ok(convert(tmp_path / "clear.png", "pdf"))
    assert min(Image.open(ok(convert(pdf, "png"))).convert("RGB").getpixel((25, 25))) > 250


@pytest.mark.parametrize("mode", ["1", "L", "P", "LA", "I;16", "CMYK"])
def test_unusual_modes(convert, tmp_path, mode):
    im = Image.new("I;16", (40, 40), 32768) if mode == "I;16" else Image.new("RGB", (40, 40), "gray").convert(mode)
    src = tmp_path / ("x.tif" if mode == "CMYK" else "x.png")
    im.save(src)
    for target in formats.TARGETS["image"]:
        out = ok(convert(src, target))
    if mode == "I;16":
        assert abs(Image.open(tmp_path / "x.jpg").getpixel((20, 20)) - 128) < 4


def test_multipage_tiff(convert, tmp_path):
    a, b = Image.new("RGB", (40, 40)), Image.new("RGB", (40, 80))
    a.save(tmp_path / "scan.tif", save_all=True, append_images=[b])
    with pymupdf.open(ok(convert(tmp_path / "scan.tif", "pdf"))) as doc:
        assert doc.page_count == 2


def test_never_overwrites_even_at_the_same_time(convert, tmp_path):
    src = picture(tmp_path / "a.png")
    (tmp_path / "a.jpg").write_bytes(b"mine")
    outs = {ok(convert.wait(j)) for j in [convert.start(src, "jpg") for _ in range(8)]}
    assert len(outs) == 8 and (tmp_path / "a.jpg").read_bytes() == b"mine"


def test_plain_errors_and_no_leftovers(convert, tmp_path):
    (tmp_path / "bad.png").write_bytes(b"nope")
    (tmp_path / "bad.pdf").write_bytes(b"nope")
    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y")
    good = picture(tmp_path / "good.png")
    n = len(list(tmp_path.iterdir()))
    for src, target, word in [("bad.png", "pdf", "damaged"), ("bad.png", "jpg", "damaged"), ("bad.pdf", "jpg", "damaged"),
                              ("locked.pdf", "png", "password"), ("gone.png", "jpg", "exists"), ("good.png", "mp4", "can't be converted")]:
        r = convert(tmp_path / src, target)
        assert r["state"] == "error" and word in r["error"], (src, r)
    assert "combined" in convert([good, good], "jpg")["error"]
    assert "folder" in convert(good, "jpg", tmp_path / "nowhere")["error"]
    for name in ("bad.png", "bad.pdf", "locked.pdf", "gone.png", "x.txt"):
        assert probe(tmp_path / name)["error"]
    assert len(list(tmp_path.iterdir())) == n


def test_bad_options_fall_back(convert, tmp_path):
    ok(convert(picture(tmp_path / "a.png"), "jpg", quality="; rm", dpi="9", bitrate=None, height=True))
