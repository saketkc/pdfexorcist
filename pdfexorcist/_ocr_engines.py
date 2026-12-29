"""OCR engines and page rendering."""

import functools
import logging
import os
import shutil
import subprocess
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ._chart_boxes import _overlap
from ._registry import OCR_DPI, register, tesseract_words
from ._text_engines import _words
from .rows import Page, group_words

logger = logging.getLogger(__name__)

UPRIGHT = "pdfexorcist, upright images"  # the producer of a PDF of pages that need no levelling


def _corners(x: int, y: int, w: int, h: int, _text: str) -> tuple[int, int, int, int]:
    """A tesseract word's box as (x0, y0, x1, y1)."""
    return x, y, x + w, y + h


@register("tesseract", default=False)
def tesseract_(pdf: Path) -> Iterator[Page]:
    """Run Tesseract on rendered pages."""
    import io

    import pymupdf

    if not shutil.which("tesseract"):
        raise ImportError("tesseract is not on PATH")
    with pymupdf.open(pdf) as doc:
        for i, page in enumerate(doc, start=1):
            img, scale = _render(page, OCR_DPI)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            read = functools.partial(tesseract_words, buf.getvalue())
            with ThreadPoolExecutor(2) as pool:
                block, sparse = pool.map(read, (6, 11))
            # psm 6 can drop a number centred beside a wrapped label; psm 11 finds it
            taken = [_corners(*w) for w in block]
            block += [w for w in sparse if not any(_overlap(_corners(*w), b) for b in taken)]
            words = []
            for *box, text in block:
                x, y, w, h = (v * scale for v in box)
                words.append((x, x + w, y + h, text, y))
            yield i, group_words(words)


@dataclass(frozen=True)
class Rendered:
    """A rendered page for OCR and display."""

    image: Any  # PIL image, levelled when the page is a photo
    scale: float  # points per pixel
    angle: float  # degrees a photo was rotated by to level it (0.0: not rotated)
    size0: tuple[int, int]  # pixel size before levelling
    dpi: int


def _long_thin(r: Any) -> bool:
    """Whether a rectangle is shaped like a table rule; outlined glyphs are shorter."""
    return (r.width >= 20 and r.height <= 2.5) or (r.height >= 20 and r.width <= 2.5)


def _erase_vector_rules(img: Any, page: Any, dpi: int) -> None:
    """White out a ruled grid's lines on img, in place; OCR reads them as '|'."""
    import pymupdf
    from PIL import ImageDraw

    rot = page.rotation_matrix
    rules = []
    for d in page.get_drawings():
        box = d["rect"] * rot
        if _long_thin(box):
            rules.append(box)
            continue
        if d.get("color") is None:
            continue
        for op, *a in d["items"]:
            if op == "l":
                ends = [(a[0] * rot, a[1] * rot)]
            elif op == "re":
                q = a[0] * rot
                ends = [(q.tl, q.tr), (q.bl, q.br), (q.tl, q.bl), (q.tr, q.br)]
            else:
                continue
            rules += filter(_long_thin, (pymupdf.Rect(*e).normalize() for e in ends))
    across = sum(r.width > r.height for r in rules)
    if across < 4 or len(rules) - across < 2:
        return
    px = dpi / 72
    pad = max(2, round(0.75 * px))
    draw = ImageDraw.Draw(img)
    for r in rules:
        dx, dy = (0, pad) if r.width > r.height else (pad, 0)
        x0, y0, x1, y1 = (round(v * px) for v in r)
        draw.rectangle([x0 - dx, y0 - dy, x1 + dx, y1 + dy], fill="white")


def render_page(
    page: Any,
    dpi: int | None = None,
    text_dpi: int = OCR_DPI,
    *,
    erase_rules: bool = False,
) -> Rendered:
    """Render a page at text or native image resolution."""
    from PIL import Image

    photo = False
    if dpi is None:
        native = _image_dpi(page)
        dpi, photo = (native, True) if native else (text_dpi, False)
    pix = page.get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    if erase_rules and not photo:
        _erase_vector_rules(img, page, dpi)
    level = photo and page.parent.metadata.get("producer") != UPRIGHT  # our own pages are level
    angle = _skew(img) if level else 0.0
    return Rendered(_level(img, angle), 72 / dpi, angle, img.size, dpi)


def _render(page: Any, dpi: int | None = None) -> tuple[Any, float]:
    """Return a rendered image and its scale."""
    r = render_page(page, dpi, erase_rules=True)
    return r.image, r.scale


def _image_dpi(page: Any) -> int | None:
    """Return native DPI for a single-image page."""
    from .pages import image_boxes

    imgs = image_boxes(page)
    if len(imgs) == 1 and imgs[0][0].contains(page.rect * 0.99):
        box, info = imgs[0]  # info's width is in the image's own, unrotated pixels
        return round(72 * info["width"] / (box.height if page.rotation % 180 else box.width))
    return None


def _deskew(img: Any) -> Any:
    """Level a photographed page by its horizontal lines."""
    return _level(img, _skew(img))


def _level(img: Any, angle: float) -> Any:
    """Rotate an image counterclockwise when needed."""
    from PIL import Image

    if not angle:
        return img
    logger.info("deskewing a photographed page by %.2f degrees", angle)
    return img.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor="white")


def _skew(img: Any) -> float:
    """Estimate a page's counterclockwise levelling angle."""
    import cv2
    import numpy as np

    edges = cv2.Canny(cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY), 50, 150)
    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 1800,
        threshold=200,
        minLineLength=img.width // 3,
        maxLineGap=10,
    )
    angles = [
        a
        for x1, y1, x2, y2 in ([] if lines is None else lines.reshape(-1, 4))
        if abs(a := np.degrees(np.arctan2(y2 - y1, x2 - x1))) < 10
    ]
    angle = float(np.median(angles)) if angles else 0.0
    return 0.0 if abs(angle) < 0.2 else angle


def _images(pdf: Path) -> Iterator[tuple]:
    """Yield rendered pages and scales."""
    import pymupdf

    with pymupdf.open(pdf) as doc:
        for i, page in enumerate(doc, start=1):
            yield (i, *_render(page))


class Worker:
    """A subprocess answering each length-prefixed PNG with one JSON line; started on first use.

    timeout: seconds for one image; a worker that takes longer is restarted once, then
    ask() raises TimeoutError.
    """

    def __init__(self, cmd: list[str], timeout: float | None = None) -> None:
        self.cmd = cmd
        self.timeout = timeout
        self.proc: Any = None
        self.log: Any = None

    def __enter__(self) -> "Worker":
        return self

    def __exit__(self, exc_type: object, *_: object) -> None:
        if self.proc is not None and exc_type is None:
            self.proc.stdin.close()
            if self.proc.wait():
                raise self._failed()
        self.close()

    def ask(self, img: Any) -> Any:
        """The worker's answer for one image; raise with its log if it died."""
        try:
            return self._ask(img)
        except TimeoutError as e:
            logger.warning("%s; restarting it", e)
            return self._ask(img)

    def _ask(self, img: Any) -> Any:
        import io
        import json
        import tempfile

        if self.proc is None:
            self.log = tempfile.TemporaryFile()  # noqa: SIM115  # open while the worker runs
            self.proc = subprocess.Popen(
                self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log
            )
        png = io.BytesIO()
        img.save(png, format="PNG")
        hung = threading.Event()

        def stop(proc: Any = self.proc) -> None:
            hung.set()
            proc.kill()  # ends the write or read below

        timer = threading.Timer(self.timeout, stop) if self.timeout else None
        if timer:
            timer.start()
        try:
            self.proc.stdin.write(len(png.getbuffer()).to_bytes(4, "big"))
            self.proc.stdin.write(png.getbuffer())
            self.proc.stdin.flush()
            answer = self.proc.stdout.readline()
        except BrokenPipeError:  # it died while loading, or was stopped
            answer = b""
        finally:
            if timer:
                timer.cancel()
        if hung.is_set():
            self.close()
            if not answer.endswith(b"\n"):
                raise TimeoutError(f"OCR worker gave no answer in {self.timeout:g} s")
            return json.loads(answer)
        if not answer:
            self.proc.wait()
            err = self._failed()
            self.close()
            raise err
        return json.loads(answer)

    def _failed(self) -> subprocess.CalledProcessError:
        self.log.seek(0)
        return subprocess.CalledProcessError(self.proc.returncode, self.cmd, stderr=self.log.read())

    def close(self) -> None:
        if self.proc is not None and self.proc.poll() is None:  # an error, or the caller stopped
            self.proc.kill()
            self.proc.wait()
        if self.log is not None:
            self.log.close()
        self.proc = self.log = None


@register("ocrmac", default=False)
def ocrmac_(pdf: Path, tries: int = 3, timeout: float = 60.0) -> Iterator[Page]:
    """Run Apple Vision OCR through ocrmac; tries: readings of a page that comes back empty."""
    import sys

    import ocrmac  # noqa: F401  # ImportError here, so extract() skips the engine

    cmd = [sys.executable, "-m", "pdfexorcist._vision_worker", str(tries)]
    with Worker(cmd, timeout=timeout) as worker:
        for i, img, scale in _images(pdf):
            w, h = img.width * scale, img.height * scale
            words = []
            for text, _, (x, y, bw, bh) in worker.ask(img):
                words += _words(x * w, (x + bw) * w, (1 - y - bh) * h, (1 - y) * h, text)
            yield i, group_words(words)


@register("paddleocr", default=False)
def paddleocr_(pdf: Path) -> Iterator[Page]:
    """Run PaddleOCR 3."""
    import numpy as np

    ocr = _paddle()
    for i, img, scale in _images(pdf):
        res = ocr.predict(np.array(img)[:, :, ::-1])[0]  # paddle expects BGR
        words = []
        for text, box in zip(res["rec_texts"], res["rec_boxes"], strict=True):
            x0, y0, x1, y1 = (float(v) * scale for v in box)
            words += _words(x0, x1, y0, y1, text)
        yield i, group_words(words)


@register("doctr", default=False)
def doctr_(pdf: Path) -> Iterator[Page]:
    """Run docTR's OCR models on onnxruntime (OnnxTR)."""
    import numpy as np

    ocr = _doctr()
    for i, img, scale in _images(pdf):
        w, h = img.width * scale, img.height * scale
        page = ocr([np.array(img)]).pages[0]
        words = []
        for word in (wd for b in page.blocks for ln in b.lines for wd in ln.words):
            (x0, y0), (x1, y1) = word.geometry  # relative to the page
            words += _words(x0 * w, x1 * w, y0 * h, y1 * h, word.value)
        yield i, group_words(words)


@register("indra", default=False)
def indra_(pdf: Path) -> Iterator[Page]:
    """Run Datalab's Indra OCR on onnxruntime."""
    import numpy as np

    ocr = _indra()
    for i, img, scale in _images(pdf):
        words = []
        for line in ocr(np.array(img.convert("L")), turn=False).lines:  # the page is upright
            x0, y0, x1, y1 = (v * scale for v in line.box)
            words += _words(x0, x1, y0, y1, line.text)
        yield i, group_words(words)


@functools.lru_cache(maxsize=1)
def _indra() -> Any:
    """Load Indra OCR models once per process."""
    import multiprocessing

    import indra_ocr
    import onnxruntime

    threads = 1 if multiprocessing.parent_process() else 4  # a --jobs worker gets one core
    cuda = "CUDAExecutionProvider"  # only onnxruntime-gpu has it; CoreML was slower than the CPU
    gpu = [cuda, "CPUExecutionProvider"] if cuda in onnxruntime.get_available_providers() else None
    return indra_ocr.load(threads=threads, providers=gpu).ocr


@functools.lru_cache(maxsize=1)
def _doctr() -> Any:
    """Load docTR models once per process."""
    from onnxtr.models import ocr_predictor

    return ocr_predictor()


@functools.lru_cache(maxsize=1)
def _paddle() -> Any:
    """Load PaddleOCR models once per process."""
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    from paddleocr import PaddleOCR

    return PaddleOCR(
        lang="en",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
    )
