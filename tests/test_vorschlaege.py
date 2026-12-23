"""Tests der Beförderungs- und Ehrungsregeln mit erfundenen Mitgliedern."""

import datetime as dt

import polars as pl
import pytest

from src.vorschlaege import ermittle_vorschlaege, plus_jahre

AUSWERTUNGSTAG = dt.date(2026, 12, 31)
BEFOERDERUNGSDATUM = dt.date(2027, 1, 1)
JHV = dt.date(2027, 1, 30)

FRUEH = dt.date(2010, 1, 1)
EINSATZ = "Einheit Dingden"


def zeitpunkt(datum: dt.date | None) -> dt.datetime | None:
    return None if datum is None else dt.datetime.combine(datum, dt.time.min)


def vorschlag(
    rollen: list[tuple] | None = None,
    dienstgrad: tuple[str, dt.date] | None = None,
    lehrgaenge: dict[str, dt.date] | None = None,
    geburtsdatum: dt.date = dt.date(1990, 6, 15),
) -> dict:
    """Vorschlag für ein Mitglied. Rollen: (Einheit, Start, Ende[, Rolle])."""
    rollen = rollen or [(EINSATZ, dt.date(2013, 5, 1), None)]
    datum = pl.Datetime("us")

    df = ermittle_vorschlaege(
        stammdaten=pl.DataFrame(
            {"FEUERnetz-ID": ["Fw1"], "Geburtsdatum": [zeitpunkt(geburtsdatum)]}
        ),
        rollen=pl.DataFrame(
            [
                ("Fw1", r[0], zeitpunkt(r[1]), zeitpunkt(r[2]), (*r, "Mitglied")[3])
                for r in rollen
            ],
            schema={
                "FEUERnetz-ID": pl.String,
                "Einheit": pl.String,
                "Start": datum,
                "Ende": datum,
                "Rolle": pl.String,
            },
            orient="row",
        ),
        dienstgrade=pl.DataFrame(
            [("Fw1", dienstgrad[0], zeitpunkt(dienstgrad[1]), zeitpunkt(dienstgrad[1]))]
            if dienstgrad
            else [],
            schema={
                "FEUERnetz-ID": pl.String,
                "Dienstgrad": pl.String,
                "Ernannt ab": datum,
                "Urkundendatierung": datum,
            },
            orient="row",
        ),
        qualifikationen=pl.DataFrame(
            [
                ("Fw1", name, zeitpunkt(start))
                for name, start in (lehrgaenge or {}).items()
            ],
            schema={
                "FEUERnetz-ID": pl.String,
                "Qualifikation": pl.String,
                "Start": datum,
            },
            orient="row",
        ),
        auswertungstag=AUSWERTUNGSTAG,
        befoerderungsdatum=BEFOERDERUNGSDATUM,
        jahreshauptversammlung=JHV,
    )
    assert df.height == 1
    return df.row(0, named=True)


def vor_jahren(jahre: int, tage_zu_spaet: int = 0) -> dt.date:
    """Ernennung, mit der die Wartezeit genau zur JHV erfüllt ist."""
    return plus_jahre(JHV, -jahre) + dt.timedelta(days=tage_zu_spaet)


# --- Beförderungen mit Wartezeit -------------------------------------------

WARTEZEITEN = [
    ("Feuerwehrmann", "Feuerwehrfrau", 2, {"Truppmann": FRUEH}, "OFFr / OFM"),
    ("Oberfeuerwehrmann", "Oberfeuerwehrfrau", 5, {}, "HFFr / HFM"),
    ("Oberfeuerwehrmann", "Oberfeuerwehrfrau", 1, {"Truppführer": FRUEH}, "UBM"),
    ("Oberfeuerwehrmann", "Oberfeuerwehrfrau", 1, {"Gruppenführer": FRUEH}, "BM"),
    ("Brandmeister", "Brandmeisterin", 2, {}, "OBM"),
    ("Oberbrandmeister", "Oberbrandmeisterin", 5, {}, "HBM"),
]


@pytest.mark.parametrize("mann, frau, jahre, lehrgaenge, erwartet", WARTEZEITEN)
def test_wartezeit(mann, frau, jahre, lehrgaenge, erwartet):
    for dienstgrad in (mann, frau):
        erfuellt = vorschlag(
            dienstgrad=(dienstgrad, vor_jahren(jahre)), lehrgaenge=lehrgaenge
        )
        zu_frueh = vorschlag(
            dienstgrad=(dienstgrad, vor_jahren(jahre, 1)), lehrgaenge=lehrgaenge
        )
        assert erfuellt["Beförderung"] == erwartet
        assert zu_frueh["Beförderung"] is None


def test_ernennung_auf_der_jhv_vor_fuenf_jahren():
    """Fünf Jahre nach einer JHV ist die Wartezeit zur nächsten JHV erfüllt."""
    ergebnis = vorschlag(dienstgrad=("Oberbrandmeister", dt.date(2022, 1, 28)))
    assert ergebnis["Beförderung"] == "HBM"
    assert ergebnis["Beförderungs Datum"] == dt.datetime(2027, 1, 28)


@pytest.mark.parametrize("mann, frau, jahre, lehrgaenge, erwartet", WARTEZEITEN)
def test_datum_bei_wartezeit(mann, frau, jahre, lehrgaenge, erwartet):
    """1. Januar, oder das spätere Ende der Wartezeit bis zur JHV.

    Beim BM gilt das Ende des Lehrgangs, oder das spätere Ende der Wartezeit.
    """
    for ernennung, datum in (
        (vor_jahren(jahre, -60), BEFOERDERUNGSDATUM),
        (vor_jahren(jahre, -10), JHV - dt.timedelta(days=10)),
        (vor_jahren(jahre), JHV),
    ):
        if erwartet == "BM":
            # Lehrgang lange vor der Wartezeit: Ende der Wartezeit
            datum = plus_jahre(ernennung, jahre)
        ergebnis = vorschlag(dienstgrad=(mann, ernennung), lehrgaenge=lehrgaenge)
        assert ergebnis["Beförderung"] == erwartet
        assert ergebnis["Beförderungs Datum"].date() == datum


@pytest.mark.parametrize(
    "beginn, datum",
    [
        (dt.date(2025, 6, 1), dt.date(2025, 12, 1)),
        (dt.date(2026, 7, 10), dt.date(2027, 1, 10)),
        (dt.date(2026, 7, 30), dt.date(2027, 1, 30)),
    ],
)
def test_datum_nach_sechs_monaten(beginn, datum):
    ergebnis = vorschlag(
        [(EINSATZ, beginn, None)], dienstgrad=("Feuerwehrmann-Anwärter", beginn)
    )
    assert ergebnis["Beförderung"] == "FFr / FM"
    assert ergebnis["Beförderungs Datum"].date() == datum


def test_brandmeister_wird_nach_fuenf_jahren_obm_und_nicht_hbm():
    assert vorschlag(dienstgrad=("Brandmeister", vor_jahren(5)))["Beförderung"] == "OBM"


# --- Beförderungen mit Lehrgang --------------------------------------------

STABI = {"Verbandsführer Stabsarbeit": FRUEH, "Leiter einer Feuerwehr": FRUEH}
GESTERN = dt.date(2026, 12, 30)

LEHRGAENGE = [
    ("Hauptfeuerwehrfrau", {"Truppführer": FRUEH}, "UBM"),
    ("Hauptfeuerwehrmann", {"Gruppenführer": FRUEH}, "BM"),
    ("Unterbrandmeisterin", {"Gruppenführer": FRUEH}, "BM"),
    ("Oberbrandmeister", {"Zugführer": FRUEH}, "BI"),
    ("Hauptbrandmeisterin", {"Zugführer": FRUEH}, "BI"),
    ("Brandinspektorin", {"Verbandsführer": FRUEH}, "BOI"),
    ("Brandinspektor", STABI, "StBI"),
    ("Brandoberinspektorin", STABI, "StBI"),
]


@pytest.mark.parametrize("dienstgrad, lehrgaenge, erwartet", LEHRGAENGE)
def test_lehrgang(dienstgrad, lehrgaenge, erwartet):
    rang = (dienstgrad, GESTERN)
    assert vorschlag(dienstgrad=rang, lehrgaenge=lehrgaenge)["Beförderung"] == erwartet
    assert vorschlag(dienstgrad=rang)["Beförderung"] is None
    zu_spaet = {name: JHV + dt.timedelta(days=1) for name in lehrgaenge}
    assert vorschlag(dienstgrad=rang, lehrgaenge=zu_spaet)["Beförderung"] is None


@pytest.mark.parametrize("dienstgrad, lehrgaenge, erwartet", LEHRGAENGE)
def test_lehrgang_bis_zur_jhv(dienstgrad, lehrgaenge, erwartet):
    """Das Datum liegt dann nicht vor dem Ende des Lehrgangs."""
    for ende in (dt.date(2027, 1, 15), JHV):
        ergebnis = vorschlag(
            dienstgrad=(dienstgrad, GESTERN),
            lehrgaenge={name: ende for name in lehrgaenge},
        )
        assert ergebnis["Beförderung"] == erwartet
        assert ergebnis["Beförderungs Datum"].date() == ende


@pytest.mark.parametrize(
    "dienstgrad", ["Brandmeister", "Oberbrandmeisterin", "Hauptbrandmeister"]
)
@pytest.mark.parametrize("lehrgaenge", [{"Verbandsführer": FRUEH}, STABI])
def test_boi_und_stbi_erst_ab_bi(dienstgrad, lehrgaenge):
    ergebnis = vorschlag(dienstgrad=(dienstgrad, GESTERN), lehrgaenge=lehrgaenge)
    assert ergebnis["Beförderung"] is None


def test_stbi_braucht_beide_lehrgaenge():
    for name in STABI:
        ergebnis = vorschlag(
            dienstgrad=("Brandinspektor", GESTERN), lehrgaenge={name: FRUEH}
        )
        assert ergebnis["Beförderung"] is None


def test_stadtbrandinspektor_wird_nicht_weiter_vorgeschlagen():
    ergebnis = vorschlag(dienstgrad=("Stadtbrandinspektorin", FRUEH), lehrgaenge=STABI)
    assert ergebnis["Beförderung"] is None


def test_bm_datum_ist_lehrgangsende():
    ergebnis = vorschlag(
        dienstgrad=("Unterbrandmeister", FRUEH),
        lehrgaenge={"Gruppenführer": dt.date(2026, 11, 20)},
    )
    assert ergebnis["Beförderungs Datum"] == dt.datetime(2026, 11, 20)


@pytest.mark.parametrize(
    "lehrgang, datum",
    [
        # Lehrgang nach der Wartezeit: Ende des Lehrgangs
        (dt.date(2026, 11, 20), dt.date(2026, 11, 20)),
        # Lehrgang während der Wartezeit: Ende der Wartezeit
        (dt.date(2026, 3, 1), dt.date(2026, 6, 1)),
    ],
)
def test_bm_ab_ofm_datum(lehrgang, datum):
    ergebnis = vorschlag(
        dienstgrad=("Oberfeuerwehrmann", dt.date(2025, 6, 1)),
        lehrgaenge={"Gruppenführer": lehrgang},
    )
    assert ergebnis["Beförderung"] == "BM"
    assert ergebnis["Beförderungs Datum"].date() == datum


def test_sonst_gilt_das_befoerderungsdatum():
    ergebnis = vorschlag(dienstgrad=("Oberbrandmeister", FRUEH))
    assert ergebnis["Beförderungs Datum"] == dt.datetime(2027, 1, 1)


# --- Einstieg ---------------------------------------------------------------


@pytest.mark.parametrize(
    "dienstgrad", ["Feuerwehrmann-Anwärter", "Feuerwehrfrau-Anwärterin"]
)
def test_anwaerter_und_anwaerterin_gleich(dienstgrad):
    beginn = dt.date(2026, 7, 30)
    erfuellt = vorschlag([(EINSATZ, beginn, None)], dienstgrad=(dienstgrad, beginn))
    assert erfuellt["Beförderung"] == "FFr / FM"
    assert erfuellt["Beförderungs Datum"] == dt.datetime(2027, 1, 30)

    beginn = dt.date(2026, 7, 31)
    zu_frueh = vorschlag([(EINSATZ, beginn, None)], dienstgrad=(dienstgrad, beginn))
    assert zu_frueh["Beförderung"] is None


def test_neuaufnahme_ohne_dienstgrad():
    frueh = vorschlag([(EINSATZ, dt.date(2026, 3, 1), None)])
    assert frueh["Beförderung"] == "FFr / FM"
    assert frueh["Beförderungs Datum"] == dt.datetime(2026, 9, 1)
    assert (
        vorschlag([(EINSATZ, dt.date(2026, 11, 1), None)])["Beförderung"]
        == "FFrA / FMA"
    )


@pytest.mark.parametrize(
    "fruehere, erwartet",
    [
        ([], dt.datetime(2026, 11, 1)),
        # Externe Feuerwehr zählt nicht als Mitgliedschaft in Hamminkeln
        (
            [("Externe Feuerwehr", dt.date(2020, 1, 1), dt.date(2026, 10, 31))],
            dt.datetime(2026, 11, 1),
        ),
        # Nahtloser Wechsel innerhalb von Hamminkeln
        (
            [
                (
                    "Unterstützungseinheit Dingden",
                    dt.date(2026, 9, 1),
                    dt.date(2026, 10, 31),
                )
            ],
            dt.datetime(2026, 9, 1),
        ),
        # Wiedereintritt nach Unterbrechung
        (
            [(EINSATZ, dt.date(2015, 1, 1), dt.date(2016, 12, 31))],
            dt.datetime(2026, 11, 1),
        ),
    ],
)
def test_fma_datum_ist_beginn_der_mitgliedschaft_in_hamminkeln(fruehere, erwartet):
    ergebnis = vorschlag([*fruehere, (EINSATZ, dt.date(2026, 11, 1), None)])
    assert ergebnis["Beförderung"] == "FFrA / FMA"
    assert ergebnis["Beförderungs Datum"] == erwartet


def test_uebertritt_aus_jugendfeuerwehr_ohne_wartezeit():
    uebertritt = dt.date(2026, 12, 1)
    ergebnis = vorschlag(
        [
            ("Jugendfeuerwehr Dingden", dt.date(2019, 1, 1), dt.date(2026, 11, 30)),
            (EINSATZ, uebertritt, None),
        ],
        geburtsdatum=dt.date(2008, 12, 1),
    )
    assert ergebnis["Beförderung"] == "FFr / FM"
    assert ergebnis["Beförderungs Datum"] == dt.datetime(2026, 12, 1)


# --- Abteilungen ------------------------------------------------------------


def test_unterstuetzungseinheit_nur_bis_feuerwehrmann():
    rollen = [("Unterstützungseinheit Dingden", dt.date(2015, 1, 1), None)]
    assert vorschlag(rollen)["Beförderung"] == "FFr / FM"

    # Anwärter nach der Probezeit, auch zum Tag der JHV
    for beginn in (dt.date(2026, 3, 1), dt.date(2026, 7, 30)):
        anwaerter = vorschlag(
            [("Unterstützungseinheit Dingden", beginn, None)],
            dienstgrad=("Feuerwehrmann-Anwärter", beginn),
        )
        assert anwaerter["Beförderung"] == "FFr / FM"
    zu_frueh = dt.date(2026, 7, 31)
    assert (
        vorschlag(
            [("Unterstützungseinheit Dingden", zu_frueh, None)],
            dienstgrad=("Feuerwehrfrau-Anwärterin", zu_frueh),
        )["Beförderung"]
        is None
    )

    # Danach keine weitere Beförderung, auch nicht mit Lehrgängen
    for dienstgrad in ("Feuerwehrfrau", "Oberfeuerwehrmann", "Oberbrandmeister"):
        ergebnis = vorschlag(
            rollen,
            dienstgrad=(dienstgrad, FRUEH),
            lehrgaenge={"Truppmann": FRUEH, "Truppführer": FRUEH},
        )
        assert ergebnis["Beförderung"] is None
    ergebnis = vorschlag(
        rollen, dienstgrad=("Feuerwehrmann", FRUEH), lehrgaenge={"Truppmann": FRUEH}
    )
    assert ergebnis["Beförderung"] is None


@pytest.mark.parametrize(
    "einheit, rolle",
    [
        ("Ehrenabteilung Dingden", "Mitglied"),
        ("Jugendfeuerwehr Dingden", "Mitglied"),
        (EINSATZ, "Zweitmitglied (Doppelmitgliedschaft)"),
    ],
)
def test_keine_befoerderung(einheit, rolle):
    ergebnis = vorschlag(
        [(einheit, FRUEH, None, rolle)], dienstgrad=("Oberbrandmeister", FRUEH)
    )
    assert ergebnis["Beförderung"] is None


def test_ausgetretene_erhalten_keine_vorschlaege():
    ergebnis = vorschlag(
        [(EINSATZ, dt.date(2001, 6, 1), dt.date(2026, 12, 30))],
        dienstgrad=("Oberbrandmeister", FRUEH),
    )
    assert ergebnis["Beförderung"] is None
    assert ergebnis["Ehrung"] is None


# --- Dienstzeit ---------------------------------------------------------------


def test_kuerzere_mitgliedschaft_innerhalb_einer_laengeren():
    lang = (EINSATZ, dt.date(2000, 6, 1), None)
    kurz = ("Externe Feuerwehr", dt.date(2010, 1, 1), dt.date(2015, 12, 31))
    ergebnis = vorschlag([lang, kurz], geburtsdatum=dt.date(1980, 1, 1))
    assert ergebnis["Dienstzeit"] == 26
    assert ergebnis["Dienstzeit Aktiv"] == 26


def test_unterbrechung_zaehlt_nicht():
    ergebnis = vorschlag(
        [
            (EINSATZ, dt.date(2000, 1, 1), dt.date(2005, 12, 31)),
            (EINSATZ, dt.date(2020, 6, 1), None),
        ],
        geburtsdatum=dt.date(1980, 1, 1),
    )
    assert ergebnis["Dienstzeit"] == 12


def test_nahtloser_wechsel_verliert_keinen_tag():
    ergebnis = vorschlag(
        [
            (EINSATZ, dt.date(2001, 12, 31), dt.date(2010, 12, 31)),
            ("Unterstützungseinheit Dingden", dt.date(2011, 1, 1), None),
        ],
        geburtsdatum=dt.date(1980, 1, 1),
    )
    assert ergebnis["Dienstzeit"] == 25


def test_externe_zeit_zaehlt_zweitmitgliedschaft_nicht():
    ergebnis = vorschlag(
        [
            ("Externe Feuerwehr", dt.date(2000, 6, 1), dt.date(2010, 5, 31)),
            (EINSATZ, dt.date(2010, 6, 1), None),
        ],
        geburtsdatum=dt.date(1980, 1, 1),
    )
    assert ergebnis["Dienstzeit"] == 26

    ergebnis = vorschlag(
        [
            (
                EINSATZ,
                dt.date(2000, 6, 1),
                dt.date(2010, 5, 31),
                "Zweitmitglied (Doppelmitgliedschaft)",
            ),
            (EINSATZ, dt.date(2010, 6, 1), None),
        ],
        geburtsdatum=dt.date(1980, 1, 1),
    )
    assert ergebnis["Dienstzeit"] == 16


def test_ehrenabteilung_nur_allgemeine_dienstzeit():
    ergebnis = vorschlag(
        [
            (EINSATZ, dt.date(1986, 6, 1), dt.date(2016, 5, 31)),
            ("Ehrenabteilung Dingden", dt.date(2016, 6, 1), None),
        ],
        geburtsdatum=dt.date(1960, 1, 1),
    )
    assert ergebnis["Dienstzeit"] == 40
    assert ergebnis["Dienstzeit Aktiv"] == 30
    assert ergebnis["Ehrung"] == "Verband - 40 Jahre"


def test_aktiver_dienst_ab_zehn_jahren():
    ergebnis = vorschlag(
        [
            ("Kinderfeuerwehr Dingden", dt.date(2007, 6, 15), dt.date(2011, 6, 14)),
            ("Jugendfeuerwehr Dingden", dt.date(2011, 6, 15), dt.date(2019, 6, 14)),
            (EINSATZ, dt.date(2019, 6, 15), None),
        ],
        geburtsdatum=dt.date(2001, 6, 15),
    )
    assert ergebnis["Dienstzeit"] == 19
    assert ergebnis["Dienstzeit Aktiv"] == 15


# --- Ehrungen -----------------------------------------------------------------


@pytest.mark.parametrize(
    "eintritt, erwartet",
    [
        (dt.date(2002, 6, 1), None),
        (dt.date(2002, 1, 1), None),
        (dt.date(2001, 12, 31), "Land - 25 Jahre"),
        (dt.date(2001, 6, 1), "Land - 25 Jahre"),
        (dt.date(2000, 6, 1), None),
        (dt.date(1991, 6, 1), "Land - 35 Jahre"),
        (dt.date(1986, 6, 1), "Verband - 40 Jahre"),
        (dt.date(2016, 6, 1), "Verband - 10 Jahre"),
    ],
)
def test_jubilaeum(eintritt, erwartet):
    ergebnis = vorschlag([(EINSATZ, eintritt, None)], geburtsdatum=dt.date(1970, 1, 1))
    assert ergebnis["Ehrung"] == erwartet


def test_fuenfzig_jahre_land_nur_im_aktiven_dienst():
    eintritt = dt.date(1976, 6, 1)
    aktiv = vorschlag([(EINSATZ, eintritt, None)], geburtsdatum=dt.date(1962, 1, 1))
    assert aktiv["Ehrung"] == "Land - 50 Jahre"

    ehren = vorschlag(
        [
            (EINSATZ, eintritt, dt.date(2020, 12, 31)),
            ("Ehrenabteilung Dingden", dt.date(2021, 1, 1), None),
        ],
        geburtsdatum=dt.date(1955, 1, 1),
    )
    assert ehren["Ehrung"] == "Verband - 50 Jahre"


def test_ab_67_keine_landesehrung():
    """Der aktive Dienst endet am Tag vor dem 67. Geburtstag (31.05.2024)."""
    geburtsdatum = dt.date(1957, 6, 1)
    zu_kurz = vorschlag(
        [(EINSATZ, dt.date(1999, 6, 2), None)], geburtsdatum=geburtsdatum
    )
    assert zu_kurz["Dienstzeit Aktiv"] == 24
    erreicht = vorschlag(
        [(EINSATZ, dt.date(1999, 6, 1), None)], geburtsdatum=geburtsdatum
    )
    assert erreicht["Dienstzeit Aktiv"] == 25
    assert erreicht["Ehrung"] is None
