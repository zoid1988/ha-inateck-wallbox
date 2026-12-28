# Lokale Einrichtung und schnelle Fehlerhilfe

Diese Anleitung betrifft die Zuordnung bereits vorhandener ESPHome-Messwerte.
Dafür benötigt die Integration keine Origin-Anmeldung. Der Empfänger muss seine
Sensoren selbst bereitstellen; die Zuordnung installiert keine Firmware und
startet keinen Ladevorgang.

## Messwerte zuordnen

Der lokale Weg bleibt ab Alpha.12 auch ohne vorhandenes ESPHome-Gerät sichtbar.
Der Vorbereitungsschritt erklärt die benötigten dekodierten Sensoren. Sobald
der Empfänger in HA angelegt ist, prüft **Weiter** die Geräteliste erneut.
Dabei wird keine Geräteverbindung geöffnet.

1. Wähle in der Integration den lokalen ESPHome-Empfänger aus.
2. Ordne **Betriebsstatus** und **Leistung** zu. Leistung bezeichnet den tatsächlichen
   Verbrauch in W oder kW. Die Stromvorgabe in A ist ein eigenes, optionales Feld.
3. Ergänze vorhandene Strom-, Spannungs-, Temperatur- und Energiesensoren.
   Nicht vorhandene Zusatzsensoren bitte leer lassen. Jede Entität darf nur
   einmal zugeordnet sein und muss zum ausgewählten Empfänger gehören.
4. Ergänze nach Möglichkeit **Bluetooth-Verbindung** und **Alter der letzten
   gültigen Wallbox-Antwort**. Bluetooth beschreibt die Verbindung vom ESP zur
   Wallbox; die WLAN-/HA-Verbindung des ESP ist eine andere Diagnose.
5. Prüfe die Übersicht der gemeldeten HA-Werte. Leistung, Strom, Spannung,
   Temperatur und Energie werden in den bekannten Einheiten dargestellt.
   **Zuordnung ändern**, **Anderen Empfänger auswählen** und **Messwerte erneut
   prüfen** führen zurück in denselben Assistenten. Eigener Name und bewusst
   leere Zusatzfelder bleiben beim Bearbeiten erhalten.
6. Wähle ausdrücklich **Wallbox-Eintrag anlegen**. Erst dann wird gespeichert.
   Ein ausgeschalteter oder vorübergehend offline befindlicher Empfänger lässt
   sich mit seinen registrierten Entitäten zuordnen. Fehlende erforderliche
   Werte und ein gemeldetes Energieproblem werden vorab erklärt. „—“ ist kein
   Nullwert; gültige **0 W** bleiben als Messwert sichtbar.

Die Übersicht liest vorhandene HA-Zustände ohne Abonnements, Kontoanmeldung
oder Gerätebefehle. Ohne passende Antwortalter-/Frischequellen bestätigt sie
keine unabhängige Aktualität. Beim Speichern werden Gerät, Zuordnung,
Registryidentitäten und Einheiten nochmals geprüft; eine zwischenzeitlich
entfernte, deaktivierte oder ersetzte Quelle wird nicht stillschweigend übernommen.

Übliche Einheiten wie kW statt W, Wh statt kWh oder °F statt °C werden umgerechnet.
Eine vorhandene, offensichtlich falsche Einheit wird direkt am betreffenden Feld
angezeigt. Bei einem offline befindlichen Sensor ohne Einheitenangabe wird die
Einrichtung nicht blockiert; dadurch sind noch keine brauchbaren Livewerte bestätigt.

Erscheint ein Fehler, bleiben die bisherigen Auswahlen erhalten. Ein bewusst
geleertes optionales Feld wird nach einer Korrektur nicht automatisch wieder
gefüllt. Bei einer fehlerhaften Neukonfiguration wird der bisher gespeicherte
Eintrag erst nach erfolgreicher Korrektur ersetzt.

## Fehlermeldung im Zuordnungsformular

| Meldung | Nächster Schritt |
| --- | --- |
| Erforderliche Quelle fehlt | Betriebsstatus und tatsächliche Leistung auswählen. |
| Mehrfach zugeordnet | Für jedes Feld eine eigene passende Entität verwenden. |
| Falsches Gerät | Die Quelle desselben ausgewählten ESP verwenden; gegebenenfalls zuerst den Empfänger korrigieren. |
| Entität entfernt | Eine noch vorhandene Quelle auswählen. Eine neue Entität mit demselben Namen ersetzt die alte Zuordnung nicht automatisch. |
| Entität deaktiviert | Unter Einstellungen → Geräte & Dienste → Entitäten nach deaktivierten Entitäten suchen, die Quelle aktivieren oder eine andere wählen. |
| Falscher Entitätstyp | Einen passenden Sensor beziehungsweise Binärsensor aus der Liste auswählen. |
| Unpassende Einheit | Die Messgröße prüfen: W/kW für Leistung, A/mA für Strom, V/mV für Spannung, Wh/kWh für Energie und Sekunden/Minuten für Antwortalter. |

Die Prüfung kontrolliert Gerät, Typ, eindeutige Zuordnung und bekannte Einheiten.
Sie kann beispielsweise zwei verschieden benannte Leistungssensoren desselben
Geräts nicht fachlich voneinander unterscheiden. Prüfe deshalb, ob die ausgewählte
Quelle tatsächlich die Wallbox beschreibt.

## Hinweis unter Reparaturen

Ab alpha.11 erscheint unter **Einstellungen → System → Reparaturen** ein Hinweis,
wenn das gespeicherte ESPHome-Gerät oder eine zugeordnete Entität entfernt,
deaktiviert oder durch eine andere Registrierung ersetzt wurde. Auch eine
optionale, weiterhin gespeicherte Zuordnung kann diesen Hinweis auslösen.

Öffne den Hinweis und bestätige den Wechsel in den vorhandenen Dialog zur
Neukonfiguration. Wähle die passenden Sensoren; eine nicht mehr benötigte
optionale Zuordnung kannst du dort ausdrücklich entfernen. Bei einem entfernten
Empfänger folgt der unten beschriebene Austausch. Gespeicherte Auswahlen werden
erst nach deiner Bestätigung geändert. Ein bereits geöffneter
Neukonfigurationsdialog wird wiederverwendet.

Der Hinweis verschwindet, sobald die gespeicherte Zuordnung wieder gültig ist,
etwa nach dem erneuten Aktivieren einer Quelle oder erfolgreicher Neukonfiguration.
Bei einem bereits mit Einrichtungsfehler angehaltenen Eintrag prüft auch ein
erneutes Laden oder Öffnen der Reparatur die Zuordnung. Ignorierte Hinweise
werden durch erneute Prüfungen nicht wieder eingeblendet. Jeder Wallbox-Eintrag
hat seinen eigenen Hinweis; das Entfernen des Eintrags entfernt auch den Hinweis.

Ist der lokale Eintrag mit einem Einrichtungsfehler angehalten, führt die
Reparatur auch bei inzwischen gültiger Quelle zur Neukonfiguration. Bestätige
dort die vorhandenen Sensoren. Das Speichern lädt den Eintrag erneut, auch wenn
die Zuordnung unverändert bleibt. So kann er wieder aktuelle Messwerte liefern.
Eine bereits geladene Integration benötigt bei gültiger Quelle keine solche
Neukonfiguration. Entitätskennungen und eigene Namen bleiben erhalten.

Ein vorübergehender WLAN-/Bluetooth-Ausfall oder der Zustand „nicht verfügbar“
allein erzeugt diesen Hinweis nicht. Dafür gibt es den lokalen Verbindungsstatus.
Im bewusst gewählten Modus **Cloud** wird keine lokale Zuordnung verlangt;
bei **Lokal bevorzugt** bleibt eine beschädigte lokale Zuordnung auch mit
Cloud-Fallback relevant. Die Reparatur sendet keine Ladebefehle und installiert
keine Firmware.

## ESPHome-Empfänger verwalten oder ersetzen

Öffne **vorhandener Wallbox-Eintrag → Neukonfigurieren → Anderen Empfänger
zuordnen**. Ab Alpha 15 darf der alte ESP dabei weiterhin in HA vorhanden sein.
Wähle den neuen, bereits in ESPHome eingerichteten Empfänger aus, ordne seine Sensoren zu
und bestätige ausdrücklich, dass sie zu **derselben physischen Wallbox** gehören.
Die Bestätigung zeigt ab Alpha.12 die gemeldeten Werte des Ersatzempfängers.
Bis zu dieser Bestätigung bleibt die bisherige Konfiguration gespeichert;
Abbrechen übernimmt keine neue Zuordnung.

Ist der Wallbox-Eintrag nach einem Startfehler wegen des entfernten Empfängers
angehalten, kannst du diesen Austausch auch über seinen Hinweis unter
**Einstellungen → System → Reparaturen** öffnen. Nach der abschließenden
Bestätigung lädt HA denselben Wallbox-Eintrag mit der neuen Quelle erneut.

Ein Empfänger, der schon einem anderen Wallbox-Eintrag zugeordnet ist, wird
abgelehnt. Das wird unmittelbar vor dem Speichern erneut geprüft: Hat ein
anderer, parallel geöffneter Dialog den Empfänger inzwischen übernommen, endet
der überholte Dialog mit „bereits eingerichtet“. Die erfolgreiche Zuordnung
bleibt erhalten; es wird kein zweiter Wallbox-Eintrag für diesen Empfänger
angelegt. Entfernte, deaktivierte oder während der Einrichtung ersetzte
Sensoren müssen erneut ausgewählt werden. Ein nur vorübergehend offline
befindlicher, weiterhin registrierter ESP öffnet die normale Sensorzuordnung;
ein Empfängerwechsel ist dafür nicht nötig.

Wird der Wallbox-Integrationseintrag während eines offenen Dialogs in einem
anderen Fenster gelöscht, endet der Dialog beim nächsten Schritt mit dem
Hinweis, dass der Eintrag entfernt wurde. Das gilt auch bei der abschließenden
Bestätigung eines Empfängertauschs. Die ESPHome-Quellen bleiben erhalten; eine
erneute Einrichtung beginnt bei Bedarf über **Integration hinzufügen**.

Der bestehende Integrationseintrag, seine abgeleiteten Entitäts-IDs, eigenen
Entitätsnamen, Optionen und eine vorhandene Origin-Verknüpfung bleiben erhalten.
Die bisherige HA-Historie bleibt damit den bisherigen Entitäten zugeordnet.
Ein neuer Energiezähler wird jedoch mit seinem tatsächlich gemeldeten Stand
übernommen: Der Ablauf überträgt keinen ESP-Zählerstand, ergänzt keine fehlende
Energie und korrigiert keine Langzeitstatistik. Prüfe deshalb insbesondere den
Gesamtenergiezähler vor der Bestätigung. Für einen prüfbaren alten Zählerstand
gibt es separat den [Offline-Migrationskandidaten](energy-checkpoint-migration.md).

Der Austausch betrifft lokale Einträge mit vorhandenem oder entferntem Empfänger.
Er installiert keine Firmware und überträgt keine Wallbox-Zugangsdaten. Die Prüfung derselben
physischen Wallbox erfolgt durch deine Bestätigung, nicht durch automatische
Erkennung. Ein anderer Lader sollte als eigener Wallbox-Eintrag eingerichtet werden.

## Warum fehlen aktuelle Werte?

Öffne am Gerät die Diagnose **Lokaler Verbindungsstatus** und anschließend die
zugeordneten ESPHome-Quellen. Der erste angezeigte Fehler ist ein Hinweis auf die
betroffene Verbindung oder Quelle; er beweist keinen bestimmten Hardwaredefekt.

| Anzeige | Was prüfen? |
| --- | --- |
| ESP-Verbindung nicht verfügbar | Ist der ESP in der ESPHome-Integration erreichbar? Ist der zugeordnete Verbindungsstatus gültig? |
| HA–ESP-Kommunikation nicht bestätigt | Meldet der vorhandene Bestätigungssensor tatsächlich eine neue Bestätigung? Ein WLAN-Symbol allein reicht nicht. |
| Bluetooth-Status unbekannt | Existiert die ausgewählte Bluetooth-Entität und liefert sie einen gültigen Ein-/Aus-Status? |
| Keine Bluetooth-Verbindung zur Wallbox | Stromversorgung und Funkreichweite prüfen. Diese Anzeige allein sagt nicht, ob die Wallbox ausgeschaltet ist. |
| Aktualität der Antworten unbekannt | Liefert der Antwortalter-Sensor eine gültige, nichtnegative Dauer mit passender Einheit? |
| Wallbox-Antworten veraltet | Es fehlt seit mehr als 60 Sekunden eine aktuelle gültige Antwort. Auch ein eingefrorener Alterssensor läuft in HA weiter auf „veraltet“. |
| Warte auf neue Messwerte nach Wiederverbindung | Auf neue Status- und Leistungsberichte warten. Die Rückkehr einer Verbindung gibt alte Messwerte nicht automatisch frei. |
| Messwertquelle oder Empfänger nicht verfügbar | Betriebsstatus-/Leistungsquelle, Entitätenzuordnung, Aktivierung und Einheiten prüfen. |
| Antwortalter nicht zugeordnet | Vorhandene Werte können angezeigt werden; ohne diese Diagnose kann die Integration ihre Aktualität nicht unabhängig überwachen. Einen geeigneten vorhandenen Alterssensor über Neukonfigurieren ergänzen. |
| Lokale Antworten aktuell | Die erforderlichen Messwerte und die konfigurierten Verbindungs-/Frischeprüfungen sind gültig. Das ist keine Bestätigung der tatsächlichen Ladefunktion. |

**0 W ist ein Messwert, „nicht verfügbar“ bedeutet fehlende gültige Daten.**
Der Wert 0 darf deshalb auch längere Zeit gleich bleiben. Ein unveränderter Wert
ist allein kein Beleg für eine eingefrorene Verbindung. Fehlende Werte werden
nicht durch Null ersetzt. Energiewarnungen und unvollständige Historie werden
nicht durch eine Wiederverbindung repariert.

Details zu den Beobachtungsgrenzen und zur Wiederverbindung stehen unter
[Local availability and recovery](local-availability.md). Diese Hilfe verändert
keine Cloud-Auswahl, Messwerte, Zählerstände oder automatischen Ladeeinstellungen.

## Nach der Einrichtung

Ab Alpha 13 führt **Konfigurieren → Verbindung und Daten prüfen** durch lokale
Verbindung, Cloud-Zustand, Energiequalität und Sensorabdeckung. Erneut prüfen
wertet vorhandene Zustände aus und startet keine Geräteabfrage. Details und
Grenzen: [Verbindungscheck](connection-check.md).

## Vom Cloud-Eintrag zum lokalen Empfänger

Ab Alpha 14 bleibt beim Hinzufügen eines lokalen Empfängers die bisherige
Cloud-Konfiguration bis zur ausdrücklichen Bestätigung derselben physischen
Wallbox erhalten. Vorschau, Bearbeiten und erneutes Prüfen sind vor dem
Speichern möglich. Danach gilt lokal bevorzugt, ohne Cloud-Fallback und ohne
separate Cloud-Diagnose. Eintrag, Kontoverknüpfung und bestehende Entitätsidentitäten
bleiben erhalten; Energie wird nicht zwischen Quellen übertragen.
[Quellenwechsel und Grenzen](source-switching.md).

## Lokale Zuordnung lösen und später wieder verwenden

Ab Alpha 15 bietet die Empfängerverwaltung einen ausdrücklich bestätigten Wechsel
auf die vorhandene Cloud-Verknüpfung. Lokale Wallbox-Anzeigen bleiben mit ihren
Registrierungen und Namen erhalten, sind ohne Quelle aber nicht verfügbar. ESP
und Quellsensoren werden nicht gelöscht; auf dem ESP verbleibende Schlüssel werden
nicht entfernt. Details, spätere Wiederanbindung und wichtige Grenzen bei einem
Downgrade: [Empfänger-Lebenszyklus](receiver-management.md).
