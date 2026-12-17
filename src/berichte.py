"""PDF-Berichte mit Typst erstellen und mit Ghostscript verkleinern."""

import os
import subprocess

from src.logger import setup_logger
from src.settings import settings

logger = setup_logger(__name__)


def erstelle_bericht(report: str) -> None:
    """Erstelle aus berichte/<report>.typ eine PDF-Datei im output-Ordner."""
    ordner = os.path.join(settings.ORDNER_AUSGABE, settings.ORDNER_REPORT)
    entwurf = os.path.join(ordner, report + ".pdf")
    ergebnis = os.path.join(ordner, report.capitalize() + ".pdf")
    try:
        subprocess.run(
            [
                "typst",
                "compile",
                "--root",
                ".",
                os.path.join(settings.ORDNER_REPORT, report + ".typ"),
                entwurf,
            ],
            check=True,
        )
        subprocess.run(
            [
                "gs",
                "-sDEVICE=pdfwrite",
                "-dPDFSETTINGS=/ebook",
                "-dNOPAUSE",
                "-dQUIET",
                "-dBATCH",
                f"-sOutputFile={ergebnis}",
                entwurf,
            ],
            check=True,
        )
        os.unlink(entwurf)
    except Exception:
        logger.exception(f"Bericht {report} nicht erstellt.")
