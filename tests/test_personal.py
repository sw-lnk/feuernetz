"""Tests für die Merkmale der Grafiken mit erfundenen Mitgliedern."""

import datetime as dt

import polars as pl
import pytest

from src.personal import Personalauswertung

AGT = "Atemschutztauglichkeit (AGT)"
CSA = "Träger von Chemikalienschutzanzügen (CSA)"
VORBEI, KUENFTIG = dt.datetime(2026, 5, 31), dt.datetime(2028, 5, 31)


def merkmale(*qualifikationen: tuple) -> dict:
    """Merkmale eines Mitglieds mit Qualifikationen (Name, Ende)."""
    auswertung = Personalauswertung(dt.date(2026, 12, 31))
    mitglied = pl.DataFrame({"FEUERnetz-ID": ["Fw1"], "Rolle": ["Mitglied"]})
    # cached_property: gesetzte Werte ersetzen das Einlesen der Exporte
    auswertung.personalauswertung = mitglied
    auswertung.vorschlaege = mitglied.select(
        "FEUERnetz-ID", pl.lit("Dingden").alias("Ortsteil")
    )
    auswertung.df_qualifikationen = pl.DataFrame(
        [("Fw1", name, ende) for name, ende in qualifikationen],
        schema={
            "FEUERnetz-ID": pl.String,
            "Qualifikation": pl.String,
            "Ende": pl.Datetime("us"),
        },
        orient="row",
    )
    return auswertung.mitglieder_mit_merkmalen().row(0, named=True)


@pytest.mark.parametrize("name, spalte", [(AGT, "Atemschutz"), (CSA, "CSA")])
def test_atemschutz_und_csa_nur_ohne_enddatum(name, spalte):
    assert merkmale((name, None))[spalte]
    assert not merkmale((name, VORBEI))[spalte]
    assert not merkmale((name, KUENFTIG))[spalte]
    # Nach einer Unterbrechung wieder eingetragen
    assert merkmale((name, VORBEI), (name, None))[spalte]


@pytest.mark.parametrize("klasse", ["C", "CE"])
def test_fuehrerschein_zaehlt_auch_nach_dem_kontrolltermin(klasse):
    assert merkmale((klasse, VORBEI))["Führerschein C"]


def test_tauglichkeit_nach_g26():
    assert merkmale(("G26.3", KUENFTIG))["Tauglichkeit"] == "tauglich"
    assert merkmale(("G26.3", VORBEI))["Tauglichkeit"] == "nicht tauglich"
    assert merkmale()["Tauglichkeit"] == "nicht tauglich"
