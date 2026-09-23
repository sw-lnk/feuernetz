import datetime as dt

from src.einsatz import Einsatzauswertung
from src.personal import Personalauswertung
from src.utils import ordnerstruktur_erstellen

if __name__ == "__main__":
    ordnerstruktur_erstellen()

    einsatzauswertung = Einsatzauswertung(
        datum_auswertung_start=dt.date(2026, 1, 1),
        datum_auswertung_ende=dt.date(2026, 12, 31),
    )

    einsatzauswertung.schreibe_einsatz_details_csv()
    einsatzauswertung.schreibe_datum_auswertung()
    einsatzauswertung.schreibe_daten_bericht()
    einsatzauswertung.erstelle_berichte()
    einsatzauswertung.boxplot_fahrzeuge(einheiten=["Loikum"])
    einsatzauswertung.ausrueckezeiten_fahrzeug(kennung="HMM.4", ortsteil=["Loikum"])
    einsatzauswertung.uebersicht_boxplot()
    einsatzauswertung.uebersicht_kategorie_lineplot()
    einsatzauswertung.uebersicht_anzahl_lineplot()

    personalauswertung = Personalauswertung(
        datum_auswertung=dt.date(2026, 12, 31),
        datum_befoerderung=dt.date(2027, 1, 1),
        jahr_jahreshauptversammlung=2027,
    )

    personalauswertung.schreibe_personaldaten()
