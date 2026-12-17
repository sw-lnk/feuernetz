"""Grafiken für den Personalbericht.

Die Funktionen erwarten eine Zeile je Mitglied mit den Spalten Alter, Geschlecht,
Abteilung und Ortsteil, für Qualifikationen zusätzlich Aktiver Dienst, Tauglichkeit
und die Merkmale Atemschutz, CSA und Führerschein C. Jede Funktion schreibt eine
PNG-Datei in den Ordner.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import polars as pl
import seaborn as sns
from matplotlib import pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

from src.settings import settings

# Jede Ausprägung hat in allen Grafiken dieselbe Farbe. Die Reihenfolge ist auch
# bei Farbfehlsichtigkeit unterscheidbar.
FARBEN = {
    "Geschlecht": {"M": "#257de0", "W": "#f47230"},
    "Abteilung": dict(
        zip(
            settings.abteilungen,
            ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"],
            strict=False,
        )
    ),
    "Tauglichkeit": {"tauglich": "#008a17", "nicht tauglich": "#f2a600"},
}
EINFARBIG = "#257de0"
GRAU = "#666666"

# Übergänge zwischen den Abteilungen
ALTERSGRENZEN = [10, 18, 60, 67]
ALTERSGRENZEN_EINSATZ = [18, 60, 67]

STIL = {
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#bbbbbb",
    "axes.labelcolor": GRAU,
    "xtick.color": GRAU,
    "ytick.color": GRAU,
    "legend.frameon": False,
    "savefig.dpi": 150,
}


@contextmanager
def _grafik(pfad: Path, titel: str, **subplots) -> Iterator:
    """Neue Grafik, die am Ende gespeichert und geschlossen wird."""
    with plt.rc_context(STIL):
        fig, axes = plt.subplots(layout="constrained", **subplots)
        try:
            fig.suptitle(titel)
            yield axes
            fig.savefig(pfad, bbox_inches="tight")
        finally:
            plt.close(fig)


def _altersgrenzen(ax: plt.Axes, grenzen: list[int]) -> None:
    for alter in grenzen:
        ax.axvline(alter, color="#999999", linewidth=0.8, zorder=0)
        ax.annotate(
            str(alter),
            (alter, 1),
            xycoords=("data", "axes fraction"),
            ha="center",
            va="bottom",
            fontsize="small",
            color=GRAU,
        )


def _klassen(alter: pl.Series, breite: int) -> list[int]:
    """Klassengrenzen, die alle Alter einschließen."""
    if alter.is_empty():
        return [0, breite]
    beginn = alter.min() // breite * breite
    return list(range(beginn, alter.max() + breite + 1, breite))


def _histogramm(
    ax: plt.Axes,
    df: pl.DataFrame,
    merkmal: str,
    klassen: list[int],
    grenzen: list[int],
    legende: bool = True,
) -> None:
    """Gestapelte Altersverteilung. Eine Klasse enthält ihre untere Grenze."""
    farben = FARBEN[merkmal]
    if not df.is_empty():
        sns.histplot(
            data=df.select("Alter", merkmal).to_pandas(),
            x="Alter",
            hue=merkmal,
            hue_order=list(farben),
            palette=farben,
            multiple="stack",
            # Alle Alter sind ganzzahlig, so liegt kein Wert auf einer Grenze.
            bins=[grenze - 0.5 for grenze in klassen],
            alpha=1,
            edgecolor="white",
            linewidth=1,
            legend=False,
            ax=ax,
        )
    _altersgrenzen(ax, grenzen)
    ax.set(xlabel="Alter", ylabel="Anzahl")
    ax.yaxis.set_major_locator(MaxNLocator(integer=True, min_n_ticks=1))
    if legende:
        ax.legend(
            handles=[Patch(color=farbe, label=name) for name, farbe in farben.items()],
            title=merkmal,
            loc="upper left",
            bbox_to_anchor=(1, 1),
        )


def _boxplot(
    ax: plt.Axes, df: pl.DataFrame, y: str, reihenfolge: list[str], grenzen: list[int]
) -> None:
    farben = FARBEN["Geschlecht"]
    sns.boxplot(
        data=df.select("Alter", y, "Geschlecht").to_pandas(),
        x="Alter",
        y=y,
        order=reihenfolge,
        hue="Geschlecht",
        hue_order=list(farben),
        palette=farben,
        saturation=1,
        ax=ax,
    )
    _altersgrenzen(ax, grenzen)
    ax.set(xlabel="Alter", ylabel=None)
    if ax.get_legend():
        sns.move_legend(ax, "upper left", bbox_to_anchor=(1, 1))


def _balken(
    ax: plt.Axes,
    df: pl.DataFrame,
    y: str,
    reihenfolge: list[str],
    merkmal: str | None = None,
    hinweis: str = "Keine Einträge",
) -> None:
    """Anzahl je Kategorie mit Beschriftung der Balken."""
    if df.is_empty():
        ax.set_axis_off()
        ax.text(0.5, 0.5, hinweis, ha="center", va="center", color=GRAU)
        return
    farben = FARBEN.get(merkmal)
    sns.countplot(
        data=df.select(y, *([merkmal] if merkmal else [])).to_pandas(),
        y=y,
        order=reihenfolge,
        hue=merkmal,
        hue_order=list(farben) if farben else None,
        palette=farben,
        color=None if farben else EINFARBIG,
        saturation=1,
        edgecolor="white",
        linewidth=1,
        ax=ax,
    )
    for balken in ax.containers:
        ax.bar_label(
            balken,
            labels=[f"{wert:.0f}" if wert > 0 else "" for wert in balken.datavalues],
            padding=3,
            color=GRAU,
        )
    ax.set(xlabel="Anzahl", ylabel=None)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, min_n_ticks=1))
    if ax.get_legend():
        sns.move_legend(ax, "upper left", bbox_to_anchor=(1, 1), title=merkmal)


def _alter_nach_geschlecht(
    pfad: Path, titel: str, df: pl.DataFrame, grenzen: list[int]
) -> None:
    """Altersverteilung nach Abteilung, Männer und Frauen nebeneinander."""
    klassen = _klassen(df["Alter"], 5)
    with _grafik(pfad, titel, ncols=2, sharex=True, sharey=True, figsize=(12, 5)) as (
        links,
        rechts,
    ):
        for ax, geschlecht, name in (
            (links, "M", "Männlich"),
            (rechts, "W", "Weiblich"),
        ):
            teil = df.filter(pl.col("Geschlecht").eq(geschlecht))
            _histogramm(ax, teil, "Abteilung", klassen, grenzen, legende=ax is rechts)
            ax.set_title(name, pad=18)


def _qualifikation(
    df: pl.DataFrame, ordner: Path, spalte: str, merkmal: str, dateien: dict[str, str]
) -> None:
    """Altersverteilung und Anzahl je Ortsteil in der aktiven Einsatzabteilung."""
    inhaber = df.filter(
        pl.col("Aktiver Dienst"),
        pl.col("Abteilung").eq("Einsatzabteilung"),
        pl.col(spalte),
    )
    with _grafik(ordner / dateien["alter"], f"{dateien['titel']} Gesamt") as ax:
        _histogramm(
            ax, inhaber, merkmal, _klassen(inhaber["Alter"], 3), ALTERSGRENZEN_EINSATZ
        )
    with _grafik(ordner / dateien["einheit"], f"{dateien['titel']} je Einheit") as ax:
        _balken(ax, inhaber, "Ortsteil", settings.ortsteile, merkmal)


def grafiken_mitglieder(df: pl.DataFrame, ordner: Path) -> None:
    with _grafik(ordner / "Mitglieder_alter_box.png", "Altersverteilung Gesamt") as ax:
        _histogramm(ax, df, "Geschlecht", _klassen(df["Alter"], 2), ALTERSGRENZEN)

    with _grafik(
        ordner / "Mitglieder_alter_box_orga.png", "Altersverteilung nach Abteilung"
    ) as ax:
        _boxplot(ax, df, "Abteilung", settings.abteilungen, ALTERSGRENZEN)

    with _grafik(
        ordner / "Mitglieder_einheit.png", "Altersverteilung je Einheit"
    ) as ax:
        _boxplot(ax, df, "Ortsteil", settings.ortsteile, ALTERSGRENZEN)

    with _grafik(
        ordner / "Mitglieder_einheit_FK.png", "Altersverteilung Führungskräfte"
    ) as ax:
        fuehrungskraefte = df.filter(
            pl.col("Gruppenführer").is_not_null(),
            pl.col("Aktiver Dienst"),
            pl.col("Abteilung").eq("Einsatzabteilung"),
        )
        _boxplot(
            ax, fuehrungskraefte, "Ortsteil", settings.ortsteile, ALTERSGRENZEN_EINSATZ
        )

    _alter_nach_geschlecht(
        ordner / "Mitglieder_alter.png",
        "Altersverteilung Gesamt nach Abteilungen",
        df,
        ALTERSGRENZEN,
    )
    for ortsteil in settings.ortsteile:
        _alter_nach_geschlecht(
            ordner / f"Mitglieder_alter_{ortsteil}.png",
            f"Altersverteilung in {ortsteil}",
            df.filter(pl.col("Ortsteil").eq(ortsteil)),
            ALTERSGRENZEN,
        )

    nachwuchs = df.filter(
        pl.col("Abteilung").is_in(["Kinderfeuerwehr", "Jugendfeuerwehr"])
    )
    klassen = _klassen(nachwuchs["Alter"], 1)
    with _grafik(
        ordner / "Mitglieder_KiFw_JFw_alter.png",
        "Altersverteilung Kinder- und Jugendfeuerwehr",
        ncols=2,
        sharey=True,
        figsize=(12, 5),
    ) as axes:
        for ax, abteilung in zip(
            axes, ["Kinderfeuerwehr", "Jugendfeuerwehr"], strict=True
        ):
            teil = nachwuchs.filter(pl.col("Abteilung").eq(abteilung))
            _histogramm(ax, teil, "Geschlecht", klassen, [10], legende=ax is axes[-1])
            ax.set_title(abteilung, pad=18)
            ax.xaxis.set_major_locator(MaxNLocator(integer=True))


def grafiken_qualifikationen(df: pl.DataFrame, ordner: Path) -> None:
    _qualifikation(
        df,
        ordner,
        "Atemschutz",
        "Tauglichkeit",
        {
            "titel": "Atemschutzgeräteträger",
            "alter": "AGT_alter.png",
            "einheit": "AGT_einheiten.png",
        },
    )
    _qualifikation(
        df,
        ordner,
        "CSA",
        "Tauglichkeit",
        {
            "titel": "Chemikalienschutzanzugträger",
            "alter": "CSA_alter.png",
            "einheit": "CSA_einheiten.png",
        },
    )
    _qualifikation(
        df,
        ordner,
        "Führerschein C",
        "Geschlecht",
        {
            "titel": "Führerscheininhaber:innen Klasse C",
            "alter": "LKW_alter.png",
            "einheit": "LKW_einheit.png",
        },
    )


def grafiken_personalbewegung(df: pl.DataFrame, ordner: Path) -> None:
    """Aufnahmen, Austritte und Wechsel, eine Zeile je Personalbewegung."""
    im_jahr = "Aufnahme und Austritt in einem Jahr"

    with _grafik(
        ordner / "Mitglieder_neu.png", "Übersicht neuer Mitglieder", figsize=(8, 6)
    ) as ax:
        neu = df.filter(pl.col("Personalbewegung").is_in(["Neuaufnahme", im_jahr]))
        _balken(ax, neu, "Ortsteil", settings.ortsteile, "Abteilung")

    with _grafik(
        ordner / "Mitglieder_verlust.png", "Übersicht ausgeschiedener Mitglieder"
    ) as ax:
        verlust = df.filter(pl.col("Personalbewegung").is_in(["Ausgetreten", im_jahr]))
        _balken(ax, verlust, "Abteilung", settings.abteilungen, "Geschlecht")

    wechsel = df.filter(pl.col("Personalbewegung").str.contains("->", literal=True))
    for ortsteil in settings.ortsteile:
        teil = wechsel.filter(pl.col("Ortsteil").eq(ortsteil))
        arten = sorted(teil["Personalbewegung"].unique())
        with _grafik(
            ordner / f"Mitglieder_wechsel_{ortsteil}.png",
            f"Personalwechsel {ortsteil}",
            figsize=(8, 1.5 + 0.5 * max(len(arten), 1)),
        ) as ax:
            _balken(ax, teil, "Personalbewegung", arten, hinweis="Keine Wechsel")
