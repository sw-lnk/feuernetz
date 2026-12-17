from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Angaben zur Kommune
    kommune_name: str = "Stadt Hamminkeln"
    postleitzahlen: list[int] = [46499]
    amtlicher_gemeindeschluessel: str = "05170012"  # Amtliche Gemeindeschlüssel (AGS)

    # Individuelle Vorgaben
    abteilungen: list[str] = [
        "Einsatzabteilung",
        "Unterstützungseinheit",
        "Ehrenabteilung",
        "Jugendfeuerwehr",
        "Kinderfeuerwehr",
    ]
    ortsteile: list[str] = [
        "Hamminkeln",
        "Dingden",
        "Brünen",
        "Loikum",
        "Wertherbruch",
        "Mehrhoog",
    ]
    einheiten: list[str] = ["HMM.1", "HMM.2", "HMM.3", "HMM.4", "HMM.5", "HMM.6"]

    # Personalauswertung
    rollen_mitglieder: list[str] = [
        "Mitglied",
        "Mitglied (Beamter)",
        "Zweitmitglied (Doppelmitgliedschaft)",
    ]

    einheiten_ignore: list[str] = [
        "Stadt Hamminkeln",
        "Vorgeplante überörtliche Hilfe",
        "Stabsstellen und Fachberater",
        "Funkwerkstatt",
        "IuK Gruppe",
        # "Externe Feuerwehr",
    ]

    ehrungen_verband: list[int] = [10, 40, 50, 60, 70, 75, 80]
    ehrungen_land: list[int] = [25, 35, 50]

    # Einsatzauswertung
    stichworte_brand: list[str] = [
        "Brand: Großbrand (mehr als 3 C-Rohre)",
        "Brand: Kleinbrand A (max. 1 kleines Löschgerät)",
        "Brand: Kleinbrand B (max. 1 C-Rohr)",
        "Brand: Mittelbrand (2-3 C-Rohre)",
    ]
    stichworte_th: list[str] = [
        "Tech. Hilfe: Betriebsunfall",
        "Tech. Hilfe: Einsturz baulicher Anlage",
        "Tech. Hilfe: Gefahr durch Tier",
        "Tech. Hilfe: Mensch in Notlage",
        "Tech. Hilfe: Sonstiges",
        "Tech. Hilfe: Tier in Notlage",
        "Tech. Hilfe: Verkehrsunfall und -störung",
        "Tech. Hilfe: Wasser- und Sturmschaden",
    ]

    stichworte_cbrn: list[str] = [
        "CBRN: biologischer Gefahrstoff",
        "CBRN: Gasausströmung",
        "CBRN: Gasfreisetzung",
        "CBRN: Gefahrguteinsatz (Transport)",
        "CBRN: Gefahrstoffeinsatz (Lagerung)",
        "CBRN: Mensch in Notlage",
        "CBRN: radioaktiver oder nuklearer Gefahrstoffen",
        "CBRN: Ölspureinsatz",
        "CBRN: Ölunfall",
    ]

    stichworte_fehlalarm: list[str] = [
        "Fehlalarm: Blinde Alarme (Anscheinsgefahr, in gutem Glauben)",
        "Fehlalarm: Blinde Alarme durch Rauchwarnmelder",
        "Fehlalarm: Böswillige Alarme (auch vorsätzliche Auslösung einer Brandmeldeanlage)",
        "Fehlalarm: Falschalarme in Brandmeldeanlagen",
    ]

    stichworte_sonstige: list[str] = [
        "Brand: Überörtlicher Einsatz außerhalb NRW",
        "Brand: Überörtlicher Einsatz in NRW",
        "Sonstiges: Brandsicherheitswache",
        "Sonstiges: First Responder",
        "Sonstiges: Sonstiges",
        "Tech. Hilfe: Überörtlicher Einsatz außerhalb NRW",
        "Tech. Hilfe: Überörtlicher Einsatz in NRW",
    ]

    # Ordnernamen
    ORDNER_SRC: str = "src"
    ORDNER_EINGABE: str = "input"
    ORDNER_AUSGABE: str = "output"
    ORDNER_JAHRESBERICHT: str = "jahresbericht"
    ORDNER_AUSGABE_GRAFIK: str = "grafik"
    ORDNER_REPORT: str = "berichte"

    # Dateinamen Export FEUERnetz
    einsatz_grunddaten: str = "Einsatzexport.csv"
    einsatz_details: str = "Einsatz - Ausrückezeiten.xlsx"

    # Datumsformate
    zeitzone: str = "Europe/Berlin"
    DATUM_FORMAT_JMT: str = "%Y-%m-%d"
    DATUM_FORMAT_TMJ: str = "%d.%m.%Y"
    DATUM_FORMAT_TMJ_Zeit: str = "%d.%m.%Y %H:%M"
    DATUM_FORMAT_JMT_Zeit_Sek: str = "%Y-%m-%d %H:%M:%S"
    DATUM_FORMAT_TMJ_Zeit_Sek: str = "%d.%m.%Y %H:%M:%S"
    DATUM_AUSGABE: str = DATUM_FORMAT_TMJ

    # Ausgabe-Datei-Namen
    daten_auswertung_einsatz: str = "daten_auswertung_einsatz.json"

    # FEUERnetz Systemparameter
    # feuernetz_id_prefix: str = "Fw"
    feuernetz_id_ignore: list[str] = ["Fw000001", "Fw001000"]

    # Logger
    DEBUG: bool = False
    LOG_FILE: str = "log"


# Instanziiert die Einstellungen
settings = Settings()
