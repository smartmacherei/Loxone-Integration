# Changelog

Alle nennenswerten Änderungen an dieser Integration.
Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/).

## [1.8.6b1] - 2026-12-21 (Vorabversion)

Fehler aus einer vollständigen Prüfung von 1.8.5. Alles offline mit Home Assistant 2026.11.2
getestet, nichts davon an einem Miniserver.

Raumzuordnung:

- Behoben: Mit Bausteinparametern (seit 1.8.5b3) startete die Integration nicht mehr, wenn nach dem
  Update ein Raum einem anderen HA-Bereich zugeordnet wurde. Bei neuen Installationen bekamen Geräte
  mit Parametern keinen Bereich. Parameter gehören jetzt zum Raum ihres Bausteins. Eine von HA
  abgelehnte Zuordnung steht im Log und hält die Einrichtung nicht mehr auf. Betroffene Installationen
  werden beim nächsten Laden repariert; manuell gesetzte Bereiche bleiben. Blieb ein Gerät im falschen
  Bereich, den Bereich einmal von Hand setzen.
- Behoben: Der Dienst `loxone.sync_areas` brach mit HA 2026.11 bei Entitäten ohne eigenen Namen ab.
  Jetzt setzt er dort den Bereich am Gerät, falls es noch keinen hat.

HA → Loxone (Weg 3):

- Behoben: Nach dem Löschen und erneuten Hinzufügen der Integration nahm die automatische Prüfung alle
  bisherigen HA-Werte aus dem Programm. Automatische Prüfungen entfernen jetzt nichts mehr, bevor
  der Knopf „HA-Werte ins Programm übernehmen“ einmal gedrückt wurde. Das gilt auch für bestehende
  Installationen.
- Behoben: Ein/Aus-Werte wurden seit 1.8.5b1 beim Start und alle 5 Minuten wiederholt, auch wenn im
  Programm noch die Impulsbefehle aus 1.8.1 bis 1.8.4 standen; jede Wiederholung löste dort einen
  Impuls aus. Solange ein Wert noch so einen Befehl hat, geht er nur bei einer echten
  Zustandsänderung raus. Konnte das Programm beim Laden nicht gelesen werden, gilt das für alle
  Ein/Aus-Werte.
- Behoben: Eigene digitale Befehle auf einem Schlüssel der Integration (`<schlüssel>=1` als Impuls,
  `<schlüssel>=2` für eine Option) wurden auf analog umgestellt. Sie bleiben jetzt unverändert. Hat
  ein Schlüssel nur solche Befehle, legt die Integration ihren analogen Befehl einmal dazu an.
- Behoben: Schlug der Programm-Download beim Laden fehl, entfernte der Knopf die Verdrahtung der aus HA
  gesteuerten Bausteinparameter. Sie bleibt jetzt erhalten.
- Behoben: Wurde ein Baustein mit so einem Parameter in Loxone Config gelöscht, blieben Analogspeicher
  und Verweise im Programm zurück. Der nächste Knopfdruck räumt sie auf.
- Behoben: Einige Bausteinparameter zeigten `$$STRING::…$$` als Einheit, und am MediaClient waren vier
  Lautstärken doppelt.

Upload und Sicherung:

- Behoben: Hatten zwei Miniserver im Verbund denselben Namen, zählte vor dem Upload nur der Zustand des
  zuletzt gefragten. Jetzt zählt jeder.
- Behoben: Eine abgebrochene Sicherung (Speicher voll, HA beendet) sperrte die Einrichtung für dieses
  Programm dauerhaft. Sicherungen werden jetzt unter einem vorläufigen Namen geschrieben, beschädigte
  neu angelegt.

Verbindung:

- Behoben: Ein Verbindungsverlust lud alle Miniserver-Einträge neu. War einer davon gerade in der
  Einrichtung, blieb ein anderer dauerhaft entladen. Jetzt lädt nur der betroffene Eintrag neu, und
  `loxone.reload` behandelt jeden Eintrag für sich.
- Behoben: Mit `websockets` ab Version 17 schlug jedes Senden fehl, und die Integration lud etwa jede
  Sekunde neu. Unerwartete Fehler werden außerdem mit wachsendem Abstand bis 5 Minuten wiederholt.
- Behoben: Bei jedem Laden blieb eine WebSocket-Verbindung zum Miniserver offen.
- Behoben: Nach einem manuellen Neuladen löste ein noch wartender Verbindungsversuch ein zweites aus.
  Auch das manuelle Neuladen direkt nach einem Verbindungsverlust lädt kein Programm hoch.
- Behoben: Verweigerte der Miniserver die Token-Erneuerung, wurde sie jede Sekunde wiederholt. Jetzt
  meldet sich die Integration neu an.
- Sicherer: Das Debug-Log enthält keine Token, Hashes und Benutzernamen aus dem WebSocket mehr.
  Debug-Logs älterer Versionen nicht veröffentlichen.
- Verbessert: Die Registry-Bereinigung liest das Programm nicht mehr in der Ereignisschleife von HA.

Geräte:

- Behoben: Alarmanlage, Tore, Fenster, Jalousien, Audiozonen, Lichtsteuerungen, Dimmer, Klimageräte und
  der Raumregler V2 zeigten nach jedem Laden kurz einen falschen Zustand (unscharf, geschlossen, aus,
  an). Automationen konnten darauf auslösen. Bis zum ersten Wert sind sie jetzt unbekannt oder nicht
  verfügbar.
- Behoben: `fan.turn_on`, `fan.turn_off` und `fan.toggle` wurden von HA abgelehnt. Drehzahl und
  Voreinstellung aus einer Szene kommen jetzt beide an.
- Behoben: „Einschalten“ eines laufenden Komfortschalters schaltete ihn dauerhaft ein (`on`, seit
  1.8.5b3). Jetzt wird nichts gesendet, der Nachlauf bleibt.
- Geändert: Schalter zeigen den Zustand, den der Miniserver meldet, nicht mehr sofort den gesendeten.
  Entdeckte Klemmen zeigen ihn weiter sofort.
- Behoben: `climate.set_temperature` beachtet `hvac_mode`, und direkt nach einem Moduswechsel (Szene)
  gilt die Temperatur für den neuen Modus. Am Raumregler V2 ändert sie bei laufender manueller
  Übersteuerung die Übersteuerung statt der Komforttemperatur.
- Geändert: Am alten Raumregler lässt sich eine Temperatur, die relativ zur Komforttemperatur festgelegt
  ist, nicht mehr mit einem festen Wert überschreiben; HA zeigt eine Fehlermeldung.
- Behoben: Eine Szene mit Stimmung und Helligkeit sendet beides. Helligkeit 1 schaltet einen Dimmer nicht
  mehr aus. Die Lautstärke wird gerundet statt abgeschnitten.
- Behoben: Texteingaben gibt es jetzt als beschreibbare Entität (`text`); bisher wurde sie nie angelegt.
  Der Sensor bleibt.
- Behoben: Radiobausteine ohne „Alles aus“ bieten die Option nicht mehr an.
- Behoben: Die Dienste für Sonnenautomatik und Beschattung überspringen Tore und Fenster in einem Bereich,
  statt abzubrechen.

## [1.8.5] - 2026-12-21

- Finale Version von 1.8.5b5, am Code keine weitere Änderung. Sie fasst die Vorabversionen
  1.8.5b1 bis 1.8.5b5 zusammen:
  - Ein/Aus-Werte von HA → Loxone halten ihren Zustand; von der Integration angelegte
    digitale Befehle werden beim Laden auf analog umgestellt, was eine Programmänderung
    auslöst (1.8.5b1).
  - Nach einem Neuladen wegen Verbindungsverlust lädt die Integration kein Programm hoch
    (1.8.5b2).
  - Vor jedem Upload prüft sie den SPS-Zustand aller Miniserver und lädt nur im
    Normalbetrieb hoch (1.8.5b3, Issue #17).
  - Bausteinparameter erscheinen als Zahl-Entitäten, bei Einzelanlagen per Weg 3 aus HA
    verstellbar (1.8.5b3), dazu viele Korrekturen aus einem Code-Review (1.8.5b3).
  - Loxone Config 17.3 (Programmformat 179) ist für die automatische UDP-Einrichtung
    freigegeben; vorher Abbruch mit `PROGRAM_FORMAT_UNSUPPORTED` (1.8.5b4, Issue #23).
  - Energieflussmonitor als Leistungssensoren mit Einheit; Farblichter aus Szenen schalten
    ein (1.8.5b4, Issues #22, #24).
  - Gateway/Client mit einem Client auf eigenem Port; klare Meldung, wenn kein UDP-Empfang
    läuft (1.8.5b5, Issue #28).
  Die Einzelheiten stehen in den Abschnitten der Vorabversionen darunter.
- Doku: Die Gerätekarte der Integration ist die Geräteseite des Miniservers und heißt wie der
  Miniserver in Loxone Config, nicht „Loxone (smartmacherei)“ (PR #31).

## [1.8.5b5] - 2026-11-26 (Vorabversion)

- Behoben: Gateway/Client-Anlagen mit einem Client auf einem anderen Port als 80. Loxone Config
  schreibt den Port in die Adresse des Clients („192.168.1.11:88“), die Integration übernahm ihn in
  den Host. Der UDP-Empfang konnte den Client deshalb nicht als Absender auflösen, meldete
  „UDP-Port nicht verfügbar“ und startete nicht. Ohne ihn gab es keine automatische
  UDP-Einrichtung, und „HA-Werte ins Programm übernehmen“ verlangte eine Option, die schon
  eingeschaltet war. Mit demselben Host scheiterten auch die Abfrage der Client-Klemmen und die
  SPS-Zustandsprüfung vor einem Upload. Der Port wird jetzt abgetrennt; es gilt `SLAVE/@Port`, dann
  der Port aus der Adresse, dann `ExP`. Issue #28.
- Robuster: Lässt sich eine Miniserver-Adresse nicht auflösen, überspringt der UDP-Empfang nur
  diesen Absender und warnt im Log; für die übrigen läuft er weiter. Löst keine Adresse auf, startet
  er wie bisher nicht, statt jedes Paket stillschweigend zu verwerfen. Das Log nennt jetzt den Grund,
  warum der Empfang nicht startet.
- Verbessert: Ist „Echtzeitwerte per UDP automatisch einrichten“ eingeschaltet, läuft aber kein
  UDP-Empfang, nennen der Knopf „HA-Werte ins Programm übernehmen“, der UDP-Status und die Diagnose
  die Ursache: `receiver_failed` (Port belegt oder keine Adresse auflösbar), `discovery_off`
  („Weitere Ein- und Ausgänge erkennen“ aus) oder `udp_port_off` (kein UDP-Port). Bisher verlangten
  sie, die schon eingeschaltete Option einzuschalten.

## [1.8.5b4] - 2026-11-26 (Vorabversion)

- Behoben: Loxone Config 17.3 speichert alle Objekte im Format 179. Die automatische
  UDP-Einrichtung ließ nur 175 und 178 zu (im Gateway/Client-Verbund zusätzlich 174) und brach
  bei jedem mit 17.3 gespeicherten Projekt mit `PROGRAM_FORMAT_UNSUPPORTED` ab, bei Einzelanlagen
  wie im Verbund. 179 ist jetzt freigegeben. Im Vergleich mit Format 174 (Config 16.1) im selben
  Kundenprojekt behalten alle Objekttypen, die die Integration schreibt, ihre Attribute und
  Kindelemente. Mit dem 17.3-Programm aus Issue #23 (Gateway und 3 Clients) findet die
  Einrichtung alle Objekte und ändert nichts. Das Neuanlegen an einem Miniserver mit 17.3 ist
  nicht an Hardware geprüft. Issue #23.
- Verbessert: Scheitert die Einrichtung an einem nicht freigegebenen Programmformat, nennen
  Status, Log, Diagnose und Benachrichtigung das gefundene Objektformat und die Config-Version,
  z. B. „Gespeichert mit Loxone Config 17.3.11.12“, und als nächsten Schritt die freigegebenen
  Formate: bei einem älteren Projekt mit Config 17.1 oder neuer speichern, bei einem neueren auf
  ein Update warten. Ausgegeben werden nur ASCII-Ziffern (`format_details`). Fehlt dagegen der
  Miniserver-Bezug eines Programms, nennt die Meldung kein Format.
- Neu: Energieflussmonitor. Netz-, Produktions- und Speicherleistung (`Gpwr`, `Ppwr`, `Spwr`)
  und die Leistung jedes Knotens (`actual0…N`, benannt nach dem Knoten der obersten Ebene, auf
  den `actualEfmState` zeigt) erscheinen als Sensoren in der Einheit des Bausteins
  (`actualFormat`, meist kW) mit Geräteklasse Leistung und Zustandsklasse `measurement`.
  Vorzeichen wie von Loxone: Netz > 0 = Bezug, Speicher > 0 = Entladung. Dazu der CO2-Faktor in
  kg/kWh und der Export- und Importpreis je kWh als Zahl ohne Währung. Grundlage ist der
  Abschnitt EnergyFlowMonitor im Structure File von Loxone. Nicht dokumentierte Werte
  (`selfConsumption`, `storageChargeFromProduction`, deren Summen, `jLocked`) bleiben Rohwerte.
  Bestehende Entitäten behalten Entity-ID und Verlauf. Issue #22.
- Behoben: Rohwerte von Bausteinen ohne eigene Umsetzung legten ihr Gerät unter dem Namen des
  zuerst angelegten Zustands an, etwa „Energieflussmonitor: jLocked“. Das Gerät heißt jetzt wie
  der Baustein. Das betrifft alle solchen Bausteine; selbst vergebene Gerätenamen bleiben.
- Behoben: Farblichter (RGB, LumiTech, Tunable White) unter einer Lichtsteuerung blieben aus,
  wenn eine Szene Farbe oder Farbtemperatur zusammen mit Helligkeit setzte. Gesendet wurde die
  gespeicherte Helligkeit, nach dem Ausschalten also 0. Jetzt gilt die Helligkeit aus dem Aufruf,
  sonst die letzte Helligkeit über 0, sonst 100 %. Einfaches Einschalten sendet die letzte Farbe
  bzw. Farbtemperatur mit dieser Helligkeit statt `On`, das `ColorPickerV2` nicht kennt.
  Beitrag von BlackEntrance, PR #13, Issue #24.

## [1.8.5b3] - 2026-11-18 (Vorabversion)

- Neu: Bausteinparameter in HA. Jeder Funktionsbaustein bringt seine Parameter (z. B. Fahrzeit
  auf/ab der Beschattung, Nachlaufzeit der Präsenz) als Zahl-Entitäten unter „Konfiguration“ an
  sein Gerät. Welche Anschlüsse Parameter sind, steht in `block_parameters.json`, erzeugt mit
  `scripts/build_block_parameters.py` aus der Bausteindoku von Loxone Config 17.2.10.21. Gelesen
  wird der Wert aus dem Programm, das HA beim Laden und danach einmal täglich per HTTP holt: kein
  UDP, keine 30-Sekunden-Abfrage, keine Anrechnung auf `udp_max_signals`. Vom Anwender verdrahtete
  Parameter fehlen. Parameter von Bausteinen mit Visu-Häkchen sind aktiv, die von reinen
  Logikbausteinen deaktiviert angelegt.
- Neu (ungeprüft an echter Hardware): Parameter aus HA verstellen über Weg 3. Bekommt eine
  Parameter-Entität das Label `loxone` und wird „HA-Werte ins Programm übernehmen“ gedrückt,
  legt die Integration je Parameter einen Wert- und einen Übernahmebefehl am Weg-3-Eingang an
  und verdrahtet auf der Seite des Bausteins: Wert → Analogspeicher (Remanenz an) → Parameter.
  HA sendet Wert, dann `<key>.set=1` und `<key>.set=0`; die Flanke übernimmt den Wert. Der
  Speicher hält ihn über einen Neustart des Miniservers, auch ohne HA. Label entfernen und Knopf
  drücken entfernt die Verdrahtung; dann gilt wieder der Wert aus dem Programm. Nur
  Einzelanlagen, kein Gateway/Client. Ohne Verdrahtung lehnt die Entität Änderungen mit Hinweis
  ab. Die übernommenen Parameter zählen wie jeder Weg-3-Wert zur Grenze `udp_max_signals`.
- Verbessert: Scheitert die UDP-Einrichtung an einer eigenen Prüfung, nennen Status, Log und
  Diagnose diese Prüfung jetzt als `reason`, zum Beispiel `Ambiguous or missing VirtualInCaption`
  oder `Foreign object uses the HA values short name`. Der Status zeigt sie auch als
  `error_reason`, die Benachrichtigung im Fehlertext. Bisher stand bei `PROGRAM_PREPARE_FAILED`
  nur `ValueError`. Ausgegeben wird nur, was exakt in einer festen Liste steht; diese Texte
  nennen eine Prüfung und nie einen Wert. Andere Fehlertexte, Serverantworten und
  Projektinhalte bleiben draußen.
- Behoben: Die Bereinigung gelöschter Einträge lief im Gateway/Client-Verbund nie, im Log stand
  `Loxone registry cleanup skipped (ValueError)`. Sie arbeitet jetzt mit dem Gesamtprojekt,
  auch ohne die Beta-Option für den Verbund, und schreibt wie bisher zuerst eine Sicherung. Auf
  einer solchen Anlage kann der erste Lauf deshalb erstmals Einträge entfernen: nur
  Entitäten und Geräte, die im ganzen Projekt und in der Struktur des Miniservers fehlen und
  in HA nicht geladen sind.
- Sicherer: Die Bereinigung läuft nur noch, wenn das Projekt den ganzen Verbund abdeckt: je
  Miniserver ein Programm, das Gateway ist vorhanden und kein Client fehlt. Ein einzelnes
  Teilprogramm galt bisher als vollständiges Projekt und hätte die Einträge der anderen
  Miniserver als gelöscht behandeln können. Das Log nennt jetzt, warum sie übersprungen wurde.
- Behoben: Die automatische UDP-Einrichtung brach mit `PROGRAM_PREPARE_FAILED` ab
  (`Duplicate UUID in patched program`), sobald das Projekt ein Anlagenschema mit platzierten
  Objekten enthielt. Das Anlagenschema führt jedes platzierte Objekt mit dessen UUID
  (`<SObj U="…">`), und die Prüfung auf doppelte UUIDs hielt diese Verweise für zweite Objekte.
  Sie lehnt jetzt nur noch UUIDs ab, die durch die Änderung der Integration öfter vorkommen als
  im Originalprogramm. Betraf ebenso HA-Werte (Weg 3) und Bausteinparameter. Nachgestellt mit
  dem Programm aus Issue #14 (Einzelanlage); Issue #6 (Gateway/Client) zeigt denselben Verlauf.
- Behoben: Intelligente Raumregelung. Stand der Regler in der Loxone-App auf „Heizen“ oder
  „Kühlen“ (Automatik, nur Heizen bzw. nur Kühlen), zeigte HA „Auto“; der manuelle Kühlbetrieb
  erschien als „Heizen/Kühlen“. HA zeigt jetzt Heizen bzw. Kühlen. „Heizen“ und „Kühlen“ aus HA
  schalten wie die App in diese Automatik-Betriebsarten statt in die manuellen. Eine in HA
  gesetzte Temperatur ändert dann die Komforttemperatur bis zum Ende des nächsten
  Komfortzeitraums, statt eine manuelle Temperatur zu setzen. Im Komfort- und Sparbetrieb
  verschiebt sie dafür den Komfort-Offset um die gewünschte Änderung des aktuellen Sollwerts, wie
  in PyLoxone; bisher rechnete sie ihn immer von der Komforttemperatur fürs Heizen aus, auch beim
  Kühlen. Bei „Aus“ und im Gebäudeschutz bleibt die Komforttemperatur der Bezug, sonst landete
  der Frostschutz-Sollwert im Offset. Issue #16.
- Neu: Die automatischen Tests laufen in GitHub Actions bei jedem Push und Pull Request, ohne
  Home Assistant unter Python 3.12 und mit Home Assistant 2026.11.2 unter Python 3.14. Drei
  HA-Testdateien hingen seit HA 2026.11 im Aufbau, weil die Tests `async_initialize()` der
  Konfigurationseinträge nicht aufriefen; sie laufen wieder.
- Behoben: Die Raumzuordnung las die mit HA 2026.11 veraltete Geräte-Eigenschaft
  `DeviceEntry.config_entries`, die mit HA 2027.10 wegfällt, und behandelte Geräte mit nur
  `config_entry_id` als geteilt, ordnete sie also keinem Bereich zu. Jetzt liest sie
  `config_entry_id` und ordnet solche Geräte wieder zu.
- Behoben: Testpakete aus unveröffentlichten Ständen meldeten die Version der letzten
  Veröffentlichung (z. B. 1.8.5b2), ihre Diagnosen ließen sich davon nicht unterscheiden. Jetzt
  tragen sie eine Entwicklungsversion der nächsten (z. B. 1.8.5b3.dev5); die nächste
  Veröffentlichung wird weiter als Update angeboten.
- Behoben: Nach dem Umbenennen einer verdrahteten Parameter-Entität in HA zeigten die beiden
  Eingangsverweise im hochgeladenen Programm noch auf die gelöschten UDP-Befehle, und HA zeigte
  den Parameter trotzdem als von HA gesteuert. „HA-Werte ins Programm übernehmen“ verdrahtet ihn
  jetzt neu mit den Befehlen der umbenannten Entität.
- Behoben: Hatte man in Loxone Config nur den Analogspeicher der Integration gelöscht, scheiterte
  danach jede Prüfung mit `Duplicate UUID in patched program`. Hatte man nur die beiden
  Eingangsverweise gelöscht, galt der Parameter weiter als verdrahtet und wurde nie
  wiederhergestellt. Jetzt entfernt die Integration die übrigen eigenen Objekte und baut die
  Verdrahtung neu auf; steuert HA den Parameter nicht mehr, entfernt sie auch die Reste.
- Verbessert: Fehlt beim Verdrahten der Anschluss eines Parameters, nennt der UDP-Status jetzt
  die Prüfung (`Cannot locate parameter connector`) statt „Ursache unbestätigt“.
- Behoben: Ein einzelnes fehlerhaftes Websocket-Paket des Miniservers (unbekannter
  Nachrichtentyp, ungültiger Header, kaputtes JSON) beendete den Empfang; danach kamen keine
  Zustandsänderungen mehr an. Jetzt wird es übersprungen, spätere Werte kommen weiter an.
  Übersprungene und nicht zuordenbare Pakete werden ohne Inhalt protokolliert (nur Typ und
  Länge), damit keine Token ins Log gelangen. Antworten mit Zeilenumbruch in einem Text (z. B.
  das Echo einer Texteingabe) werden jetzt verarbeitet statt verworfen.
- Behoben: Lehnte der Miniserver die Token-Anforderung ab, lieferte er einen leeren Token oder
  meldete die Token-Anmeldung einen anderen Fehler als 401, blieb die Verbindung ohne Anmeldung
  offen und lieferte keine Werte. Jetzt verwirft die Integration den Token und verbindet sich neu.
- Behoben: Ein zweiter gesicherter Befehl (mit Visualisierungspasswort) vor der Antwort auf den
  ersten ging verloren, und nach einer fehlerhaften Salt-Antwort scheiterten alle weiteren
  gesicherten Befehle bis zum Neuladen. Jetzt können mehrere gleichzeitig unterwegs sein; jede
  Antwort gibt genau ihren Befehl frei.
- Behoben: Beim Fernzugriff über die Weiterleitung der Loxone-Cloud-DNS auf https öffnete die
  Integration den Websocket mit unverschlüsseltem `ws://` und konnte sich nicht verbinden. Jetzt
  übernimmt sie Schema und Port der Weiterleitung (`wss://`). Issue #12.
- Behoben: Auf Miniservern mit Firmware vor 10.2 schlug die Token-Verlängerung fehl, weil im
  Befehl ein Schrägstrich fehlte.
- Behoben: Alte Raumregler (IRoomController) zeigten „Automatik kühlen“, „Manuell heizen“ und
  „Manuell kühlen“ als „Aus“; „Aus“ schaltete auf Automatik kühlen, und „Heizen“/„Kühlen“
  schickten Modi, die sich nicht wählen lassen. Jetzt erscheinen die Automatik-Modi als „Auto“,
  Heiz- und Kühlmodi als „Heizen“/„Kühlen“. „Heizen“/„Kühlen“ wählen Automatik heizen/kühlen,
  „Aus“ schaltet über den Servicemodus Heizen und Kühlen ab. Die Befehle heißen wie im
  Structure File (`mode/`, `service/`, `settemp/`).
- Behoben: Bei alten Raumreglern änderte eine Solltemperatur in „Automatik kühlen“ und
  „Manuell kühlen“ die Heiztemperatur, und Regler in °F lehnten jede sinnvolle Solltemperatur ab
  (Bereich 7–35 °F). Jetzt ändert sie in allen Kühlmodi die Kühltemperatur, und der Bereich gilt
  in °C, umgerechnet in °F.
- Behoben: „Einschalten“ stellte den Raumregler V2 auf manuell Heizen/Kühlen und Klimaanlagen
  (AC Control) auf Heizen; „Aus“ setzte bei Klimaanlagen zusätzlich den Modus auf Automatik.
  Jetzt schaltet „Einschalten“ den Raumregler V2 auf Automatik, alte Raumregler verlassen „Aus“
  mit ihrem Modus, Klimaanlagen schalten nur ein. „Aus“ behält den eingestellten Modus.
- Behoben: Klimaanlagen mit °F-Format zeigten Fahrenheit-Werte als Celsius, und HA 2026.11
  meldete für alle Klima-Entitäten veraltete Temperatur-Eigenschaften, die ab HA 2027.11 nicht
  mehr wirken. Jetzt wird die Einheit aus dem Format erkannt, und es gelten die neuen
  Eigenschaften; ältere HA-Versionen funktionieren weiter.
- Behoben: Eine Solltemperatur am Raumregler V2, bevor seine Zustände vom Miniserver da waren,
  brach mit einem internen TypeError ab. Jetzt erscheint eine verständliche Fehlermeldung.
- Sicherer: Farb- und Stimmungszustände vom Miniserver wurden mit `eval()` ausgewertet. Wer im
  LAN Zustände in die unverschlüsselte Verbindung einschleusen konnte, konnte so Code in HA
  ausführen. Jetzt werden Farben streng geparst und Stimmungslisten als JSON gelesen; ungültige
  Werte werden protokolliert und ignoriert.
- Behoben: Brand- und Wassermelder zeigten einen laufenden Alarm als „frei“ und erst den
  quittierten als „Rauch erkannt“, weil der Zustand „Alarmsignale aus“ gelesen wurde. Jetzt
  meldet der Sensor Vor- und Hauptalarm (`level` 1 und 2).
- Behoben: „Einschalten“ eines laufenden Komfortschalters (Multifunktionsschalter) schaltete ihn
  aus, weil immer `pulse` gesendet wurde. Jetzt bekommt ein eingeschalteter Komfortschalter
  `on`; aus dem Aus-Zustand und beim Treppenlichtschalter startet `pulse` weiter den Nachlauf.
- Behoben: Texteingaben (TextInput) zeigten immer einen leeren Text. Jetzt zeigen sie den Text
  vom Miniserver, gekürzt auf die HA-Grenze von 255 Zeichen.
- Behoben: Lüftungen bekamen Befehle mit erfundenen Modusnamen (z. B.
  `setTimer/3600/50/Low/-1`), Voreinstellungen taten nichts, und „Einschalten“ ohne Drehzahl
  sendete nichts. Jetzt sind die Voreinstellungen die Lüftungsmodi aus Loxone und die Befehle
  tragen die Modus-ID. „Einschalten“ ohne Angabe kehrt zur Automatik zurück, „Ausschalten“
  stellt die Drehzahl für eine Stunde auf 0.
- Behoben: Ein Dimmer oder der Masterwert einer Lichtsteuerung auf seiner Mindesthelligkeit
  erschien als aus. Jetzt gilt nur Position 0 als aus, und Anzeige und Stellwert rechnen gleich.
- Behoben: Lichtstimmungen mit Komma im Namen ließen sich nicht auswählen (gesendet wurde z. B.
  `changeTo/warm`, oder es gab einen Fehler), und Namen mit „true“ oder „false“ wurden
  verfälscht. Jetzt wird genau die gewählte Stimmung aktiviert, die Namen bleiben unverändert.
- Behoben: Die Seite „Systeminformationen“ brach beim Loxone-Abschnitt mit einem Fehler ab.
  Jetzt zeigt sie Seriennummer, Projektname, lokale URL und Softwareversion des Miniservers.
- Behoben: Beim Herunterfahren von HA, erstmals nach der Installation und nach jeder täglichen
  Token-Erneuerung, wurde die Integration mitten im Shutdown neu geladen, samt neuer Verbindung,
  Programm-Download und UDP-Prüfung. Ohne gültigen Token brach das Beenden mit einem Fehler ab
  und ließ die Verbindung offen. Jetzt lädt nur eine Änderung der Optionen neu, und die
  Verbindung wird immer geschlossen.
- Behoben (Weg 2, Issue #17): Nach einem Token-Fehler lief neben dem markierten Neuladen ein
  zweites, unmarkiertes, das die Sperre „nach Verbindungsabbruch kein Upload“ aus 1.8.5b2
  aushebelte. Ein unerwarteter Fehler der Miniserver-Verbindung ließ alle Entitäten
  stillschweigend einfrieren. Jetzt lädt jeder Verbindungsfehler genau einmal und markiert neu,
  also ohne Programm-Upload.
- Behoben: Lehnte der Miniserver das Token dauerhaft ab, lud die Integration etwa jede Sekunde
  neu, jedes Mal mit Struktur- und Programm-Download. Jetzt verdoppelt sich die Wartezeit bis
  höchstens 5 Minuten; das Log nennt den nächsten Versuch, nach einer erfolgreichen Anmeldung
  beginnt sie wieder bei 1 s.
- Behoben: Mit zwei Miniservern (zwei Integrationseinträge) bediente jeder Dienstaufruf nur den
  zuletzt eingerichteten, jeder Entitätsbefehl ging an beide, und das Entladen eines Eintrags
  entfernte die Dienste des anderen. Starteten beide gleichzeitig, konnten Startwerte und
  Gerätezuordnung des einen verloren gehen. Jetzt geht jeder Befehl genau einmal an den
  Miniserver, dem die UUID gehört, die Dienste bleiben bis zum letzten Eintrag, und ein
  verpasster Startwert kommt spätestens mit der nächsten Abfrage an.
- Behoben: Beim Start blockierten das Entpacken und das mehrfache Durchsuchen des
  Miniserver-Programms HA für Sekunden. Jetzt läuft beides im Hintergrund.
- Behoben (Weg 3): Mit einem Hostnamen statt einer IP löste jeder gesendete HA-Wert eine
  blockierende DNS-Abfrage aus, drei je Parameteränderung; mit einer Adresse der Form
  `https://host:port/pfad` kam kein Wert an. Jetzt wird der Name einmal im Hintergrund aufgelöst,
  nach einem Fehler alle 5 Minuten erneut, mit einer einzigen Warnung.
- Behoben: Ein in Loxone Config umbenanntes Gerät behielt in HA bis zum Neustart seinen alten
  Namen. Jetzt reicht ein Neuladen der Integration.
- Behoben (Weg 2, Gateway/Client, Issue #17): Die Integration konnte ein geändertes Programm
  hochladen und die SPS neu starten, während das Gateway nach „In den Miniserver speichern“ die
  Teilprogramme noch an die Clients verteilte. Das galt bei manuellem Neuladen, `loxone.reload`,
  einer Optionsänderung, dem ersten Laden nach einem HA-Neustart und der Taste „HA-Werte ins
  Programm übernehmen“. Jetzt fragt sie vor jedem Upload den SPS-Zustand des Miniservers und
  aller Clients ab (`/jdev/sps/state`). Meldet einer nicht „läuft“ (5) oder antwortet nicht,
  wird nichts hochgeladen und nichts neu gestartet. Der Status zeigt `upload_deferred` mit
  `deferred_reason: miniserver_busy` und dem Zustand je Miniserver; die Benachrichtigung nennt
  den Grund.
- Geändert: Die Prüfung „Clients prüfen“ (`CLIENT_UNREACHABLE`) entfällt. Ein Client, der nicht
  antwortet, verschiebt den Upload jetzt, statt einen Fehler auszulösen. Ein nach einem
  Verbindungsverlust verschobener Upload trägt `deferred_reason: connection_reload`.
- Behoben: Ein alter Raumregler, der in Loxone auf „nur Heizen“ beschränkt ist, bot in HA
  trotzdem „Kühlen“ an, und die Auswahl schaltete ihn auf automatisches Kühlen. Jetzt bietet HA
  nur die erlaubten Betriebsarten an („nur Kühlen“ entsprechend ohne „Heizen“) und lehnt andere
  ab, ohne einen Befehl zu senden.
- Behoben: Bei Klimaanlagen (AC Control) ließ HA immer Solltemperaturen von 7 bis 35 °C zu, auch
  außerhalb des Bereichs, den der Miniserver erlaubt. Jetzt gelten die Grenzen
  `minTemp`/`maxTemp` des Bausteins (ab Loxone Config 15.3); ohne sie bleibt es bei den
  Standardgrenzen von HA.
- Behoben: Mit HA 2026.11 (aiohttp 3.14) warnte jede Anfrage an den Miniserver „BasicAuth is
  deprecated and will be removed in aiohttp 4.0“; mit aiohttp 4.0 hätte die Anmeldung nicht mehr
  funktioniert. Jetzt sendet die Integration die Anmeldung als eigenen Authorization-Header, mit
  derselben Zeichenkodierung wie bisher (latin-1), ohne Warnung und auch mit älteren
  HA-Versionen.
- Behoben: Dienstaufrufe wie `loxone.event_websocket_command` scheiterten mit „Action not
  found“, solange die Integration neu lud, zum Beispiel nach einer Programmanpassung oder einem
  Verbindungsabbruch; Skripte brachen dabei ab. Jetzt bleiben die Dienste die ganze Laufzeit von
  HA registriert, ein Aufruf ohne verbundenen Miniserver wird mit einer Warnung übersprungen.
  Beobachtet am Demo-Koffer.

## [1.8.5b2] - 2026-10-30 (Vorabversion)

- Behoben (Weg 2): Beim Speichern aus Loxone Config bricht die Verbindung ab, die Integration lädt
  neu und prüft dabei das Programm. War eine Anpassung nötig, hat sie während der Verteilung an die
  Clients hochgeladen und die Logik neu gestartet. Nach einem Neuladen wegen Verbindungsverlust
  ändert sie das Programm nicht mehr. Der UDP-Status zeigt dann **Anpassung offen, nichts
  hochgeladen**. Die Anpassung folgt beim nächsten ausdrücklichen Neuladen, nach einem HA-Neustart
  oder per Knopf „HA-Werte ins Programm übernehmen“. Gemeldet an einer Anlage, die bei „Verteilung
  an Clients“ hängen blieb. Die Vermutung aus 1.7.5b1 hatte nur die 60-Sekunden-Prüfung erfasst.

## [1.8.5b1] - 2026-10-25 (Vorabversion)

- Behoben (Weg 3, HA → Loxone): Ein/Aus-Werte (Schalter, Binärsensoren, `input_boolean`,
  `light`, `fan` u. Ä.) standen in Loxone auf „Aus“, obwohl HA „Ein“ meldete. Seit 1.8.1 waren
  sie digitale Befehle mit `<schlüssel>=1`; die lösen nur einen Impuls aus, der Zustand bleibt
  nicht stehen. Gemeldet an einer echten Anlage (Licht und drei Pumpen eines Whirlpools).
- Ein/Aus-Werte sind jetzt analoge Befehle mit `<schlüssel>=\v` und kommen als 1 oder 0 an. Sie
  gehen wie Zahlenwerte bei jeder Änderung, alle 5 Minuten, beim Start und nach jedem
  Programmwechsel raus.
- Digitale Befehle, die die Integration angelegt hat (`=1` aus 1.8.1 bis 1.8.4, `=\v` aus
  1.8.0), stellt sie beim nächsten Laden auf analog mit `=\v` um. Das ist eine Programmänderung
  (Sicherung, Upload, kurzer Neustart der Miniserver-Logik) und passiert auch bei einem reinen
  Update. UUID, Kurzname und Titel bleiben.
- Eigene Befehle bleiben, wie sie sind, auch digitale wie `<schlüssel>=0`. Ein solcher Befehl
  löst durch das Wiederholen alle 5 Minuten aus, solange der Zustand 0 ist; er wird nicht mehr
  gebraucht.

## [1.8.4] - 2026-10-23

- Verbessert: Lehnt der Miniserver das Lesen des Programms ab, nennt die UDP-Meldung die
  Ursache. HTTP 403 ergibt `MINISERVER_ACCESS_DENIED` (Anmeldung gültig, dem Benutzer fehlen
  die Rechte; empfohlen: Benutzergruppe mit „Web-Interface / Apps“, „FTP“ und „Loxone Config“,
  geprüft mit „Vollzugriff“), HTTP 401 ergibt `MINISERVER_LOGIN_REJECTED` (Zugangsdaten
  falsch). Bisher hieß beides `PROGRAM_DOWNLOAD_FAILED`, „eine genauere Ursache ist nicht
  bestätigt“. Anlass: An einer echten Anlage antwortete der Miniserver auf
  `/dev/fslist/prog` mit 403.
- Korrigiert: Der Eintrag zu 1.8.3 schrieb den dort beobachteten Abbruch
  `PROGRAM_DOWNLOAD_FAILED` dem Host zu. Ursache war der 403.

## [1.8.3] - 2026-10-23

- Behoben: Stand im Feld **Host** eine Browser-Adresse wie `http://192.168.178.123/`, lief die
  Einrichtung ins Leere. Die Verbindung fragte `//jdev/cfg/apiKey` an (mit doppeltem
  Schrägstrich), der Miniserver antwortete mit 404 „no Webinterface available“, und die
  Integration meldete „Unrecognized command“. Programm-Download, UDP-Absenderfilter und der
  Sender für Weg 3 nutzen den Host ebenfalls direkt und hätten mit so einer Adresse auch nicht
  funktioniert. (Korrigiert mit 1.8.4: Der an der Anlage beobachtete Abbruch
  `PROGRAM_DOWNLOAD_FAILED` kam nicht vom Host, sondern von fehlenden Benutzerrechten, siehe
  1.8.4.) Der Host wird jetzt beim
  Speichern bereinigt: ohne `http://`, ohne Schrägstrich am Ende, ein Port in der Adresse
  wandert ins Feld **Port**. Bestehende Einträge werden beim nächsten Laden einmal
  bereinigt, ohne Neuladen. Ein sauberer Host bleibt Zeichen für Zeichen gleich.
  `https://` bleibt nur bei einem anderen Port als 443 stehen, weil sonst nur Port 443
  auf https schließen lässt.
- Neu: Die Raumzuordnung wählt für jeden Loxone-Raum den HA-Bereich mit gleichem Namen vor
  (Groß-/Kleinschreibung und Leerzeichen am Rand egal). Gespeichert wird erst beim Bestätigen.
  Räume, die man beim Speichern leer lässt, merkt sich die Integration (`room_area_unmapped`)
  und wählt sie später nicht wieder vor; neue Räume werden vorausgewählt. Zuordnungen, die vor
  1.8.3 gespeichert wurden, bekommen keine Namens-Vorauswahl, weil dort unbekannt ist, welche
  leeren Felder Absicht waren. Einmal mit 1.8.3 speichern, dann greift sie für neue Räume.
- Behoben: Alte Tor-Bausteine (Torsteuerung V1, im Programm `Door`, in der Strukturdatei
  `Gate`), die Raffstores oder Rollläden fahren, erschienen in HA als Garagentor. Liegt der
  Baustein in Loxone in einer Kategorie vom Typ Beschattung, bekommt er jetzt die
  Geräteklasse **Jalousie**. Erkannt wird am Kategorietyp, nicht am Namen. Die `unique_id`
  bleibt, eine in HA selbst gesetzte Darstellung („Anzeigen als“) hat weiter Vorrang.

## [1.8.2] - 2026-10-19

- Behoben: Nach jedem Speichern aus Loxone Config hat die Integration das Programm beim
  nächsten Laden noch einmal hochgeladen (Sicherung, Upload, Neustart der Miniserver-Logik),
  obwohl sich an ihren Objekten nichts geändert hatte. Ursache: Config setzt beim Speichern das
  Kennzeichen `Analog` an den Logger-Referenzen der verwalteten Seite neu, nach Art des
  Quell-Konnektors. An einer echten Anlage waren es 259 von 501 Referenzen. Der Vergleich hat
  dieses Kennzeichen mitgezählt und die Seite deshalb für geändert gehalten. Er lässt es jetzt
  aus; was der Logger sendet, bestimmt das Meldungsformat (`<v>` / `<v.n>`).
- Neue Namen im Loxone-Programm, damit man die Objekte leichter findet: Seite und Logger heißen
  **Home Assistant - Loxone nach HA (UDP)**, der virtuelle UDP-Eingang für Weg 3 heißt
  **Home Assistant - HA nach Loxone (UDP)**. Die bisherigen Namen (`HA UDP`,
  `HA UDP (smartmacherei)`, `HA Werte`) werden erkannt und beim nächsten Laden einmal
  umbenannt. UUIDs, Kurznamen und Befehle bleiben, die Verdrahtung in Config bleibt gültig.
  Einen Namen, den man dem Eingang in Config selbst gegeben hat, fasst die Integration nicht an.
- Das Umbenennen ist eine Programmänderung: Ein Update auf 1.8.2 führt beim ersten Laden einmal
  Sicherung, Upload und einen kurzen Neustart der Miniserver-Logik durch.

## [1.8.1] - 2026-10-19

- Behoben (Weg 3, HA → Loxone): Digitale HA-Werte (Schalter, Binärsensoren, `input_boolean`,
  `light` u. Ä.) kamen im Miniserver nicht an. Der Befehl hatte die Erkennung `<schlüssel>=\v`,
  aber der Platzhalter `\v` wirkt nur an analogen Befehlen. An einem echten Miniserver
  gemessen: das Paket kam an (UDP-Monitor), der digitale Befehl löste nicht aus, mit der
  Erkennung `<schlüssel>=1` schon. Digitale Werte bekommen jetzt `=1`, Zahlenwerte bleiben
  analog mit `\v`.
- Digitale Werte sind Impulse und gehen deshalb nur noch bei einem echten Zustandswechsel an
  den Miniserver, nicht mehr bei Attributänderungen, alle 5 Minuten, beim Start oder nach einem
  Programmwechsel. Sonst würde eine Klingel oder ein Umschalter ständig neu auslösen. Zahlenwerte
  senden wie bisher.
- Bestehende digitale Befehle mit `=\v` stellt die Integration beim nächsten Laden auf `=1` um.
  Das ist eine Programmänderung (Sicherung, Upload, kurzer Neustart der Miniserver-Logik) und
  passiert auch bei einem reinen Update. UUID, Kurzname und Titel bleiben, die Verdrahtung in
  Config bleibt gültig.
- Befehle werden über den Schlüssel der Entität gefunden, nicht mehr über den Erkennungstext.
  Eigene Änderungen in Config bleiben: analog gestellte Befehle, zusätzliche Befehle zum selben
  Schlüssel (z. B. `<schlüssel>=0`) und Befehle, deren Erkennung nicht mit `<schlüssel>=`
  beginnt. Stellt man einen digitalen Wert auf Zahlen um, bekommt der Befehl auch den
  Platzhalter `\v`.
- Für den Zustand 0 gibt es bei digitalen Werten weiterhin keinen Befehl.

## [1.8.0] - 2026-10-19

- Finale Version von 1.8.0b1, am Code keine weitere Änderung. Sie fasst die Vorabversionen
  1.7.5b1 bis 1.8.0b1 zusammen:
  - Die automatische UDP-Einrichtung prüft das Programm nur noch beim Laden oder Neuladen
    der Integration, nicht mehr zyklisch (1.7.5b1).
  - Der FTP-Aufbau fällt auf Klartext-FTP zurück, wenn der Miniserver `AUTH TLS` vor dem
    Login mit 530 oder 534 beantwortet (1.7.5b3). Benutzername und Passwort gehen dabei im
    Klartext über das lokale Netz.
  - Das Loxone-Gerät hat die Entität **Home Assistant verbunden**; eine Neuinstallation legt
    das Label **loxone** an und setzt sie auf die Wunschliste für Weg 3 (1.8.0b1).
  - Der Sensor „UDP-Status“ trägt keine UUID-Listen mehr als Attribut (1.8.0b1).
  Die Einzelheiten stehen in den Abschnitten der Vorabversionen darunter.

## [1.8.0b1] - 2026-10-19 (Vorabversion)

- Neu: Das Loxone-Gerät hat die Entität **Home Assistant verbunden** (immer an). Eine
  Neuinstallation legt das Label **loxone** (Symbol `mdi:alpha-l-box`, grün) selbst an,
  falls es fehlt, gibt es dieser Entität und setzt sie auf die Wunschliste für Weg 3
  (HA → Loxone); weitere Entitäten mit dem Label bleiben bis zum Knopfdruck draußen.
  Die erste automatische UDP-Einrichtung schreibt den Wert zusammen mit den UDP-Loggern
  ins Programm. Enthält das Programm die Logger schon, löst der neue Wert allein einen
  Upload und Neustart aus. Eine bestehende Installation bekommt nach dem Update nur die
  Entität, weder Label noch Programmänderung.
- Behoben: Der Sensor „UDP-Status“ trug nach der Einrichtung die vollständige UUID-Liste
  aller Klemmen (`scopes`) als Attribut. Bei mehreren hundert Klemmen überschritt das
  die 16384 Byte der HA-Datenbank; HA warnte alle 30 Sekunden und speicherte die
  Attribute nicht. Der Sensor zeigt jetzt `scope_signals` (Anzahl je Programm). Die
  vollständigen Listen bleiben im Diagnose-Download.

## [1.7.5b3] - 2026-10-19 (Vorabversion)

- FTP-Aufbau zum Miniserver: Antwortet der Miniserver auf `AUTH TLS` vor dem Login
  mit 530 (oder 534), gilt das wie 500/502/504 als „kein FTPS“. Die Integration
  verbindet dann neu und loggt sich einmal per Klartext-FTP ein, statt wegen eines
  vermeintlich abgelehnten Logins abzubrechen. Betrifft die automatische
  UDP-Einrichtung und die Diagnose „Verbindung prüfen“. Benutzername und Passwort
  gehen dabei im Klartext über das lokale Netz.
- Diagnose: `FTP_LOGIN_REJECTED` steht nur noch für einen echten Login-Versuch. Ein
  530 in anderen Schritten heißt `FTP_NOT_LOGGED_IN`.
- Der Wechsel auf Klartext-FTP wird mit dem Antwortcode protokolliert (ohne Servertext).
- Die Dokumentation zur automatischen UDP-Einrichtung beschreibt die unverschlüsselte
  FTP-Sitzung jetzt offen.

## [1.7.5b2] - 2026-10-06 (Vorabversion)

- Gleiche UDP-Änderung wie 1.7.5b1. Die zusätzliche Manifest-Abhängigkeit `httpx`
  wurde entfernt: Home Assistant bringt sie selbst mit; die aktuelle
  Hassfest-Prüfung lehnt diesen redundanten Eintrag ab.

## [1.7.5b1] - 2026-10-06 (Vorabversion)

- Die automatische UDP-Einrichtung prüft das Programm nur noch beim Laden oder
  Neuladen der Integration. Die 60-Sekunden-Abfrage entfällt, damit HA nach einem
  Speichern aus Loxone Config nicht während der Client-Verteilung erneut hochlädt
  und die Logik neu startet. Nach Config-Änderungen die Verteilung abwarten und HA
  ausdrücklich neu laden. Der Knopf „HA-Werte ins Programm übernehmen“ bleibt erhalten.
- Nach einer Programmanpassung durch HA fordert der UDP-Status zum Neuladen nach
  abgeschlossenem Programmstart und abgeschlossener Client-Verteilung auf. Erst
  dabei wird die Aktivierung geprüft; es gibt keine automatische Folgeprüfung.

## [1.7.4] - 2026-09-24

- Finale Version von 1.7.4b1 (gemeinsames Programmdatum im Gateway/Client-Verbund),
  am Code keine weitere Änderung.
- Der Dienst „Bereiche abgleichen“ (`sync_areas`) hat jetzt einen deutschen Namen und Text.

## [1.7.4b1] - 2026-09-23 (Vorabversion)

- Gateway/Client: Nach einer Programmänderung durch die Integration meldete das Gateway
  „Client-Programm veraltet“, obwohl alle Miniserver liefen. Die Integration gab dem
  Gesamtprojekt und jedem geänderten Teilprogramm eine eigene Uhrzeit, unveränderte Teile
  behielten ihre alte. Jetzt tragen `sps.Loxone` und alle Teilprogramme dasselbe
  Programmdatum (`Date`/`DateS`), wie Loxone Config es speichert.

## [1.7.3] - 2026-09-14

- Gateway/Client: Die Client-Prüfung vor dem Upload war zu streng und meldete erreichbare Clients als
  nicht erreichbar (`CLIENT_UNREACHABLE`, obwohl alle Clients liefen). Jetzt zählt jede HTTP-Antwort
  des Clients, notfalls ein offener HTTPS-Port; nur keine Verbindung gilt als Ausfall. Der Status
  landet im Protokoll.

## [1.7.2] - 2026-09-14

- Weg 3: Beim erneuten Übernehmen bleiben vorhandene UDP-Befehle unverändert (Titel, Skalierung,
  analog/digital, Kennung, Kürzel). Neue Entitäten werden angehängt, abgewählte entfernt. Bisher
  wurde der ganze Eingang neu geschrieben, wodurch in Config gemachte Änderungen verloren gingen.
- Gateway/Client: Vor jedem Upload prüft die Integration, ob alle Client-Miniserver antworten.
  Antwortet einer nicht, bleibt das Programm unverändert (`CLIENT_UNREACHABLE`, Schritt „Clients
  prüfen“), damit kein Client mit veraltetem Programm zurückbleibt.

## [1.7.1] - 2026-09-14

- Weg 3: Ist der Zustand einer Entität beim Knopfdruck unbekannt, entscheidet die Domäne über
  analog oder digital (Binärsensor, Schalter, Licht, Schloss, Rollo, Lüfter, Sirene, Ventil = digital).
- Weg 3: Zahlenwerte werden im Loxone-Programm als analoge UDP-Befehle angelegt (`Analog="true"`);
  bisher legte Config sie als Digitaleingänge an. Bestehende Einträge ohne das Merkmal werden beim
  nächsten Knopfdruck neu geschrieben.
- Weg 3: Hat Loxone Config den Eingang „HA Werte“ mit neuen Kennungen neu angelegt (z. B. nach einer
  Bearbeitung), übernimmt die Integration ihn anhand von Titel oder Kürzel statt mit
  „PROGRAM_PREPARE_FAILED“ abzubrechen. Vom Anwender geänderte Befehlstitel bleiben erhalten.

## [1.7.0] - 2026-09-14

- Die UDP-Einrichtung im Gateway/Client-Verbund ist keine Beta mehr: an einer Anlage mit
  vier Miniservern bestätigt (Seite „HA UDP“ auf allen Miniservern, Lebenszeichen von
  allen, kein erneuter Upload nach HA-Neustart). Die Option heißt jetzt „UDP auch im
  Gateway/Client-Verbund einrichten“; gespeicherte Optionen bleiben gültig.
- Tür-, Fenster- und Toröffnungskontakte übernehmen die Statustexte aus Loxone: Steht dort
  1 = „Geschlossen“ und 0 = „Offen“ (auch „closed/open“, „zu/auf“), zeigt HA die Entität
  jetzt passend zur Klasse, also „geschlossen“ bei Wert 1. Erkannte Klemmen bringen ihre
  Statustexte aus Config mit; ohne Texte bleibt alles wie bisher.
- Weg 3, HA → Loxone: Entitäten mit dem Label „loxone“ werden per Knopf „HA-Werte ins
  Programm übernehmen“ als virtueller UDP-Eingang „HA Werte“ (Port 55556) mit einem
  Befehl je Wert ins Programm des Gateways bzw. des einzigen Miniservers geschrieben;
  Zustandsänderungen gehen als UDP-Pakete raus, alle Werte zusätzlich alle 5 Minuten und
  nach jedem Programmwechsel. Neuer Diagnose-Sensor „HA → Loxone“ mit den wartenden
  Änderungen. Ohne Knopfdruck ändert sich am Programm nichts. Weg 3 setzt Weg 2 voraus.
  Neuer Fehlercode `HA_VALUES_PORT_IN_USE`.
- Batterie und Geräteinterna (Online-Status, Schutzabschaltungen, Systemtemperatur)
  belegen keinen UDP-Platz mehr, auch nicht einen der 5 je Miniserver im
  Gateway/Client-Verbund. Die Plätze bleiben für Taster und Kontakte. Bestehende
  Einrichtungen ändern sich erst, wenn Loxone Config das nächste Mal speichert.
- Diese Klemmen werden, sobald in HA aktiviert, alle 4 Stunden per HTTP gelesen statt
  alle 30 Sekunden, und verfallen nicht als „nicht verfügbar“. Der Startwert kommt
  weiter beim Setup.

## [1.7.0b2] - 2026-09-14 (Vorabversion)

- Das Neuladen der Integration nach dem Speichern der Optionen schlug seit 1.6.0 fehl
  („a coroutine was expected“). Der Eintrag blieb in „Entladen fehlgeschlagen“, die
  Entitäten wurden nicht mehr versorgt und geänderte Optionen, auch die Beta-Option für
  den Gateway/Client-Verbund, kamen nie an. Behoben; Optionen wirken wieder sofort.
- Analoge Klemmen, für die der Miniserver keinen Wert liefert (NaN), melden sich als
  „nicht verfügbar“, statt bei jedem Update einen Fehler ins Protokoll zu schreiben.

## [1.7.0b1] - 2026-09-11 (Vorabversion)

- Beta: UDP-Einrichtung auch im Gateway/Client-Verbund, nur mit der neuen Option
  „Beta: UDP auch im Gateway/Client-Verbund einrichten“ (Vorgabe aus). Ohne die Option
  bleibt alles wie in 1.6.x: Verbund-Archive werden nicht angefasst.
- Mit der Option bekommt jeder Miniserver in seinem eigenen Programm einen eigenen Logger
  und eine Seite „HA UDP“, dazu ein eigenes Lebenszeichen, das unter der Miniserver-UUID
  gesendet wird. Fällt ein Client aus, wechseln nur dessen Klemmen auf Abfrage.
- Gesamtprojekt und alle Teilprogramme werden gleich geändert; das Archiv wird nur auf
  das Gateway gespielt, das die Teilprogramme nach dem Neustart an die Clients verteilt.
- Begrenzung für den ersten Feldtest: höchstens 5 Klemmen je Miniserver, nur solche, die
  in HA eingeschaltet starten. Die globale Höchstzahl gilt weiterhin zuerst.
- Programmformat 174 (Config 16.x) wird nur auf diesem Beta-Weg akzeptiert.
- Neuer Fehlercode `ARCHIVE_PROJECT_MISSING`; `ARCHIVE_MULTIPLE_PROGRAMS` verweist auf
  die Beta-Option. Diagnose zeigt je Miniserver, ob sein Lebenszeichen ankommt.
- Noch nicht an echter Hardware geprüft.

## [1.6.3] - 2026-09-11

- Die von der Integration angelegte Seite und der Logger im Miniserver-Programm
  heißen jetzt „HA UDP". Bestehende Anlagen mit dem Namen „HA UDP (smartmacherei)"
  werden weiter erkannt und nicht angefasst; der neue Name kommt erst, wenn die
  Seite ohnehin neu aufgebaut wird, etwa nach einer Programmänderung.

## [1.6.2] - 2026-09-11

- In Home Assistant deaktivierte Entitäten werden nicht mehr abgefragt. Die Auswahl,
  was der Miniserver beantworten muss, liegt damit beim Nutzer: Entität abschalten,
  Abfrage entfällt ab dem nächsten Zyklus; wieder einschalten, Abfrage läuft wieder.
- Geräteinterna werden als Diagnose deaktiviert angelegt: Online-Status je Gerät,
  Übertemperatur- und Unterspannungsabschaltung, interne Temperaturen und
  Rohformate. Sie belegen weder Entität noch Abfrage, bis jemand sie einschaltet.
  Batteriewerte bleiben aktiv, aber in der Diagnose-Kategorie. Bestehende
  Entitäten werden nicht verändert; die Vorgabe gilt nur für neu angelegte. Im
  Verbund des Testers betrifft das rund 340 von 1942 erkannten Klemmen.
- Kontrollabfrage bei gesundem UDP- oder WebSocket-Weg alle 30 statt 5 Minuten;
  den Ausfall des Weges meldet das Lebenszeichen ohnehin.

## [1.6.1] - 2026-09-11

- Die Höchstzahl gilt ausdrücklich für alle Wege und steht jetzt oben im Formular:
  zusätzlich erkannte Klemmen als Entitäten, ihre Abfrage, UDP-Logger und künftig
  Signale von Home Assistant nach Loxone. Schlüssel und gespeicherter Wert bleiben.
- Die Abfrage erkannter Klemmen ist unabhängig von der Anzahl gedeckelt: höchstens
  200 Anfragen je 30-Sekunden-Zyklus, höchstens zwei gleichzeitig je Miniserver.
  Große Anlagen werden im Umlauf abgefragt, die am längsten nicht abgefragte Klemme
  zuerst; das Protokoll nennt den daraus folgenden Abstand je Klemme. Werte, die nur
  auf ihre Runde warten, werden nicht als nicht verfügbar markiert.

## [1.6.0] - 2026-09-11

- Gateway/Client-Verbünde: Die Erkennung liest jetzt das Gesamtprojekt `sps.Loxone`
  aus dem Programmarchiv statt der ersten Programmdatei, die je nach Archiv ein
  zufälliger Miniserver war. Klemmen aller Miniserver werden gefunden und je
  Miniserver gruppiert; Klemmen eines Clients werden direkt am Client abgefragt
  (gleiche Zugangsdaten, Adresse aus dem Projekt). Der UDP-Empfänger akzeptiert
  Pakete von allen Miniserver-Adressen. Fehlt `sps.Loxone`, werden die
  Teilprogramme zusammengeführt. An einem Verbund mit vier Miniservern stieg die
  Zahl erkennbarer Klemmen von 306 auf 1942.
- Die Höchstzahl (Vorgabe 500) gilt jetzt für die zusätzlich erkannten Klemmen
  insgesamt: Entitäten, Abfrage und UDP-Logger, in Programmreihenfolge. Die Option
  steht im Formular unter Weg 1; der Schlüssel bleibt, gespeicherte Werte gelten
  weiter. Wird die Grenze erreicht, meldet das Protokoll die gefundene Anzahl.
- Diagnose-Download enthält die Miniserver des Projekts (Name, Rolle, Adresse) und
  die Zahl der direkt am Client abgefragten Klemmen.
- Die automatische UDP-Einrichtung bleibt für Verbünde gesperrt
  (`ARCHIVE_MULTIPLE_PROGRAMS`); die Vorarbeit dazu ist im Loxone-Skill dokumentiert.

## [1.5.0] - 2026-09-11

- Die Integration heißt jetzt schlicht „Loxone“ (Manifest, HACS, Dialogtitel).
  Bestehende Einträge werden beim Start umbenannt. Die Seite im Miniserver-Programm
  behält den Namen „HA UDP (smartmacherei)“, damit eingerichtete Anlagen erkannt bleiben.
- Einrichtungsdialog aufgeräumt: oben die Zugangsdaten, darunter die zwei Wege.
  Weg 1 (HA → Loxone) ist immer aktiv und bündelt Erkennung, Lichtkreise und
  Raumzuordnung. Weg 2 (Loxone → HA) ist die optionale UDP-Echtzeit mit Port und
  neuer Höchstzahl der Signale (Vorgabe 500, einstellbar 1–10000). Klemmen über
  der Grenze bleiben bei der 30-Sekunden-Abfrage; die Grenze schützt Miniserver,
  Netzwerk und HA bei sehr großen Anlagen. Diagnose zeigt Grenze und Anzahl.
- Szenen-Optionen entfernt. Lichtstimmungen bleiben als Effekte der Licht-Entität
  verfügbar (`light.turn_on` mit `effect`). Erzeugte Szenen-Entitäten werden beim
  Update aus dem Register entfernt (Konfigurationsversion 4).
- Weniger Miniserver-Traffic: Die 60-Sekunden-Prüfung liest nur noch das
  Verzeichnislisting; das Programm wird erst nach einem neuen Speichern aus
  Loxone Config erneut heruntergeladen. Bisher wurde das komplette Archiv jede
  Minute geladen, beim Tester 1,5 MB pro Minute über zwei Stunden. Ein
  gleichbleibender Fehler wird nur einmal als Warnung und danach im Debug-Log
  protokolliert.
- Zustandsupdates gehen über den internen Dispatcher statt über das Bus-Ereignis
  `loxone_event`. Damit verschwinden die Recorder-Warnungen „Event data exceed
  maximum size“ und die Datenbank wächst nicht mehr mit jedem Loxone-Wert.
  `loxone_event` wird nicht mehr ausgelöst; Automationen auf Entitätszustände
  umstellen. `loxone_send` und die Dienste sind unverändert.
- Home Assistant 2026.9: Registry-Zugriffe ohne die veraltete Mapping-API. Die
  Bereinigung gelöschter Geräte versteht `config_entry_id` und schützt Eltern von
  Child-Geräten; behebt „Loxone registry cleanup skipped (KeyError)“. Veraltete
  Konstante für ppm ersetzt.
- Gateway/Client-Anlagen: Ein Archiv mit mehreren Programmdateien wird weiterhin
  unverändert gelassen (`ARCHIVE_MULTIPLE_PROGRAMS`), jetzt ohne minütlichen
  Download. Alle übrigen Funktionen (WebSocket, Abfrage) laufen normal.
- README: Haftungsausschluss für die automatische Programmänderung, die zwei
  Wege im Einrichtungsdialog, aktualisierte Grenzen und Einstellungen.

## [1.4.6] - 2026-09-10

- „Diagnosedaten herunterladen“ enthält bei aktiver automatischer UDP-Einrichtung
  jetzt das vollständige Programmarchiv. Nach einem Fehler werden die originalen
  Bytes des fehlgeschlagenen Versuchs beigefügt, selbst bei ungültigem ZIP. So
  kann der Support die Archivprüfung lokal nachvollziehen.
- Ohne gespeicherten Fehlerstand wird das aktuelle Archiv ausschließlich lesend
  heruntergeladen und als neue Aufnahme gekennzeichnet. Größe, Zeitpunkt,
  SHA-256-Prüfsumme und Prüfergebnis stehen neben den Base64-kodierten Daten.
  Das bestehende Limit von 64 MiB bleibt erhalten; Abruffehler werden sicher
  gemeldet und verhindern den übrigen Diagnose-Download nicht.
- Dieser Support-Download enthält bewusst nicht anonymisierte Projektdaten und
  darf nur vertraulich weitergegeben werden. Logs und Statusattribute enthalten
  weiterhin keine Archivdaten. Keine zusätzlichen Uploads, Aktivierungen oder
  Entsperrungen. Nach erfolgreicher Einrichtung wird der Fehlerstand verworfen.
- Support-Werkzeug `scripts/extract_program_archive.py` stellt das Originalarchiv
  aus der Diagnose-JSON wieder her und prüft Größe sowie Prüfsumme.

## [1.4.5] - 2026-09-10

- Startfehler bei Loxone-Zählern behoben: Die gemeinsamen Geräteinformationen
  werden korrekt übernommen. Der Fehler konnte bisher die Einrichtung der
  gesamten Sensorplattform abbrechen.
- UDP-Fehler bei der Archivprüfung werden genauer erklärt: nicht lesbares ZIP,
  fehlende oder mehrere Programmdateien, doppelte Einträge, fehlende
  Begleitdateien, Größenlimit und fehlerhafte Prüfsumme haben eigene Fehlercodes.
  Diagnosedaten nennen sichere Dateizähler und fehlende bekannte Pflichtdateien,
  ohne Kundendateinamen oder Projektinhalte auszugeben.
- Der Diagnose-Download zeigt fehlgeschlagene Entitätsplattformen einzeln.
  Ein teilweise erfolgreicher Start wird als `partial` gekennzeichnet, auch wenn
  Home Assistant den Plattformfehler intern abfängt. Nach erfolgreicher
  Wiederherstellung wird dieser aktuelle Fehler bereinigt.
- Die Sicherheitsprüfung des Archivs bleibt unverändert streng. Es werden keine
  zusätzlichen Uploads oder Miniserver-Neustarts ausgelöst und keine gesperrten
  Versuche automatisch freigegeben. Ein abweichender Archivaufbau wird nicht
  pauschal als beschädigtes Kundenprojekt bezeichnet.

## [1.4.4] - 2026-09-10

- Startfehler aus Kundenlogs behoben: Die Raumzuordnung verwendet ausdrücklich
  Geräte- und Bereichs-IDs. HA-Versionen, deren Register beim Durchlaufen
  Geräteobjekte liefern, führen dadurch nicht mehr zum TypeError beim Start.
- Neuer Diagnoseknopf „Verbindung prüfen“ und Aktion `loxone.check_connection`:
  Prüft die konfigurierte Miniserver-Adresse, den Webport, Webzugriff, FTP-Port 21,
  TLS, FTP-Anmeldung und den lesenden FTP-Datenkanal. Kein Upload, Neustart oder
  automatisches Entsperren. Schreibrechte werden nicht getestet.
- Diagnose-Download enthält den Startverlauf mit letztem erfolgreichen Schritt,
  Fehlercode, sicherem Exception-Typ und Zeitpunkt. Letzte explizite
  Verbindungsprüfung und Startfehler bleiben nach HA-Neustart nachvollziehbar.
- WebSocket-Verbindung und bestätigte Anmeldung werden getrennt erfasst.
  UDP-Port, Listener, Paketzähler und Alter gültiger Daten helfen, Empfangsfehler
  von Einrichtungsfehlern zu unterscheiden. UDP-Setup-Schritte werden zusätzlich
  als begrenzter Verlauf und bei aktiviertem Debug-Logging protokolliert.
- Neue Diagnosemeldungen enthalten keine Passwörter, Tokens, Projektinhalte oder
  rohen Serverantworten. Timeouts werden nicht pauschal als Firewallfehler erklärt.

## [1.4.3] - 2026-09-10

- Die Raumzuordnung ist bei Einrichtung und Konfiguration standardmäßig
  eingeschaltet. Nach dem Verbindungsdialog öffnet sich die gemeinsame Raumliste.
  Zum Überspringen kann der Schalter ausgeschaltet werden. Bereiche werden
  weiterhin erst durch die bestätigte Auswahl zugeordnet.

## [1.4.2] - 2026-09-10

- Raumzuordnung als gemeinsame Liste: Alle Loxone-Räume erscheinen in einem
  Dialog mit jeweils einer HA-Bereichsauswahl. Bestehende Zuordnungen sind
  vorausgewählt. Änderungen werden gemeinsam gespeichert; das X entfernt eine
  Zuordnung. Der bisherige Ablauf mit wiederholter Raumauswahl entfällt.
- Gleichnamige Räume bleiben durch ihre IDs unterscheidbar. Manuelle
  Bereichszuordnungen und das Verhalten der UDP-Einrichtung bleiben unverändert.

## [1.4.1] - 2026-09-10

- Verständliche deutsche und englische Beschriftungen im Einrichtungsdialog:
  Jede Option erklärt jetzt direkt darunter, was sie bewirkt.
- Lichtstimmungen als HA-Szenen, einzelne Lichtkreise und Raumzuordnung werden
  ohne interne Fachbegriffe erklärt. Die Wartezeit betrifft nur das Anlegen der
  Szenen beim Start, nicht das spätere Schalten.
- UDP-Empfangsport und Miniserver-Webport sind klar unterscheidbar. Der Hinweis
  auf Programmänderung und kurzen Logik-Neustart bleibt bei der UDP-Einrichtung.
- Fehlerhafte Formatierung beim UDP-Port behoben (`UNCLOSED_TAG`).
  Nach dem Update HA neu starten und die Browserseite neu laden, damit keine
  alten Übersetzungen oder internen Feldnamen aus dem Cache angezeigt werden.
- Nur Oberflächentexte geändert; Schalt- und Einrichtungsverhalten unverändert.

## [1.4.0] - 2026-09-10

- Add optional Loxone room-to-Home Assistant area mapping during setup and in
  integration options. Store stable IDs, preserve manual assignments, and map
  shared multiroom hardware through entity areas. Removing a mapping retains
  the last placement. Room mapping does not modify the Miniserver program.
- Report automatic UDP setup failures by stage with stable error codes, safe
  German/English explanations and targeted checks. Expose current and historical
  errors in status attributes and diagnostics; retain original errors across
  blocked retries and clear current errors after verified recovery.
- Distinguish setup progress from UDP reception and planned from verified backups.
  Preserve all upload, activation and retry safeguards. Exclude raw project data
  and unsafe exception/server text from diagnostics.

## [1.3.6] - 2026-09-09

- Fix double removal of startup/shutdown event listeners during integration
  reload. Ignore queued events after unload and report normal WebSocket task
  cancellation at debug level instead of as an error.

## [1.3.5] - 2026-09-09

- Reconcile deleted project UUIDs on integration setup/reload. Back up affected
  registry records before removing stale entities and empty devices. Preserve
  offline, disabled, shared and still-loaded devices; skip cleanup when the full
  project cannot be verified or changes during the operation.
- Handle logger inputs disconnected by Loxone Config after deleting their source
  device. Remove only provably integration-generated references to absent signals;
  retain protection against overwriting user content and existing project backups.
- Release startup/shutdown listeners on unload and retain the WebSocket task for
  cleanup, avoiding callbacks to a removed config entry after repeated reloads.

## [1.3.4] - 2026-09-09

- Default new connections to HTTP port 80 instead of 8080. Existing explicitly
  configured ports are preserved. A fresh demo installation timed out on the old
  default; changing its port to 80 restored setup and healthy UDP reception.
- Update English/German setup instructions to match the corrected default.

## [1.3.3] - 2026-09-09

- Fix the live-detected ventilation entity collision: presence, humidity, air
  quality and outdoor temperature now use their proper HA sensor platforms.
  Presence retains its own state UUID while grouping under the ventilation device.
- Remove stale ventilation measurements previously registered as fans.
- Fix cleanup returning a router object during options reload, which HA attempted
  to await and rejected. Cleanup now returns nothing.
- Validated with regression tests and the installed HA 2026.7.2 runtime.
- Installed on demo HA; verified automatic program backup/activation, live UDP
  heartbeat and integration reload without duplicate entities. Physical device
  transition tests and backup restoration remain outstanding.

## [1.3.2] - 2026-09-09 (local test build)

- Resolve equivalent terminal/WebSocket states through explicit project wiring,
  including the supported Tree/Air Wallbox target-power API channel. Never add
  visualization flags or infer signal equivalence from names.
- Correct the verified Wallbox HTTP watts/kW mismatch; reject unresolved display
  placeholders and failed server responses instead of publishing false values.
- Keep quiet WebSocket signals healthy while connected, recover their cached state
  after UDP loss, and expire stale direct-terminal values after all paths fail.
- Reject ambiguous, inverted or scaled source aliases. Preserve verified project
  backups before automatic program changes.
- Live read checks: 1,129 of 1,213 terminal endpoints returned usable values;
  all 24 mapped WebSocket terminals received states, including both Wallboxes.
  Isolated HA runtime validation covers 1,213 terminals and 332 additional states.
  Physical transitions, activation/restart and restoration remain pending.

## [1.3.1] - 2026-09-09 (local test build)

- Extend direct discovery and grouping to Link/protocol terminals; retain generic
  signals, with corrected fire-alarm, motion and unlocked-state classification.
- Add current, voltage, pressure and battery classification, read-only special
  terminal values and supplementary WebSocket states for non-native controls.
- Add a system-second heartbeat, per-signal source selection, periodic verification,
  bounded polling, sender filtering and protection against late HTTP replies.
- Fix boolean U attributes being mistaken for duplicate UUIDs; preserve requested
  analog precision. Keep mandatory verified backups and activation safeguards.
- Fix shared structure mutation during platform setup and event listener cleanup.
- Isolated HA 2026.7.2 construction/event checks: 1,213 terminal entities and 332
  supplementary state sensors; offline patch is idempotent. Physical acceptance,
  program activation and restoration remain pending. No release has been published.

## [1.3.0] - 2026-09-09

### Added

- Optional automatic UDP logger setup during installation and after program changes.
  Existing installations opt in; the new-installation form enables the option by default
  and explains the program modification and brief Miniserver logic restart.
- Mandatory, verified full original ZIP and `.Loxone` project backups before every
  program modification, with SHA-256 metadata and English/German recovery instructions.
- Verified temporary FTP upload, source recheck, pending-upload detection and a
  persistent activation guard to prevent automatic restart loops.
- UDP status sensor and setup/receiver diagnostics.
- English and German customer documentation, including limitations and restoration.

### Validation

- Offline integrity and transaction tests; import and setup checks on HA 2026.7.2.
- Dry run against the demo Miniserver 17.2.8.28 program; no live program write performed.
- Live upload/restart/recovery acceptance testing remains outstanding.

## [1.2.1] – 2026-09-05

### Behoben

- **Der Sensor „Loxone Software Version" verdoppelte sich nach jedem Miniserver-Update.** Seine
  `unique_id` enthielt die Firmware-Version (`<Seriennummer>-17.1.6.30`). Nach einem Update legte
  Home Assistant deshalb einen neuen Sensor `sensor.loxone_software_version_2` an, der alte blieb
  für immer `unavailable` im Entitätsregister. Die `unique_id` ist jetzt fest
  (`<Seriennummer>-loxone_software_version`); beim Start werden vorhandene alte Einträge auf die
  neue ID umgezogen (Entity-ID und Verlauf bleiben) und Duplikate entfernt. Aufgefallen am
  Demo-Koffer beim Update 17.1.6.30 → 17.2.8.28.

## [1.2.0] – 2026-09-05

Echtzeit für auto-entdeckte Klemmen. Bisher wurden sie alle 30 s per HTTP nachgezogen, weil
der Miniserver über den WebSocket nur Bausteine mit Visu-Häkchen pusht. Jetzt gibt es einen
zweiten Weg, den der Miniserver selbst anbietet: ein **Logger-Objekt mit UDP-Adresse**.

### Hinzugefügt

- **UDP-Push-Kanal** (`udp_push.py`). Die Integration lauscht auf einem UDP-Port (Option
  *„UDP-Port für Echtzeitwerte"*, Vorgabe `55555`, `0` = aus) und speist jedes Datagramm
  `<Zeit>;<Logger>;<Klemmen-UUID>;<Wert>` in denselben Event-Bus, den der WebSocket-Stream
  nutzt. Die Entities merken keinen Unterschied. Angenommen werden nur UUIDs, die als
  Control bekannt sind; unveränderte Werte werden verworfen (analoge Eingänge melden auch
  Rauschen unterhalb der Anzeigeauflösung — ein unbelegter 0-10-V-Eingang lieferte ~1
  Datagramm je Sekunde).

  Gemessen am Demo-Koffer (Miniserver Gen 2, FW 17.1.6.30):

  | | |
  |---|---|
  | Latenz Schaltbefehl → Datagramm in HA | **12–20 ms** |
  | Impulse 20 ms und länger | vollständig (Ein und Aus) |
  | Impulse 10 ms (ein SPS-Zyklus) | teils verloren — SPS-Grenze, kein Logger-Problem |
  | Broadcast-Ziel (`192.168.0.255`, `255.255.255.255`) | funktioniert — der Miniserver muss die HA-Adresse nicht kennen |
  | SD-Karte | kein Schreibzugriff, `/log` bleibt unverändert |

- **Einrichtung im Miniserver-Programm** übernimmt das Skript `ha_udp_logger.py` aus dem
  [Loxone-Config-Skill](https://github.com/smartmacherei/loxone-skill): Es zieht das Programm
  aus dem Miniserver, legt ein Logger-Objekt `/dev/udp/<HA-IP>/<Port>` und eine Seite
  „HA UDP" mit einer Logger-Referenz je Klemme an und lädt das Programm zurück — genau so,
  wie Loxone Config speichert (`/prog/sps_new.zip` + `dev/sps/restart`). Wichtig: Die
  Zuweisung direkt an der Klemme (`<LoggerMailer>` im Klemmenobjekt) wertet der Miniserver
  **nicht** aus; nur die Referenz auf einer Seite (`OutputRefLM`) sendet.

- Tests für Parser und Protokoll (`tests/test_udp_push.py`, ohne Home Assistant lauffähig).

### Geändert

- Das 30-s-Polling bleibt als Rückfallebene bestehen: Es fängt verlorene Datagramme und
  Klemmen ohne Logger-Referenz (unverdrahtete Ausgänge haben keine Quelle, die man
  referenzieren könnte).

### Bekannte Grenzen

- Beim Programmstart schickt der Miniserver kein Gesamtabbild, nur Klemmen, deren Wert sich
  beim Start ändert. Die Startwerte kommen weiterhin per HTTP.
- Farbwerte (`<v.col>`) rendert der Logger als `0`; solche Ausgänge legt die Discovery ohnehin
  nicht an.

## [1.1.2] – 2026-08-28

Behebt zwei Fehler, die ein Code-Review an 1.1.0/1.1.1 gefunden hat.

### Behoben

- **Analoge Klemmen blieben ohne `device_class`, wenn sie nur über den Gerätenamen erkannt
  wurden.** Der Filter in `topology.classify_terminal()` gibt den Gerätenamen als Kategorie
  an `match_sensor_description()` — die Entity in `sensor.py` klassifizierte anschließend
  aber **erneut**, ohne diesen Kontext. Eine `%`-Klemme an einem „Feuchtesensor" kam damit
  zwar durch den Filter, landete in HA aber ohne `device_class`, ohne Einheiten-
  Normalisierung (`°`→`°C`, `Lx`→`lx`) und mit nacktem `MEASUREMENT`. Filter und Entity
  sehen jetzt dieselben Eingaben (`auto_category`).

- **Änderungen im Options-Dialog wirkten erst nach einem Neustart.** Die Integration
  registrierte keinen Update-Listener; `async_config_entry_updated` existierte, wurde aber
  nie angemeldet. Wer Auto-Discovery abschaltete, sah schlicht keine Wirkung. Jetzt lädt
  sich der Config-Entry bei jeder Optionsänderung selbst neu — verifiziert: Umschalten
  wirkt nach ~5 s ohne Neustart (50 → 22 Entities und zurück).

### Geändert

- `enumerate_discoverable()` nimmt die bereits gebaute `device_map` entgegen, statt das
  Programm-XML ein zweites Mal zu parsen und die Map neu aufzubauen. Bei großen Projekten
  spart das spürbar Zeit im Event-Loop.

- README: Hinweis ergänzt, dass auto-entdeckte Schalter **direkt auf die Klemme schreiben**
  — am Loxone-Programm vorbei. Ist derselbe Ausgang zusätzlich visualisiert, existieren
  zwei Schalter für dasselbe Relais.

- `_ALWAYS_KEEP_TYPES` enthält bewusst nur Miniserver-Klemmen und schaltbare Ausgänge,
  nicht die Eingänge von Tree-/Air-Geräten. Diese Asymmetrie ist jetzt im Code begründet.

## [1.1.1] – 2026-08-28

### Behoben

- **Physische Ein- und Ausgänge fehlten.** Der Relevanzfilter aus 1.1.0 hat auch die
  Miniserver-Klemmen verworfen (`Switch 1–7`, `LED 1–8`, `Voltage 2–4`, `Wheel 1`) sowie
  schaltbare Geräteausgänge wie das Klick-Signal einer Touch-Oberfläche. Deren Namen sind
  generisch („Switch 3", „Q1"), eine Bedeutung lässt sich daraus nicht ableiten — trotzdem
  gehören sie nach Home Assistant, es sind genau die Klemmen, die man am Verteiler anfasst.

  Neu: `_ALWAYS_KEEP_TYPES` legt physische I/O immer an, unabhängig von der Klassifikation —
  `DigitalIn`, `VoltageIn`, `Actor` (Miniserver-Klemmen) sowie `TreeActor` und `LoxAIRactor`
  (schaltbare Geräteausgänge). Alles Übrige braucht weiterhin eine erkennbare
  Gerätefunktion.

  Am Demo-Koffer: **54 statt 31** Klemmen. Draußen bleiben die 11 echten Parameter
  (`Overrun Time Presence`, `Time`, `Volume Minimum/Maximum`, `Fahrzeit`, `Stromfluss` …).

- Damit ist auch die Einschränkung aus 1.1.0 zurückgenommen, dass Discovery *nur* lesende
  Entities anlegt. Schaltbare Ausgänge werden wieder als Schalter erzeugt — sie sind der
  Grund, warum man Discovery überhaupt einschaltet. Wem das zu weit geht, schaltet
  Auto-Discovery per Option ab.

## [1.1.0] – 2026-08-28

### Hinzugefügt

- **Auto-Discovery klassifiziert jetzt nach Gerätefunktion.** Bisher wurde jede physische
  Klemme ohne Visu-Häkchen zu einer Entity — auch Konfigparameter („Overrun Time Presence",
  „Volume Maximum"), Anzeige-LEDs und Miniserver-Interna („Computing power throttling").
  Angelegt wird nur noch, was sich einer Gerätefunktion zuordnen lässt, orientiert an den
  Gerätetypen von Matter: Bewegung, Helligkeit, Temperatur, Leckmelder, Fensterkontakt,
  Batteriestand, Störungsmeldung, Erreichbarkeit.

  Der Filter ist keine zweite Namensliste, sondern nutzt dieselbe Klassifikation, die die
  Entity später ohnehin bekommt: Greift weder die Einheiten-Tabelle (`sensor.py`) noch die
  Namens-Tabelle (`binary_sensor.py`), ist es keine Gerätefunktion. Der Gerätename dient
  dabei als Kontext — „Eingang 1" allein sagt nichts, „Eingang 1" am „Wassersensor Air" ist
  ein Leckmelder.

  Am Demo-Koffer: **65 → 31 Klemmen**, jede mit passender `device_class`.

- **Auto-Discovery abschaltbar** über die neue Option *„Physische Klemmen automatisch
  entdecken"* in Einrichtung und Optionen (Vorgabe: an, also unverändertes Verhalten).
  Für Kundenprojekte, in denen auch die gefilterte Liste noch zu viel ist. Abgeschaltet
  entfällt auch das zyklische HTTP-Nachziehen.

- **Tree-Ausgänge werden erkannt** (`TreeActor`, `TreeAactor`). Bisher kannte die
  Topologie-Auswertung nur die Tree-*Eingänge*, wodurch Tree-Klemmen bei der
  Geräte-Gruppierung fehlten.

- **CHANGELOG.md** – diese Datei.

### Geändert

- **Discovery legt ausschließlich lesende Entities an.** Ausgänge werden nicht mehr als
  Schalter erzeugt. Ein auto-entdeckter Schalter ließe Home Assistant auf eine Klemme
  schreiben, die der Errichter bewusst nicht freigegeben hat. Wer eine Klemme bedienen
  will, setzt in Loxone Config das Visu-Häkchen — dann wird sie ohnehin ein regulärer
  Baustein und über den WebSocket gepusht.

### Behoben

- **Langsamer Start, wenn der Miniserver fehlt.** Der Erreichbarkeits-Probe beim Setup
  wartete die vollen `TIMEOUT`-Sekunden ab, obwohl Home Assistant über
  `ConfigEntryNotReady` ohnehin selbst im Hintergrund weiterversucht. Er gibt jetzt nach
  `SETUP_PROBE_TIMEOUT` (5 s) auf. Alle weiteren Anfragen — vor allem die unter Umständen
  große Strukturdatei — behalten das volle Timeout.

  Gemessen auf dem Demo-Koffer (HA 2026.7.2), Miniserver per Blackhole-IP unerreichbar:

  | Szenario | vorher | nachher |
  |---|---|---|
  | Miniserver erreichbar | 12 s | 11 s |
  | Miniserver unerreichbar | 42 s | 16 s |

### Hinweise zum Update

Bereits angelegte Entities für nun gefilterte Klemmen verschwinden nicht von selbst — sie
bleiben als `unavailable` in der Entity-Registry stehen und lassen sich dort löschen. Das
ist Home-Assistant-Standardverhalten; ein automatisches Aufräumen würde bei einem
versehentlich gesetzten Schalter Verlauf und Verknüpfungen vernichten.

## [1.0.0]

Erste Version dieses Forks von [PyLoxone](https://github.com/JoDehli/PyLoxone).
Geräte-Gruppierung über die Miniserver-Topologie, Auto-Discovery physischer Klemmen,
`device_class`-Ableitung, HTTP-Initialwerte.
