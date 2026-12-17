import datetime as dt
import json
import os
import pathlib
import subprocess

import polars as pl
import seaborn as sns
from matplotlib import pyplot as plt

from src.logger import setup_logger
from src.settings import settings

logger = setup_logger(__name__)


class Einsatzauswertung:
    datums_format = settings.DATUM_FORMAT_TMJ  # "%d.%m.%Y"
    postleitzahlen = settings.postleitzahlen

    def __init__(
        self,
        datum_auswertung_start: dt.date,
        datum_auswertung_ende: dt.date,
    ):
        self.datum_auswertung_start: dt.date = min(
            [datum_auswertung_start, datum_auswertung_ende]
        )
        self.datum_auswertung_ende: dt.date = max(
            [datum_auswertung_start, datum_auswertung_ende]
        )

    def schreibe_datum_auswertung(self) -> None:
        """Schreiben der Datumswerte in eine .json-Datei"""
        data = {
            "datum_auswertung_start": self.datum_auswertung_start.strftime(
                settings.DATUM_FORMAT_TMJ
            ),
            "datum_auswertung_ende": self.datum_auswertung_ende.strftime(
                settings.DATUM_FORMAT_TMJ
            ),
        }

        # Save dictionary to JSON file with indentation and sorted keys
        with open(
            os.path.join(settings.ORDNER_AUSGABE, settings.daten_auswertung_einsatz),
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(data, file, indent=4, sort_keys=True, ensure_ascii=False)

    def lese_einsatz_grunddaten(self) -> pl.DataFrame:
        """Lese Einsatzgrunddaten"""
        df = pl.read_csv(
            os.path.join(settings.ORDNER_EINGABE, settings.einsatz_grunddaten),
            separator=";",
            encoding="iso-8859-1",
        )
        df = df.with_columns(
            [
                pl.col("Beginn").str.to_datetime(settings.DATUM_FORMAT_TMJ_Zeit_Sek),
                pl.col("Ende").str.to_datetime(settings.DATUM_FORMAT_TMJ_Zeit_Sek),
            ]
        )

        df = df.filter(
            pl.col("Beginn").ge(self.datum_auswertung_start),
            pl.col("Beginn").dt.date().le(self.datum_auswertung_ende),
        )

        return df

    def einsatz_grunddaten(self) -> pl.DataFrame:
        return self.lese_einsatz_grunddaten().with_columns(
            pl.when(pl.col("Einsatzkategorie").is_in(settings.stichworte_brand))
            .then(pl.lit("Brand"))
            .when(pl.col("Einsatzkategorie").is_in(settings.stichworte_th))
            .then(pl.lit("Tech. Hilfe"))
            .when(pl.col("Einsatzkategorie").is_in(settings.stichworte_cbrn))
            .then(pl.lit("CBRN"))
            .when(pl.col("Einsatzkategorie").is_in(settings.stichworte_fehlalarm))
            .then(pl.lit("Fehlalarm"))
            .when(pl.col("Einsatzkategorie").is_in(settings.stichworte_sonstige))
            .then(pl.lit("Sonstiges"))
            .otherwise(None)
            .alias("Kategorie"),
            pl.col("Beginn").dt.month().alias("Monat"),
            pl.col("Beginn").dt.strftime("%b").alias("Monat_"),
            pl.col("Beginn").dt.year().alias("Jahr"),
        )

    def lese_einsatz_details(self) -> pl.DataFrame:
        df = pl.read_excel(
            os.path.join(settings.ORDNER_EINGABE, settings.einsatz_details),
            engine="xlsx2csv",
        )
        df = df.with_columns(
            [
                pl.col("Beginn").str.to_datetime(settings.DATUM_FORMAT_JMT_Zeit_Sek),
                pl.col("Alarm").str.to_datetime(settings.DATUM_FORMAT_JMT_Zeit_Sek),
            ]
        )

        df = df.filter(
            pl.col("Beginn").ge(self.datum_auswertung_start),
            pl.col("Beginn").dt.date().le(self.datum_auswertung_ende),
        )

        df = df.with_columns(
            [
                pl.col("Ausruecken S3").str.to_datetime(
                    settings.DATUM_FORMAT_JMT_Zeit_Sek
                ),
                pl.col("Eintreffen S4").str.to_datetime(
                    settings.DATUM_FORMAT_JMT_Zeit_Sek
                ),
                pl.col("Ende S2").str.to_datetime(settings.DATUM_FORMAT_JMT_Zeit_Sek),
            ]
        )
        df = df.with_columns(
            [
                pl.col("VF").cast(int).replace(0, None),
                pl.col("ZF").cast(int).replace(0, None),
                pl.col("GF").cast(int).replace(0, None),
                pl.col("FM (SB)").cast(int).replace(0, None),
                pl.col("davon AGT").cast(int).replace(0, None),
                (pl.col("Diff. Alarm-S3 Sek.") / 60).alias("Diff. Alarm-S3 Min."),
                (pl.col("Diff. S3-S4 Sek.") / 60).alias("Diff. S3-S4 Min."),
                (
                    (pl.col("Ende S2") - pl.col("Alarm")).dt.total_seconds() / 60 / 60
                ).alias("Gesamtdauer"),
                pl.col("Einheit").str.split(" ").list.last().alias("Ortsteil"),
            ]
        )

        return df

    def einsatz_details(self) -> pl.DataFrame:
        return self.lese_einsatz_details()

    def schreibe_einsatz_details_csv(self) -> None:
        df_grund = self.lese_einsatz_grunddaten()
        df = self.einsatz_details().filter(
            pl.col("Einsatznummer").is_in(
                df_grund.select("Einsatznummer").to_series().to_list()
            ),
        )
        df.write_csv(
            os.path.join(settings.ORDNER_AUSGABE, "einsatzdetails.csv"),
            decimal_comma=True,
        )

    def schreibe_daten_bericht(self) -> None:
        """Schreibe Daten für Berichte in Ausgabe-Ordner."""
        date_str_format = settings.DATUM_FORMAT_TMJ_Zeit  # "%d.%m.%Y %H:%M"

        df_details = self.einsatz_details()

        col_selection = [
            "Einsatznummer",
            "Fahrzeug",
            "Stichwort",
            "Alarm",
            "Diff. Alarm-S3 Min.",
            "Ausruecken S3",
            "Diff. S3-S4 Min.",
            "Eintreffen S4",
            "Ende S2",
            "Gesamtdauer",
        ]

        (
            df_details.select(col_selection)
            .with_columns(
                pl.col("Fahrzeug").str.replace("FL.HMM.", ""),
                pl.col("Alarm").dt.strftime(format=date_str_format),
                pl.col("Ausruecken S3").dt.strftime(format=date_str_format),
                pl.col("Eintreffen S4").dt.strftime(format=date_str_format),
                pl.col("Ende S2").dt.strftime(format=date_str_format),
                pl.selectors.float().round(1),
            )
            .rename({"Einsatznummer": "ID", "Gesamtdauer": "Dauer ges. Stunden"})
            .write_csv(
                file=os.path.join(settings.ORDNER_AUSGABE, "statuszeiten_gesamt.csv")
            )
        )

        for einheit in settings.einheiten:
            einheit_text = einheit.replace(".", "_")
            (
                df_details.filter(pl.col("Fahrzeug").str.contains(einheit))
                .select(col_selection)
                .with_columns(
                    pl.col("Fahrzeug").str.replace("FL.HMM.", ""),
                    pl.col("Alarm").dt.strftime(format=date_str_format),
                    pl.col("Ausruecken S3").dt.strftime(format=date_str_format),
                    pl.col("Eintreffen S4").dt.strftime(format=date_str_format),
                    pl.col("Ende S2").dt.strftime(format=date_str_format),
                    pl.selectors.float().round(1),
                )
                .rename({"Einsatznummer": "ID", "Gesamtdauer": "Dauer ges. Stunden"})
                .write_csv(
                    os.path.join(
                        settings.ORDNER_AUSGABE, f"statuszeiten_{einheit_text}.csv"
                    ),
                    decimal_comma=True,
                )
            )

    def erstelle_berichte(self) -> None:
        """Erstelle Berichte zur Einsatzauswertung."""
        # reports = [
        #     "einsatzauswertung",
        #     "einsatzauswertung_le1",
        #     "einsatzauswertung_le2",
        #     "einsatzauswertung_le3",
        #     "einsatzauswertung_le4",
        #     "einsatzauswertung_le5",
        #     "einsatzauswertung_le6",
        # ]

        reports = [
            file.stem
            for file in pathlib.Path(settings.ORDNER_REPORT).iterdir()
            if file.is_file()
            and file.suffix == ".typ"
            and file.name.startswith("einsatzauswertung")
        ]
        print(reports)

        # TODO: Fortschrittsbalken anzeigen.
        for report in reports:
            try:
                subprocess.run(
                    [
                        "typst",
                        "compile",
                        "--root",
                        ".",
                        os.path.join(settings.ORDNER_REPORT, report + ".typ"),
                        os.path.join(
                            settings.ORDNER_AUSGABE,
                            settings.ORDNER_REPORT,
                            report + ".pdf",
                        ),
                    ],
                    check=True,
                )

                subprocess.run(
                    [
                        "gs",
                        "-sDEVICE=pdfwrite",
                        "-dPDFSETTINGS=/ebook",
                        "-dNOPAUSE",
                        "-dQUIET",
                        "-dBATCH",
                        f"-sOutputFile={os.path.join(settings.ORDNER_AUSGABE, settings.ORDNER_REPORT, report.capitalize() + '.pdf')}",
                        os.path.join(
                            settings.ORDNER_AUSGABE,
                            settings.ORDNER_REPORT,
                            report + ".pdf",
                        ),
                    ],
                    check=True,
                )

                os.unlink(
                    os.path.join(
                        settings.ORDNER_AUSGABE, settings.ORDNER_REPORT, report + ".pdf"
                    )
                )
            except Exception:
                logger.exception(f"Bericht {report} nicht erstellt.")

    def boxplot_fahrzeuge(
        self, einheiten: list[str] | None = None, privat_fzg: bool = False
    ) -> plt.Axes:

        df = self.einsatz_details()
        if not privat_fzg:
            df = df.filter(pl.col("Fahrzeug").str.contains("privat").not_())
        if einheiten is not None:
            df = df.filter(
                pl.col("Ortsteil").is_in(einheiten),
            )

        ax = sns.boxplot(
            data=df.to_pandas(),
            x="Fahrzeug",
            y="Gesamt",
        )

        datei_name = "boxplot_personal_fahrzeug_"
        if einheiten:
            datei_name += "_".join(einheiten)
        else:
            datei_name += "_".join(set(df["Ortsteil"].to_list()))

        datei_name += ".png"

        ax.tick_params(axis="x", labelrotation=90)
        ax.set_ylabel("Personal Gesamt")
        plt.tight_layout()
        plt.savefig(
            os.path.join(
                settings.ORDNER_AUSGABE, settings.ORDNER_AUSGABE_GRAFIK, datei_name
            )
        )
        plt.close()

    def ausrueckezeiten_fahrzeug(
        self,
        kennung: str | None = None,
        ortsteil: list[str] | None = None,
        x_tick_rotation: int = 90,
        privat_fzg: bool = False,
    ) -> None:
        df_fzg = self.einsatz_details()

        if not privat_fzg:
            df_fzg = df_fzg.filter(pl.col("Fahrzeug").str.contains("privat").not_())

        df_fzg = df_fzg.with_columns(
            pl.when(pl.col("Einsatznummer").is_nan())
            .then(pl.lit("Ja"))
            .otherwise(pl.lit("Nein"))
            .alias("Stammeinheit")
        ).sort("Fahrzeug")

        if kennung:
            df_fzg = df_fzg.filter(pl.col("Fahrzeug").str.contains(kennung))

        df_est = self.lese_einsatz_grunddaten().filter(
            pl.col("Einsatznummer").is_in(
                df_fzg.select("Einsatznummer").to_series().to_list()
            ),
        )

        if ortsteil:
            df_est = df_est.filter(pl.col("Ortsteil").is_in(ortsteil))

            df_fzg = df_fzg.with_columns(
                pl.when(
                    pl.col("Einsatznummer").is_in(
                        df_est.select("Einsatznummer").to_series().to_list()
                    ),
                )
                .then(pl.lit("Ja"))
                .otherwise(pl.lit("Nein"))
                .alias("Stammeinheit")
            )

        fig, axes = plt.subplots(1, 3)

        sns.boxplot(
            ax=axes[0],
            data=df_fzg.to_pandas(),
            x="Fahrzeug",
            y="Diff. Alarm-S3 Min.",
            hue="Stammeinheit" if ortsteil else None,
            hue_order=["Ja", "Nein"] if ortsteil else None,
        )

        sns.boxplot(
            ax=axes[1],
            data=df_fzg.to_pandas(),
            x="Fahrzeug",
            y="Diff. S3-S4 Min.",
            hue="Stammeinheit" if ortsteil else None,
            hue_order=["Ja", "Nein"] if ortsteil else None,
        )

        sns.boxplot(
            ax=axes[2],
            data=df_fzg.to_pandas(),
            x="Fahrzeug",
            y="Gesamtdauer",
            # showfliers=False,
            hue="Stammeinheit" if ortsteil else None,
            hue_order=["Ja", "Nein"] if ortsteil else None,
        )

        fig.figure.suptitle("Fahrzeug-Statuszeiten")

        if kennung:
            fig.figure.suptitle(f"Statuszeiten {kennung}")

        axes[0].set(
            xlabel=None,
            ylabel="Zeit Alarm bis Ausrücken [Min]",
        )

        axes[1].set(xlabel=None, ylabel="Zeit Ausrücken bis Eintreffen [Min]")

        axes[2].set(xlabel=None, ylabel="Gesamtdauer [h]")

        axes[0].tick_params(axis="x", labelrotation=x_tick_rotation)
        axes[1].tick_params(axis="x", labelrotation=x_tick_rotation)
        axes[2].tick_params(axis="x", labelrotation=x_tick_rotation)

        plt.tight_layout()

        datei_name_list = ["statuszeiten"]
        if kennung:
            datei_name_list.append(kennung)
        if ortsteil is not None:
            datei_name_list += ortsteil

        datei_name = "_".join(datei_name_list)

        output_file = os.path.join(
            settings.ORDNER_AUSGABE, settings.ORDNER_AUSGABE_GRAFIK, datei_name + ".png"
        )
        plt.tight_layout()
        plt.savefig(output_file, bbox_inches="tight")
        plt.close()

    def uebersicht_boxplot(self, jahre: list[int] | None = None):
        df = self.lese_einsatz_grunddaten().with_columns(
            pl.when(pl.col("Einsatzkategorie").is_in(settings.stichworte_brand))
            .then(pl.lit("Brand"))
            .when(pl.col("Einsatzkategorie").is_in(settings.stichworte_th))
            .then(pl.lit("Tech. Hilfe"))
            .when(pl.col("Einsatzkategorie").is_in(settings.stichworte_cbrn))
            .then(pl.lit("CBRN"))
            .when(pl.col("Einsatzkategorie").is_in(settings.stichworte_fehlalarm))
            .then(pl.lit("Fehlalarm"))
            .when(pl.col("Einsatzkategorie").is_in(settings.stichworte_sonstige))
            .then(pl.lit("Sonstiges"))
            .otherwise(None)
            .alias("Kategorie"),
            pl.col("Beginn").dt.month().alias("Monat"),
            pl.col("Beginn").dt.strftime("%b").alias("Monat_"),
            pl.col("Beginn").dt.year().alias("Jahr"),
        )

        if jahre:
            df = df.filter(pl.col("Jahr").is_in(jahre))

        sns.countplot(
            data=df.to_pandas(), x="Kategorie", hue="Jahr", palette="tab10"
        ).set_ylabel("Anzahl")
        plt.tight_layout()
        plt.savefig(
            os.path.join(
                settings.ORDNER_AUSGABE,
                settings.ORDNER_AUSGABE_GRAFIK,
                "einsatz_uebersicht_boxplot.png",
            )
        )
        plt.close()

    def uebersicht_kategorie_lineplot(self):
        df = self.einsatz_grunddaten()
        jahre = list(set(df.get_column("Jahr").to_list()))
        jahre.sort(reverse=True)

        plot_df = (
            df.group_by(["Jahr", "Monat", "Monat_", "Kategorie"])
            .agg(pl.len().alias("Anzahl"))
            .sort(["Jahr", "Monat", "Kategorie"])
            .select(["Monat_", "Jahr", "Kategorie", "Anzahl"])
        )
        sns.lineplot(
            data=plot_df.to_pandas(),
            style="Jahr",
            style_order=jahre,
            hue="Kategorie",
            x="Monat_",
            y="Anzahl",
        ).set_xlabel(None)
        plt.tight_layout()
        plt.savefig(
            os.path.join(
                settings.ORDNER_AUSGABE,
                settings.ORDNER_AUSGABE_GRAFIK,
                "einsatz_uebersicht_kategorie_lineplot.png",
            )
        )
        plt.close()

    def uebersicht_anzahl_lineplot(self):
        df = self.einsatz_grunddaten()
        jahre = list(set(df.get_column("Jahr").to_list()))
        jahre.sort(reverse=True)

        plot_df = (
            df.group_by(["Jahr", "Monat", "Monat_"])
            .agg(pl.len().alias("Anzahl"))
            .sort(["Jahr", "Monat"])
            .select(["Monat_", "Jahr", "Anzahl"])
        )

        sns.lineplot(
            data=plot_df.to_pandas(),
            style="Jahr",
            style_order=jahre,
            x="Monat_",
            y="Anzahl",
        ).set_xlabel(None)
        plt.tight_layout()
        plt.savefig(
            os.path.join(
                settings.ORDNER_AUSGABE,
                settings.ORDNER_AUSGABE_GRAFIK,
                "einsatz_uebersicht_anzahl_lineplot.png",
            )
        )
        plt.close()
