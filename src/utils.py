import datetime as dt
import os

from src.settings import settings

# Tage pro Monat
tage_je_monat = {
    1: 31,
    2: 28,
    3: 31,
    4: 30,
    5: 31,
    6: 30,
    7: 31,
    8: 31,
    9: 30,
    10: 31,
    11: 30,
    12: 31,
}


def ordnerstruktur_erstellen() -> None:
    """Ordnerstrukturen anlegen"""
    os.makedirs(settings.ORDNER_EINGABE, exist_ok=True)
    os.makedirs(settings.ORDNER_AUSGABE, exist_ok=True)
    os.makedirs(
        os.path.join(settings.ORDNER_AUSGABE, settings.ORDNER_AUSGABE_GRAFIK),
        exist_ok=True,
    )
    os.makedirs(
        os.path.join(settings.ORDNER_AUSGABE, settings.ORDNER_JAHRESBERICHT),
        exist_ok=True,
    )


def datum_jahreshauptversammlung(jahr: int) -> dt.datetime:
    """Datum der Jahreshauptversammlung ermitteln (Letzter Samstag im Januar)"""
    last_day = dt.datetime(  # noqa: DTZ001
        year=jahr, month=1, day=31
    )

    offset = (last_day.weekday() - 5) % 7

    return last_day - dt.timedelta(days=offset)
