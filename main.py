"""Auswertungen starten.

    uv run main.py                    alle Auswertungen
    uv run main.py personal           nur die Personalauswertung
    uv run main.py einsatz karte      mehrere Auswertungen

Auswertungszeitraum und Stichtage stehen in den Funktionen unten.
"""

import argparse
import datetime as dt
from collections.abc import Callable

import matplotlib

from src.einsatz import Einsatzauswertung
from src.personal import Personalauswertung
from src.utils import ordnerstruktur_erstellen
from src.wasserentnahme import schreibe_karte


def einsatz() -> None:
    """Einsatzauswertung mit Grafiken und PDF-Berichten."""
    einsatzauswertung = Einsatzauswertung(
        datum_auswertung_start=dt.date(2026, 1, 1),
        datum_auswertung_ende=dt.date(2026, 12, 31),
    )

    einheit_ortsteil = {
        "HMM.1": ["Hamminkeln", "Ringenberg"],
        "HMM.2": ["Dingden"],
        "HMM.3": ["Brünen", "Marienthal"],
        "HMM.4": ["Loikum"],
        "HMM.5": ["Wertherbruch"],
        "HMM.6": ["Mehrhoog"],
    }

    sonderfahrzeuge = {
        "Hamminkeln": ["DLK", "RW", "GW-L2"],
        "Brünen": ["ELW"],
    }

    einsatzauswertung.schreibe_einsatz_details_csv()
    einsatzauswertung.schreibe_datum_auswertung()
    einsatzauswertung.schreibe_daten_bericht()

    for einheit in einheit_ortsteil:
        einsatzauswertung.ausrueckezeiten_fahrzeug(kennung=einheit)

    for ortsteil, fahrzeuge in sonderfahrzeuge.items():
        for fahrzeug in fahrzeuge:
            einsatzauswertung.ausrueckezeiten_fahrzeug(
                kennung=fahrzeug, ortsteil=[ortsteil]
            )

    einsatzauswertung.uebersicht_boxplot()
    einsatzauswertung.uebersicht_kategorie_lineplot()
    einsatzauswertung.uebersicht_anzahl_lineplot()

    # Die Berichte binden die Grafiken ein und kommen deshalb zuletzt.
    einsatzauswertung.erstelle_berichte()


def karte() -> None:
    """Karte der Wasserentnahmestellen."""
    schreibe_karte()


def personal() -> None:
    """Personalauswertung mit Vorschlägen, Grafiken und PDF-Bericht."""
    personalauswertung = Personalauswertung(
        datum_auswertung=dt.date(2026, 12, 31),
        datum_befoerderung=dt.date(2027, 1, 1),
        jahr_jahreshauptversammlung=2027,
    )

    personalauswertung.schreibe_personaldaten()
    personalauswertung.schreibe_jahresbericht()

    # Der Bericht bindet die Grafiken ein und kommt deshalb zuletzt.
    personalauswertung.schreibe_grafiken()
    personalauswertung.erstelle_bericht()


AUSWERTUNGEN: dict[str, Callable[[], None]] = {
    "einsatz": einsatz,
    "karte": karte,
    "personal": personal,
}


def auswahl(argumente: list[str] | None = None) -> list[str]:
    """Gewählte Auswertungen in fester Reihenfolge, ohne Angabe alle."""
    parser = argparse.ArgumentParser(
        description="Auswertungen der FEUERnetz-Exporte starten.",
        epilog="Ohne Angabe laufen alle Auswertungen.",
    )
    parser.add_argument(
        "auswertungen",
        nargs="*",
        choices=list(AUSWERTUNGEN),
        metavar="AUSWERTUNG",
        help=f"eine oder mehrere von: {', '.join(AUSWERTUNGEN)}",
    )
    gewaehlt = parser.parse_args(argumente).auswertungen
    return [name for name in AUSWERTUNGEN if not gewaehlt or name in gewaehlt]


def main(argumente: list[str] | None = None) -> None:
    namen = auswahl(argumente)
    # Grafiken werden nur gespeichert, nie in einem Fenster angezeigt.
    matplotlib.use("Agg")
    ordnerstruktur_erstellen()
    for name in namen:
        AUSWERTUNGEN[name]()


if __name__ == "__main__":
    main()
