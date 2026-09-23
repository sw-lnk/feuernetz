import datetime as dt
import os
from functools import cached_property

import polars as pl

from src.logger import setup_logger
from src.settings import settings
from src.utils import datum_jahreshauptversammlung

logger = setup_logger(__name__)


class Personalauswertung:
    datums_format = settings.DATUM_FORMAT_TMJ  # "%d.%m.%Y"

    ortsteile = settings.ortsteile
    abteilungen = settings.abteilungen
    ehrung_verband = settings.ehrungen_verband
    ehrung_land = settings.ehrungen_land

    def __init__(
        self,
        datum_auswertung: dt.date,
        datum_befoerderung: dt.date | None = None,
        jahr_jahreshauptversammlung: int | None = None,
    ):
        self.datum_auswertung = dt.datetime.combine(
            date=datum_auswertung,
            time=dt.time.max,
        )
        self._datum_auswertung_min = dt.datetime.combine(
            date=self.datum_auswertung.date(), time=dt.time.min
        )

        self.erster_tag_jahr = dt.datetime(  # noqa: DTZ001
            year=self.datum_auswertung.year,
            month=1,
            day=1,
        )

        self.erster_tag_vorjahr = dt.datetime(  # noqa: DTZ001
            year=self.datum_auswertung.year - 1,
            month=1,
            day=1,
        )

        self.letzter_tag_folgejahr = dt.datetime(  # noqa: DTZ001
            year=self.datum_auswertung.year + 1,
            month=12,
            day=31,
        )

        self.jahr_jahreshauptversammlung = (
            jahr_jahreshauptversammlung
            if jahr_jahreshauptversammlung
            else self.datum_auswertung.year + 1
        )

        self.datum_jahreshauptversammlung = datum_jahreshauptversammlung(
            self.jahr_jahreshauptversammlung
        )

        self.datum_befoerderung = (
            datum_befoerderung
            if datum_befoerderung
            else self.datum_auswertung + dt.timedelta(days=1)
        )

        self.expr_ignore_feuernetz_ids = (
            pl.col("FEUERnetz-ID").is_in(settings.feuernetz_id_ignore).not_()
        )
        self.expr_start_le_datum_auswertung = pl.col("Start").le(self.datum_auswertung)
        self.expr_start_ge_erster_tag_jahr = pl.col("Start").ge(self.erster_tag_jahr)
        self.expr_ende_le_datum_auswertung = pl.col("Ende").le(self.datum_auswertung)
        self.expr_ende_ge_erster_tag_jahr = pl.col("Ende").ge(self.erster_tag_jahr)

    @cached_property
    def df_stammdaten(self):
        return pl.read_csv(
            os.path.join(settings.ORDNER_EINGABE, "Personalliste.csv"),
            separator=";",
            encoding="iso-8859-1",
            schema_overrides={
                "Geburtsdatum": pl.Datetime,
                "Angelegt am": pl.Datetime,
            },
            ignore_errors=True,
        ).filter(self.expr_ignore_feuernetz_ids)

    @cached_property
    def df_dienstgrade(self):
        return pl.read_excel(
            os.path.join(
                settings.ORDNER_EINGABE, "Personal - Beförderungshistorie.xlsx"
            ),
            schema_overrides={
                "Namenordnung": pl.String,
                "Ernannt ab": pl.Datetime,
                "Urkundendatierung": pl.Datetime,
            },
        ).filter(self.expr_ignore_feuernetz_ids)

    def lese_rollen(self) -> pl.DataFrame:
        return pl.read_excel(
            os.path.join(settings.ORDNER_EINGABE, "Personal - Rollenauswertung.xlsx"),
            schema_overrides={
                "Start": pl.Datetime,
                "Ende": pl.Datetime,
                "Dienstgrad bei Ernennung": pl.String,
                "Dienstgrad bei Austritt": pl.String,
            },
        ).filter(self.expr_ignore_feuernetz_ids)

    @cached_property
    def df_rollen(self):
        return (
            self.lese_rollen()
            .join(
                self.df_stammdaten.select(["FEUERnetz-ID", "Geburtsdatum"]),
                on="FEUERnetz-ID",
                how="left",
            )
            .filter(
                self.expr_start_le_datum_auswertung,
                pl.col("Rolle").is_in(settings.rollen_mitglieder),
                pl.col("Einheit").is_in(settings.einheiten_ignore).not_(),
                self.expr_ignore_feuernetz_ids,
            )
            .with_columns(pl.col("Einheit").str.split(" ").alias("einheit_parts"))
            .with_columns(
                pl.col("einheit_parts").list.first().alias("Abteilung"),
                pl.col("einheit_parts").list.last().alias("Ortsteil"),
            )
            .with_columns(
                pl.when(pl.col("Abteilung") == "Einheit")
                .then(pl.lit("Einsatzabteilung"))
                .otherwise(pl.col("Abteilung"))
                .alias("Abteilung")
            )
            .sort(by="Start")
            .drop(["einheit_parts"])
        )

    @cached_property
    def df_qualifikationen(self):
        return pl.read_excel(
            os.path.join(
                settings.ORDNER_EINGABE, "Personal - Qualifikationsexport.xlsx"
            ),
            schema_overrides={
                "Namenordnung": pl.String,
                "Start": pl.Datetime,
                "Ende": pl.Datetime,
            },
        ).filter(self.expr_ignore_feuernetz_ids)

    def rollen_gruppiert(self):
        return (
            self.df_rollen.with_columns(
                pl.col("Ende").fill_null(self._datum_auswertung_min),
            )
            .with_columns(
                pl.col("Ende").shift().over("FEUERnetz-ID").alias("Ende Prev"),
                pl.datetime(
                    year=pl.col("Geburtsdatum").dt.year() + 10,
                    month=pl.col("Geburtsdatum").dt.month(),
                    day=pl.col("Geburtsdatum").dt.day(),
                ).alias("Start Aktiv"),
                pl.datetime(
                    year=pl.col("Geburtsdatum").dt.year() + 67,
                    month=pl.col("Geburtsdatum").dt.month(),
                    day=pl.col("Geburtsdatum").dt.day(),
                )
                .dt.offset_by(by="-1d")
                .alias("Ende Aktiv"),
            )
            # Dienstzeit gesamt
            .with_columns(
                pl.when(pl.col("Start") < pl.col("Ende Prev"))
                .then(pl.col("Ende Prev"))
                .otherwise(pl.col("Start"))
                .alias("Start_")
            )
            .with_columns((pl.col("Ende") - pl.col("Start_")).alias("Dienstzeit"))
            # Aktive Dienstzeit
            .with_columns(
                pl.when(pl.col("Start_") < pl.col("Start Aktiv"))
                .then(pl.col("Start Aktiv"))
                .otherwise(pl.col("Start_"))
                .alias("Start Aktiv_"),
                pl.when(pl.col("Ende") > pl.col("Ende Aktiv"))
                .then(pl.col("Ende Aktiv"))
                .otherwise(pl.col("Ende"))
                .alias("Ende Aktiv_"),
            )
            .with_columns(
                (pl.col("Ende Aktiv_") - pl.col("Start Aktiv_")).alias(
                    "Dienstzeit Aktiv"
                )
            )
            .with_columns(
                pl.when(pl.col("Dienstzeit Aktiv").lt(pl.duration(days=0)))
                .then(pl.duration(days=0))
                .otherwise(pl.col("Dienstzeit Aktiv"))
            )
            .group_by("FEUERnetz-ID")
            .agg(
                pl.col("Rolle")
                .filter(
                    pl.col("Einheit").str.starts_with("Extern").not_(),
                    pl.col("Ende").ge(self._datum_auswertung_min)
                    | pl.col("Ende").is_null(),
                )
                .first()
                .alias("Rolle"),
                pl.col("Einheit")
                .filter(
                    pl.col("Einheit").str.starts_with("Extern").not_(),
                    pl.col("Ende").ge(self._datum_auswertung_min),
                )
                .first()
                .alias("Einheit Aktuell"),
                pl.col("Start").max().alias("Einheit Aktuell Start"),
                pl.col("Start").first().alias("Eintritt Feuerwehr"),
                pl.col("Dienstzeit").sum(),
                pl.col("Dienstzeit Aktiv").sum(),
            )
            .select(
                [
                    "FEUERnetz-ID",
                    "Rolle",
                    "Einheit Aktuell",
                    "Einheit Aktuell Start",
                    "Eintritt Feuerwehr",
                    "Dienstzeit",
                    "Dienstzeit Aktiv",
                ]
            )
        )

    @cached_property
    def personalbewegung(self) -> pl.DataFrame:
        return (
            self.df_rollen.filter(
                pl.col("Rolle").str.to_lowercase().str.contains("mitglied"),
                # pl.col("Einheit").str.starts_with("Externe").not_(),
            )
            .sort(by="Start")
            .with_columns(
                pl.col("Einheit").shift().over("FEUERnetz-ID").alias("Einheit Prev"),
                pl.col("Einheit").shift(-1).over("FEUERnetz-ID").alias("Einheit Folge"),
            )
            .with_columns(
                pl.when(
                    pl.col("Ende").is_null(),
                    self.expr_start_ge_erster_tag_jahr,
                    self.expr_start_le_datum_auswertung,
                    pl.col("Einheit Prev").is_null(),
                )
                .then(pl.lit("Neuaufnahme"))
                .when(
                    self.expr_start_ge_erster_tag_jahr,
                    self.expr_start_le_datum_auswertung,
                    self.expr_ende_ge_erster_tag_jahr,
                    self.expr_ende_le_datum_auswertung,
                    pl.col("Einheit Prev").is_null(),
                    pl.col("Einheit Folge").is_null(),
                )
                .then(pl.lit("Aufnahme und Austritt in einem Jahr"))
                .when(
                    self.expr_ende_ge_erster_tag_jahr,
                    self.expr_ende_le_datum_auswertung,
                    pl.col("Einheit Folge").is_null(),
                )
                .then(pl.lit("Ausgetreten"))
                .when(
                    self.expr_start_ge_erster_tag_jahr,
                    self.expr_start_le_datum_auswertung,
                    pl.col("Einheit Prev").str.starts_with("Unterstützungseinheit"),
                )
                .then(pl.lit("Unterstützungabteilung -> Einsatzabteilung"))
                .when(
                    self.expr_start_ge_erster_tag_jahr,
                    self.expr_start_le_datum_auswertung,
                    pl.col("Einheit Prev").str.starts_with("Jugend"),
                )
                .then(pl.lit("Jugendfeuerwehr -> Einsatzabteilung"))
                .when(
                    self.expr_start_ge_erster_tag_jahr,
                    self.expr_start_le_datum_auswertung,
                    pl.col("Einheit Prev").str.starts_with("Einheit"),
                    pl.col("Einheit").str.starts_with("Unterstützungseinheit"),
                )
                .then(pl.lit("Einsatzabteilung -> Unterstützungseinheit"))
                .when(
                    self.expr_start_ge_erster_tag_jahr,
                    self.expr_start_le_datum_auswertung,
                    pl.col("Einheit Prev").str.starts_with("Kinderfeuerwehr"),
                    pl.col("Einheit").str.starts_with("Jugendfeuerwehr"),
                )
                .then(pl.lit("Kinderfeuerwehr -> Jugendfeuerwehr"))
                .when(
                    self.expr_ende_ge_erster_tag_jahr,
                    self.expr_ende_le_datum_auswertung,
                    pl.col("Einheit Folge").str.starts_with("Ehrenabteilung"),
                    pl.col("Einheit").str.starts_with("Einsatzabteilung"),
                )
                .then(pl.lit("Einsatzabteilung -> Ehrenabteilung"))
                .when(
                    self.expr_ende_ge_erster_tag_jahr,
                    self.expr_ende_le_datum_auswertung,
                    pl.col("Einheit Folge").str.starts_with("Ehrenabteilung"),
                    pl.col("Einheit").str.starts_with("Unterstützungseinheit"),
                )
                .then(pl.lit("Unterstützungseinheit -> Ehrenabteilung"))
                # .otherwise(pl.lit("Personalbewegung"))
                .alias("Personalbewegung")
            )
            .filter(
                pl.col("Personalbewegung").is_not_null(),
            )
            .select(
                ["FEUERnetz-ID", "Personalbewegung", "Einheit Prev", "Einheit Folge"]
            )
        )

    def dienstgrad_gruppiert(self):
        # Dienstgrade filtern und nach FEUERnetz-ID gruppieren: Ernennungs- / Beförderungsdatum
        return (
            self.df_dienstgrade.sort("Ernannt ab")
            .filter(
                pl.col("Ernannt ab").le(self.datum_auswertung),
                pl.col("Urkundendatierung").le(self.datum_auswertung),
            )
            .group_by("FEUERnetz-ID")
            .agg(
                pl.col("Ernannt ab").last().alias("Dienstgrad Ernennung"),
                pl.col("Dienstgrad").last().alias("Dienstgrad Letzte"),
            )
        )

    def qualifikationen_pivot(self) -> pl.DataFrame:
        return self.df_qualifikationen.pivot(
            values="Start",
            index="FEUERnetz-ID",
            on="Qualifikation",
            aggregate_function="min",
        ).select(
            [
                "FEUERnetz-ID",
                "Truppmann",
                "Truppführer",
                "Gruppenführer",
                "Zugführer",
                "Verbandsführer",
                "Verbandsführer Stabsarbeit",
                "Leiter einer Feuerwehr",
                "Atemschutztauglichkeit (AGT)",
                "G26.3",
                "ABC-Einsatz",
                "C",
                "CE",
                "C1",
                "C1E",
            ]
        )

    @cached_property
    def personalauswertung(self):
        return (
            self.df_stammdaten.join(
                self.dienstgrad_gruppiert(), on="FEUERnetz-ID", how="left"
            )
            .join(
                self.personalbewegung,
                on="FEUERnetz-ID",
                how="left",
            )
            .join(
                self.rollen_gruppiert(),
                on="FEUERnetz-ID",
                how="left",
            )
            # Einsatzfunktionen und Lehrgänge nach FwDV2
            # Atemschutztauglichkeitsuntersuchung
            # Führerscheine
            .join(
                self.qualifikationen_pivot(),
                on="FEUERnetz-ID",
                how="left",
            )
            .with_columns(
                # Geschlecht anzeigen
                pl.when(pl.col("Anrede").eq("Herr"))
                .then(pl.lit("M"))
                .when(pl.col("Anrede").eq("Frau"))
                .then(pl.lit("W"))
                .otherwise(None)
                .alias("Geschlecht"),
                # Alter in Jahren ermitteln
                pl.when(
                    pl.date(
                        pl.col("Geburtsdatum").dt.year(),
                        self.datum_auswertung.month,
                        self.datum_auswertung.day,
                    )
                    >= pl.col("Geburtsdatum")
                )
                .then(self.datum_auswertung.year - pl.col("Geburtsdatum").dt.year())
                .otherwise(
                    self.datum_auswertung.year - pl.col("Geburtsdatum").dt.year() - 1
                )
                .alias("Alter"),
                # Aktuelle Abteilung
                pl.when(pl.col("Einheit Aktuell").str.starts_with("Einheit"))
                .then(pl.lit("Einsatzabteilung"))
                .otherwise(pl.col("Einheit Aktuell").str.split(by=" ").list.first())
                .alias("Abteilung"),
            )
            .with_columns(
                # Altersgruppe ermitteln
                pl.when(pl.col("Einheit").str.len_chars().eq(0))
                .then(None)
                .when(pl.col("Alter").lt(6))
                .then(pl.lit("> 6"))
                .when(pl.col("Alter").lt(10))
                .then(pl.lit("6 - 9"))
                .when(pl.col("Alter").lt(18))
                .then(pl.lit("10 - 17"))
                .when(pl.col("Alter").lt(28))
                .then(pl.lit("18 - 27"))
                .when(pl.col("Alter").lt(38))
                .then(pl.lit("28 - 37"))
                .when(pl.col("Alter").lt(48))
                .then(pl.lit("38 - 47"))
                .when(pl.col("Alter").lt(58))
                .then(pl.lit("48 - 57"))
                .when(pl.col("Alter").lt(68))
                .then(pl.lit("58 - 67"))
                .otherwise(pl.lit("> 67"))
                .alias("Altersgruppe"),
                # Im aktiven Dienst?
                pl.when(pl.col("Einheit Aktuell").eq(""))
                .then(None)
                .when(pl.col("Rolle").str.starts_with("Mitglied").not_())
                .then(False)
                .when(pl.col("Alter").ge(67))
                .then(False)
                .when(pl.col("Alter").lt(10))
                .then(False)
                .when(pl.col("Abteilung").str.contains("Ehren"))
                .then(False)
                .otherwise(True)
                .alias("Aktiver Dienst"),
                # Ehrungen ermitteln
                pl.when(pl.col("Einheit Aktuell").eq(""))
                .then(None)
                .when(
                    pl.col("Alter").ge(10),
                    pl.col("Alter").lt(67),
                    pl.col("Abteilung").str.contains("Ehren").not_(),
                    pl.col("Rolle").str.starts_with("Mitglied"),
                    (pl.col("Dienstzeit Aktiv").dt.total_days() / 365.25)
                    .cast(int)
                    .is_in(self.ehrung_land),
                )
                .then(
                    pl.format(
                        "Land - {} Jahre",
                        (pl.col("Dienstzeit Aktiv").dt.total_days() / 365.25).cast(int),
                    )
                )
                .when(
                    pl.col("Rolle").str.starts_with("Mitglied"),
                    (pl.col("Dienstzeit").dt.total_days() / 365.25)
                    .cast(int)
                    .is_in(self.ehrung_verband),
                )
                .then(
                    pl.format(
                        "Verband - {} Jahre",
                        (pl.col("Dienstzeit").dt.total_days() / 365.25).cast(int),
                    )
                )
                .otherwise(None)
                .alias("Ehrung"),
                # Dienstzeit von Tage in Jahre umrechnen
                (pl.col("Dienstzeit").dt.total_days() / 365.25)
                .cast(int)
                .alias("Dienstzeit"),
                (pl.col("Dienstzeit Aktiv").dt.total_days() / 365.25)
                .cast(int)
                .alias("Dienstzeit Aktiv"),
                # Mitglied in der Einsatzabteilung
                pl.col("Abteilung").eq("Einsatzabteilung").alias("Einsatzabteilung"),
            )
            .with_columns(
                # Organisatorische Abteilung ermitteln
                pl.col("Abteilung").fill_null(
                    pl.col("Einheit (lang)")
                    .str.split(by=" ")
                    .list.first()
                    .str.replace("Einheit", "Einsatzabteilung")
                )
            )
        )

    def befoerderung_ermitteln(self):
        # Beförderungen ermitteln
        return (
            self.personalauswertung.filter(
                pl.col("Abteilung").eq("Einsatzabteilung")
                | pl.col("Abteilung").eq("Unterstützungseinheit"),
                pl.col("Rolle").str.starts_with("Mitglied"),
                pl.col("Dienstgrad Letzte").is_null()
                | pl.col("Dienstgrad Letzte")
                .is_in(["Stadtbrandinspektor", "Stadtbrandinspektorin"])
                .not_(),
            )
            .with_columns(
                ## Übertritt von der Jugendfeuerwehr in die Einsatzabteilung -> Feuerwehrmann / -frau
                pl.when(
                    pl.col("Dienstgrad Letzte").is_null(),
                    pl.col("Einheit Prev").str.contains("Jugendfeuerwehr"),
                )
                .then(pl.lit("FFr / FM"))
                ## Bei Neuaufnahme und Mitgliedschaft von 6 Monaten -> Feuerwehrmann / -frau
                ## Anwärter und Mitgliedschaft von 6 Monaten -> Feuerwehrmann / -frau
                .when(
                    pl.col("Dienstgrad Letzte").is_null()
                    | pl.col("Dienstgrad Letzte").str.ends_with("Anwärter"),
                    pl.col("Einheit Aktuell Start")
                    .dt.offset_by("6mo")
                    .le(self.datum_jahreshauptversammlung)
                    | pl.col("Dienstgrad Ernennung")
                    .dt.offset_by("6mo")
                    .le(self.datum_jahreshauptversammlung),
                )
                .then(pl.lit("FFr / FM"))
                ## Wenn sonst kein Dienstgrad vergeben ist
                .when(
                    pl.col("Dienstgrad Letzte").is_null(),
                )
                .then(pl.lit("FFrA / FMA"))
                ## Führungskräfte inkl. Lehrgang
                ### Beförderung zum Stadtbrandinspektor
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").ne("Stadtbrandinspektor"),
                    pl.col("Dienstgrad Letzte").ne("Stadtbrandinspektorin"),
                    pl.col("Verbandsführer Stabsarbeit").le(self.datum_befoerderung),
                    pl.col("Leiter einer Feuerwehr").le(self.datum_befoerderung),
                )
                .then(pl.lit("StBI"))
                ### Beförderung zum Brandoberinspektor
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").is_in(
                        [
                            "Brandinspektor",
                            "Brandinspektorin",
                            "Brandmeister",
                            "Brandmeisterin",
                            "Oberbrandmeister",
                            "Oberbrandmeisterin",
                            "Hauptbrandmeister",
                            "Hauptbrandmeisterin",
                        ]
                    ),
                    pl.col("Verbandsführer").le(self.datum_befoerderung),
                )
                .then(pl.lit("BOI"))
                ### Beförderung zum Brandinspektor
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").is_in(
                        [
                            "Oberbrandmeister",
                            "Oberbrandmeisterin",
                            "Hauptbrandmeister",
                            "Hauptbrandmeisterin",
                        ]
                    ),
                    # pl.col('Dienstgrad FF').is_in(["OBM", "HBM"]),
                    pl.col("Zugführer").le(self.datum_befoerderung),
                )
                .then(pl.lit("BI"))
                ### Beförderung vom Oberfeuerwehrmann zum Brandmeister
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").is_in(
                        ["Oberfeuerwehrmann", "Oberfeuerwehrfrau"]
                    ),
                    # pl.col('Dienstgrad FF').is_in(["OFFr", "OFM"]),
                    pl.col("Dienstgrad Ernennung")
                    .dt.offset_by("1y")
                    .le(self.datum_befoerderung),
                    pl.col("Gruppenführer").le(self.datum_befoerderung),
                )
                .then(pl.lit("BM"))
                ### Beförderung zum Brandmeister
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").is_in(
                        [
                            "Oberfeuerwehrmann",
                            "Oberfeuerwehrfrau",
                            "Hauptfeuerwehrmann",
                            "Hauptfeuerwehrfrau",
                            "Unterbrandmeister",
                            "Unterbrandmeisterin",
                        ]
                    ),
                    pl.col("Gruppenführer").le(self.datum_befoerderung),
                )
                .then(pl.lit("BM"))
                ### Beförderung vom Hauptfeuerwehrmann zum Unterbrandmeister
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").is_in(
                        ["Hauptfeuerwehrmann", "Hauptfeuerwehrfrau"]
                    ),
                    pl.col("Truppführer").le(self.datum_befoerderung),
                )
                .then(pl.lit("UBM"))
                ### Beförderung vom Oberfeuerwehrmann zum Unterbrandmeister
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").is_in(
                        ["Oberfeuerwehrmann", "Oberfeuerwehrfrau"]
                    ),
                    pl.col("Dienstgrad Ernennung")
                    .dt.offset_by("1y")
                    .le(self.datum_befoerderung),
                    pl.col("Truppführer").le(self.datum_befoerderung),
                )
                .then(pl.lit("UBM"))
                ## Beförderung mit entsprechender Dienstzeit
                ### Beförderung vom Feuerwehrmann zum Oberfeuerwehrmann
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").is_in(
                        ["Feuerwehrmann", "Feuerwehrfrau"]
                    ),
                    pl.col("Truppmann").le(self.datum_befoerderung),
                    pl.col("Dienstgrad Ernennung")
                    .dt.offset_by("2y")
                    .le(self.datum_befoerderung),
                )
                .then(pl.lit("OFFr / OFM"))
                ### Beförderung vom Oberfeuerwehrmann zum Hauptfeuerwehrmann
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").is_in(
                        ["Oberfeuerwehrmann", "Oberfeuerwehrfrau"]
                    ),
                    # pl.col('Dienstgrad FF').is_in(["OFFr", "OFM"]),
                    pl.col("Dienstgrad Ernennung")
                    .dt.offset_by("5y")
                    .le(self.datum_befoerderung),
                )
                .then(pl.lit("HFFr / HFM"))
                ### Beförderung vom Brandmeister zum Oberbrandmeister
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad FF").eq("BM"),
                    pl.col("Dienstgrad Ernennung")
                    .dt.offset_by("2y")
                    .le(self.datum_befoerderung),
                )
                .then(pl.lit("OBM"))
                ### Beförderung vom Oberbrandmeister zum Hauptbrandmeister
                .when(
                    pl.col("Abteilung").eq("Einsatzabteilung"),
                    pl.col("Dienstgrad Letzte").is_in(
                        ["Brandmeister", "Brandmeisterin"]
                    ),
                    # pl.col('Dienstgrad FF').eq('OBM'),
                    pl.col("Dienstgrad Ernennung")
                    .dt.offset_by("5y")
                    .le(self.datum_befoerderung),
                )
                .then(pl.lit("HBM"))
                .alias("Beförderung")
            )
            .with_columns(
                # Beförderungsdatum ermitteln
                pl.when(
                    pl.col("Beförderung").is_null(),
                )
                .then(None)
                # Beförderung zum Brandmeister -> Beförderungsdatum entspricht Abschlussdatum Lehrgang Gruppenführer-Basis
                .when(pl.col("Beförderung").eq("BM"))
                .then(pl.col("Gruppenführer"))
                # Beförderung vom Anwärter zum Feuerwehrmann -> Beförderungsdatum entspricht Eintrittsdatum plus 6 Monate
                .when(
                    pl.col("Beförderung").eq("FFr / FM"),
                    pl.col("Dienstgrad Letzte").str.contains("Anwärter"),
                )
                .then(pl.col("Dienstgrad Ernennung").dt.offset_by("6mo"))
                .when(
                    pl.col("Beförderung").eq("FFr / FM"),
                    pl.col("Personalbewegung").eq("Neuaufnahme"),
                )
                .then(pl.col("Einheit Aktuell Start").dt.offset_by("6mo"))
                # Beförderung zum Feuerwehrmann bei Übertritt aus der Jugendfeuerwehr
                .when(
                    pl.col("Beförderung").eq("FFr / FM"),
                    pl.col("Einheit Prev").str.contains("Jugendfeuerwehr"),
                )
                .then(pl.col("Geburtsdatum").dt.offset_by("18y"))
                # Alle anderen Beförderungen auf 'datum_befoerderung' setzen
                .otherwise(
                    pl.datetime(
                        year=self.datum_befoerderung.year,
                        month=self.datum_befoerderung.month,
                        day=self.datum_befoerderung.day,
                    )
                )
                .alias("Beförderungs Datum")
            )
            .filter(pl.col("Beförderung").is_not_null())
            .select(
                [
                    "FEUERnetz-ID",
                    "Nachname",
                    "Vorname",
                    "Beförderung",
                    "Beförderungs Datum",
                ]
            )
        )

    def personalauswertung_inkl_befoerderung(self):
        return self.personalauswertung.join(
            self.befoerderung_ermitteln(),
            on=["FEUERnetz-ID", "Vorname", "Nachname"],
            how="left",
        )

    def schreibe_personaldaten(self) -> None:
        self.df_rollen.unique("FEUERnetz-ID", keep="first").group_by(
            ["Ortsteil", "Abteilung"]
        ).agg(pl.col("FEUERnetz-ID").count()).write_csv(
            os.path.join(
                settings.ORDNER_AUSGABE,
                f"personal_ges_uni_pivot_{self.datum_auswertung.strftime('%Y%m%d')}.csv",
            )
        )

        self.df_rollen.group_by(["Ortsteil", "Abteilung"]).agg(
            pl.col("FEUERnetz-ID").count()
        ).write_csv(
            os.path.join(
                settings.ORDNER_AUSGABE,
                f"personal_ges_pivot_{self.datum_auswertung.strftime('%Y%m%d')}.csv",
            )
        )

        self.personalauswertung_inkl_befoerderung().write_csv(
            os.path.join(
                settings.ORDNER_AUSGABE,
                f"personal_{self.datum_auswertung.strftime('%Y%m%d')}.csv",
            )
        )

        self.befoerderung_ermitteln().write_csv(
            os.path.join(
                settings.ORDNER_AUSGABE,
                f"personal_befoerderung_{self.jahr_jahreshauptversammlung}.csv",
            )
        )
