"""Personalbewegungen und Mitgliederzahlen.

Das Modul liest und schreibt keine Dateien. Die Eingabe sind Rollen mit den
Spalten FEUERnetz-ID, Einheit, Abteilung, Ortsteil, Start und Ende.
"""

import datetime as dt

import polars as pl

from src.settings import settings

BEWEGUNG_SPALTEN = ["FEUERnetz-ID", "Personalbewegung", "Einheit Prev", "Einheit Folge"]


def personalbewegungen(rollen: pl.DataFrame, auswertungstag: dt.date) -> pl.DataFrame:
    """Aufnahmen, Austritte und Wechsel der Abteilung im Auswertungsjahr.

    Ein Wechsel zählt in dem Jahr, in dem die neue Mitgliedschaft beginnt. Die
    Rollen müssen auch Mitgliedschaften enthalten, die nach dem Auswertungstag
    beginnen. Sonst gilt ein Wechsel zum Jahreswechsel als Austritt. Einheit,
    Abteilung und Ortsteil sind bei einem Wechsel die neuen.
    """
    jahresbeginn = dt.date(auswertungstag.year, 1, 1)
    start, ende = pl.col("Start").dt.date(), pl.col("Ende").dt.date()
    id_ = "FEUERnetz-ID"

    beginnt = start.is_between(jahresbeginn, auswertungstag)
    endet = ende.is_between(jahresbeginn, auswertungstag)
    ohne_vorherige = pl.col("Einheit Prev").is_null()
    # Keine spätere und keine länger laufende Mitgliedschaft
    letzte = pl.col("Einheit Folge").is_null() & (
        pl.col("_ende") == pl.col("_ende").max().over(id_)
    )
    wechsel = (
        pl.col("_abteilung_prev").is_in(settings.abteilungen)
        & pl.col("Abteilung").is_in(settings.abteilungen)
        & (pl.col("_abteilung_prev") != pl.col("Abteilung"))
    )

    return (
        rollen.sort("Start", maintain_order=True)
        .with_columns(
            pl.col("Einheit").shift().over(id_).alias("Einheit Prev"),
            pl.col("Einheit").shift(-1).over(id_).alias("Einheit Folge"),
            pl.col("Abteilung").shift().over(id_).alias("_abteilung_prev"),
            ende.fill_null(dt.date.max).alias("_ende"),
        )
        .with_columns(
            pl.when(beginnt & endet & ohne_vorherige & letzte)
            .then(pl.lit("Aufnahme und Austritt in einem Jahr"))
            .when(endet & letzte)
            .then(pl.lit("Ausgetreten"))
            .when(beginnt & ohne_vorherige)
            .then(pl.lit("Neuaufnahme"))
            .when(beginnt & wechsel)
            .then(pl.format("{} -> {}", "_abteilung_prev", "Abteilung"))
            .alias("Personalbewegung")
        )
        .filter(pl.col("Personalbewegung").is_not_null())
        .select(*BEWEGUNG_SPALTEN, "Einheit", "Abteilung", "Ortsteil")
    )


def laufende_mitgliedschaften(
    rollen: pl.DataFrame, auswertungstag: dt.date
) -> pl.DataFrame:
    """Am Auswertungstag laufende Mitgliedschaften, ohne externe Feuerwehren."""
    start, ende = pl.col("Start").dt.date(), pl.col("Ende").dt.date()
    return rollen.filter(
        start <= auswertungstag,
        ende.is_null() | (ende >= auswertungstag),
        pl.col("Einheit").str.starts_with("Extern").not_(),
    )


def mitgliederzahlen(rollen: pl.DataFrame) -> pl.DataFrame:
    return (
        rollen.group_by("Ortsteil", "Abteilung")
        .agg(pl.col("FEUERnetz-ID").count())
        .sort("Ortsteil", "Abteilung")
    )
