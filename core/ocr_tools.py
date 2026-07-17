"""OCR OCRTools —— Image/PDF text extraction, supportChinese"""

import os
import tempfile
from typing import Optional

from core.tools import register_tool


def _get_ocr_engine():
    """get OCR engine instance(lazy initialization + cache)"""
    global _ocr_cache
    if hasattr(_get_ocr_engine, "cache"):
        return _get_ocr_engine.cache

    # prefertry easyocr
    reader = None
    engine_name = ""
    try:
        import easyocr
        reader = easyocr.Reader(["ch_sim", "en"], gpu=False)
        engine_name = "easyocr"
    except Exception:
        pass

    if reader is None:
        try:
            import pytesseract
            # test whether tesseract is available
            pytesseract.get_tesseract_version()
            reader = pytesseract
            engine_name = "tesseract"
        except Exception:
            pass

    if reader is None:
        return None, ""

    _get_ocr_engine.cache = (reader, engine_name)
    return reader, engine_name


def _ocr_with_easyocr(reader, image_path: str, lang: str) -> str:
    """Use easyocr recognize image text( PIL ReadsupportChinesePath)"""
    try:
        from PIL import Image
        import numpy as np
        img = Image.open(image_path).convert("RGB")
        img_np = np.array(img)
    except Exception as e:
        return f"ReadImagefailed: {str(e)[:100]}"

    results = reader.readtext(img_np)
    if not results:
        return "No text recognized"

    lines = []
    for bbox, text, confidence in results:
        lines.append(text)
    return "\n".join(lines)


def _ocr_with_tesseract(pytesseract_mod, image_path: str, lang: str) -> str:
    """Use pytesseract recognize image text"""
    try:
        from PIL import Image
        img = Image.open(image_path)

        # Tesseract Languagecode mapping
        lang_map = {
            "ch_sim": "chi_sim",
            "ch_tra": "chi_tra",
            "eng": "eng",
            "jpn": "jpn",
            "kor": "kor",
        }
        # Parse lang parameter, such as "ch_sim+eng" -> "chi_sim+eng"
        tesseract_lang = "+".join(lang_map.get(l, l) for l in lang.split("+"))

        text = pytesseract_mod.image_to_string(img, lang=tesseract_lang)
        return text.strip() or "No text recognized"
    except Exception as e:
        return f"Tesseract recognition failed: {str(e)[:200]}"


SUPPORTED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".webp"}


def _is_supported_image(path: str) -> bool:
    ext = os.path.splitext(path)[1].lower()
    return ext in SUPPORTED_IMAGE_EXT


# ═══════════════════════════════════════════════════════════════
# Tools: OCR recognize one image
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="ocr_image",
    description="recognize text in an image(OCR), supportChineseandEnglish, support PNG/JPG/BMP/TIFF/WEBP Format",
    parameters={
        "path": {"type": "string", "description": "ImageFull file path(also supports image_path parameter name)"},
        "image_path": {"type": "string", "description": "ImageFull file path (alias for path)"},
        "lang": {
            "type": "string",
            "description": "recognition language, ch_sim=Simplified Chinese, eng=English, +connection,  ch_sim+eng",
        },
    },
    category="utility",
    timeout=60,
)
def ocr_image(path: str = "", image_path: str = "", lang: str = "ch_sim+eng") -> str:
    # parameter name
    if image_path and not path:
        path = image_path
    if not path:
        return "Error: provide an image path(parameter name path or image_path)"
    from core.path_policy import check_path
    path, err = check_path(path, must_exist=True, must_be_file=True)
    if err:
        return err
    if not os.path.isfile(path):
        return f"Error: file does not exist'{path}'"
    if not _is_supported_image(path):
        ext = os.path.splitext(path)[1]
        return f"Error: unsupported image format'{ext}', support {', '.join(sorted(SUPPORTED_IMAGE_EXT))}"

    reader, engine_name = _get_ocr_engine()
    if reader is None:
        return (
            "Error: OCR engine is not installed. Install one of these:\n"
            "  1. easyocr(recommended): pip install easyocr\n"
            "  2. pytesseract: pip install pytesseract(requires the Tesseract-OCR system package)"
        )

    try:
        if engine_name == "easyocr":
            text = _ocr_with_easyocr(reader, path, lang)
        elif engine_name == "tesseract":
            text = _ocr_with_tesseract(reader, path, lang)
        else:
            text = "Unknown OCR engine"

        size = os.path.getsize(path)
        size_str = _format_size(size)
        return (
            f"📄 OCR recognition result\n"
            f"File: {os.path.basename(path)} ({size_str})\n"
            f"engine: {engine_name} | Language: {lang}\n"
            f"{'─' * 40}\n"
            f"{text}"
        )
    except Exception as e:
        return f"OCR recognition error: {str(e)[:300]}"


# ═══════════════════════════════════════════════════════════════
# Tools: OCR recognize PDF
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="ocr_pdf",
    description=" PDF Filerun OCR OCR(convert PDF pages to imagesrecognize text)",
    parameters={
        "path": {"type": "string", "description": "PDF Full file path"},
        "image_path": {"type": "string", "description": "PDF Full file path (alias for path)"},
        "lang": {
            "type": "string",
            "description": "OCR language, default ch_sim+eng",
        },
        "pages": {
            "type": "string",
            "description": "page range to recognize, such as 1-5 or 1,3,5, Default all",
        },
    },
    category="utility",
    timeout=300,
)
def ocr_pdf(path: str = "", image_path: str = "", lang: str = "ch_sim+eng", pages: str = "") -> str:
    if image_path and not path:
        path = image_path
    if not path:
        return "Error: provide a PDF path(parameter name path or image_path)"
    from core.path_policy import check_path
    path, err = check_path(path, must_exist=True, must_be_file=True)
    if err:
        return err
    if not os.path.isfile(path):
        return f"Error: file does not exist'{path}'"
    if os.path.splitext(path)[1].lower() != ".pdf":
        return "Error: PDF files only"

    reader, engine_name = _get_ocr_engine()
    if reader is None:
        return "Error: OCR engine is not installed (easyocr or pytesseract)"

    try:
        # convert PDF pages to images
        from pypdf import PdfReader
        pdf = PdfReader(path)

        total_pages = len(pdf.pages)
        page_range = _parse_page_range(pages, total_pages)

        results = []
        for page_num in page_range:
            # Use pdfplumber or pypdfium2 render page as image
            page_text = _ocr_pdf_page(path, page_num, reader, engine_name, lang)
            results.append(f"── No. {page_num}/{total_pages} page ──\n{page_text}")

        summary = (
            f"📄 PDF OCR recognition completed\n"
            f"File: {os.path.basename(path)} (total {total_pages} page)\n"
            f"engine: {engine_name} | : {len(page_range)} page\n"
            f"{'═' * 40}\n"
        )
        return summary + "\n\n".join(results)

    except Exception as e:
        return f"PDF OCR Error: {str(e)[:300]}"


def _parse_page_range(page_str: str, total: int) -> list[int]:
    """Parsepage number, Return 1-based page numberlist"""
    if not page_str:
        return list(range(1, total + 1))

    pages = set()
    for part in page_str.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            a, b = int(a.strip()), int(b.strip())
            pages.update(range(max(1, a), min(total, b) + 1))
        else:
            p = int(part)
            if 1 <= p <= total:
                pages.add(p)
    return sorted(pages) if pages else list(range(1, total + 1))


def _ocr_pdf_page(pdf_path: str, page_num: int, reader, engine_name: str, lang: str) -> str:
    """ PDF specified pageImagerun OCR"""
    try:
        #  pypdfium2 pagehigh-resolution image
        import pypdfium2 as pdfium
        pdf_doc = pdfium.PdfDocument(pdf_path)
        page = pdf_doc[page_num - 1]
        bitmap = page.render(scale=2)  # 2x improve recognition accuracy
        pil_image = bitmap.to_pil()

        # Saveas a temporary file
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            tmp_path = f.name
            pil_image.save(tmp_path, format="PNG")

        try:
            if engine_name == "easyocr":
                text = _ocr_with_easyocr(reader, tmp_path, lang)
            else:
                text = _ocr_with_tesseract(reader, tmp_path, lang)
            return text
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    except ImportError:
        return "(pypdfium2 is required: pip install pypdfium2)"
    except Exception as e:
        return f"(No. {page_num} pagerecognition failed: {str(e)[:100]})"


# ═══════════════════════════════════════════════════════════════
# Tools: batch OCR
# ═══════════════════════════════════════════════════════════════

@register_tool(
    name="ocr_batch",
    description="batch-recognize text in folder images(OCR), support PNG/JPG/BMP/TIFF",
    parameters={
        "directory": {"type": "string", "description": "Folder path to scan"},
        "lang": {
            "type": "string",
            "description": "OCR language, default ch_sim+eng",
        },
        "recursive": {
            "type": "boolean",
            "description": "Whether to scan subfolders recursively, default false",
        },
    },
    category="utility",
    timeout=600,
)
def ocr_batch(directory: str, lang: str = "ch_sim+eng", recursive: bool = False) -> str:
    directory = os.path.abspath(directory)
    if not os.path.isdir(directory):
        return f"Error: folder does not exist'{directory}'"

    reader, engine_name = _get_ocr_engine()
    if reader is None:
        return "Error: OCR engine is not installed (easyocr or pytesseract)"

    # collect all image files
    image_files = []
    if recursive:
        for root, dirs, files in os.walk(directory):
            for fn in files:
                if _is_supported_image(os.path.join(root, fn)):
                    image_files.append(os.path.join(root, fn))
    else:
        for fn in os.listdir(directory):
            full = os.path.join(directory, fn)
            if os.path.isfile(full) and _is_supported_image(full):
                image_files.append(full)

    if not image_files:
        supported = ", ".join(sorted(SUPPORTED_IMAGE_EXT))
        return f"in'{directory}'no supported image files found in({supported})"

    image_files.sort()
    results = []
    success = 0
    failed = 0

    for img_path in image_files:
        try:
            text = _ocr_with_easyocr(reader, img_path, lang) if engine_name == "easyocr" \
                else _ocr_with_tesseract(reader, img_path, lang)
            char_count = len(text.strip())
            results.append(f"  ✅ {os.path.basename(img_path)} ({char_count} characters)")
            success += 1
        except Exception as e:
            results.append(f"  ❌ {os.path.basename(img_path)}: {str(e)[:60]}")
            failed += 1

    header = (
        f"📄 batch OCRResult\n"
        f"Scan directory: {directory}\n"
        f"engine: {engine_name} | Language: {lang}\n"
        f"Grand total: {len(image_files)} File | Success: {success} | failed: {failed}\n"
        f"{'─' * 40}\n"
    )
    return header + "\n".join(results)


def _format_size(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"
