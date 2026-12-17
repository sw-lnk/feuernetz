import datetime as dt
import os
from functools import cached_property

import polars as pl

from src.logger import setup_logger
from src.settings import settings
from src.utils import datum_jahreshauptversammlung
from src.vorschlaege import ermittle_vorschlaege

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

    @cached_property
    def vorschlaege(self) -> pl.DataFrame:
        """Beförderungs- und Ehrungsvorschläge, eine Zeile je Mitglied."""
        return ermittle_vorschlaege(
            stammdaten=self.df_stammdaten,
            rollen=self.lese_rollen(),
            dienstgrade=self.df_dienstgrade,
            qualifikationen=self.df_qualifikationen,
            auswertungstag=self.datum_auswertung,
            befoerderungsdatum=self.datum_befoerderung,
            jahreshauptversammlung=self.datum_jahreshauptversammlung,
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
                self.vorschlaege.select(
                    "FEUERnetz-ID", "Dienstgrad Ernennung", "Dienstgrad Letzte"
                ),
                on="FEUERnetz-ID",
                how="left",
            )
            .join(
                self.personalbewegung,
                on="FEUERnetz-ID",
                how="left",
            )
            .join(
                self.vorschlaege.select(
                    "FEUERnetz-ID",
                    "Rolle",
                    "Einheit Aktuell",
                    "Einheit Aktuell Start",
                    "Eintritt Feuerwehr",
                    "Dienstzeit",
                    "Dienstzeit Aktiv",
                    pl.col("Ehrung").alias("Ehrungsvorschlag"),
                ),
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
                pl.col("Ehrungsvorschlag").alias("Ehrung"),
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
            .drop("Ehrungsvorschlag")
        )

    def befoerderung_ermitteln(self):
        return (
            self.df_stammdaten.select("FEUERnetz-ID", "Nachname", "Vorname")
            .join(self.vorschlaege, on="FEUERnetz-ID", how="inner")
            .filter(pl.col("Beförderung").is_not_null())
            .select(
                "FEUERnetz-ID",
                "Nachname",
                "Vorname",
                "Beförderung",
                "Beförderungs Datum",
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

    def schreibe_jahresbericht(self) -> None:
        """Schreibe die CSV-Dateien für Beförderungen und Ehrungen."""
        df = self.df_stammdaten.join(
            self.vorschlaege, on="FEUERnetz-ID", how="left"
        ).filter(pl.col("Rolle").is_not_null())
        jahr = self.datum_befoerderung.year

        df.filter(pl.col("Beförderung").is_not_null()).select(
            "FEUERnetz-ID",
            "Nachname",
            "Vorname",
            "Ortsteil",
            "Abteilung",
            "Dienstgrad Letzte",
            "Beförderung",
            "Beförderungs Datum",
        ).write_csv(os.path.join(settings.ORDNER_AUSGABE, f"befoerderungen_{jahr}.csv"))

        df.filter(pl.col("Ehrung").is_not_null()).select(
            "FEUERnetz-ID",
            "Anrede",
            "Nachname",
            "Vorname",
            "Ortsteil",
            "Abteilung",
            "Dienstgrad FF",
            "Beförderung",
            "Geburtsdatum",
            "Eintritt Feuerwehr",
            "Ehrung",
        ).write_csv(os.path.join(settings.ORDNER_AUSGABE, f"ehrungen_{jahr}.csv"))

        dienstgrade = {
            "FFrA / FMA": "FMA",
            "FFr / FM": "FM",
            "OFFr / OFM": "OFM",
            "HFFr / HFM": "HFM",
            "UBM": "UBM",
            "BM": "BM",
            "OBM": "OBM",
            "HBM": "HBM",
            "BI": "BI",
            "BOI": "BOI",
            "StBI": "StBI",
        }
        listen = [
            (pl.col("Beförderung").eq(vorschlag), dateiname)
            for vorschlag, dateiname in dienstgrade.items()
        ] + [
            (pl.col("Ehrung").eq(f"{art} - {jahre} Jahre"), f"{art}-{jahre}Jahre")
            for art, stufen in (
                ("Verband", self.ehrung_verband),
                ("Land", self.ehrung_land),
            )
            for jahre in stufen
        ]
        for bedingung, dateiname in listen:
            df.filter(bedingung).select("Nachname", "Vorname", "Ortsteil").write_csv(
                os.path.join(
                    settings.ORDNER_AUSGABE,
                    settings.ORDNER_JAHRESBERICHT,
                    f"{dateiname}.csv",
                )
            )
