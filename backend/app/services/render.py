"""
High-fidelity slide rendering.

- PDF → PNG: PyMuPDF native, fast, in-process.
- PPTX → PNG: drives the installed Microsoft PowerPoint via COM, through a
  PowerShell subprocess. Requires PowerPoint on Windows. Each slide is exported
  exactly as PowerPoint would display it (themes, images, fonts, layout).

The PowerShell-subprocess pattern is used (rather than `comtypes` in-process) for
two reasons: (1) COM is process-affine and unfriendly to FastAPI's worker threads,
and (2) any crash in PowerPoint stays inside the child process.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import fitz  # PyMuPDF


_PPTX_COM_SCRIPT = r"""
param(
    [Parameter(Mandatory=$true)][string]$Pptx,
    [Parameter(Mandatory=$true)][string]$OutDir,
    [int]$Width = 1920,
    [int]$Height = 1080
)
$ErrorActionPreference = "Stop"
$ppt = $null
$pres = $null
try {
    if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir | Out-Null }
    $ppt = New-Object -ComObject PowerPoint.Application
    # WithWindow=$false hides the presentation window even if the app is visible.
    $pres = $ppt.Presentations.Open($Pptx, $true, $true, $false)
    $count = $pres.Slides.Count
    for ($i = 1; $i -le $count; $i++) {
        $out = Join-Path $OutDir ("slide_{0:D3}.png" -f $i)
        $pres.Slides.Item($i).Export($out, "PNG", $Width, $Height)
    }
    Write-Output ("OK:{0}" -f $count)
} catch {
    Write-Error $_.Exception.Message
    exit 1
} finally {
    if ($pres) { try { $pres.Close() } catch {} }
    if ($ppt)  { try { $ppt.Quit()   } catch {} }
}
"""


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


def render_pptx_to_pngs(
    pptx_bytes: bytes, width: int = 1920, height: int = 1080, timeout: int = 300
) -> list[bytes]:
    """
    Render each PPTX slide as PNG bytes by driving PowerPoint COM.
    Raises RuntimeError if PowerPoint is not available or conversion fails.
    """
    if sys.platform != "win32":
        raise RuntimeError("PPTX → PNG rendering currently requires Windows + PowerPoint.")

    with tempfile.TemporaryDirectory(prefix="presentai_render_") as tmp:
        tmp_path = Path(tmp)
        pptx_path = tmp_path / "input.pptx"
        out_dir = tmp_path / "slides"
        out_dir.mkdir()
        script_path = tmp_path / "render.ps1"

        pptx_path.write_bytes(pptx_bytes)
        script_path.write_text(_PPTX_COM_SCRIPT, encoding="utf-8")

        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy", "Bypass",
                "-File", str(script_path),
                "-Pptx", str(pptx_path),
                "-OutDir", str(out_dir),
                "-Width", str(width),
                "-Height", str(height),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        if result.returncode != 0:
            stderr = (result.stderr or "").strip()
            stdout = (result.stdout or "").strip()
            raise RuntimeError(
                f"PowerPoint COM render failed (exit {result.returncode}): {stderr or stdout or 'unknown error'}"
            )

        pngs: list[bytes] = []
        for f in sorted(out_dir.glob("slide_*.png")):
            pngs.append(f.read_bytes())
        if not pngs:
            raise RuntimeError("PowerPoint COM produced no slide images")
        return pngs


def render_to_pngs(file_bytes: bytes, ext: str) -> list[bytes]:
    """Dispatcher: PDF or PPTX → list of PNG byte strings."""
    ext = ext.lower().lstrip(".")
    if ext == "pdf":
        return render_pdf_to_pngs(file_bytes)
    if ext == "pptx":
        return render_pptx_to_pngs(file_bytes)
    raise ValueError(f"Unsupported render format: {ext}")
