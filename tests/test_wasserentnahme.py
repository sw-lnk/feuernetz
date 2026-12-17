"""Tests für die Karte der Wasserentnahmestellen mit erfundenen Daten."""

import polars as pl
import pytest

from src.settings import settings
from src.wasserentnahme import (
    einheiten_kurz,
    erstelle_karte,
    lese_wasserentnahmestellen,
    mit_position,
    popup_html,
    schreibe_karte,
    symbol,
)


def stelle(**werte) -> dict:
    return {
        "FEUERnetz ID": "1",
        "Materialtyp": "Hydrant",
        "Bezeichner": "Teststraße 1",
        "Status": "einsatzbereit",
        "Ausgegeben an Einheit": "Einheit Dingden (LE-2)",
        "Leitungsdurchmesser": "100",
        "Leitungsart": "DN",
        "Typ": "Unterflurhydrant",
        "Anschluss": "",
        "Externe Inventarnummer": "",
        # So vertauscht liefert FEUERnetz die Position
        "Breitengrad": "6.6",
        "Längengrad": "51.7",
    } | werte


def html(*stellen: dict, **kwargs) -> str:
    return erstelle_karte(pl.DataFrame(stellen), **kwargs).get_root().render()


@pytest.mark.parametrize(
    "breite, laenge", [("6.6", "51.7"), ("51.7", "6.6"), ("51,7", "6,6")]
)
def test_position_unabhaengig_von_vertauschten_spalten(breite, laenge):
    df = mit_position(pl.DataFrame([stelle(Breitengrad=breite, Längengrad=laenge)]))
    assert df.select("lat", "lon").row(0) == (51.7, 6.6)


@pytest.mark.parametrize("breite, laenge", [("", "51.7"), (None, None), ("0", "0")])
def test_ohne_gueltige_position_nicht_dargestellt(breite, laenge):
    df = pl.DataFrame(
        [stelle(), stelle(Breitengrad=breite, Längengrad=laenge)],
        infer_schema_length=None,
    )
    assert mit_position(df).height == 1


def test_einheiten_kurz():
    assert einheiten_kurz("Einheit Dingden (LE-2)") == "LE-2"
    assert (
        einheiten_kurz("Einheit Loikum (LE-4), Einheit Wertherbruch (LE-5)")
        == "LE-4, LE-5"
    )
    assert einheiten_kurz("Einheit Dingden (LE-2), Einheit Dingden (LE-2)") == "LE-2"
    assert einheiten_kurz(None) == ""


def test_symbol_zeigt_den_status():
    assert symbol("Hydrant", "einsatzbereit")[1] == "blue"
    assert symbol("Hydrant", "Prüfung notwendig")[1] == "blue"
    assert symbol("Hydrant", "Instandhaltung notwendig")[1] == "black"
    assert symbol("Hydrant", "unbekannt")[1] == "lightblue"
    assert symbol("Zisterne", "unbekannt")[1] == "lightgray"


def test_popup_maskiert_html():
    text = popup_html(stelle(Bezeichner="<script>x</script>") | {"lat": 51.7, "lon": 6})
    assert "<script>" not in text
    assert "&lt;script&gt;" in text


def test_ausser_betrieb_nur_auf_wunsch():
    defekt = stelle(Bezeichner="Defekte Stelle", Status="irreparable/defekt")
    assert "Defekte Stelle" in html(stelle(), defekt)
    ohne = html(stelle(), defekt, ausser_betrieb_anzeigen=False)
    assert "Defekte Stelle" not in ohne
    assert "Teststraße 1" in ohne


def test_karte_aus_mehreren_exporten(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ORDNER_EINGABE", str(tmp_path))
    monkeypatch.setattr(settings, "ORDNER_AUSGABE", str(tmp_path))
    with pytest.raises(FileNotFoundError):
        lese_wasserentnahmestellen()

    for einheit, ids in (("LE1", ["1", "2"]), ("LE2", ["2", "3"])):
        pl.DataFrame([stelle(**{"FEUERnetz ID": i}) for i in ids]).to_pandas().to_csv(
            tmp_path / f"Wasserentnahmestellen_{einheit}.csv",
            sep=";",
            encoding="iso-8859-1",
            index=False,
        )
    assert lese_wasserentnahmestellen()["FEUERnetz ID"].to_list() == ["1", "2", "3"]

    # Ohne Gemeindegrenze und POI-Datei
    schreibe_karte()
    assert (tmp_path / "wasserentnahmestellen.html").exists()
