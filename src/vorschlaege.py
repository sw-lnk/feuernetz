"""Regeln für Beförderungs- und Ehrungsvorschläge.

Grundlage ist Anlage 1 der VOFF NRW von 2017 mit diesen Hamminkelner Ausnahmen:

- BM ist direkt ab HFFr/HFM und nach einem Jahr ab OFFr/OFM möglich.
- StBI ist ab BI möglich.
- Beim Übertritt aus der Jugendfeuerwehr entfällt die Wartezeit von sechs Monaten.

Wartezeiten und Lehrgänge müssen bis zur JHV erfüllt sein. Das Datum des Vorschlags
ist dann das Beförderungsdatum, oder das Ende von Wartezeit oder Lehrgang, wenn
eines davon erst danach endet.
Beim FFr/FM ist es immer das Ende der sechs Monate. Beim BM ist es das Ende des
Gruppenführer-Lehrgangs, oder das Ende der Wartezeit, wenn der Lehrgang davor endet.

Das Modul liest und schreibt keine Dateien. Die Entscheidung über Beförderungen
und Ehrungen trifft die Wehrleitung.
"""

import calendar
import datetime as dt
from dataclasses import dataclass, field

import polars as pl

from src.settings import settings

EIN_TAG = dt.timedelta(days=1)

ANWAERTER = ("Feuerwehrmann-Anwärter", "Feuerwehrfrau-Anwärterin")
FM = ("Feuerwehrmann", "Feuerwehrfrau")
OFM = ("Oberfeuerwehrmann", "Oberfeuerwehrfrau")
HFM = ("Hauptfeuerwehrmann", "Hauptfeuerwehrfrau")
UBM = ("Unterbrandmeister", "Unterbrandmeisterin")
BM = ("Brandmeister", "Brandmeisterin")
OBM = ("Oberbrandmeister", "Oberbrandmeisterin")
HBM = ("Hauptbrandmeister", "Hauptbrandmeisterin")
BI = ("Brandinspektor", "Brandinspektorin")
BOI = ("Brandoberinspektor", "Brandoberinspektorin")


@dataclass(frozen=True)
class Regel:
    vorschlag: str
    bisher: tuple[str, ...]
    jahre: int = 0
    lehrgaenge: tuple[str, ...] = ()


# Die erste zutreffende Regel gilt.
REGELN_EINSATZABTEILUNG = (
    Regel(
        "StBI", BI + BOI, 0, ("Verbandsführer Stabsarbeit", "Leiter einer Feuerwehr")
    ),
    Regel("BOI", BI, 0, ("Verbandsführer",)),
    Regel("BI", OBM + HBM, 0, ("Zugführer",)),
    Regel("BM", OFM, 1, ("Gruppenführer",)),
    Regel("BM", HFM + UBM, 0, ("Gruppenführer",)),
    Regel("UBM", HFM, 0, ("Truppführer",)),
    Regel("UBM", OFM, 1, ("Truppführer",)),
    Regel("OFFr / OFM", FM, 2, ("Truppmann",)),
    Regel("HFFr / HFM", OFM, 5),
    Regel("OBM", BM, 2),
    Regel("HBM", OBM, 5),
)


@dataclass(frozen=True)
class Mitgliedschaft:
    rolle: str
    einheit: str
    start: dt.date
    ende: dt.date | None

    @property
    def extern(self) -> bool:
        return self.einheit.startswith("Extern")

    @property
    def ehrenabteilung(self) -> bool:
        return self.einheit.startswith("Ehrenabteilung")

    @property
    def zaehlt_als_dienstzeit(self) -> bool:
        """Zweitmitgliedschaften zählen nicht."""
        return self.rolle.startswith("Mitglied")

    @property
    def abteilung(self) -> str:
        erstes_wort = self.einheit.split(" ")[0]
        return "Einsatzabteilung" if erstes_wort == "Einheit" else erstes_wort

    @property
    def ortsteil(self) -> str:
        return self.einheit.split(" ")[-1]


@dataclass(frozen=True)
class Stichtage:
    auswertungstag: dt.date
    befoerderungsdatum: dt.date
    jahreshauptversammlung: dt.date


@dataclass
class Mitglied:
    geburtsdatum: dt.date | None
    mitgliedschaften: list[Mitgliedschaft] = field(default_factory=list)
    dienstgrad: str | None = None
    ernennung: dt.date | None = None
    lehrgaenge: dict[str, dt.date] = field(default_factory=dict)

    def aktuelle_mitgliedschaft(self, tag: dt.date) -> Mitgliedschaft | None:
        for m in self.mitgliedschaften:
            if not m.extern and (m.ende is None or m.ende >= tag):
                return m
        return None

    def vorherige_mitgliedschaft(
        self, aktuell: Mitgliedschaft
    ) -> Mitgliedschaft | None:
        fruehere = [m for m in self.mitgliedschaften if m.start < aktuell.start]
        return fruehere[-1] if fruehere else None

    def eintritt_hamminkeln(self, aktuell: Mitgliedschaft) -> dt.date:
        """Beginn der ununterbrochenen Mitgliedschaft, ohne externe Feuerwehren."""
        beginn = aktuell.start
        for m in reversed(self.mitgliedschaften):
            nahtlos = m.ende is None or m.ende + EIN_TAG >= beginn
            if not m.extern and m.start < beginn and nahtlos:
                beginn = m.start
        return beginn


def plus_monate(datum: dt.date, monate: int) -> dt.date:
    """Gleicher Tag im Zielmonat, sonst dessen letzter Tag."""
    jahr, monat = divmod(datum.year * 12 + datum.month - 1 + monate, 12)
    letzter_tag = calendar.monthrange(jahr, monat + 1)[1]
    return dt.date(jahr, monat + 1, min(datum.day, letzter_tag))


def plus_jahre(datum: dt.date, jahre: int) -> dt.date:
    return plus_monate(datum, 12 * jahre)


def volle_jahre(
    zeitraeume: list[tuple[dt.date, dt.date]], auswertungstag: dt.date
) -> int:
    """Volle Jahre aus Zeiträumen (Start und Ende einschließlich).

    Jeder Tag zählt nur einmal. Ein Jahr ist am Jahrestag voll, der laufende
    Auswertungstag selbst zählt deshalb noch nicht mit.
    """
    tage = 0
    abgedeckt_bis = dt.date.min  # erster noch nicht gezählter Tag
    for start, ende in sorted(zeitraeume):
        bis = min(ende + EIN_TAG, auswertungstag)
        start = max(start, abgedeckt_bis)
        if bis > start:
            tage += (bis - start).days
            abgedeckt_bis = bis

    if not tage:
        return 0

    beginn = abgedeckt_bis - dt.timedelta(days=tage)
    jahre = abgedeckt_bis.year - beginn.year
    return jahre if plus_jahre(beginn, jahre) <= abgedeckt_bis else jahre - 1


def dienstzeit(mitglied: Mitglied, auswertungstag: dt.date) -> int:
    return volle_jahre(
        [
            (m.start, m.ende or auswertungstag)
            for m in mitglied.mitgliedschaften
            if m.zaehlt_als_dienstzeit
        ],
        auswertungstag,
    )


def dienstzeit_aktiv(mitglied: Mitglied, auswertungstag: dt.date) -> int:
    """Dienstzeit vom 10. bis vor dem 67. Geburtstag, ohne Ehrenabteilung."""
    if mitglied.geburtsdatum is None:
        return 0
    beginn = plus_jahre(mitglied.geburtsdatum, 10)
    ende = plus_jahre(mitglied.geburtsdatum, 67) - EIN_TAG
    return volle_jahre(
        [
            (max(m.start, beginn), min(m.ende or auswertungstag, ende))
            for m in mitglied.mitgliedschaften
            if m.zaehlt_als_dienstzeit and not m.ehrenabteilung
        ],
        auswertungstag,
    )


def im_aktiven_dienst(
    mitglied: Mitglied, aktuell: Mitgliedschaft, auswertungstag: dt.date
) -> bool:
    if mitglied.geburtsdatum is None or aktuell.ehrenabteilung:
        return False
    return (
        plus_jahre(mitglied.geburtsdatum, 10)
        <= auswertungstag
        < plus_jahre(mitglied.geburtsdatum, 67)
    )


def ehrungsvorschlag(mitglied: Mitglied, auswertungstag: dt.date) -> str | None:
    """Landesehrung im aktiven Dienst, sonst Verbandsehrung."""
    aktuell = mitglied.aktuelle_mitgliedschaft(auswertungstag)
    if aktuell is None or not aktuell.zaehlt_als_dienstzeit:
        return None

    jahre_aktiv = dienstzeit_aktiv(mitglied, auswertungstag)
    if (
        im_aktiven_dienst(mitglied, aktuell, auswertungstag)
        and jahre_aktiv in settings.ehrungen_land
    ):
        return f"Land - {jahre_aktiv} Jahre"

    jahre = dienstzeit(mitglied, auswertungstag)
    if jahre in settings.ehrungen_verband:
        return f"Verband - {jahre} Jahre"
    return None


def _datum_nach_wartezeit(wartezeit_ende: dt.date, stichtage: Stichtage) -> dt.date:
    """Beförderungsdatum, oder das spätere Ende von Wartezeit oder Lehrgang.

    Beide müssen bis zur JHV erfüllt sein, das prüft der Aufrufer.
    """
    return max(stichtage.befoerderungsdatum, wartezeit_ende)


def _einstieg(
    mitglied: Mitglied, aktuell: Mitgliedschaft, stichtage: Stichtage
) -> tuple[str, dt.date] | None:
    """Vorschläge ohne Dienstgrad und für Anwärterinnen und Anwärter."""
    vorherige = mitglied.vorherige_mitgliedschaft(aktuell)
    ohne_dienstgrad = mitglied.dienstgrad is None

    if ohne_dienstgrad and vorherige and vorherige.abteilung == "Jugendfeuerwehr":
        if mitglied.geburtsdatum is None:
            return "FFr / FM", stichtage.befoerderungsdatum
        return "FFr / FM", plus_jahre(mitglied.geburtsdatum, 18)

    beginn = [aktuell.start] + ([mitglied.ernennung] if mitglied.ernennung else [])
    wartezeit_ende = min(plus_monate(b, 6) for b in beginn)
    if wartezeit_ende <= stichtage.jahreshauptversammlung:
        # Das Datum ist immer das Ende der Wartezeit, auch vor dem 1. Januar.
        return "FFr / FM", wartezeit_ende

    if ohne_dienstgrad:
        return "FFrA / FMA", mitglied.eintritt_hamminkeln(aktuell)
    return None


def befoerderungsvorschlag(
    mitglied: Mitglied, stichtage: Stichtage
) -> tuple[str, dt.date] | None:
    """Vorgeschlagener Dienstgrad und Datum."""
    aktuell = mitglied.aktuelle_mitgliedschaft(stichtage.auswertungstag)
    if (
        aktuell is None
        or not aktuell.zaehlt_als_dienstzeit
        or aktuell.abteilung not in ("Einsatzabteilung", "Unterstützungseinheit")
    ):
        return None

    if mitglied.dienstgrad is None or mitglied.dienstgrad in ANWAERTER:
        return _einstieg(mitglied, aktuell, stichtage)

    if aktuell.abteilung != "Einsatzabteilung" or mitglied.ernennung is None:
        return None

    for regel in REGELN_EINSATZABTEILUNG:
        # Befördert wird auf der JHV. Bis dahin müssen die Wartezeit erfüllt und
        # die Lehrgänge abgeschlossen sein.
        wartezeit_ende = plus_jahre(mitglied.ernennung, regel.jahre)
        lehrgaenge_ende = max(
            (mitglied.lehrgaenge.get(name, dt.date.max) for name in regel.lehrgaenge),
            default=dt.date.min,
        )
        if (
            mitglied.dienstgrad in regel.bisher
            and wartezeit_ende <= stichtage.jahreshauptversammlung
            and lehrgaenge_ende <= stichtage.jahreshauptversammlung
        ):
            if regel.vorschlag == "BM":
                # Ende des Lehrgangs, oder das spätere Ende der Wartezeit
                return "BM", max(lehrgaenge_ende, wartezeit_ende)
            return regel.vorschlag, _datum_nach_wartezeit(
                max(wartezeit_ende, lehrgaenge_ende), stichtage
            )
    return None


def _datum(wert: dt.datetime | dt.date | None) -> dt.date | None:
    return wert.date() if isinstance(wert, dt.datetime) else wert


def _zeitpunkt(wert: dt.date | None) -> dt.datetime | None:
    return None if wert is None else dt.datetime.combine(wert, dt.time.min)


def _mitglieder(
    stammdaten: pl.DataFrame,
    rollen: pl.DataFrame,
    dienstgrade: pl.DataFrame,
    qualifikationen: pl.DataFrame,
    auswertungstag: dt.date,
) -> dict[str, Mitglied]:
    mitglieder = {
        fn_id: Mitglied(geburtsdatum=_datum(geburtsdatum))
        for fn_id, geburtsdatum in stammdaten.select(
            "FEUERnetz-ID", "Geburtsdatum"
        ).iter_rows()
    }

    for fn_id, rolle, einheit, start, ende in (
        rollen.filter(
            pl.col("Rolle").is_in(settings.rollen_mitglieder),
            pl.col("Einheit").is_in(settings.einheiten_ignore).not_(),
            pl.col("Start").dt.date() <= auswertungstag,
        )
        .sort("Start", maintain_order=True)
        .select("FEUERnetz-ID", "Rolle", "Einheit", "Start", "Ende")
        .iter_rows()
    ):
        if fn_id in mitglieder:
            mitglieder[fn_id].mitgliedschaften.append(
                Mitgliedschaft(rolle, einheit, _datum(start), _datum(ende))
            )

    for fn_id, dienstgrad, ernennung in (
        dienstgrade.filter(
            pl.col("Ernannt ab").dt.date() <= auswertungstag,
            pl.col("Urkundendatierung").dt.date() <= auswertungstag,
        )
        .sort("Ernannt ab", maintain_order=True)
        .select("FEUERnetz-ID", "Dienstgrad", "Ernannt ab")
        .iter_rows()
    ):
        if fn_id in mitglieder:
            mitglieder[fn_id].dienstgrad = dienstgrad
            mitglieder[fn_id].ernennung = _datum(ernennung)

    for fn_id, name, start in (
        qualifikationen.drop_nulls("Start")
        .select("FEUERnetz-ID", "Qualifikation", "Start")
        .iter_rows()
    ):
        if fn_id in mitglieder:
            lehrgaenge = mitglieder[fn_id].lehrgaenge
            lehrgaenge[name] = min(_datum(start), lehrgaenge.get(name, dt.date.max))

    return mitglieder


SCHEMA = {
    "FEUERnetz-ID": pl.String,
    "Dienstgrad Ernennung": pl.Datetime("us"),
    "Dienstgrad Letzte": pl.String,
    "Rolle": pl.String,
    "Einheit Aktuell": pl.String,
    "Einheit Aktuell Start": pl.Datetime("us"),
    "Abteilung": pl.String,
    "Ortsteil": pl.String,
    "Eintritt Feuerwehr": pl.Datetime("us"),
    "Dienstzeit": pl.Int64,
    "Dienstzeit Aktiv": pl.Int64,
    "Ehrung": pl.String,
    "Beförderung": pl.String,
    "Beförderungs Datum": pl.Datetime("us"),
}


def ermittle_vorschlaege(
    stammdaten: pl.DataFrame,
    rollen: pl.DataFrame,
    dienstgrade: pl.DataFrame,
    qualifikationen: pl.DataFrame,
    auswertungstag: dt.date,
    befoerderungsdatum: dt.date,
    jahreshauptversammlung: dt.date,
) -> pl.DataFrame:
    """Vorschläge und ihre Grundlagen, genau eine Zeile je Mitglied."""
    stichtage = Stichtage(
        _datum(auswertungstag),
        _datum(befoerderungsdatum),
        _datum(jahreshauptversammlung),
    )
    tag = stichtage.auswertungstag

    zeilen = []
    for fn_id, mitglied in _mitglieder(
        stammdaten, rollen, dienstgrade, qualifikationen, tag
    ).items():
        aktuell = mitglied.aktuelle_mitgliedschaft(tag)
        befoerderung, datum = befoerderungsvorschlag(mitglied, stichtage) or (
            None,
            None,
        )
        hat_rollen = bool(mitglied.mitgliedschaften)
        zeilen.append(
            (
                fn_id,
                _zeitpunkt(mitglied.ernennung),
                mitglied.dienstgrad,
                aktuell.rolle if aktuell else None,
                aktuell.einheit if aktuell else None,
                _zeitpunkt(aktuell.start) if aktuell else None,
                aktuell.abteilung if aktuell else None,
                aktuell.ortsteil if aktuell else None,
                _zeitpunkt(mitglied.mitgliedschaften[0].start) if hat_rollen else None,
                dienstzeit(mitglied, tag) if hat_rollen else None,
                dienstzeit_aktiv(mitglied, tag) if hat_rollen else None,
                ehrungsvorschlag(mitglied, tag),
                befoerderung,
                _zeitpunkt(datum),
            )
        )
    return pl.DataFrame(zeilen, schema=SCHEMA, orient="row")
