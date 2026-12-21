Vorabversion mit den Fehlerkorrekturen aus einer vollständigen Prüfung von 1.8.5. Tester gesucht: Alles ist offline getestet, aber noch nicht an einem Miniserver.

Die wichtigsten Korrekturen (vollständig im CHANGELOG):

- **Raumzuordnung:** Wurde nach dem Update auf 1.8.5 ein Raum einem anderen HA-Bereich zugeordnet, startete die Integration nicht mehr. Bei neuen Installationen bekamen Geräte mit Bausteinparametern keinen Bereich. Beides ist behoben, betroffene Installationen werden beim nächsten Laden repariert.
- **HA-Werte bleiben im Programm:** Nach dem Löschen und erneuten Hinzufügen der Integration entfernte die automatische Prüfung alle bisherigen HA-Werte. Das passiert nicht mehr.
- **Keine Extra-Impulse:** Alte Ein/Aus-Befehle aus 1.8.1 bis 1.8.4 lösen nicht mehr beim Start und alle 5 Minuten aus.
- **Eigene digitale Befehle** im UDP-Eingang der Integration bleiben digital.
- **Upload-Sperre:** Sie berücksichtigt jeden Miniserver, auch bei gleichen Namen, und gilt auch, wenn direkt nach einem Verbindungsverlust von Hand neu geladen wird.
- **Verbindung:** Ein Verbindungsverlust lädt nur noch den betroffenen Miniserver neu. `websockets` ab Version 17 funktioniert. Es bleiben keine Verbindungen mehr offen.
- **Geräte:**
  - Alarm, Tore, Jalousien, Lichter und Klima zeigen nach dem Laden keinen falschen Zustand mehr.
  - Lüftungen lassen sich ein- und ausschalten.
  - Klima-, Lüftungs- und Lichtszenen senden die richtigen Werte.
  - Texteingaben sind beschreibbar.

Was sich im Verhalten ändert:

- **Kurz unbekannt:** Bis zum ersten Wert vom Miniserver sind die genannten Geräte „unbekannt“ oder „nicht verfügbar“.
- **Schalter** zeigen den Zustand, den der Miniserver meldet, nicht mehr sofort den gesendeten.
- **Komfortschalter:** Erneutes Einschalten bei laufendem Nachlauf sendet nichts mehr.
- **Entfernen von HA-Werten:** Automatische Prüfungen entfernen erst Werte, nachdem „HA-Werte ins Programm übernehmen“ einmal gedrückt wurde.
- **Alter Raumregler:** Eine relativ zur Komforttemperatur festgelegte Temperatur lässt sich nicht mehr mit einem festen Wert überschreiben.

Vor dem Testen:

- Das Loxone-Projekt in Loxone Config zusätzlich selbst sichern. Ist die automatische UDP-Einrichtung eingeschaltet, kann die Integration beim ersten Laden das Programm anpassen (Sicherung, Upload, kurzer Neustart der Miniserver-Logik).
- In HACS bei der Loxone-Integration die Vorabversionen einschalten, 1.8.6b1 installieren und Home Assistant neu starten. Zurück geht es über HACS mit einer älteren Version.

Bitte testen und melden, auch wenn alles klappt:

1. Nach dem Update: Lädt die Integration, und zeigt der UDP-Status keinen Fehler?
2. Einen Raum in den Optionen einem anderen HA-Bereich zuordnen. Sind die Geräte danach dort?
3. Alarm, Tore, Jalousien, Licht, Klima und Lüftung: Stimmen die Zustände nach einem Neuladen, und kommen Befehle und Szenen an?
4. Mit HA → Loxone: Kommen Ein/Aus-Werte und Zahlen in Loxone richtig an, auch nach einem Neustart des Miniservers?
5. Mit Loxone Config 17.3: Läuft die automatische UDP-Einrichtung durch?
6. Mit Gateway/Client: Läuft die Verteilung nach „In Miniserver speichern“ ohne Hänger durch (#17)?

Bei Fehlern bitte Version, Firmware, Miniserver-Typ und die Meldung angeben. Die Diagnosedaten enthalten das vollständige Programm, bitte nur vertraulich weitergeben.

Validierung:

- **Tests:** ohne HA 487 bestanden (188 übersprungen), mit HA 2026.11.2 675 bestanden (dazu 60 Teiltests), in GitHub Actions. Die Änderungen wurden vor dem Mergen zweimal unabhängig geprüft.
- **Mit echten Projekten (offline):** Das Aufräumen von Parameter-Verdrahtungen entfernt an 5 Loxone-Projekten kein fremdes Objekt.
- **Nicht an Hardware geprüft:** alle Änderungen dieser Version, die Neuanlage der UDP-Einrichtung mit Config 17.3, der SPS-Zustand eines Gen1-Miniservers während der Verteilung (#17).
