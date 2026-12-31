"""Tests für den Auswertungszeitraum der Einsätze."""

import datetime as dt
import json

import polars as pl

from src.einsatz import Einsatzauswertung
from src.settings import settings

ERSTER, LETZTER = dt.date(2026, 1, 1), dt.date(2026, 12, 31)


def test_letzter_tag_gehoert_zum_zeitraum(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ORDNER_EINGABE", str(tmp_path))
    beginn = [
        "31.12.2025 23:59:59",
        "01.01.2026 00:00:00",
        "31.12.2026 23:59:59",
        "01.01.2027 00:00:00",
    ]
    zeilen = [f"{nr};{zeit};{zeit}" for nr, zeit in enumerate(beginn)]
    (tmp_path / settings.einsatz_grunddaten).write_text(
        "\n".join(["Einsatznummer;Beginn;Ende", *zeilen]), encoding="iso-8859-1"
    )

    df = Einsatzauswertung(ERSTER, LETZTER).lese_einsatz_grunddaten()
    assert df["Einsatznummer"].to_list() == [1, 2]


def test_bericht_nennt_den_letzten_tag(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ORDNER_AUSGABE", str(tmp_path))
    Einsatzauswertung(ERSTER, LETZTER).schreibe_datum_auswertung()
    daten = json.loads((tmp_path / settings.daten_auswertung_einsatz).read_text())
    assert daten == {
        "datum_auswertung_start": "01.01.2026",
        "datum_auswertung_ende": "31.12.2026",
    }


def test_grafiken_werden_erstellt(tmp_path, monkeypatch):
    """Seaborn muss die Tabellen mit der installierten Polars-Version lesen können."""
    monkeypatch.setattr(settings, "ORDNER_AUSGABE", str(tmp_path))
    grafik = tmp_path / settings.ORDNER_AUSGABE_GRAFIK
    grafik.mkdir()

    beginn = [dt.datetime(2026, monat, 1, 12) for monat in (1, 2, 3)]
    grunddaten = pl.DataFrame(
        {
            "Einsatznummer": [1, 2, 3],
            "Beginn": beginn,
            "Ortsteil": ["Dingden", "Brünen", "Dingden"],
            "Einsatzkategorie": settings.stichworte_brand[:3],
        }
    )
    details = pl.DataFrame(
        {
            "Einsatznummer": [1, 2, 3],
            "Fahrzeug": ["FL.HMM.2.HLF"] * 3,
            "Ortsteil": ["Dingden"] * 3,
            "Gesamt": [6, 8, 9],
            "Diff. Alarm-S3 Min.": [4.0, 5.0, 6.0],
            "Diff. S3-S4 Min.": [3.0, 4.0, 5.0],
            "Gesamtdauer": [1.0, 1.5, 2.0],
        }
    )
    auswertung = Einsatzauswertung(ERSTER, LETZTER)
    monkeypatch.setattr(auswertung, "lese_einsatz_grunddaten", lambda: grunddaten)
    monkeypatch.setattr(auswertung, "lese_einsatz_details", lambda: details)

    auswertung.ausrueckezeiten_fahrzeug(kennung="HMM.2")
    auswertung.ausrueckezeiten_fahrzeug(kennung="HLF", ortsteil=["Dingden"])
    auswertung.boxplot_fahrzeuge(["Dingden"])
    auswertung.uebersicht_boxplot()
    auswertung.uebersicht_kategorie_lineplot()
    auswertung.uebersicht_anzahl_lineplot()

    assert {datei.name for datei in grafik.iterdir()} == {
        "statuszeiten_HMM.2.png",
        "statuszeiten_HLF_Dingden.png",
        "boxplot_personal_fahrzeug_Dingden.png",
        "einsatz_uebersicht_boxplot.png",
        "einsatz_uebersicht_kategorie_lineplot.png",
        "einsatz_uebersicht_anzahl_lineplot.png",
    }


def test_statuszeiten_mit_dezimalkomma(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ORDNER_AUSGABE", str(tmp_path))
    zeit = dt.datetime(2026, 1, 1, 12)
    details = pl.DataFrame(
        {
            "Einsatznummer": [1],
            "Fahrzeug": ["FL.HMM.2.HLF20.1"],
            "Stichwort": ["Brand"],
            "Alarm": [zeit],
            "Diff. Alarm-S3 Min.": [4.5],
            "Ausruecken S3": [zeit],
            "Diff. S3-S4 Min.": [3.5],
            "Eintreffen S4": [zeit],
            "Ende S2": [zeit],
            "Gesamtdauer": [1.5],
        }
    )
    auswertung = Einsatzauswertung(ERSTER, LETZTER)
    monkeypatch.setattr(auswertung, "lese_einsatz_details", lambda: details)
    auswertung.schreibe_daten_bericht()

    gesamt = (tmp_path / "statuszeiten_gesamt.csv").read_text(encoding="utf-8")
    assert '"4,5"' in gesamt
    assert gesamt == (tmp_path / "statuszeiten_HMM_2.csv").read_text(encoding="utf-8")


def test_exporte_werden_nur_einmal_gelesen(monkeypatch):
    aufrufe = []
    auswertung = Einsatzauswertung(ERSTER, LETZTER)
    for name in ("lese_einsatz_grunddaten", "lese_einsatz_details"):
        monkeypatch.setattr(
            auswertung, name, lambda name=name: aufrufe.append(name) or pl.DataFrame()
        )
    for _ in range(2):
        _ = auswertung.df_grunddaten, auswertung.df_details
    assert aufrufe == ["lese_einsatz_grunddaten", "lese_einsatz_details"]
