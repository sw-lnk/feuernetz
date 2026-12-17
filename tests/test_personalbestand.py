"""Tests für Personalbewegungen und Mitgliederzahlen mit erfundenen Mitgliedern."""

import datetime as dt

import polars as pl
import pytest

from src.personalbestand import (
    laufende_mitgliedschaften,
    mitgliederzahlen,
    personalbewegungen,
)

TAG = dt.date(2026, 12, 31)
ABTEILUNG = {"Einheit": "Einsatzabteilung"}


def rollen(*zeilen: tuple) -> pl.DataFrame:
    """Rollen: (FEUERnetz-ID, Einheit, Start, Ende)."""

    def zeit(d):
        return None if d is None else dt.datetime.combine(d, dt.time.min)

    daten = []
    for fn_id, einheit, start, ende in zeilen:
        erstes, *_, ortsteil = einheit.split(" ")
        abteilung = ABTEILUNG.get(erstes, erstes)
        daten.append((fn_id, einheit, abteilung, ortsteil, zeit(start), zeit(ende)))
    return pl.DataFrame(
        daten,
        schema={
            "FEUERnetz-ID": pl.String,
            "Einheit": pl.String,
            "Abteilung": pl.String,
            "Ortsteil": pl.String,
            "Start": pl.Datetime("us"),
            "Ende": pl.Datetime("us"),
        },
        orient="row",
    )


def bewegung(*zeilen: tuple) -> list[str]:
    df = rollen(*(("Fw1", *z) for z in zeilen))
    return personalbewegungen(df, TAG)["Personalbewegung"].to_list()


ALT = dt.date(2010, 1, 1)
MAI, JUNI = dt.date(2026, 5, 31), dt.date(2026, 6, 1)


@pytest.mark.parametrize(
    "von, nach, erwartet",
    [
        ("Einheit", "Ehrenabteilung", "Einsatzabteilung -> Ehrenabteilung"),
        (
            "Unterstützungseinheit",
            "Ehrenabteilung",
            "Unterstützungseinheit -> Ehrenabteilung",
        ),
        (
            "Unterstützungseinheit",
            "Einheit",
            "Unterstützungseinheit -> Einsatzabteilung",
        ),
        (
            "Einheit",
            "Unterstützungseinheit",
            "Einsatzabteilung -> Unterstützungseinheit",
        ),
        ("Jugendfeuerwehr", "Einheit", "Jugendfeuerwehr -> Einsatzabteilung"),
        ("Kinderfeuerwehr", "Jugendfeuerwehr", "Kinderfeuerwehr -> Jugendfeuerwehr"),
    ],
)
def test_wechsel_wird_einmal_gezaehlt(von, nach, erwartet):
    assert bewegung((f"{von} Dingden", ALT, MAI), (f"{nach} Dingden", JUNI, None)) == [
        erwartet
    ]


def test_wechsel_des_ortsteils_ist_kein_abteilungswechsel():
    assert (
        bewegung(
            ("Jugendfeuerwehr Dingden", ALT, MAI),
            ("Jugendfeuerwehr Brünen", JUNI, None),
        )
        == []
    )


def test_aufnahme_und_austritt():
    assert bewegung(("Einheit Dingden", JUNI, None)) == ["Neuaufnahme"]
    assert bewegung(("Einheit Dingden", ALT, MAI)) == ["Ausgetreten"]
    assert bewegung(("Einheit Dingden", dt.date(2026, 2, 1), MAI)) == [
        "Aufnahme und Austritt in einem Jahr"
    ]
    assert bewegung(("Einheit Dingden", ALT, None)) == []


def test_wechsel_zum_jahreswechsel_ist_kein_austritt():
    """Er zählt im Folgejahr, in dem die neue Mitgliedschaft beginnt."""
    assert (
        bewegung(
            ("Einheit Dingden", ALT, TAG),
            ("Ehrenabteilung Dingden", dt.date(2027, 1, 1), None),
        )
        == []
    )


def test_ende_einer_zusaetzlichen_mitgliedschaft_ist_kein_austritt():
    assert (
        bewegung(
            ("Einheit Dingden", ALT, None),
            ("Einheit Brünen", dt.date(2020, 1, 1), MAI),
        )
        == []
    )


def test_mitgliederzahlen_nur_laufende_mitgliedschaften():
    df = rollen(
        ("Fw1", "Einheit Dingden", ALT, None),
        ("Fw2", "Einheit Dingden", ALT, TAG),
        ("Fw3", "Einheit Dingden", ALT, dt.date(2026, 12, 30)),
        ("Fw4", "Jugendfeuerwehr Dingden", ALT, MAI),
        ("Fw4", "Einheit Dingden", JUNI, None),
        ("Fw5", "Externe Feuerwehr", ALT, None),
        ("Fw6", "Einheit Dingden", dt.date(2027, 1, 1), None),
    )
    ergebnis = mitgliederzahlen(laufende_mitgliedschaften(df, TAG))
    assert ergebnis.rows() == [("Dingden", "Einsatzabteilung", 3)]
