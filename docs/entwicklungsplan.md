# Verbindlicher Entwicklungsplan

Stand: 29. Dezember 2026. Ursprünglicher Ausgangspunkt: `fdf50aa`, Integration
`0.1.0-alpha.11`; aktuelles zusammenhängendes Softwarepaket: Alpha 16.
Dieser Plan ersetzt die alte, thematisch gewachsene Roadmap
als Reihenfolge für neue Arbeit. Technische Detaildokumente bleiben Nachweise.

## 1. Das nächste Produktziel

**Ein neuer Nutzer kann die Integration über einen GitHub-Link im Marketplace
installieren und die untersuchte Inateck VCS-Z4-22S zuverlässig auslesen.**

Zwei Wege gehören zum Ziel: Origin ohne ESP und ein öffentlicher ESPHome-Empfänger.
Nach der bewussten Einrichtung soll der lokale Weg ohne laufende Cloud-Nutzung
arbeiten können. Die Wallbox selbst kann unabhängig davon Herstellerdienste nutzen.

Die erste reguläre Version ist als **0.1.0, lesend** vorgesehen. Das ist eine
Zielversion, keine bereits vergebene Freigabe. Start/Stopp und Stromänderungen
kommen nach einer eigenen Abnahme. Eine allgemeine Katalogaufnahme ist für das
aktuelle Nutzerziel nicht erforderlich.

Erfolgreich heißt: Installation, Einrichtung, echte aktuelle Messwerte,
Wiederverbindung und nachvollziehbare Fehlerbehandlung funktionieren ohne private
Entwicklerdateien. Ein Broker-Login, ein grünes BLE-Symbol und bestandene
Simulationen reichen dafür jeweils allein nicht aus.

## 2. Belegter Ausgangsstand

| Bereich | Bereits vorhanden | Noch nicht nachgewiesen |
| --- | --- | --- |
| Verteilung | Öffentliches Repo, Marketplace-Link, Manifest, Bilder, Lizenz, Anleitung | Echte Erstinstallation über den Marketplace in einer sauberen HA-Umgebung |
| HA | GUI, lokale Zuordnung, Datenquellenwahl, Reparaturen, Diagnose, stabile Entitätsbindungen | Vollständiger Erstnutzerablauf mit realen Geräten |
| Tests | 479 HA-Tests; Zielmatrix 2026.12.0/.2/.3; 1.234 Python-/C++-Tests; synthetische Upgrade-/Rollback-Proben | Reale Betriebsfreigabe folgt daraus nicht |
| Origin | Frische Vorbereitung, reale GUI-Anmeldung, Geräteauswahl und Broker-Verbindung am 29.12. bestanden | Tatsächliche neue Geräteantworten und reale Messwertprüfung |
| Öffentlicher ESP | Firmware baut, Zuordnung und Provisionierung sind implementiert und simuliert geprüft | Genau dieses Image wurde noch nicht mit realer Wallbox abgenommen |
| Privater ESP | Einzelne reale Lese-, Strom- und Start/Stopp-Tests erfolgreich | Wiederkehrende Ausfälle nicht abschließend erklärt; kein bestandener ununterbrochener 24-h-Nachweis |
| Ladesteuerung | Adapter und Tests vorbereitet; unabhängige Freigabesperren aktiv | Öffentlicher Preflight und physische Steuerungsabnahme |

Die vollständigen Workflows auf `6b26adb` waren erfolgreich. Beim Abgleich für
diesen Plan war auf dem reinen Dokumentationsstand `fdf50aa` der HA-Workflow
bereits erfolgreich, Protokoll-/ESP-Prüfungen liefen beziehungsweise warteten
noch. Dies ist ein datierter Stand und kein dauerhaft aktueller CI-Badge.

Wallbox und ESP sind laut Nutzer derzeit nicht für Tests verfügbar. Hardware-
Arbeit wird als blockiert geführt; sie wird nicht durch weitere Simulationen
oder wiederholtes Abfragen ausgeschalteter Geräte als erledigt behandelt.

## 3. Reihenfolge und Abhängigkeiten

`A1 Erstinstallation → A2 frischer Origin-Zugang → B1 Cloud-Messwerte →`
`B2 öffentlicher ESP → B3 Stabilität → C1 lesende Veröffentlichung`

A0 verbessert einmalig den Arbeitsablauf. D1 Ladesteuerung und D2 Katalog sind
spätere Pakete. Ein belegter Fehler unterbricht diese Reihenfolge für genau
dessen Behebung; danach geht es zum fehlgeschlagenen Abnahmepunkt zurück.

**Entscheidung 28.12.2026:** Auf ausdrücklichen Nutzerwunsch nach einem größeren
Arbeitspaket wird während der Gerätepause L1 vorgezogen: den vorhandenen lokalen
Erstnutzerpfad als zusammenhängenden Assistenten abschließen. L1 hängt weder vom
Origin-Erstzugang noch von verfügbarer Hardware ab. Es ersetzt keine der realen
Abnahmen und eröffnet keinen weiteren Protokoll- oder Cloud-Forschungszweig.

Zeitangaben unten sind Arbeitsbudgets für einen ersten Durchlauf, keine
Fertigstellungszusagen. Unbekannte Fehler werden gesondert eingeschätzt.

| ID | Priorität | Ergebnis | Voraussetzung | Erstes Arbeitsbudget |
| --- | --- | --- | --- | --- |
| A0 | P0, einmalig | Sparsame CI und ein gepflegter Arbeitsstand | Keine Hardware | 30–45 Minuten |
| A1 | P0 | Installation aus dem Marketplace belegt | Separate HA-Testumgebung, GitHub-Verbindung | 45–60 Minuten |
| L1 | P1, vorgezogen | Geführte lokale Einrichtung mit geprüfter Messwertvorschau | Synthetische HA-Quellen; keine Geräte oder Konten | Ein zusammenhängendes Softwarepaket |
| L2 | P1, vorgezogen | Betrieb und Selbstdiagnose im bestehenden HA-Ablauf | Synthetische HA-Quellen; keine Geräte oder Konten | Ein zusammenhängendes Softwarepaket |
| L3 | P1, vorgezogen | Quellenwechsel mit Vorschau und bestätigter Cloud→lokal-Zuordnung | Synthetische HA-Quellen; keine Geräte oder Konten | Ein zusammenhängendes Softwarepaket |
| L4 | P1, vorgezogen | Vollständiger Empfänger-Lebenszyklus mit erhaltener Historienzuordnung | Synthetische HA-/Speicherprüfung; keine Hardware | Ein zusammenhängendes Softwarepaket |
| L5 | P2, optional vorgezogen | Lokales Ladejournal mit Energie, datierten Preisen, Kosten und CSV | Synthetische HA-/Speicherprüfung; keine Hardware | Ein zusammenhängendes Softwarepaket |
| A2 | P0 | Frischer Origin-Einstieg oder präzise belegter Blocker | Saubere Testumgebung; eigene Anmeldung bei Bedarf | 30 Minuten Diagnose, danach Entscheidung |
| B1 | P1 | Echte Cloud-Messwerte über den öffentlichen Weg | A2, Wallbox eingeschaltet; kein Auto/ESP nötig | 45–60 Minuten |
| B2 | P1 | Öffentliche ESP-Firmware tatsächlich eingerichtet | A2, ESP und Wallbox; ggf. USB | 90–120 Minuten |
| B3 | P1 | Wiederverbindung und Betrieb belastbar geprüft | B2, fester Aufbau | 60–90 Minuten aktiv plus 24 h Beobachtungsfenster |
| C1 | P1 | Erste lesende reguläre Veröffentlichung | A1/A2/B1/B2/B3 bestanden | 60–90 Minuten |
| D1 | P2, später | Öffentlich freigegebene Ladesteuerung | Stabile Basis, öffentliche Vorprüfungen, Auto | Eigenes Testfenster nach Vorbereitung |
| D2 | P3, optional | Allgemeine Auffindbarkeit im Katalog | Veröffentlichtes geeignetes Release | Einreichung kurz; externe Reviewzeit offen |

**Weiterer Nutzerauftrag:** Nach L1 folgt als zusammenhängendes Paket L2 der
Betrieb nach der Einrichtung: vorhandene Befunde innerhalb der bestehenden
HA-Einstellungen verständlich erklären und mit dem Diagnose-Download verbinden.
Es bleibt unabhängig von Geräten und Origin-Erstzugang; reale Abnahmen bleiben
unverändert offen.

## 4. Arbeitspakete mit Abnahme und Stoppregel

### A0 — Arbeitsaufwand begrenzen

Einmalig die CI-Auslöser nach Änderungen aufteilen. Dokumentationsänderungen
sollen keine ESP-Firmware kompilieren. Änderungen an Empfänger, Toolchain oder
gemeinsamer Protokolllogik müssen die betroffenen Prüfungen weiter auslösen.
HA-, Release-/Paket- und gemeinsam genutzte Änderungen dürfen nicht unbemerkt
aus einer notwendigen Prüfung fallen. Manuelle vollständige Prüfung erhalten.

**Abnahme:** Änderungsklassen und zugehörige Checks sind dokumentiert, an einem
Dokumentations- und einem relevanten Codefall geprüft. Keine Testprüfung wird
inhaltlich entfernt. Ein einzelner Statusabschnitt unten enthält die nächste
Aufgabe; keine zusätzliche Projektverwaltung wird programmiert.

**Stopp:** Nach 45 Minuten keine weitere CI-Optimierung. A1 ist wichtiger als
eine perfekte Pipeline. Der Plan selbst führt dieses Paket noch nicht aus.

**Nachweis 27.12.2026:** `5b59006` und `5729687` teilen die Workflows auf.
18 repräsentative Pfadfälle sowie die zusätzliche native HA-Bridge-Abhängigkeit
wurden geprüft; Push-/PR-Filter stimmen überein, alle vier manuellen Auslöser
bleiben erhalten. Repository validation, HA, Python/native und ESPHome waren
auf `5729687` erfolgreich. Der erste Marketplace-Abruf lieferte keinen Inhalt
für die unveränderte `hacs.json`; exakt diese öffentliche URL antwortete danach
mit HTTP 200 und gültigem JSON. Der gezielte Wiederholungslauf bestand ohne
Schemaänderung oder ignorierte Prüfung. Details zur Zuordnung: [CI](ci.md).
Der reine Dokumentations-Push `b0ab46f` startete anschließend ausschließlich
Repository validation und bestand. HA-/Protokolltests und ESP-Kompilierung
wurden für diesen Push nicht gestartet. A0 ist damit abgeschlossen.

### A1 — Einen echten neuen Nutzer nachstellen

Eine getrennte HA-Testumgebung verwenden, ohne vorhandene Inateck-Installation,
private Dateien oder Origin-Cache. Die produktive HA-Konfiguration nicht dafür
leeren. Den aktuellen Commit festhalten. Über den Marketplace den GitHub-Link
hinzufügen, installieren und den Konfigurationsdialog öffnen. Die UI-Sprache,
gewählte Quelle und tatsächlich installierte Version festhalten. Einmal normales
Neuladen/Neustarten und Entfernen prüfen.

**Abnahme:** Alle Laufzeitdateien kommen aus dem Repo; kein Kopieren per Shell,
kein installiertes Entwicklerpaket und keine privaten Imports notwendig. Das
Formular öffnet sich ohne Import-/Abhängigkeitsfehler. Entfernung beschädigt
keine ESPHome-Quellen. Der Nachweis nennt Umgebung, Commit und Ergebnis.

**Stopp:** Bei einem Installationsfehler genau diesen reproduzieren und beheben.
Nicht gleichzeitig Login, Firmware und Marketplace-Verteilung umbauen. Eine
Fixture-/ZIP-Probe wird nicht als bestandener realer Marketplace-Klickpfad geführt.

**Nachweis 27.12.2026:** Die [reale Installationsprobe](marketplace-install-test.md)
bestand: GitHub-Link, Erstinstallation auf `2e90308`, Assistent, Neustart,
Marketplace-Update auf `952ba7f`, erneuter Neustart/Assistent und Deinstallation.
Eine dabei gefundene Registry-Kompatibilitätswarnung wurde gezielt korrigiert
und verschwand im aktualisierten echten Prozess. Der lokale GitHub-Testzugang
wurde entfernt und die Testinstanz beendet. A1 ist damit für Installation und
Entfernung abgeschlossen; es ist keine Freigabe der Datenquellen B1/B2.

**Gezielte Software-Nacharbeit:** Die Installationsprobe zeigte, dass der
Marketplace den README-Abschnitt mit der Warnung zum unbestätigten Cloud-
Erststart ausblendete. Der Hinweis gehört außerhalb der Installations-Ausnahme
in die sichtbare Beschreibung. Derselbe Unterschied zwischen Installation,
vorhandener lokaler Quelle und unbestätigter Ersteinrichtung wird im deutschen
und englischen Einrichtungsdialog erklärt. Das ist eine Darstellungskorrektur,
keine zusätzliche Datenquellen- oder Gerätefreigabe.

Diese Nacharbeit ist in `5bc5846` abgeschlossen: Warnung außerhalb beider
README-Ausnahmen, Featuretabelle präzisiert, vier Beschreibungstexte angepasst.
Menüoptionen und Ablauf blieben gleich. Bestehende 60 Einrichtungs-/Zuordnungstests
bestanden jeweils auf HA .0/.3, ebenso 1.234 Python-/C++-Tests. Die GitHub-
Prüfungen für Repository/Marketplace/hassfest, die vollständige HA-Matrix und
Python/native waren erfolgreich. Die Prüfung der Textkorrektur erfolgte an
Quellen/Struktur und vorhandenen Tests; eine neue Live-GUI-Probe wurde nicht
als zusätzlicher Nachweis behauptet.

### L1 — Lokale Einrichtung für neue Nutzer fertigstellen

**Nutzerziel:** Nach der Installation erkennt ein neuer Nutzer, was lokal benötigt
wird, wählt seinen vorhandenen Empfänger, prüft die zugeordneten Messwerte und
legt den Eintrag bewusst an. Fehler lassen sich im selben Ablauf korrigieren.

**Lieferumfang Alpha 12:**

1. Lokaler Einstieg bleibt auch ohne ESP sichtbar; Vorbereitung erklärt die
   Voraussetzungen und prüft nach Fortsetzen erneut HAs Gerätebestand.
2. Sensorzuordnung führt vor dem Speichern zu einer Vorschau: Leistung,
   Strom/Stromvorgabe, Spannung, Temperatur, Sitzungs-/Gesamtenergie und Antwortalter
   in den Laufzeiteinheiten. Fehlende Werte bleiben von null unterscheidbar.
3. Nicht verfügbare Pflichtquellen und gemeldete Energieprobleme erhalten eigene
   Hinweise. Zuordnung ändern, anderen Empfänger wählen, erneut prüfen und
   ausdrücklich anlegen sind vollständige Wege des Assistenten.
4. Quellenidentität, Einheiten und Empfängerbelegung werden vor dem Speichern
   erneut validiert. Der bestehende bestätigte Empfängertausch bekommt dieselbe
   Vorschau; Bestandsdaten und Eintragsversion bleiben kompatibel.
5. Deutsche/englische Texte, durchgehende HA-Flow-Tests, aktualisierte Anleitung,
   Versionsmetadaten und Upgrade-/Rollback-Nachweis gehören zum selben Paket.

**Abnahme:** Ganze Abläufe einschließlich Abbrechen, Korrigieren, bewusst leerer
Zusatzfelder, Empfängerwechsel und veränderter Quellen werden mit echten HA-
Flow-Managern geprüft. Die Vorschau liest nur vorhandene HA-Zustände, eröffnet
keine Verbindung und legt keinen Eintrag vor der Bestätigung an. Zusätzlich
wird der deutsche Klickpfad in einer getrennten HA-Instanz mit künstlichen
Quellen bis zum laufenden Eintrag geprüft. Das ist eine GUI-Probe der lokal
installierten Komponente, keine erneute Marketplace-Installationsabnahme.

**Grenze:** Ein Offline-Empfänger darf bewusst eingerichtet werden. Eine
Vorschau bestätigt weder Messgenauigkeit noch physische Verbindung oder Frische
ohne geeignete Diagnosequelle. Kein Firmware-Installer, keine automatische
Cloud-Anmeldung und keine Ladesteuerungsfreigabe gehören zu diesem Paket.

Details und Nachweise: [Alpha 12](release-notes-alpha12.md),
[lokale Einrichtung](local-setup.md), [Tests](testing.md).

### L2 — Betrieb und Selbstdiagnose für Erstnutzer

**Ziel:** Nach der Einrichtung kann ein Nutzer ohne Rohlogs erkennen, welche
Beobachtung vorliegt und welche vorhandene Stelle er als Nächstes prüfen soll.

**Lieferumfang Alpha 13:** Diagnosemenü in den vorhandenen Integrationseinstellungen;
Übersicht der aktiven Quelle; getrennte lokale, Cloud- und Energie-Erklärungen;
Abdeckung aller lokalen Feldrollen; erneute Auswertung und Rückwege; dieselbe
begrenzte Beobachtung im normalen HA-Diagnose-Download (Schema 8); Deutsch und
Englisch, komplette HA-Flow-Tests, Anleitung und Paket-Kompatibilitätsprüfung.

**Abnahme:** Ganze Bedienwege ohne Transportaufrufe oder Änderungen; Verlust und
Wiederkehr, eingefrorenes Antwortalter, ungültige Einheiten/Werte, entfernte oder
wiederverwendete Sensoren, Umbenennung, reine Cloud-Konfiguration, Eintragsfehler,
Entladen und Entfernen bei offenem Dialog. Snapshot enthält nur feste Codes,
Booleans und Zähler; weder private Entitätsnamen noch Messwerte oder Geheimnisse.
Broker-Verbindung bleibt von frischen Geräteantworten getrennt. Unbekannte
Energiequalität ist kein fehlerfreier Zähler. Die UI erklärt ihre Beweisgrenzen.

**Grenze:** Kein neuer Monitor, keine Geräteabfrage, kein Reconnect/Retry/Login,
keine automatische Reparatur oder Ladesteuerung. Der Check verwendet die
vorhandenen Quellen und Frischeregeln; er ersetzt keine reale Abnahme.
[Umfang](release-notes-alpha13.md), [Bedienung](connection-check.md).

### L3 — Datenquellen sicher wechseln

**Ziel:** Bestehende Nutzer können Betriebsart und lokale Quelle bewusst ändern,
ohne einen zweiten Wallbox-Eintrag anzulegen oder eine neuere Konfiguration zu
überschreiben.

**Lieferumfang Alpha 14:** Vorschau der fünf tatsächlich unterschiedlichen
Quellenpolitiken; lokale Verfügbarkeit vor dem Übernehmen; Bearbeiten/Prüfen/
Abbrechen ohne Transport-Refresh; ausdrückliches Übernehmen einschließlich des
bestehenden bewussten Lese-Neuversuchs; Konflikterkennung bei geänderten Daten
oder Optionen. Cloud→lokal erhält Vorschau und explizite Bestätigung derselben
physischen Wallbox, erneute Quellenprüfung und lokalen Betrieb mit Fallback aus.

**Abnahme:** Ganze HA-Flows mit synthetischen Transporten; Abbruch bleibt ohne
Änderung, neue Einstellungen bleiben bei Konflikt erhalten, keine vorgezogene
Anmeldung/Verbindung durch die Vorschau. Wechsel hin und zurück erhält Eintrag,
Entitätsidentitäten, Namen, andere Optionen und lokale Energiebasis. Cloud-Energie
wird nicht in lokale Zähler übernommen. Stopp-/Entfernungszustände sind geprüft.

**Grenze:** Keine automatische physische Identifizierung, kein Firmware- oder
Zählertransfer, kein neuer Cloud-Erstzugang, keine Ladesteuerungsfreigabe. Die
bestehenden Frische-/Fallbackregeln bleiben unverändert. Dieses Paket ersetzt
keine reale Datenquellenabnahme. [Umfang](release-notes-alpha14.md),
[Bedienung](source-switching.md).

### L4 — Vollständiger Empfänger-Lebenszyklus

**Ziel:** Im vorhandenen HA-Eintrag lokale Quellen bearbeiten, einen weiterhin
vorhandenen ESP ersetzen, lokale Zuordnung bewusst lösen und später wieder
anbinden können. Historienzuordnung und Nutzerpräferenzen bleiben nachvollziehbar.

**Lieferumfang Alpha 15:** Managementmenü, Ersetzen ohne vorheriges Löschen des
alten ESP, bestätigtes Lösen nur mit Kontoverknüpfung, inaktive lokale Rollen mit
stabilen Registrierungen/Namen/Deaktivierungspräferenzen, Wiedereinbindung über
den bestehenden bestätigten Ablauf, Schutz vor parallelen Revisionen. Einheitlicher
laufzeitgebundener Reload bei Topologieänderung und unveränderter Neukonfiguration;
HA Repairs öffnet direkt die passende Bearbeitung. Diagnose-Schema 9 enthält nur
feste erhaltene Feldrollen. Die vorhandene Paketprobe prüft deren Speicherung
zusätzlich über getrennte Prozesse; CI verwendet diese Variante.

**Abnahme:** Ganze synthetische HA-Zyklen vom vorhandenen Empfänger über Ersatz,
Cloud-Umstellung, Reload und Rückkehr. Keine Löschung von ESPHome-Quellen, keine
Null- oder Cloud-Ersatzenergie für inaktive lokale Rollen, eigene Namen/UUIDs und
Deaktivierung bleiben erhalten. Konflikte und alte Callbacks dürfen neue Laufzeiten
nicht ändern. Paket-/GUI-Prüfung, aktuelle Anleitungen und ein gemeinsamer Commit.

**Grenze:** Kein Schlüssel-Löschen auf dem ESP, kein Firmware- oder Zählertransfer,
keine physische Identifizierung, keine Ladesteuerungsfreigabe. Erhaltene Rollen
benötigen Alpha 15; vor Downgrade auf ältere Alphas ist eine Sicherung vor dem
Lösen wiederherzustellen. Die separate ältere Paketprobe deckt gemeinsame
Alt-Konfigurationen ab, nicht den neuen Retentionszustand auf altem Code.
[Umfang](release-notes-alpha15.md), [Bedienung](receiver-management.md).

### L5 — Ladejournal, Energie und Kosten

**Nutzerauftrag 29.12.2026:** Als optionales Produktpaket während der Gerätepause
lokale Sitzungsaufzeichnung mit Energie-/Kostenübersicht entwickeln. Das Paket
ist kein zusätzliches Muss für die erste lesende Freigabe und ersetzt B1/B2/B3
nicht. Es fügt keine Ladesteuerung hinzu.

**Lieferumfang Alpha 16:** ausdrückliches Einschalten im vorhandenen HA-Dialog,
Leistungsschwelle und zusammengefasste kurze Pausen, geprüfte lokale Gesamtzähler,
Decimal-Auswertung und datierte Preise, unbekannte statt erfundene Werte,
Tages-/Monatszuordnung mit Grenzen an Mitternacht und Tarifwechseln, begrenzter
HA-Speicher, stabile Journalentitäten, Standard-Dashboard-Vorlage sowie CSV in
GUI und als lesende Antwortaktion. Deutsch und Englisch. Keine Geräteabfragen,
Cloud-Rohzählerübernahme, rückwirkende Historienergänzung oder Tarifumschreibung.

**Abnahme:** künstliche Ganzabläufe mit Pausen, Neustart, Lücken, Zählerfehlern,
Zeitumstellung, Tarifwechsel und Speicherfehlern; native GUI und Dashboard;
Erhalt eigener Namen nach Ausschalten/Reload; drei kalte Prozesse mit echten
HA-Speicherformaten. CSV enthält keine Kontodaten oder Geräteadressen. Der
Export bleibt eine private lokale Aktivitätsaufzeichnung, kein Diagnoseanhang.

**Grenze:** Wirkliche Zählergenauigkeit, Funkverbindung, öffentliche Firmware
und physische Ladevorgänge benötigen weiterhin Hardware. Das Journal beginnt
bei Aktivierung; eine unterbrochene physische Sitzung wird nicht geraten oder
über unbekannte Zeiträume verbunden. [Umfang](release-notes-alpha16.md),
[Bedienung und Grenzen](charging-journal.md).

### A2 — Den Origin-Erststart als Hauptblocker klären

Den vorhandenen Einstieg einmal unter sauberen Bedingungen prüfen: Einwilligung,
benötigter Download, Kontoanmeldung und Geräteauswahl getrennt bewerten. Einen
vorhandenen Entwicklercache ausdrücklich ausschließen. Zugangsdaten über die
GUI eingeben; keine Passwörter oder Kontoantworten in Chat, Git oder Testfixtures.

Bei einem Fehler die konkrete Grenze festhalten: Download nicht erreichbar,
Anmeldung abgelehnt, unerwartete Antwort oder Geräteauswahl nicht möglich.
Nur den belegten Fehler der bestehenden Implementierung bearbeiten. Für die
Verteilung muss ein regulär zugänglicher, autorisierter Bereitstellungsweg
vorliegen; private Entwicklerdaten sind keine Installation voraussetzende Lösung.

**Abnahme:** Eine unverbrauchte Umgebung erreicht mit dem veröffentlichten Code
die unterstützte Geräteauswahl; Abbruch und ein erwarteter Anmeldefehler bleiben
verständlich und hinterlassen keine angeblich fertige Einrichtung. Eine neue
HTTP-Fehlerbehandlung allein erfüllt diesen Punkt nicht.

**Stopp:** Höchstens 30 Minuten erste Diagnose; derselbe gesperrte Download wird
nicht ohne geänderte Bedingung immer wieder versucht. Ist der reguläre Zugang
extern blockiert, wird A2 mit Grund und benötigtem nächsten Nachweis blockiert.
Dann keine weiterführende Cloud-/Provisionierungsfreigabe behaupten. Eine
Änderung des Veröffentlichungsumfangs wird als Produktentscheidung benannt.

**Nachweis 29.12.2026:** Der vorhandene öffentliche Vorbereitungsschritt liest
eine feste Klartextkonstante aus einer per Hash und Version geprüften App-Datei;
er entschlüsselt keine App und führt keinen Herstellercode aus. Ein erneuter
Versuch in vollständig leerem HA-Speicher bestand mit unverändertem Code:
HTTP 302 → 200, 51.725.573 Bytes, alle bestehenden Prüfungen und neu geschriebener
Cache gültig. Der frühere HTTP-403-Downloadfehler ist damit an diesem Datum nicht
reproduziert. Eine zweite, ebenfalls leere native HA-Testinstanz absolvierte den
normalen GUI-Weg bis zur echten Nutzeranmeldung, Auswahl der VCS-Z4-22S und
Eintragserstellung. Die Oberfläche bestätigte die Broker-Verbindung, meldete aber
keine frische Geräteantwort. A2 ist für den Erstzugang abgeschlossen; B1 bleibt
für aktuelle Messwerte offen. Nach der Prüfung wurden Browser und HA beendet
sowie Testsitzung, Cache und lokale Testanmeldung entfernt. Siehe
[Erststartprüfung](first-setup-check.md).

**Korrektur nach Nutzerangabe 27.12.2026:** Der Projektinhaber hatte bereits
Kontakt mit dem Support. Nach seiner Auskunft bestätigte dieser, dass es keine
offiziellen Schnittstellen/APIs gibt und auch keine geplant sind. Die
zusätzlich vorbereitete Anfrage ist zurückgezogen und wurde nie versendet;
ihr Nachrichtentext ist entfernt. Siehe [Zugangsstatus](origin-vendor-request.md).
Es wird weder erneut nach derselben offiziellen API gesucht noch auf eine
weitere Herstellerantwort gewartet.

Eine offizielle API ist keine notwendige Voraussetzung einer Community-
Integration. Der unabhängig davon erfolgreich geprüfte Erstzugang schließt A2
ab. A0/A1 und ihre Nachweise bleiben gültig; B1/B2/B3 benötigen weiterhin ihre
eigenen Messwert- und Gerätenachweise.

### B1 — Cloud allein verifizieren, ohne Auto

Nach A2 die eingeschaltete Wallbox mit dem öffentlichen Code und frischer
Einrichtung lesen. Zuerst ohne ESP-Abhängigkeit. Status, Stromvorgabe und
verfügbare Messwerte mit Herstelleranzeige/App vergleichen. Mindestens drei
aufeinanderfolgende gültige, zugeordnete Antworten über etwa fünf Minuten
nachweisen. Einen regulären HA-Neustart und die Rückkehr aktueller Daten prüfen.

**Abnahme:** Nicht nur der Broker ist verbunden: echte neue Geräteantworten
liefern plausible Werte. Ohne aktuelle Antworten werden Werte als nicht
verfügbar angezeigt. Keine Schalt-/Strombefehle. Zugangsdaten erscheinen nicht
im reduzierten Bericht. Lokale Energiehistorie bleibt unabhängig.

**Stopp:** Bei ausbleibenden Antworten genau eine Hypothese pro Versuch prüfen:
Wallbox online, Kontozuordnung, Transport oder Antwortzuordnung. Nach zwei
erfolglosen Versuchen ohne neue Erkenntnis Versuch beenden und Belege auswerten.

### B2 — Den öffentlichen ESP-Pfad abnehmen

Vor einer Installation bestehende Firmware, Konfiguration, Partitionierung und
Energie-/Entitätsstände sichern; einen geprüften Rückweg festhalten. Möglichst
einen separaten ESP verwenden, falls vorhanden. Andernfalls ein geplantes
Umbaufenster nutzen. Bei fehlendem OTA-Zugang oder ungeeigneter Partitionierung
einmal klar den benötigten USB-Schritt benennen.

Genau den öffentlichen Build installieren und Commit/Image zuordnen. Über die
normale ESPHome-Integration anbinden und die bereits implementierte Einrichtung
prüfen. Neue korrelierte Messwerte müssen mindestens zehn Minuten fortlaufend
ankommen. Einen normalen ESP-Neustart und anschließend das Laden seiner
gespeicherten Einrichtung prüfen. Falls vorgesehen, lokale Datenauswahl ohne
laufende Cloud-Verbindung verifizieren.

**Abnahme:** Öffentliche Firmware und öffentlicher Einrichtungsweg funktionieren
mit dieser Wallbox. Eine Bestätigung gespeicherter Einrichtung allein genügt
nicht: danach müssen echte lesbare Antworten ankommen. Keine privaten
Firmwareteile oder stillschweigend übertragenen alten Zählerstände. Ladesteuerung
bleibt gesperrt. Abweichende Energieanfänge werden offen dokumentiert.

**Stopp:** Fehlen zur öffentlichen Einrichtung nötige Voraussetzungen oder
gültige Antworten, ist B2 blockiert. Erfolge des alten privaten ESP dürfen diesen
Punkt nicht ersetzen. Keine zweite Firmware gleichzeitig weiterentwickeln.

### B3 — Verbindungsfehler gezielt erklären und Betrieb prüfen

Ein Netzteil, ein Kabel, ein fester Standort, eine Firmware. Zunächst 20–30
Minuten Grundbetrieb prüfen. Danach HA-Neuladen, ESP-Neustart und Wallbox-
Stromzyklus einzeln mit vorheriger Markierung testen. Als anfängliches
Projektziel gilt die Rückkehr gültiger Daten innerhalb von drei Minuten nach
Wiederherstellung der jeweiligen Verbindung; Überschreitungen werden gemessen
und begründet, nicht durch erfundene Nullwerte kaschiert.

Bei einer Störung nur die vorhandenen Diagnosequellen gemeinsam auswerten:
WLAN-Ereignis, tatsächlich bestätigte HA–ESP-Kommunikation, BLE-Link, Alter
gültiger Antworten, Uptime/Bootursache, freier Heap/größter Block und laufender
Schreib-/Lesezustand. Ziel ist eine Fehlerklasse und ein belegter Auslöser,
nicht ein weiterer pauschaler Watchdog. USB-Öffnen kann den ESP zurücksetzen;
das wird als Eingriff markiert und nicht als spontaner Gerätefehler gewertet.

Nach bestandenen Kurzprüfungen ein festes 24-h-Fenster auf unverändertem Aufbau
aufzeichnen. Nach etwa zwölf Stunden eine Zwischenbilanz, am Ende eine Auswertung.
Bestehende Aufzeichnung nutzen; dafür muss kein Codex-Dialog dauernd laufen.

**Abnahme:** Keine unerklärten ESP-Resets oder dauerhaft hängenden API-/BLE-
Verbindungen; gültige Antworten und bestätigte HA-Kommunikation schreiten fort.
Ressourcen werden unter tatsächlicher Last beobachtet. Geplante Eingriffe und
fehlende Beobachtung sind separat gekennzeichnet. Es werden keine Ladeaufträge
automatisch wiederholt. Ein fehlgeschlagener Test bleibt fehlgeschlagen.

**Stopp:** Schon im kurzen Grundbetrieb auftretende Fehler zuerst beheben,
statt einen aussichtslosen 24-h-Test zu starten. Nach gezielter Korrektur erst den
fehlgeschlagenen Kurzfall wiederholen; nur danach ein neues Langzeitfenster.
Ein Umzug/Reset unterbricht den kontinuierlichen Nachweis. Die bisherigen Daten
bleiben nützlich, sind aber kein bestandener durchgehender Lauf. Die 24 Stunden
sind unser Freigabekriterium, keine Marketplace-Vorschrift.

### C1 — Erste reguläre lesende Version

**Abgegrenzte Vorbereitung ohne Geräte:** Die bereits gebauten HA-Prüfarchive
und synthetischen Speicher-Probeberichte aus erfolgreichen Matrix-Jobs als
GitHub-Actions-Artefakte 30 Tage bereitstellen. Commit, HA-Version und Laufversuch
im Artefaktnamen, SHA-256 des tatsächlichen Komponentenarchivs im vorhandenen
Bericht; ZIP-Metadaten unabhängig von Checkout-Zeit und Dateirechten. Abnahme
dieser Vorbereitung: CI grün und einen tatsächlichen Download auf Inhalt und
Hash geprüft. Dies ist kein Release und ersetzt keine der folgenden Abnahmen.

Vorbereitung auf `e05ee38` geprüft: alle drei HA-CI-Jobs bestanden, drei
Prüfdownloads erzeugt; das Archiv für HA 2026.12.3 tatsächlich heruntergeladen.
Zwei erwartete äußere Dateien, 38 unveränderte Komponentendateien und passende
Berichts-Prüfsummen bestätigt; siehe [CI-Nachweis](ci.md#downloadable-ha-review-packages).
Die reguläre Freigabe und Hardwareabnahmen bleiben offen.

Den bestandenen Commit und gegebenenfalls das zugehörige Empfängerimage
festhalten. Installationsweg, beide Datenquellen und Grenzen in einer kurzen
Endnutzeranleitung zusammenführen. Versionsnummern und Paketinhalt abgleichen;
eine synthetische Upgrade-/Rollback-Probe und einen realen Updatefall von der
getesteten Vorversion prüfen. HA-Historie und Entitätsbindungen erhalten.

**Abnahme:** A1/A2/B1/B2/B3 sind mit Nachweisen abgeschlossen, erforderliche CI
grün, keine offenen Fehler im versprochenen lesenden Kernumfang. Ein neues
GitHub-Release trägt dieselbe Versionsnummer wie das Manifest. Es beschreibt
Messwertanzeige, Voraussetzungen und Grenzen, ohne Ladesteuerung zu versprechen.
Eine Vorabversion kann zuvor gezielt an einen externen Tester gehen; dessen
Rückmeldung ist zusätzliche Evidenz und ersetzt unsere eigenen Nachweise nicht.

**Stopp:** Kein reguläres Release nur zur Erfüllung einer Katalogformalität.
Wenn nur ein Weg bestanden ist, wird dessen engerer Umfang ausdrücklich
entschieden und dokumentiert; das Gesamtziel beider Wege bleibt sichtbar offen.

### D1 — Ladesteuerung separat freigeben

Erst nach der belastbaren lesenden Basis den vorhandenen öffentlichen
Steueradapter fertig abnehmen. Tatsächlich verfügbare, frische Vorprüfungen,
gemeldete Stromstufen, Installationsgrenze und ausdrückliche Benutzerfreigabe
müssen unabhängig voneinander stimmen. Die beiden Veröffentlichungssperren
werden nicht als Ersatz für diese Prüfung geändert.

Mit Auto anschließend: niedrige Vorgabe, Start, Stromänderung, Stopp,
erneuter Start und reguläres Ende. Gerätestatus und elektrische Wirkung müssen
zusammenpassen; zusätzlich Rückmeldung des Fahrzeugs. Jede Anforderung genau
einmal; fehlende Bestätigung führt zu „unbestätigt“, nicht zu blindem Wiederholen.

**Abnahme/Stopp:** Maßgeblich ist die vorbereitete
[Geräteabnahme](hardware-acceptance.md), einschließlich Fehlerfällen und
Nicht-Wiederholung nach Verbindungsverlust. Bei widersprüchlichem Stoppergebnis
den Test beenden und regulär über Herstellersteuerung/Auto stoppen. Erst nach
eigener öffentlicher Abnahme eine gesonderte Steuerungsfreigabe planen.

### D2 — Katalogaufnahme, falls später gewünscht

Nach geeignetem veröffentlichtem Release die Voraussetzungen erneut prüfen,
die unveränderte Checkliste des Katalogs vollständig ausfüllen und den Eintrag
in `hacs/default` beantragen. Keine vorgetäuschten Tests, keine angeforderten
Reviews. Aufnahme und Wartezeit liegen bei den Maintainern. Der GitHub-Link
bleibt bis dahin der vereinbarte Verteilungsweg. Hierfür aktuell keine aktive
Entwicklungszeit einplanen.

## 5. Arbeitsregeln gegen unnötigen Aufwand

1. **Ein aktives Paket und eine konkrete Frage.** Vor Beginn Ziel, erforderliche
   Umgebung und Abnahmepunkt nennen. Fertig ist ein belegtes Ergebnis, nicht eine
   Sammlung neuer Dateien oder höherer Testzahlen.
2. **Bekannten Stand zuerst nutzen.** Planstatus, letzten Commit und vorhandene
   Nachweise lesen. Nur die betroffenen Dateien und Logausschnitte öffnen; keine
   wiederholte Vollinventur und keine wiederholte Recherche erledigter Fragen.
3. **Diagnose begrenzen.** Ein begründeter Versuch pro Hypothese; Wiederholung
   braucht eine geänderte Bedingung oder neue Evidenz. Analysezeit budgetieren,
   bei externen Blockern früh einen präzisen Befund liefern.
4. **Blockiert bleibt blockiert.** Ausgeschaltete Geräte nicht wiederholt pingen.
   Fehlende Hardware nicht mit zusätzlichen Protokoll-Abstraktionen ersetzen.
   Nur unabhängige, für das Ziel notwendige Arbeit vorziehen.
5. **Vorhandene Werkzeuge verwenden.** Keine neue Diagnose-App, kein zweiter
   Monitor und kein zweiter Prototyp, solange ein vorhandenes Werkzeug reicht.
   Ein neues Hilfsmittel braucht einen konkret fehlenden Nachweis als Begründung.
6. **Tests passend ausführen.** Während einer Änderung zuerst gezielte Tests;
   erforderliche Gesamtprüfungen vor dem logischen Abschluss. Regressionstests
   für echte Fehler, keine Tests allein für höhere Zahlen. Firmware nur nach
   relevanten Änderungen oder für einen festgelegten Abnahmebuild neu kompilieren.
7. **Zusammengehörige Änderungen abschließen.** Ein sinnvoller Commit pro Paket
   oder abgegrenzter Fehlerkorrektur; kein großer ungesicherter Zwischenstand.
   Keine langen CI-Abfrageschleifen. Nach einem Push Status sinnvoll gebündelt
   prüfen und ausstehende Prüfungen ausdrücklich benennen.
8. **Kein Ausbau vor Nutzbarkeit.** Zusätzliche Modelle, neue Dashboards,
   automatische PV-Ladung, OTA-Komfort, weitere Cloud-Anbieter und die
   Katalogeinreichung warten. Erst der versprochene Erstnutzerpfad.
9. **Nach jeder Sitzung kurze Übergabe.** Ergebnis, Commit, Tests, neue Belege,
   verbleibender Blocker und genau die nächste Aufgabe festhalten. Keine
   Zugangsdaten oder privaten Mitschnitte ins öffentliche Repository.
10. **Keine vorgetäuschte Aufwandssicherheit.** Token-/Creditkosten hängen vom
    Lauf ab und sind nicht verlässlich vorhersagbar. Wir steuern stattdessen
    Umfang, Versuchszahl und sichtbare Ergebnisse. Einen neuen großen
    Untersuchungszweig zuerst als Entscheidung benennen.

## 6. Aktueller Arbeitsstand und nächster Auftrag

| Paket | Status | Nächster Nachweis |
| --- | --- | --- |
| Plan | Erarbeitet | Dieses Dokument als gemeinsame Referenz verwenden |
| A0 | Abgeschlossen: vier Workflows auf `5729687` grün, Dokumentations-Push `b0ab46f` nur Repository validation, ebenfalls grün | Bei relevanten Codeänderungen weiter zugehörige Checks ausführen |
| A1 | Abgeschlossen: reale Erstinstallation, Update, Neustart/Assistent und Entfernung auf HA 2026.12.3; Testzugang bereinigt | B1/B2 müssen weiterhin reale Datenquellen bestätigen; siehe Installationsnachweis |
| L1 | Softwareabnahme Alpha 12 bestanden: vollständiger lokaler Assistent, Vorschau und Korrekturwege; HA-Tests, deutsche GUI-Probe und Alpha-11/12-Upgrade-/Rollback bestanden | Commitbezogene CI in Actions prüfen; reale Geräteabnahmen bleiben B2/B3 |
| L2 | Softwareabnahme Alpha 13 bestanden: Diagnoseablauf, Sensorabdeckung und gemeinsamer Snapshot; 372 HA-Tests jeweils .0/.3, deutsche GUI-/HTTP-Probe und Alpha-12/13-Upgrade-/Rollback bestanden | Commitbezogene CI in Actions prüfen; reale Geräteabnahmen bleiben B2/B3 |
| L3 | Softwareabnahme Alpha 14 bestanden: Quellenpolitik-Vorschau, explizites Übernehmen und bestätigte lokale Anbindung; 399 HA-Tests jeweils .0/.3, deutsche GUI, nativer Listener-Reload und Alpha-13/14-Upgrade-/Rollback bestanden | Commitbezogene CI in Actions prüfen; reale Geräteabnahmen bleiben B2/B3 |
| L4 | Softwareabnahme Alpha 15 bestanden: vollständiger Empfängerzyklus, 427 HA-Tests jeweils .0/.3, deutsche GUI, gespeicherte Rollen über frische Prozesse und Alpha-14/15-Altformatprobe; 1.234 Python-/C++-Tests bestanden | Commitbezogene CI in Actions prüfen; reale Geräteabnahmen bleiben B2/B3 |
| L5 | Softwareabnahme Alpha 16 bestanden: 479 HA-Tests jeweils .0/.3, 1.234 Python-/C++-Tests, native GUI/Dashboard, fünf Szenarien in drei kalten Prozessen und Alpha-15/16-Altformatprobe | Commitbezogene CI prüfen; reale Zähler-/Geräteabnahme bleibt offen |
| L6 | Softwareabnahme bestanden: jeweils 60 Prüfpunkte in drei nativen HA-Prozessen auf .0/.3, 26 neue Laborgrenztests, insgesamt 1.260 Python-/C++-Tests und weiterhin 479 HA-Tests jeweils .0/.3; bestehende Paket-/Speicherprobe bestanden | Commitbezogene CI-Matrix .0/.2/.3; keine Ersetzung von B1/B2/B3 |
| L7 | Softwareabnahme Alpha 17 bestanden: vier echte deutsche/englische Desktop-/Mobilstrecken lokal und auf Linux-CI mit 108 Prüfpunkten und zwölf Screenshots; 1.293 Python-/C++-Tests, 480 HA-Tests jeweils .0/.2/.3 und Alpha-16/17-Speicherprobe grün; verlorene Journaleingaben nach Validierungsfehler gefunden und korrigiert | [Browser- und Backend-CI](https://github.com/zoid1988/ha-inateck-wallbox/actions/runs/52617913527) bestätigt; reale Abnahmen bleiben B1/B2/B3 |
| L8 | Beta-1-Auslieferung vorbereitet: einheitliche Versionsangaben, geprüfter Komponenten-Download mit Prüfsummen/Commit/CI-Belegen, manuell gestartete Vorbereitung und ausdrücklich gewählte Vorabveröffentlichung; lokale Alpha-17/Beta-1-Speicherprobe und Browserabnahme | [Vorabversions-Workflow](prereleases.md) auf dem vollständigen geprüften Commit ausführen; reguläres C1 und Geräteabnahmen bleiben offen |
| A2 | Abgeschlossen am 29.12.: frische automatische Vorbereitung, reale GUI-Anmeldung, unterstützte Geräteauswahl und Broker-Verbindung mit öffentlichem Code; Testzugang bereinigt | B1 muss neue tatsächliche Geräteantworten bestätigen; keine weitere Herstelleranfrage |
| B1/B2 | Blockiert: Geräte nicht verfügbar | Vereinbartes Zeitfenster mit eingeschalteter Wallbox/ESP |
| B3 | Wartet auf B2 | Öffentlicher Build und unveränderter Testaufbau |
| C1 | Wartet auf Abnahmen; CI-Prüfdownloads technisch bestätigt | Reguläre Freigabe weiterhin erst nach vollständiger lesender Erstnutzerstrecke |
| D1/D2 | Zurückgestellt | Eigene spätere Freigabe beziehungsweise Nutzerwunsch |

**Nächster konkreter Schritt:** A0/A1/A2 sind abgeschlossen. Als Nächstes
folgt B1 mit eingeschalteter Wallbox: tatsächliche aktuelle Cloud-Messwerte aus
der frisch nachgewiesenen Einrichtung bestätigen. Dafür ist kein Auto nötig.
B2 und B3 prüfen anschließend öffentliche ESP-Einrichtung und Stabilität.
Die zusätzliche Herstelleranfrage ist geschlossen und keine weitere Abhängigkeit.
B1/B2 bleiben bis zur Verfügbarkeit der benötigten Geräte blockiert.
L1 schließt den lokalen Einrichtungsablauf ab; L2 ergänzt auf Nutzerwunsch den
Betrieb und die Selbstdiagnose im bestehenden HA-Ablauf. L3 ergänzt den bewussten Quellenwechsel auf weiteren Nutzerauftrag. Die
Softwarepakete bleiben unabhängig von der Gerätepause: [Alpha 12](release-notes-alpha12.md),
[Alpha 13](release-notes-alpha13.md), [Alpha 14](release-notes-alpha14.md). L4 ergänzt auf den abschließenden Nutzerauftrag
den vollständigen Empfänger-Lebenszyklus: [Alpha 15](release-notes-alpha15.md). Auf den zusätzlichen
Nutzerauftrag folgt L5 mit dem optionalen [Ladejournal in Alpha 16](release-notes-alpha16.md).
L6 ergänzt auf weiteren Auftrag das reproduzierbare [native End-to-End-Labor](end-to-end-lab.md).
Es erweitert ausschließlich Testinfrastruktur, CI und Dokumentation; Alpha-16-Code
und Hardwarefreigaben bleiben unverändert. L7 ergänzt anschließend auf Nutzerauftrag
die [automatisierte Browser-Abnahme](browser-lab.md) und die dabei belegte
[Journalformular-Korrektur in Alpha 17](release-notes-alpha17.md). Die Hardwarefreigaben
bleiben auch damit unverändert. Danach gilt der nächste fehlende reale
Abnahmepunkt; weitere Mini-Erweiterungen ersetzen keine Geräteabnahmen.
L8 bereitet auf ausdrücklichen Nutzerauftrag die [Beta 1](releases/0.1.0-beta.1.md)
als gezielte Vorabversion vor. Der [manuelle Workflow](prereleases.md) trennt
Paketvorbereitung und Veröffentlichung. Beta-Status bestätigt den beschriebenen
Softwareumfang; B1/B2/B3, reguläres C1 und die Steuerungssperren werden damit
nicht als bestanden beziehungsweise freigegeben markiert.
C1 erhält keine vorgezogene Freigabe. Private
Testpfade, Zugangstoken und Mitschnitte gehören nicht ins Repo.

**Gezielte Fehlerbehebung 28.12.2026:** Die Prüfung des HA-Diagnosewegs fand
einen unabhängigen Fehler: bei fehlgeschlagener Einrichtung oder nach Entladen
fehlte `runtime_data`, doch der Diagnose-Download griff unverändert darauf zu
(HTTP 500). Schema 7 liefert in diesem Fall einen begrenzten Bericht über
Eintragszustand und Einstellungen. Unbekannte Adapterwerte werden normalisiert,
Laufzeitwerte ohne laufenden Eintrag weggelassen; normale Berichte bleiben
verfügbar. Der echte lokale HTTP-Endpunkt lieferte vor der Korrektur für drei
synthetische Fälle HTTP 500, danach erfolgreiche Downloads. Die dauerhaften
Regressionstests rufen den Diagnosehandler ohne Netzwerk auf und prüfen auch
private Platzhalter, unveränderte Konfiguration und ein partielles Laufzeitobjekt.
Alle 301 HA-Tests jeweils unter .0/.3, 1.234 Python-/C++-Tests und die kalte
Paketprobe auf .3 bestanden lokal. Kein Geräte-/Kontozugriff und keine Änderung
der offenen Freigaben. Danach wieder zur oben benannten Abhängigkeit.

**Weitere gezielte Fehlerbehebung 28.12.2026:** Zwei gleichzeitig offene lokale
Dialoge konnten denselben Empfänger doppelt zuordnen: Ein bestehender Eintrag
bestätigte den Empfängertausch, danach speicherte ein zuvor geöffneter neuer
Einrichtungsdialog seine inzwischen überholte Auswahl. Die Zuordnung wird nun
unmittelbar vor jedem lokalen Speichern erneut geprüft. Ein Regressionstest
stellt genau diesen Ablauf mit zwei echten HA-Flows und synthetischen Quellen
nach; der zweite Dialog muss abbrechen, der erste Eintrag unverändert bleiben.
Der Test erzeugte vor der Korrektur einen zweiten Eintrag und besteht danach.
Alle 302 HA-Tests jeweils auf .0/.3, 1.234 Python-/C++-Tests und die kalte
Paketprobe auf .3 bestanden lokal. Keine Geräte-/Kontozugriffe, Firmwareänderung
oder neue Freigabe. Die CI auf `1c1b3b6` bestand auch mit dem zunächst wartenden
macOS-Job vollständig.

**Gelöschter Eintrag bei offenem Dialog, 28.12.2026:** Die lokale
Neukonfiguration konnte nach dem Löschen ihres Integrationseintrags weiter
Formulare anzeigen oder beim Speichern `UnknownEntry` auslösen. Eine gemeinsame
Prüfung beendet den überholten Dialog nun mit einem übersetzten Hinweis.
Fünf echte HA-Flow-Fälle prüfen lokale Auswahl, Sensorzuordnung und alle Stufen
des Empfängertauschs: keine Wiederanlage, kein verbliebener Flow und unveränderte
ESPHome-Quellen. Vorher scheiterten alle fünf Fälle, danach bestehen sie.
Alle 307 HA-Tests jeweils auf .0/.3, 1.234 Python-/C++-Tests und die kalte
Paketprobe auf .3 bestanden lokal. Keine Geräte-/Kontozugriffe, Firmwareänderung
oder neue Freigabe. Die CI auf `04a38ef` bestand einschließlich macOS vollständig.

**Reparatur nach lokalem Startfehler, 28.12.2026:** Die Quellenrückkehr beendete
eine Reparatur, obwohl der Eintrag weiterhin mit `SETUP_ERROR` angehalten war.
Für diesen lokalen Zustand führt der Dialog jetzt nach Bestätigung in die
vorhandene Neukonfiguration. Das Speichern lädt den Eintrag auch bei unveränderter
Zuordnung neu. Zwei echte HA-Flow-Fälle prüfen Quellenrückkehr vor beziehungsweise
während der offenen Reparatur bis zu laufender Integration und neuen Messwerten;
Eintragsidentität, Entitäts-IDs und eigene Namen bleiben erhalten; Energiewert
und neue Leistungsberichte stammen wieder aus der Quelle. Ein zusätzlicher
Fall schützt die bewusste Cloud-Wahl vor erzwungener lokaler Neukonfiguration.
Geladene Einträge behalten den bisherigen Abschluss ohne Neukonfiguration.
Alle 310 HA-Tests jeweils auf .0/.3, 1.234 Python-/C++-Tests und die kalte
Paketprobe auf .3 bestanden lokal. Keine Geräte-/Kontozugriffe, Firmwareänderung
oder neue Freigabe.

**Empfängeraustausch aus Startfehler geprüft, 28.12.2026:** Zwei vollständige
HA-Flow-Fälle sichern den bisher nicht durchgehend geprüften Austausch aus
`SETUP_ERROR` über Reparatur, Empfängerauswahl, Sensoren und Bestätigung ab.
Abbrechen erhält die alte Zuordnung und den Hinweis; Bestätigen lädt denselben
Eintrag mit der neuen Quelle. HA-Geräteidentität, Entitäts-/Registry-IDs, eigener
Name und Optionen bleiben erhalten; die Geräteverknüpfung zeigt auf den neuen
Empfänger. Dessen gemeldeter Energiezähler wird direkt angezeigt, neue Leistung
kommt über die wieder eingerichteten Abonnements an. Beide Fälle bestanden mit
der vorhandenen Laufzeitlogik; ergänzt wurden Tests und Anleitung. Der Nachweis
verwendet synthetische HA-Quellen, keine Wallbox und keinen ESP. Reale
Empfänger-/BLE-, Zählermigrations- und Stabilitätsabnahmen bleiben offen.
Alle 312 HA-Tests jeweils auf .0/.3 und 1.234 Python-/C++-Tests bestanden lokal;
Ruff, Public-tree und Diffprüfung ebenfalls. Laufzeit- und Firmwaredateien
blieben unverändert.

**Optionsrückruf während Entladen/Neuladen, 28.12.2026:** Ein noch laufender
Optionsrückruf konnte nach dem Entladen auf fehlendes `runtime_data` zugreifen
oder nach dem Neuladen den neuen Steuerungsadapter aktualisieren. Der Rückruf
ist nun an die bei seiner Registrierung erzeugte Laufzeit gebunden; vor Beginn
und nach dem wartenden Quellen-Refresh wird deren Zugehörigkeit geprüft.
Zwei kontrollierte HA-Abläufe sichern laufende und spät beginnende alte
Rückrufe ab, einschließlich unveränderter Entitätsidentität, frischer Werte
nach Reload und weiterhin nicht verfügbarer Werte nach Unload. Vor der
Korrektur scheiterten beide Fälle, danach bestehen sie. Ausschließlich
synthetische Quellen; keine Geräte-/Kontozugriffe oder Änderung der Freigaben.
Alle 314 HA-Tests jeweils auf .0/.3, 1.234 Python-/C++-Tests und die kalte
Paketprobe auf .3 bestanden lokal; Ruff, Public-tree und Diffprüfung ebenfalls.

**Löschen nach fehlgeschlagenem Entladen, 28.12.2026:** Nach einem
Plattform-Unload-Fehler entfernte HA zwar den Eintrag, dessen lokale Beobachter
beziehungsweise Cloud-Verbindung konnten jedoch weiterlaufen. Die Entfernung
meldet jetzt die eigenen Rückrufe idempotent ab und beendet Überwachung,
Datenquelle und Cloud-Worker; die Quelle wird auch bei einem Fehler während
der vorherigen Aufräumschritte zum Beenden aufgerufen. Zwei HA-Abläufe sichern
lokale und simulierte Cloud-Ressourcen, geschlossene MQTT-Verbindung, entfernte
Timer, erhaltene ESPHome-Quellen und keine neu entstehenden verwaisten
Reparaturhinweise ab. HAs `require_restart` bleibt für die hängende Plattform
wahr. Beide Fälle scheiterten vorher und bestehen nach der Korrektur. Keine
Geräte-/Kontozugriffe, Firmwareänderung oder neue Freigabe.
Alle 316 HA-Tests jeweils auf .0/.3, 1.234 Python-/C++-Tests und die kalte
Paketprobe auf .3 bestanden lokal; Ruff, Public-tree und Diffprüfung ebenfalls.

**Eigentümerschaft des HA-Stopp-Rückrufs, 28.12.2026:** Der asynchrone
Stopp-Rückruf konnte nach einem wartenden Control-Stopp auf entfernte
Laufzeitdaten zugreifen oder die Quelle einer inzwischen neu geladenen
Laufzeit stoppen. Er verwendet jetzt durchgehend die bei seiner Registrierung
erzeugte Laufzeit. Zwei kontrollierte Abläufe erfassen den registrierten
Rückruf, entladen beziehungsweise laden den Eintrag während des Wartens neu
und prüfen anschließend eigene abgeschlossene Quelle sowie unberührte neue
Quelle mit frischen Messwerten. Beide Fälle scheiterten vorher und bestehen
nach der Korrektur. Keine vollständige Systemabschalt- oder Hardwareabnahme;
keine Geräte-/Kontozugriffe, Firmwareänderung oder neue Freigabe.
Alle 318 HA-Tests jeweils auf .0/.3, 1.234 Python-/C++-Tests und die kalte
Paketprobe auf .3 bestanden lokal; Ruff, Public-tree und Diffprüfung ebenfalls.

Für spätere Statusänderungen je Paket nur ergänzen:
`Datum – Commit/Image – Prüfumgebung – Ergebnis – Nachweis – nächster Schritt`.
Historische Fehlversuche bleiben in den verlinkten Nachweisen nachvollziehbar.
