Stabile Version, fasst die Vorabversionen 1.8.5b1 bis 1.8.5b5 zusammen. Am Code gegenüber 1.8.5b5 keine Änderung.

Was neu ist gegenüber 1.8.4:

- **Loxone Config 17.3 (#23):** Config 17.3 speichert das Programm im Objektformat 179. Die automatische UDP-Einrichtung brach bisher mit `PROGRAM_FORMAT_UNSUPPORTED` ab. 179 ist freigegeben, für Einzelanlagen und Gateway/Client. Bei einem nicht freigegebenen Format nennt die Meldung das gefundene Format und die Config-Version.
- **Ein/Aus-Werte HA → Loxone:** Schalter, Binärsensoren, `input_boolean` u. Ä. halten ihren Zustand in Loxone statt nur einen Impuls auszulösen.
- **Upload nur im Normalbetrieb (#17):** Vor jedem Programm-Upload fragt die Integration den SPS-Zustand des Miniservers und aller Clients ab. Nach einem Neuladen wegen Verbindungsverlust (etwa beim Speichern aus Config) lädt sie nichts hoch.
- **Bausteinparameter:** Die Parameter der Funktionsbausteine erscheinen als Zahl-Entitäten; mit dem Label `loxone` über Weg 3 aus HA verstellbar, nur bei Einzelanlagen.
- **Energieflussmonitor (#22):** Netz-, Produktions-, Speicher- und Knotenleistung als Leistungssensoren mit Einheit.
- **Farblichter und Szenen (#24):** Eine Szene mit Farbe und Helligkeit schaltet ein ausgeschaltetes Licht ein.
- **Gateway/Client mit Client auf eigenem Port (#28):** Der UDP-Empfang startet; läuft er nicht, nennen Knopf, UDP-Status und Diagnose die Ursache.
- **Viele Korrekturen** aus einem Code-Review (Raumregler, Brandmelder, Verbindungsaufbau, Neuladen, HA-2026.11-Warnungen), Einzelheiten im CHANGELOG.
- **Doku:** Die Gerätekarte mit UDP-Status, „Verbindung prüfen“ und „HA-Werte ins Programm übernehmen“ ist die Geräteseite des Miniservers und heißt wie der Miniserver in Loxone Config.

Wichtig beim Update von 1.8.4:

- **Programmänderung beim ersten Laden:** Digitale Befehle, die die Integration für Ein/Aus-Werte angelegt hat, stellt sie auf analog um (Sicherung, Upload, kurzer Neustart der Miniserver-Logik). Einen passenden Zeitpunkt wählen.
- **Nach einem Abbruch mit `PROGRAM_FORMAT_UNSUPPORTED`:** Der Abbruch geschah vor jeder Sicherung und jedem Upload und sperrt keine Wiederholung, auch wenn die Meldung den allgemeinen Satz zu gesperrten Aktivierungsversuchen enthält. Nach dem Update und dem Neustart von HA läuft die Einrichtung von selbst neu.
- **Gateway/Client:** Für die automatische Einrichtung im Verbund müssen „Echtzeitwerte per UDP automatisch einrichten“ und „UDP auch im Gateway/Client-Verbund einrichten“ eingeschaltet sein.

Validierung:

- **Tests:** in GitHub Actions ohne HA und mit HA 2026.11.2, siehe die Vorabversionen.
- **Mit echten Daten:** das 17.3-Programm aus #23 (Gateway und 3 Clients, offline), Demo-Koffer mit Firmware 17.2.
- **Nicht an Hardware geprüft:** Neuanlage der UDP-Einrichtung an einem Miniserver mit Config 17.3, SPS-Zustand am Gen1-Miniserver (#17), Bausteinparameter über Weg 3, Client auf Port 88.
