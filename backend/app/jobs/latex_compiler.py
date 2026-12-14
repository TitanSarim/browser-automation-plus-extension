"""LaTeX → PDF via portable Tectonic (same approach as linkedin-automation)."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from ..config import BIN_DIR

log = logging.getLogger(__name__)

TECTONIC_URL = (
    "https://github.com/tectonic-typesetting/tectonic/releases/download/"
    "tectonic@0.15.0/tectonic-0.15.0-x86_64-pc-windows-msvc.zip"
)
LOCAL_TECTONIC_EXE = BIN_DIR / "tectonic.exe"


def get_compiler_info() -> dict:
    if LOCAL_TECTONIC_EXE.exists():
        return {
            "ready": True,
            "engine": "tectonic-portable",
            "path": str(LOCAL_TECTONIC_EXE),
            "portable": True,
        }
    sys_tectonic = shutil.which("tectonic")
    if sys_tectonic:
        return {
            "ready": True,
            "engine": "tectonic-system",
            "path": sys_tectonic,
            "portable": False,
        }
    pdflatex = shutil.which("pdflatex")
    if pdflatex:
        return {
            "ready": True,
            "engine": "pdflatex",
            "path": pdflatex,
            "portable": False,
        }
    return {"ready": False, "engine": "none", "path": None, "portable": False}


def download_tectonic() -> bool:
    try:
        BIN_DIR.mkdir(parents=True, exist_ok=True)
        zip_path = BIN_DIR / "tectonic.zip"
        log.info("Downloading Tectonic from %s...", TECTONIC_URL)
        urllib.request.urlretrieve(TECTONIC_URL, zip_path)
        with zipfile.ZipFile(zip_path, "r") as z:
            for item in z.namelist():
                if item.lower().endswith("tectonic.exe"):
                    with z.open(item) as src, open(LOCAL_TECTONIC_EXE, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    break
        if zip_path.exists():
            zip_path.unlink()
        return LOCAL_TECTONIC_EXE.exists()
    except Exception as e:  # noqa: BLE001
        log.error("Failed to download Tectonic: %s", e)
        return False


def ensure_compiler() -> str:
    info = get_compiler_info()
    if info["ready"]:
        return info["path"]
    if download_tectonic():
        return str(LOCAL_TECTONIC_EXE)
    raise RuntimeError(
        "No LaTeX compiler found. Place tectonic.exe under data/bin or install tectonic/pdflatex."
    )


def compile_latex_to_pdf(latex_code: str, output_pdf_path: Path, *, assets: dict[str, bytes] | None = None) -> dict:
    try:
        compiler_path = ensure_compiler()
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e), "pdf_path": None, "engine": None}

    output_pdf_path = Path(output_pdf_path)
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        tex_file = tmp_dir / "resume.tex"
        tex_file.write_text(latex_code, encoding="utf-8")
        for name, data in (assets or {}).items():
            if Path(name).name != name:
                raise ValueError("LaTeX asset names must be plain filenames")
            (tmp_dir / name).write_bytes(data)

        is_tectonic = "tectonic" in Path(compiler_path).name.lower()
        if is_tectonic:
            cmd = [compiler_path, "--untrusted", "-o", str(tmp_dir), str(tex_file)]
        else:
            cmd = [
                compiler_path,
                "-interaction=nonstopmode",
                f"-output-directory={tmp_dir}",
                str(tex_file),
            ]

        env = os.environ.copy()
        env["FONTCONFIG_PATH"] = str(tmp_dir)
        env["FONTCONFIG_FILE"] = ""

        try:
            res = subprocess.run(
                cmd,
                cwd=str(tmp_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=300,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "error": "LaTeX compilation timed out after 300s.",
                "pdf_path": None,
                "engine": Path(compiler_path).name,
            }

        compiled_pdf = tmp_dir / "resume.pdf"
        if not compiled_pdf.exists():
            err_msg = res.stderr or res.stdout or "Compilation failed without explicit error."
            lines = [ln for ln in err_msg.splitlines() if ln.startswith("!") or "error" in ln.lower()]
            short_err = "\n".join(lines[-10:]) if lines else err_msg[-500:]
            return {
                "ok": False,
                "error": f"LaTeX build failed:\n{short_err}",
                "full_output": err_msg,
                "pdf_path": None,
                "engine": Path(compiler_path).name,
            }

        shutil.copy2(compiled_pdf, output_pdf_path)
        page_count = None
        try:
            from pypdf import PdfReader

            page_count = len(PdfReader(str(output_pdf_path)).pages)
        except Exception:  # noqa: BLE001
            pass
        return {
            "ok": True,
            "pdf_path": str(output_pdf_path),
            "engine": Path(compiler_path).name,
            "error": None,
            "page_count": page_count,
        }
