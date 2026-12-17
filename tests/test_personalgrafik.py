"""Tests für die Grafiken des Personalberichts mit erfundenen Mitgliedern."""

import re
from pathlib import Path

import polars as pl
import pytest
from matplotlib import pyplot as plt
from matplotlib.colors import to_hex

from src import personalgrafik
from src.personalgrafik import (
    FARBEN,
    grafiken_mitglieder,
    grafiken_personalbewegung,
    grafiken_qualifikationen,
)

BERICHT = Path(__file__).parent.parent / "berichte" / "personalauswertung.typ"


@pytest.fixture(autouse=True)
def ohne_fenster():
    plt.switch_backend("Agg")


def mitglied(**werte) -> dict:
    return {
        "Alter": 30,
        "Geschlecht": "M",
        "Abteilung": "Einsatzabteilung",
        "Ortsteil": "Dingden",
        "Aktiver Dienst": True,
        "Gruppenführer": "2020-01-01",
        "Atemschutz": True,
        "CSA": True,
        "Führerschein C": True,
        "Tauglichkeit": "tauglich",
    } | werte


MITGLIEDER = pl.DataFrame(
    [
        mitglied(),
        mitglied(Alter=45, Geschlecht="W", Tauglichkeit="nicht tauglich"),
        mitglied(Alter=8, Abteilung="Kinderfeuerwehr"),
        mitglied(Alter=12, Abteilung="Jugendfeuerwehr", Geschlecht="W"),
        mitglied(Alter=96, Abteilung="Ehrenabteilung"),
    ]
)
BEWEGUNGEN = pl.DataFrame(
    {
        "Personalbewegung": [
            "Neuaufnahme",
            "Ausgetreten",
            "Einsatzabteilung -> Ehrenabteilung",
        ],
        "Abteilung": ["Einsatzabteilung", "Jugendfeuerwehr", "Ehrenabteilung"],
        "Ortsteil": ["Dingden", "Brünen", "Dingden"],
        "Geschlecht": ["M", "W", "M"],
    }
)


@pytest.mark.parametrize("leer", [False, True])
def test_alle_grafiken_des_berichts_entstehen(tmp_path, leer):
    grafiken_mitglieder(MITGLIEDER.head(0) if leer else MITGLIEDER, tmp_path)
    grafiken_qualifikationen(MITGLIEDER.head(0) if leer else MITGLIEDER, tmp_path)
    grafiken_personalbewegung(BEWEGUNGEN.head(0) if leer else BEWEGUNGEN, tmp_path)

    benoetigt = set(re.findall(r'grafik/([^"]+)', BERICHT.read_text(encoding="utf-8")))
    assert {datei.name for datei in tmp_path.iterdir()} == benoetigt
    assert not plt.get_fignums()


@pytest.mark.parametrize("breite", [1, 2, 3, 5])
def test_altersklassen_enthalten_alle_mitglieder(breite):
    """Auch die ältesten und die jüngsten zählen mit."""
    _, ax = plt.subplots()
    personalgrafik._histogramm(
        ax,
        MITGLIEDER,
        "Geschlecht",
        personalgrafik._klassen(MITGLIEDER["Alter"], breite),
        [],
    )
    hoehe = sum(balken.get_height() for balken in ax.patches)
    plt.close()
    assert hoehe == MITGLIEDER.height


def test_farbe_passt_zur_tauglichkeit():
    """Auch wenn nur eine Ausprägung vorkommt."""
    _, ax = plt.subplots()
    personalgrafik._balken(
        ax,
        MITGLIEDER.filter(pl.col("Tauglichkeit").eq("nicht tauglich")),
        "Ortsteil",
        ["Dingden"],
        "Tauglichkeit",
    )
    farben = {to_hex(b.get_facecolor()) for b in ax.patches if b.get_width() > 0}
    legende = [text.get_text() for text in ax.get_legend().get_texts()]
    plt.close()
    assert farben == {FARBEN["Tauglichkeit"]["nicht tauglich"]}
    assert legende == ["tauglich", "nicht tauglich"]
