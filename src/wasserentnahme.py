"""Karte der Wasserentnahmestellen im HTML-Format.

Eingaben im input-Ordner:
- Wasserentnahmestellen*.csv: Exporte aus dem Verwaltungsmodul von FEUERnetz
- gemeinden_simplify20.geojson: Verwaltungsgrenzen (optional)
- poi.csv: weitere Orte, z.B. Feuerwehrhäuser (optional)
"""

import json
import os
import re
from html import escape
from pathlib import Path

import folium
import polars as pl
from folium.plugins import MarkerCluster

from src.logger import setup_logger
from src.settings import settings

logger = setup_logger(__name__)

# Symbol (Font Awesome) und Farbe je Materialtyp
SYMBOLE = {
    "Zisterne": ("glass-water-droplet", "beige"),
    "Löschwasserbrunnen": ("arrow-up-from-ground-water", "green"),
    "Hydrant": ("arrow-up-from-water-pump", "blue"),
}
SYMBOL_UNBEKANNT = ("question", "gray")
FARBE_AUSSER_BETRIEB = "black"

STATUS_AUSSER_BETRIEB = [
    "Instandhaltung notwendig",
    "irreparable/defekt",
    "ausgemustert",
]
STATUS_EINSATZBEREIT = ["einsatzbereit", "Prüfung notwendig"]


def mit_position(df: pl.DataFrame) -> pl.DataFrame:
    """Ergänzt lat und lon und entfernt Zeilen ohne gültige Position.

    FEUERnetz vertauscht im Export die Spalten Breitengrad und Längengrad. In
    Deutschland ist der Breitengrad (47 bis 55) immer größer als der Längengrad
    (5 bis 16). Damit stimmt die Zuordnung auch nach einer Korrektur im Export.
    """
    werte = [
        pl.col(spalte)
        .cast(pl.String)
        .str.strip_chars()
        .str.replace(",", ".", literal=True)
        .cast(pl.Float64, strict=False)
        for spalte in ("Breitengrad", "Längengrad")
    ]
    ergebnis = df.with_columns(
        pl.max_horizontal(werte).alias("lat"), pl.min_horizontal(werte).alias("lon")
    ).filter(pl.col("lat").is_between(47, 56), pl.col("lon").is_between(5, 16))

    if ohne := df.height - ergebnis.height:
        logger.warning(f"{ohne} Einträge ohne gültige Position nicht dargestellt.")
    return ergebnis


def lese_wasserentnahmestellen() -> pl.DataFrame:
    """Alle Exporte, jede Entnahmestelle einmal.

    Stellen, die mehreren Einheiten zugeordnet sind, stehen in mehreren Exporten.
    """
    dateien = sorted(Path(settings.ORDNER_EINGABE).glob("Wasserentnahmestellen*.csv"))
    if not dateien:
        raise FileNotFoundError(
            f"Keine Wasserentnahmestellen*.csv in {settings.ORDNER_EINGABE} gefunden."
        )
    return pl.concat(
        [
            pl.read_csv(
                datei, separator=";", encoding="iso-8859-1", infer_schema_length=0
            )
            for datei in dateien
        ],
        how="diagonal",
    ).unique("FEUERnetz ID", keep="first", maintain_order=True)


def lese_gemeindegrenze(gemeindeschluessel: str) -> dict | None:
    pfad = Path(settings.ORDNER_EINGABE) / "gemeinden_simplify20.geojson"
    if not pfad.exists():
        logger.warning(f"{pfad} fehlt, Karte ohne Gemeindegrenze.")
        return None
    for element in json.loads(pfad.read_text(encoding="utf-8"))["features"]:
        if element["properties"]["AGS"] == gemeindeschluessel:
            return element
    logger.warning(f"Gemeindeschlüssel {gemeindeschluessel} nicht in {pfad} enthalten.")
    return None


def lese_poi() -> pl.DataFrame | None:
    pfad = Path(settings.ORDNER_EINGABE) / "poi.csv"
    if not pfad.exists():
        return None
    return pl.read_csv(
        pfad, separator=";", encoding="iso-8859-1", infer_schema_length=0
    )


def einheiten_kurz(einheiten: str | None) -> str:
    """Kürzel der Löscheinheiten, z.B. "LE-4, LE-5"."""
    return ", ".join(dict.fromkeys(re.findall(r"LE-\d+", einheiten or "")))


def popup_html(zeile: dict) -> str:
    def text(spalte: str) -> str:
        return escape((zeile.get(spalte) or "").strip())

    if zeile["Materialtyp"] == "Hydrant":
        art = text("Typ") or "Hydrant"
        angaben = f"{text('Leitungsart')} {text('Leitungsdurchmesser')}".strip()
    else:
        art, angaben = text("Materialtyp"), text("Anschluss")

    position = f"{zeile['lat']:.6f},{zeile['lon']:.6f}"
    zeilen = [
        f"<small>{art}</small>",
        f"<h4>{text('Bezeichner')}</h4>",
        f"<p>{angaben}</p>" if angaben else "",
        f"<small>{einheiten_kurz(zeile.get('Ausgegeben an Einheit'))}</small><br>",
        f"<small>Pos.: {position}</small><br>",
        f"<small>Status: {text('Status')}</small><br>",
    ]
    if nummer := text("Externe Inventarnummer"):
        zeilen.append(f"<small>Ext. Inventarnummer: {nummer}</small><br>")
    zeilen.append(
        f'<small><a href="https://maps.google.com/?q={position}" target="_blank">'
        "Google Maps</a> "
        f'<a href="https://maps.apple.com/?q={position}" target="_blank">'
        "Apple Maps</a></small>"
    )
    return "".join(zeilen)


def symbol(typ: str, status: str) -> tuple[str, str]:
    """Symbol und Farbe einer Entnahmestelle."""
    icon, farbe = SYMBOLE.get(typ, SYMBOL_UNBEKANNT)
    if status in STATUS_AUSSER_BETRIEB:
        return icon, FARBE_AUSSER_BETRIEB
    if status not in STATUS_EINSATZBEREIT:
        # Für beige gibt es keine helle Variante.
        return icon, f"light{farbe}" if farbe != "beige" else "lightgray"
    return icon, farbe


def erstelle_karte(
    entnahmestellen: pl.DataFrame,
    grenze: dict | None = None,
    poi: pl.DataFrame | None = None,
    ausser_betrieb_anzeigen: bool = True,
) -> folium.Map:
    """Karte mit einer Ebene je Materialtyp.

    Stellen außer Betrieb liegen in einer eigenen Ebene, die zunächst
    ausgeblendet ist. Ohne `ausser_betrieb_anzeigen` fehlen sie ganz, z.B. für
    eine Karte für den Einsatzdienst.
    """
    karte = folium.Map(control_scale=True, zoom_start=13)
    folium.TileLayer("opentopomap", show=False).add_to(karte)

    stellen = mit_position(entnahmestellen)
    ausser_betrieb = folium.FeatureGroup(name="Außer Betrieb", show=False)

    for (typ,), gruppe in stellen.sort("Materialtyp", maintain_order=True).group_by(
        "Materialtyp", maintain_order=True
    ):
        ebene = MarkerCluster(name=typ).add_to(karte)
        for zeile in gruppe.iter_rows(named=True):
            icon, farbe = symbol(typ, zeile["Status"])
            ziel = ausser_betrieb if farbe == FARBE_AUSSER_BETRIEB else ebene
            folium.Marker(
                location=[zeile["lat"], zeile["lon"]],
                popup=folium.Popup(popup_html(zeile), max_width=2048),
                icon=folium.Icon(color=farbe, prefix="fa", icon=icon),
            ).add_to(ziel)

    if ausser_betrieb_anzeigen:
        ausser_betrieb.add_to(karte)

    if poi is not None:
        for (typ,), gruppe in (
            mit_position(poi)
            .sort("Typ", maintain_order=True)
            .group_by("Typ", maintain_order=True)
        ):
            ebene = folium.FeatureGroup(name=typ).add_to(karte)
            for ort in gruppe.iter_rows(named=True):
                folium.Marker(
                    location=[ort["lat"], ort["lon"]],
                    popup=escape(ort["Benennung"] or ""),
                    icon=folium.Icon(color=ort["Farbe"], prefix="fa", icon=ort["Icon"]),
                ).add_to(ebene)

    if grenze is not None:
        umriss = folium.GeoJson(
            data=grenze,
            name=settings.kommune_name,
            style_function=lambda _: {"color": "black", "fill": False, "weight": 1},
            control=False,
        ).add_to(karte)
        karte.fit_bounds(umriss.get_bounds())
    elif stellen.height:
        karte.fit_bounds(
            [
                [stellen["lat"].min(), stellen["lon"].min()],
                [stellen["lat"].max(), stellen["lon"].max()],
            ]
        )

    folium.LayerControl(collapsed=False, hideSingleBase=True).add_to(karte)
    return karte


def schreibe_karte(ausser_betrieb_anzeigen: bool = True) -> None:
    """Schreibe wasserentnahmestellen.html in den output-Ordner."""
    erstelle_karte(
        lese_wasserentnahmestellen(),
        grenze=lese_gemeindegrenze(settings.amtlicher_gemeindeschluessel),
        poi=lese_poi(),
        ausser_betrieb_anzeigen=ausser_betrieb_anzeigen,
    ).save(os.path.join(settings.ORDNER_AUSGABE, "wasserentnahmestellen.html"))
