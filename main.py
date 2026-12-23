import datetime as dt

import matplotlib

from src.einsatz import Einsatzauswertung
from src.personal import Personalauswertung
from src.utils import ordnerstruktur_erstellen
from src.wasserentnahme import schreibe_karte

if __name__ == "__main__":
    # Grafiken werden nur gespeichert, nie in einem Fenster angezeigt.
    matplotlib.use("Agg")
    ordnerstruktur_erstellen()

    if True:
        einsatzauswertung = Einsatzauswertung(
            datum_auswertung_start=dt.date(2026, 1, 1),
            datum_auswertung_ende=dt.date(2026, 12, 31),
        )

        einheit_ortsteil = {
            "HMM.1": ["Hamminkeln", "Ringenberg"],
            "HMM.2": ["Dingden"],
            "HMM.3": ["Brünen", "Marienthal"],
            "HMM.4": ["Loikum"],
            "HMM.5": ["Wertherbruch"],
            "HMM.6": ["Mehrhoog"],
        }

        sonderfahrzeuge = {
            "Hamminkeln": ["DLK", "RW", "GW-L2"],
            "Brünen": ["ELW"],
        }

        einsatzauswertung.schreibe_einsatz_details_csv()
        einsatzauswertung.schreibe_datum_auswertung()
        einsatzauswertung.schreibe_daten_bericht()

        for einheit in einheit_ortsteil:
            einsatzauswertung.ausrueckezeiten_fahrzeug(kennung=einheit)

        for ortsteil, fahrzeuge in sonderfahrzeuge.items():
            for fahrzeug in fahrzeuge:
                einsatzauswertung.ausrueckezeiten_fahrzeug(
                    kennung=fahrzeug, ortsteil=[ortsteil]
                )

        einsatzauswertung.uebersicht_boxplot()
        einsatzauswertung.uebersicht_kategorie_lineplot()
        einsatzauswertung.uebersicht_anzahl_lineplot()

        # Die Berichte binden die Grafiken ein und kommen deshalb zuletzt.
        einsatzauswertung.erstelle_berichte()

    if True:
        schreibe_karte()

    if True:
        personalauswertung = Personalauswertung(
            datum_auswertung=dt.date(2026, 12, 31),
            datum_befoerderung=dt.date(2027, 1, 1),
            jahr_jahreshauptversammlung=2027,
        )

        personalauswertung.schreibe_personaldaten()
        personalauswertung.schreibe_jahresbericht()

        # Der Bericht bindet die Grafiken ein und kommt deshalb zuletzt.
        personalauswertung.schreibe_grafiken()
        personalauswertung.erstelle_bericht()
