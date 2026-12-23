"""Tests für die Auswahl der Auswertungen beim Start."""

import pytest

import main


@pytest.mark.parametrize(
    "argumente, erwartet",
    [
        ([], ["einsatz", "karte", "personal"]),
        (["personal"], ["personal"]),
        # Feste Reihenfolge, jede Auswertung nur einmal
        (["personal", "einsatz", "personal"], ["einsatz", "personal"]),
    ],
)
def test_auswahl(argumente, erwartet):
    assert main.auswahl(argumente) == erwartet


def test_unbekannte_auswertung():
    with pytest.raises(SystemExit):
        main.auswahl(["personalauswertung"])


def test_nur_gewaehlte_auswertung_laeuft(monkeypatch):
    gelaufen = []
    monkeypatch.setattr(main, "ordnerstruktur_erstellen", lambda: None)
    for name in main.AUSWERTUNGEN:
        monkeypatch.setitem(
            main.AUSWERTUNGEN, name, lambda name=name: gelaufen.append(name)
        )
    main.main(["karte"])
    assert gelaufen == ["karte"]
