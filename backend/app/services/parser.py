from io import BytesIO
from pptx import Presentation
import fitz  # PyMuPDF


def parse_pptx(file_bytes: bytes) -> list[dict]:
    prs = Presentation(BytesIO(file_bytes))
    slides: list[dict] = []
    for i, slide in enumerate(prs.slides, 1):
        title = ""
        content: list[str] = []
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            is_title_shape = False
            try:
                pf = shape.placeholder_format
                if pf is not None and pf.idx == 0:
                    is_title_shape = True
            except Exception:
                pass
            for para in shape.text_frame.paragraphs:
                text = para.text.strip()
                if not text:
                    continue
                if is_title_shape and not title:
                    title = text
                else:
                    content.append(text)
        if not title and content:
            title = content.pop(0)
        slides.append(
            {"slide_number": i, "title": title or f"Slide {i}", "content": content}
        )
    return slides


def parse_pdf(file_bytes: bytes) -> list[dict]:
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    slides: list[dict] = []
    for i, page in enumerate(doc, 1):
        blocks = page.get_text("blocks")
        texts = [b[4].strip() for b in blocks if b[4] and b[4].strip()]
        title = texts[0] if texts else f"Slide {i}"
        content = texts[1:] if len(texts) > 1 else []
        slides.append({"slide_number": i, "title": title, "content": content})
    doc.close()
    return slides
