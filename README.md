# Feuernetz
Erweiterte Auswertung der Daten aus [FEUERnetz](feuernetz.de).

## Daten aus FEUERnetz speichern
Die nachfolgenden Daten werden aus FEUERnetz als Eingabe für die weiteren Auswertungen benötigt.

### Einsatzdaten
#### Einsatzgrunddaten
1. Verwaltungsmodul
1. Einsätze
1. Filter nach Bedarf setzen
1. Exportieren
1. Erzeugte Datei als _Einsatzexport.csv_ im input-Ordner speichern

#### Ausrückezeiten
1. Verwaltungsmodul
1. Statistiken / Berichte
1. Einsatz - Ausrückezeiten
1. Bericht ausführen
1. als Excel exportieren
1. Erzeugte Datei als _Einsatz - Ausrückezeiten.xlsx_ im input-Ordner speichern

### Personaldaten
#### Stammdaten
1. Personalverwaltung
2. Personal suchen
3. Suchen
4. Mehrfachaktion
5. Stammdaten exportiern
6. Ausführen
7. Erzeugte Datei als _Personalliste.csv_ im input-Ordner speichern

#### Rollen
1. Verwaltungsmodul
2. Statistiken / Berichte
3. Personal - Rollenauswertung
4. Zeitraum auf den gewünschten Bereich einschränken. Alternativ: Startdatum auf 01.01.2000 setzen.
5. Bericht ausführen
6. als Excel exportieren
7. Erzeugte Datei als _Personal - Rollenauswertung.xlsx_ im input-Ordner speichern

#### Qualifikationen
1. Verwaltungsmodul
2. Statistiken / Berichte
3. Personal - Qualifikationsexport
4. Bericht ausführen
6. als Excel exportieren
7. Erzeugte Datei als _Personal - Qualifikationsexport.xlsx_ im input-Ordner speichern

#### Beförderungshistorie
1. Verwaltungsmodul
2. Statistiken / Berichte
3. Personal - Beförderungshistorie
4. Zeitraum auf den gewünschten Bereich einschränken. Alternativ: Startdatum auf 01.01.2000 setzen.
5. Bericht ausführen
6. als Excel exportieren
7. Erzeugte Datei als _Personal - Beförderungshistorie.xlsx_ im input-Ordner speichern

## Auswertung konfigurieren
Die Vorgaben stehen mit ihren Standardwerten in _src/settings.py_. Abweichende Werte können in einer Datei _.env_ im Projektordner oder als Umgebungsvariable gesetzt werden. Listen werden als JSON angegeben:
```
ehrungen_land=[25, 35, 50]
ORDNER_AUSGABE=output/neu
```

Wichtige Vorgaben:
- feuernetz_id_ignore: FEUERnetz-IDs, die zu ignorieren sind, z.B. vom FEUERnetz-Admin
- rollen_mitglieder: Rollen, die als Mitgliedschaft zählen
- einheiten_ignore: Einheiten, die nicht ausgewertet werden
- ehrungen_verband: Jahre für eine Ehrung vom Feuerwehrverband
- ehrungen_land: Jahre für eine Ehrung vom Land

Die Regeln für Beförderungs- und Ehrungsvorschläge stehen in _src/vorschlaege.py_, die verwendeten Begriffe in _GLOSSARY.md_.

## Auswertung starten
1. Repository in einen beliebigen Ordner clonen
1. Python Umgebung erstellen: ```python3 -m venv .venv```
1. Python Umgebung starten: ```source .venv/bin/activate```
1. Pakete installieren: ```pip install -r requirements.txt```
1. Ordner anlegen: ```python3 -m src.utils```
1. Exporte aus FEUERnetz im input-Ordner speichern
1. Auswertungszeitraum und Stichtage in _main.py_ anpassen
1. Auswertung starten: ```python3 main.py```

**Achtung:** Vorhandene Dateien im output-Ordner werden überschrieben. Mit einem eigenen Ordner bleibt der alte Stand erhalten:
```ORDNER_AUSGABE=output/neu python3 main.py```

Die PDF-Berichte lesen ihre Daten immer aus dem Ordner _output_. Für sie ist ein eigener Ordner daher nicht geeignet.

In _main.py_ ist festgelegt, welche Auswertungen laufen.

### Personalauswertung
- personal_JJJJMMTT.csv: Personaldaten mit Dienstzeit und Vorschlägen
- personal_ges_pivot.csv: Mitgliedschaften je Ortsteil und Abteilung
- befoerderungen_JJJJ.csv und ehrungen_JJJJ.csv: Vorschläge für die Wehrleitung
- jahresbericht: eine Namensliste je Dienstgrad und Ehrung
- grafik: Altersverteilung, Qualifikationen und Personalbewegungen
- berichte/Personalauswertung.pdf: Personalbericht mit allen Grafiken

Als tauglich gilt, wessen G26.3 am Auswertungstag noch gültig ist. Atemschutz und CSA zählen nur, wenn in FEUERnetz kein Enddatum hinterlegt ist. Beim Führerschein ist das Enddatum der Termin der nächsten Kontrolle und bleibt unberücksichtigt.

### Berichte
Für die Berichte im PDF-Format werden [Typst](https://typst.app) und Ghostscript benötigt sowie das Logo als _0_logo-FW-HMM.png_ im input-Ordner.

## Tests
```
pip install pytest
pytest
```
