"""
High-fidelity slide rendering.

- PDF → PNG: PyMuPDF native, fast, in-process.
- PPTX → PNG: LibreOffice headless converts pptx → pdf, then the same
  PyMuPDF path rasterizes it. Runs anywhere LibreOffice is installed
  (the Dockerfile installs it on Debian/Linux for deployment); doesn't
  require PowerPoint or Windows.

A subprocess (not a Python LibreOffice binding) is used so a hung/crashed
soffice process can't take FastAPI's worker down with it — `timeout` on
subprocess.run() bounds the damage.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import fitz  # PyMuPDF


def render_pdf_to_pngs(pdf_bytes: bytes, zoom: float = 2.0) -> list[bytes]:
    """Render each PDF page as PNG bytes."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    out: list[bytes] = []
    mat = fitz.Matrix(zoom, zoom)
    try:
        for page in doc:
            pix = page.get_pixmap(matrix=mat, alpha=False)
            out.append(pix.tobytes("png"))
    finally:
        doc.close()
    return out


def render_pptx_to_pngs(pptx_bytes: bytes, timeout: int = 120) -> list[bytes]:
    """
    Render each PPTX slide as PNG bytes: LibreOffice headless converts the
    deck to PDF, then render_pdf_to_pngs rasterizes it.
    Raises RuntimeError if LibreOffice is not available or conversion fails.
    """
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError("LibreOffice (soffice) is not installed / not on PATH.")

    with tempfile.TemporaryDirectory(prefix="presentai_render_") as tmp:
        tmp_path = Path(tmp)
        pptx_path = tmp_path / "input.pptx"
        pptx_path.write_bytes(pptx_bytes)

        # -env:UserInstallation gives this run its own profile dir so
        # concurrent requests don't collide on soffice's lock file.
        result = subprocess.run(
            [
                soffice,
                "--headless",
                "--norestore",
                f"-env:UserInstallation=file://{(tmp_path / 'loconfig').as_posix()}",
                "--convert-to", "pdf",
                "--outdir", str(tmp_path),
                str(pptx_path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        pdf_path = tmp_path / "input.pdf"
        if result.returncode != 0 or not pdf_path.exists():
            stderr = (result.stderr or "").strip()
            stdout = (result.stdout or "").strip()
            raise RuntimeError(
                f"LibreOffice pptx→pdf conversion failed (exit {result.returncode}): "
                f"{stderr or stdout or 'unknown error'}"
            )

        pdf_bytes = pdf_path.read_bytes()

    pngs = render_pdf_to_pngs(pdf_bytes)
    if not pngs:
        raise RuntimeError("LibreOffice produced an empty PDF")
    return pngs


def render_to_pngs(file_bytes: bytes, ext: str) -> list[bytes]:
    """Dispatcher: PDF or PPTX → list of PNG byte strings."""
    ext = ext.lower().lstrip(".")
    if ext == "pdf":
        return render_pdf_to_pngs(file_bytes)
    if ext == "pptx":
        return render_pptx_to_pngs(file_bytes)
    raise ValueError(f"Unsupported render format: {ext}")
