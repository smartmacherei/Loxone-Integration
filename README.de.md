# Loxone für Home Assistant — smartmacherei

[English](README.md) · [Änderungen](CHANGELOG.md) · [Support](https://github.com/smartmacherei/Loxone-Integration/issues) · [smartmacherei.at](https://smartmacherei.at/)

**Echtzeitwerte in Home Assistant, ohne zusätzliche Einträge in deiner Loxone-Visualisierung.**

Binde unterstützte Loxone-Geräte und Signale in Home Assistant ein, nach physischen
Geräten gruppiert. Geeignete Ein- und Ausgänge werden erkannt, ohne für jede Klemme
„In Visualisierung verwenden“ aktivieren zu müssen. Deine bestehende Visualisierung
bleibt auf die Funktionen konzentriert, die du dort tatsächlich brauchst.

Die Integration basiert auf [PyLoxone](https://github.com/JoDehli/PyLoxone), erweitert
um Geräteerkennung und automatische Einrichtung von smartmacherei.

[20 Geräte in Home Assistant ansehen](docs/screenshots/1.3.3/README.md) — echte
Geräteansichten auf Deutsch und Englisch aus der Demo-Installation.

## Was du bekommst

- **Mehr Signale mit weniger Einrichtung.** Unterstützte physische Ein- und Ausgänge
  entdecken, ohne dafür zusätzliche Bedienelemente in der Visualisierung anzulegen.
- **Zusammengehörige Kanäle unter einem Gerät.** Die physische Gerätezuordnung wird
  aus dem Miniserver-Programm übernommen, soweit dort verfügbar.
- **Echtzeitwerte für geeignete Signale.** Änderungen direkt empfangen, auch für
  unterstützte Signale außerhalb der Visualisierung.
- **Geprüfte Projektsicherung vor Änderungen.** Vollständiges Originalprogramm und
  eine Projektdatei zum Öffnen in Loxone Config aufbewahren.

**Aktuelle Veröffentlichung: 1.7.3.** Projektsicherung, automatischer Upload/Neustart, UDP-
Lebenszeichen und erneutes Laden wurden am Demokoffer geprüft. Physische
Zustandswechsel und Wiederherstellung aus der Sicherung müssen noch abgenommen werden.
Die UDP-Einrichtung im Gateway/Client-Verbund wurde an einer Anlage mit vier Miniservern
bestätigt. Gateway/Client-Anlagen: Alle Miniserver werden erkannt und gelesen; die
automatische UDP-Einrichtung lässt die Programme unverändert, solange die Option
„UDP auch im Gateway/Client-Verbund einrichten“ nicht eingeschaltet ist (siehe unten).
Weg 3 (HA → Loxone) ist neu in 1.7.0 und noch nicht an echter Hardware geprüft.

## Installation mit HACS

1. HACS → Menü → **Benutzerdefinierte Repositories**.
2. `https://github.com/smartmacherei/Loxone-Integration` als **Integration** hinzufügen.
3. **Loxone** herunterladen und Home Assistant neu starten.
4. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Loxone**.
5. Adresse, HTTP-Port und Zugangsdaten des Miniservers eingeben. Die Vorgabe ist
   `80`. Falls der Miniserver einen anderen HTTP-Port nutzt, diesen ausdrücklich eintragen.
6. Unter den Zugangsdaten zeigt das Formular die zwei Wege. **Weg 1 (HA → Loxone)** ist
   immer aktiv: Home Assistant liest Bausteine und Klemmen vom Miniserver; die Optionen
   dazu bestimmen nur, was angelegt wird. **Weg 2 (Loxone → HA)** ist optional: Der
   Miniserver sendet Echtzeitwerte per UDP. Dafür wird das Miniserver-Programm geändert,
   vor dem Einschalten den [Haftungsausschluss](#haftungsausschluss) lesen.

HACS bietet die GitHub-Veröffentlichungen dieses benutzerdefinierten Repositorys an.
PyLoxone und dieser Fork verwenden dieselbe Domain `loxone`; nur eine Variante
installieren. Ein vom Werkszustand abweichendes Passwort und Leseberechtigungen für
das Programm sind erforderlich. HA muss den Miniserver im lokalen Netz erreichen können.

### Benutzerrechte am Miniserver

Am besten einen eigenen Benutzer für Home Assistant anlegen, z. B. `homeassistant`. Welche
Rechte seine Benutzergruppe in Loxone Config braucht, hängt vom Weg ab:

| Nutzung | Rechte der Benutzergruppe |
|---|---|
| Weg 1: lesen und bedienen | Web-Interface / Apps |
| Weg 2 (UDP) und Weg 3 (HA → Loxone) | Web-Interface / Apps, **FTP** und **Loxone Config** |

Weg 2 und 3 laden das Programm vom Miniserver, laden es geändert per FTP nach `/prog` hoch
und starten es neu. Das Recht „Loxone Config“ gibt laut Loxone Administratorrechte; der
Benutzer ist damit praktisch Administrator, lässt sich als eigener Benutzer aber getrennt
sperren. Geprüft ist die Einrichtung mit einem Benutzer der Gruppe „Vollzugriff“; eine feinere
Einschränkung ist nicht getestet.

Ohne diese Rechte läuft Weg 1 weiter. Kann der Benutzer das Programm nicht lesen, fehlen nur
die zusätzlich erkannten Klemmen und die Gruppierung nach Geräten; das Log zeigt dann eine
Warnung. **Verbindung prüfen** zeigt Anmeldung, FTP-Login und Lesezugriff auf das Programm,
prüft aber keine Schreibrechte.

## Bedienung in Home Assistant

![Gerätekarte der Integration mit den beiden Knöpfen](docs/screenshots/1.7.0/integration-card-de.png)

Die Gerätekarte der Integration ist die Geräteseite deines Miniservers: **Einstellungen → Geräte &
Dienste → Loxone → Gerät mit dem Namen deines Miniservers** (so, wie er in Loxone Config heißt; im
Bild „Loxone (smartmacherei)“). Die Kachel „Loxone“ in der Integrationsübersicht zeigt die Karte
noch nicht, erst die Geräteseite. Dort sind alle drei Wege sichtbar (Darstellung der Karte in
Version 1.7.0):

| Element | Was es tut |
|---|---|
| **UDP-Status** | Weg 2. Zeigt, ob Echtzeitwerte vom Miniserver ankommen („Empfängt UDP-Daten“). Die Einrichtung selbst schaltest du unter *Konfigurieren* ein. |
| **HA → Loxone** | Weg 3. Zahl der Werte, die im Loxone-Programm als Eingänge stehen. Die Attribute `pending_add` und `pending_remove` zeigen, was ein Knopfdruck ändern würde. |
| **Home Assistant verbunden** | Weg 3. Immer an, solange die Integration läuft. Eine Neuinstallation gibt ihm das Label „loxone“ und setzt ihn von Anfang an auf die Wunschliste; nach einem Update bekommt er das Label nicht. |
| **Verbindung prüfen** | Prüft Webport, Anmeldung, FTP/TLS und UDP-Empfang. Keine Uploads, kein Neustart. Das Ergebnis kommt als Benachrichtigung. Bei Problemen immer zuerst drücken. |
| **HA-Werte ins Programm übernehmen** | Weg 3. Schreibt alle Entitäten mit dem Label „loxone“ ins Programm des Miniservers (Sicherung, Upload, Neustart). Ohne Knopfdruck ändert sich am Programm nichts (Ausnahme: Neuinstallation, siehe unten). |

So bringst du einen Wert von Home Assistant nach Loxone:

1. In HA der Entität (z. B. dem Thermostat) das Label **loxone** geben: Einstellungen → Geräte &
   Dienste → Entitäten → Entität öffnen → Zahnrad → Labels. Das Label gibt es einmal anzulegen
   (Einstellungen → Bereiche, Labels & Zonen → Labels), danach steht es in jeder Entität zur Wahl.

   ![Entitätsdialog mit dem Label loxone](docs/screenshots/1.7.0/entity-label-de.png)

2. Auf der Gerätekarte zeigt „HA → Loxone“ im Attribut `pending_add` die neuen Werte.
3. **HA-Werte ins Programm übernehmen** drücken. Der Miniserver startet kurz neu.
4. In Loxone Config das Projekt **vom Miniserver laden**. Unter Peripherie → Virtuelle Eingänge
   steht jetzt „Home Assistant - HA nach Loxone (UDP)“ mit einem Befehl je Wert, z. B. „Thermostat 1 Ist-Temperatur“. Die
   Befehle wie gewohnt auf die Seiten ziehen.
5. Ab jetzt schickt HA jede Änderung sofort, alle Werte zusätzlich alle 5 Minuten.

Ein weiterer Knopfdruck hängt neue Entitäten an und entfernt abgewählte; vorhandene Befehle
bleiben, wie sie sind, auch wenn du sie in Config umbenannt oder umgestellt hast.

Details zu den Wertregeln stehen unter [HA → Loxone (Weg 3)](#ha--loxone-weg-3-label-und-knopf).

## Automatische Echtzeiteinrichtung (UDP)

Bei neuen Installationen bietet das Formular die automatische Echtzeiteinrichtung
für geeignete entdeckte Klemmen an. Bestehende Installationen behalten ihr Verhalten,
bis du die Option ausdrücklich einschaltest.

Eine Grenze gilt für alle Wege (Vorgabe 500, oben im Formular einstellbar): So viele
zusätzlich erkannte Klemmen werden zu Entitäten, abgefragt und mit UDP-Loggern versehen;
später begrenzt sie auch Signale von Home Assistant nach Loxone. Die Abfrage selbst ist auf
200 Anfragen je 30 Sekunden und zwei gleichzeitige je Miniserver gedeckelt, damit eine sehr
große Anlage, etwa ein Gateway/Client-Verbund mit vielen Miniservern, im Umlauf abgefragt
wird statt Miniserver oder Netzwerk zu überlasten. In Home Assistant deaktivierte
Entitäten werden gar nicht abgefragt, und Geräteinterna (Online-Status,
Schutzabschaltungen, interne Temperatur, Rohformate) werden deaktiviert angelegt. Der
Miniserver antwortet so nur für das, was du wirklich nutzt. Die automatische
UDP-Einrichtung prüft das Programm einmal beim Laden oder Neuladen der Integration.
Es gibt keine regelmäßige Abfrage nach Programmänderungen.

**Die automatische Einrichtung ändert das Miniserver-Programm und startet seine
Logik kurz neu.** Dafür werden Berechtigungen zum Hochladen und Aktivieren benötigt.
Vor jeder Änderung sichert und prüft die Integration das vollständige Originalpaket
und ein in Config öffenbares `.Loxone`-Projekt.
**Scheitert die Sicherung, gibt es weder Upload noch Neustart.**

Nach dem Speichern aus Loxone Config zuerst die Verteilung an alle Clients abwarten,
dann die Loxone-Integration in HA neu laden. Dabei prüft sie die Einrichtung und ergänzt
sie bei Bedarf; das kann eine Sicherung und einen kurzen Programmneustart auslösen.
Nach einer solchen Änderung erneut das Ende des Programmstarts und der Client-Verteilung
abwarten und die Integration zur Kontrolle neu laden. Der UDP-Status weist darauf hin.
Lädt die Integration nur wegen einer unterbrochenen Verbindung neu, ändert sie das Programm nicht,
sondern meldet **Anpassung offen, nichts hochgeladen**.
Hochgeladen wird außerdem nur, wenn der Miniserver und alle Clients im Normalbetrieb sind
(SPS-Zustand 5); sonst, etwa während der Verteilung an die Clients, meldet sie
**Anpassung offen, nichts hochgeladen** mit dem Zustand je Miniserver.
Der Knopf „HA-Werte ins Programm übernehmen“ prüft ebenfalls ausdrücklich das Programm.
Während der Einrichtung nicht gleichzeitig aus Config speichern. Vor eigenen
Änderungen das aktuelle Programm **aus dem Miniserver laden**.

[Voraussetzungen, technische Details und Wiederherstellung](docs/automatic-udp.de.md)

## HA → Loxone (Weg 3, Label und Knopf)

Werte aus Home Assistant (Thermostat, Sensoren, Schalter) werden Eingänge im
Loxone-Programm, ohne in Loxone Config Objekte anzulegen:

1. In Home Assistant jeder Entität, die nach Loxone soll, das Label **loxone** geben.
2. Der Diagnose-Sensor **HA → Loxone** zeigt die Zahl der Werte im Programm und als
   Attribute `pending_add` / `pending_remove` (Entitäten, die seit dem letzten Knopfdruck
   das Label bekamen oder verloren), `unsupported` (Textzustände) und `beyond_limit`.
3. **HA-Werte ins Programm übernehmen** drücken. Die Integration lädt das aktuelle Programm
   vom Miniserver, sichert es, legt unter den virtuellen Eingängen des Gateways (bzw. des
   einzigen Miniservers) einen virtuellen UDP-Eingang „Home Assistant - HA nach Loxone (UDP)“ (Port 55556) mit einem
   Befehl je Wert an, lädt hoch und startet neu. Ohne Knopfdruck ändert sich nichts, auch
   wenn Labels kommen oder gehen. Nach dem Löschen und erneuten Hinzufügen der Integration bleiben
   die Werte im Programm; den Knopf einmal drücken, damit HA sie wieder sendet.
4. Ab dann geht jede Zustandsänderung als `<schlüssel>=<zahl>` raus, dazu alle Werte alle
   5 Minuten und nach jedem Programmwechsel. In Loxone Config das Projekt vom Miniserver
   laden und die Befehle aus der Peripherie auf die Seiten ziehen; Clients erreichen sie wie
   jeden Gateway-Eingang.

**Neuinstallation:** Eine neue Installation legt das Label **loxone** (Symbol `mdi:alpha-l-box`,
grün) selbst an, falls es fehlt, und gibt es der Entität **Home Assistant verbunden** am
Loxone-Gerät. Nur diese eine Entität steht damit auf der Wunschliste (weitere
Entitäten mit dem Label erscheinen als `pending_add` und kommen erst per Knopf ins Programm).
Die erste automatische UDP-Einrichtung schreibt den Wert zusammen mit den UDP-Loggern ins
Programm: ein Upload, ein Neustart. Enthält das Programm die Logger schon (zum Beispiel nach
dem Löschen und erneuten Hinzufügen der Integration), löst der neue Wert allein einen Upload
und Neustart aus. Ein Update einer bestehenden Installation legt die Entität ebenfalls an, aber
ohne Label und ohne Programmänderung.

**Befehlserkennung:** Die Integration legt jeden Wert als **analogen** Befehl mit der Erkennung
`<schlüssel>=\v` an. Er liefert den Wert an `AQ` und hält ihn bis zum nächsten Wert. Das gilt auch für
Ein/Aus-Werte (Schalter, Binärsensoren, `input_boolean`, `light` u. Ä.): Sie kommen als 1 oder 0 an,
und Loxone zeigt „Ein“, solange HA „Ein“ meldet. Digitale Befehle eignen sich dafür nicht (an einem
echten Miniserver gemessen): Mit `<schlüssel>=\v` lösen sie nie aus, mit `<schlüssel>=1` nur einen
Impuls, der Zustand bleibt nicht stehen.

HA sendet jeden Wert bei jeder Änderung, alle 5 Minuten, beim Start und nach jedem Programmwechsel. Ein
Wiederholen ändert am analogen Befehl nichts; nach einem Neustart des Miniservers steht der Zustand
spätestens nach 5 Minuten wieder richtig da. Ein/Aus-Werte wiederholt HA erst, wenn die automatische
Einrichtung das Programm einmal als eingerichtet bestätigt hat; vorher könnten dort noch Impulsbefehle
früherer Versionen stehen.

Eigene Befehle bleiben erhalten: Befehle mit eigener Erkennung (auch digitale wie `<schlüssel>=0` oder
`<schlüssel>=1`) und Befehle, deren Erkennung nicht mit `<schlüssel>=` beginnt. Ein eigener digitaler
Befehl löst durch das Wiederholen alle 5 Minuten aus, solange HA diesen Wert sendet. Für einen Impuls
nur beim Wechsel in Loxone die Flanke des analogen Werts auswerten.

Digitale Befehle, die frühere Versionen angelegt haben (`<schlüssel>=1` aus 1.8.1 bis 1.8.4,
`<schlüssel>=\v` aus 1.8.0), stellt die Integration beim nächsten Laden auf analog mit
`<schlüssel>=\v` um. Das ist eine Programmänderung (Sicherung, Upload, kurzer Neustart der
Miniserver-Logik) und passiert auch bei einem reinen Update. UUID, Kurzname und Titel bleiben.

Werte sind immer Zahlen: Zahlenzustände unverändert; on/off, open/closed und ähnliche als
1/0; Entitäten mit Attribut `options` als Index des Zustands; `climate` liefert Modus-Index
(`hvac_modes`), Ist-Temperatur, Solltemperatur und Aktions-Index (off, heating, cooling,
drying, idle, fan, preheating, defrosting). Textzustände stehen unter „unsupported“. Weg 3
setzt Weg 2 (automatische UDP-Einrichtung) voraus, weil er dieselbe Kette aus Sicherung,
Upload und Neustart nutzt. `udp_max_signals` begrenzt die Zahl der Werte.

## Umfang und Grenzen

[Geräteabdeckung und Abnahme](docs/device-coverage.de.md) unterscheiden native
Bedienfunktionen, lesende Zustände und Sonderformate mit dem aktuellen Prüfstand.

- Echtzeit gilt für geeignete Signale, nicht für jede Klemme. Unverdrahtete Ausgänge
  und nicht unterstützte Wertformate können weiterhin nur alle 30 Sekunden aktualisiert werden.
- Bereits visualisierte Bausteine nutzen weiterhin ihre bestehende Live-Verbindung.
  Für unterstützte entdeckte Klemmen sind keine zusätzlichen Visu-Einträge nötig.
- Automatische Programmanpassungen sind derzeit auf die geprüften Programmformate
  von Loxone Config 17.1/17.2 und Config 17.3 (Format 179, offline an einem 17.3-Projekt
  geprüft, noch nicht an Hardware) begrenzt. Andere Formate bleiben unverändert.
- Entdeckte Ausgangsschalter schreiben direkt auf die Klemme. Wenn das Loxone-Programm
  diese ebenfalls steuert, die gewünschten Entities prüfen oder Discovery abschalten.
- Die Miniserver-IP wird nicht automatisch nachgeführt. Eine stabile Adresse nutzen
  oder die Host-Einstellung anpassen.
- Gateway/Client-Anlagen: Die Erkennung liest das Gesamtprojekt, findet die Klemmen aller
  Miniserver und gruppiert sie je Miniserver; Klemmen eines Clients werden direkt am
  Client abgefragt. Die automatische UDP-Einrichtung bricht ohne die Option vor jeder
  Änderung mit dem Fehlercode `ARCHIVE_MULTIPLE_PROGRAMS` ab. WebSocket, Befehle und
  Räume laufen über das Gateway.
- Gateway/Client (1.7.0): Mit der Option „UDP auch im Gateway/Client-Verbund einrichten“ bekommt
  jeder Miniserver in seinem eigenen Programm einen eigenen Logger und eine Seite „Home Assistant - Loxone nach HA (UDP)“,
  begrenzt auf 5 Klemmen je Miniserver, plus ein Lebenszeichen je Miniserver. Batterie
  und Geräteinterna belegen keinen Platz; sie werden stattdessen alle 4 Stunden per HTTP
  gelesen. Gesamtprojekt und alle Teilprogramme werden gleich geändert;
  das Archiv wird nur auf das Gateway gespielt, das die Teilprogramme nach dem Neustart an
  die Clients verteilt. Programmformat 174 (Config 16.x) wird nur auf diesem Weg akzeptiert.
  An einer Anlage mit vier Miniservern mit 1.7.0b2 bestätigt; Sicherung trotzdem
  kontrollieren, Nutzung auf eigene Verantwortung.
- Weg 3 (HA → Loxone, 1.7.0): nur Zahlen, ein virtueller UDP-Eingang „Home Assistant - HA nach Loxone (UDP)“ auf Port
  55556 im Gateway (bzw. einzigen Miniserver), höchstens `udp_max_signals` Werte, und nur mit
  eingeschaltetem Weg 2. Textzustände werden nicht exportiert. Das Programm ändert sich nur
  beim Knopfdruck; danach in Loxone Config das Projekt vom Miniserver laden. Noch nicht an
  echter Hardware geprüft.
- Batterie und Geräteinterna werden alle 4 Stunden per HTTP gelesen und belegen nie einen
  UDP-Platz. Bei Anlagen, die vor 1.7.0 eingerichtet wurden, fallen die Batterie-Logger beim
  nächsten Speichern aus Loxone Config weg (ein Upload, ein Neustart).
- Tür-, Fenster-, Öffnungs- und Garagentorkontakte folgen den Loxone-Statustexten: Heißt
  Wert 1 dort „Geschlossen“/„closed“/„zu“, zeigt HA die Entität bei 1 geschlossen. Ohne
  solche Texte gilt die Rohpolarität.
- Zustandsupdates erreichen die Entitäten über einen internen Dispatcher. Das frühere
  Bus-Ereignis `loxone_event` wird nicht mehr ausgelöst; das hält die Recorder-Datenbank
  klein. Automationen sollten Entitätszustände nutzen; `loxone_send` für Befehle bleibt.
- Lichtstimmungen stehen als Effekte der Licht-Entität bereit (unten eine Lichtsteuerung
  vom Demokoffer mit ihren Stimmungen). Erzeugte Szenen-Entitäten wurden in 1.5.0
  entfernt; ihre Registereinträge werden automatisch bereinigt.

  ![Licht-Entität einer Loxone-Lichtsteuerung mit den Stimmungen als Effekte](docs/screenshots/1.7.0/light-moods-effects-de.png)

Nach Installation einer neuen Integrationsversion Home Assistant neu starten.

Nach dem Löschen von Geräten in Loxone Config das Programm auf dem Miniserver
speichern und die Loxone-Integration in HA neu laden. Gelöschte UUIDs werden mit
dem geprüften vollständigen Projekt abgeglichen; Offline-Geräte bleiben erhalten.
Die aktivierte automatische UDP-Einrichtung prüft das Programm bei diesem Neuladen,
ohne regelmäßige Hintergrundabfrage. Vor dem Entfernen werden die Registereinträge unter
`/config/loxone_registry_backups/<entry-id>/` gesichert. Ohne prüfbares Projekt
wird nichts bereinigt. Nicht eindeutig zuordenbare Entity-Kennungen können eine
manuelle Prüfung erfordern.

## Sicherungen und Hilfe

Die Projektsicherungen liegen bei einer Standardinstallation unter
`/config/loxone_backups/<server-id>/` und bleiben nach Deinstallation erhalten.
Zusätzlich auf einen separaten Rechner kopieren, damit sie auch bei Ausfall des
HA-Servers oder seines Datenträgers verfügbar sind.
[Original wiederherstellen](docs/automatic-udp.de.md#original-wiederherstellen).

Bei Problemen die HA-Meldung und Integrationsdiagnose prüfen. Der Diagnosestatus
unterscheidet die Einrichtung vom tatsächlichen Empfang aktueller Werte. Unveränderte
Eingänge senden möglicherweise erst bei der nächsten Änderung.

Für Support Versionsnummern und Fehlerbild angeben.
**Keine Zugangsdaten oder Projektsicherungen öffentlich hochladen.**

## Haftungsausschluss

Diese Integration ist ein unabhängiges Projekt der [smartmacherei e.U.](https://smartmacherei.at/) Sie steht in
keiner Verbindung zur Loxone Electronics GmbH und wird von dieser weder unterstützt
noch freigegeben. „Loxone“ und „Miniserver“ sind Marken der jeweiligen Inhaber.

**Die automatische Echtzeiteinrichtung (Weg 2) lädt das Miniserver-Programm herunter,
ergänzt eine Seite mit Logger-Objekten, lädt das geänderte Programm hoch und startet
die Miniserver-Logik neu.** Die Integration sichert und prüft vorher das vollständige
Original und bricht bei jeder fehlgeschlagenen Prüfung ab. Die Nutzung erfolgt dennoch
auf eigene Gefahr. Die Software wird gemäß Apache License 2.0 „wie besehen“ ohne jede
Gewährleistung bereitgestellt. Soweit gesetzlich zulässig, übernehmen die smartmacherei
e.U. und die Mitwirkenden keine Haftung für Schäden jeder Art aus der Nutzung dieser
Integration, insbesondere nicht für Verlust oder Beschädigung von Miniserver-Programmen,
Fehlfunktion oder Ausfall gebäudetechnischer Anlagen (Heizung, Beleuchtung, Beschattung,
Zutritt, Alarmanlage), Datenverlust oder Kosten einer Wiederherstellung. Erstelle vor
dem Einschalten eine eigene aktuelle Projektsicherung in Loxone Config, prüfe danach das
geänderte Programm und aktiviere die automatische Einrichtung nur auf Anlagen, die du
ändern darfst.

## Lizenz

Apache License 2.0 — [LICENSE](LICENSE), [NOTICE](NOTICE).
Basierend auf PyLoxone von JoDehli und Mitwirkenden, erweitert von smartmacherei.

## Room mapping / Raumzuordnung

[Optional room mapping during setup and in integration options / Optionale Raumzuordnung](docs/room-mapping.md).
[UDP setup diagnostics / UDP-Einrichtungsdiagnose](docs/udp-setup-diagnostics.md).

[Connection checks and diagnostic downloads / Verbindungspruefung und Diagnosedaten](docs/connection-diagnostics.md).
