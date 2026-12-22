# Geräteabnahme: öffentlicher Empfänger und Ladesteuerung

Dieser Ablauf ist vorbereitet, **noch nicht am Gerät bestanden**. Der öffentliche
Build bleibt lesend und enthält unabhängige ESP-/HA-Freigabesperren. Mit diesem
Build können Start-/Stopp-Schaltflächen auch nach Aktivierung in der Entitäten-
Registry keine Ladung schalten. Der Ablauf löst weder Installation noch Befehle
aus. Für die spätere Gerätephase wird ein eigenes Wartungsfenster vereinbart.

## Vor der Installation

- Bisherige ESP-Konfiguration, zugehörige Includes, echtes OTA-Image,
  Partitionierung und Energie-/Entitätsstand sichern. Das öffentliche
  Empfängerformat übernimmt den alten privaten NVS-Zähler nicht automatisch.
  Ein [Offline-Konverter](energy-checkpoint-migration.md) bereitet lediglich einen
  logischen Prüfkandidaten vor; er ersetzt weder Export noch tatsächlichen Import.
- Commit, ESPHome-/SDK-Version, SHA256 des tatsächlich installierbaren Images
  und freien OTA-Slot festhalten. Ein synthetischer Compile-Test ist kein
  Nachweis für die Partitionierung des vorhandenen ESP.
  Die [Offline-Größenprüfung](ota-size-check.md) vergleicht ein Image mit einer
  gespeicherten Tabelle; sie ersetzt keine aktuelle Geräte-/Imageprüfung.
- Eigenes Netzteil/Kabel und einen festen Standort wählen. Immer nur eine
  Einflussgröße ändern und notieren. Keine Ladung während Firmwarearbeiten.
- Installations-/Rollback-Weg prüfen. Falls OTA nicht erreichbar ist oder der
  Slot nicht passt, benötigt der Nutzer einen USB-Anschluss; zuvor wird kein
  ungesichertes Ersatz-Image übertragen.

## A — ESP und HA, noch ohne Wallbox/Auto

| Fall | Durchführung und erwarteter Nachweis |
| --- | --- |
| A1 Identität | Installierten Commit/Image-Hash zuordnen; Bootursache und fortlaufende Betriebszeit aufzeichnen. Ein Konfigurations-Hash allein reicht nicht. |
| A2 Sperren | Steuerentitäten sind standardmäßig deaktiviert. Eine bewusst aktivierte Testentität bleibt nicht verfügbar; direkter Aufruf wird als gesperrt abgelehnt. HA-Diagnose zählt keine Steuer-RPCs. |
| A3 Neustart | ESP-/HA-Neustart getrennt testen: kein gespeicherter Ladeauftrag wird wiederholt, alte Messwerte begründen keine Freigabe. |
| A4 Verbindung | Bei normalem HA-Verbindungsverlust keine periodischen API-/WLAN-Timeout-Reboots. Beide `reboot_timeout` bleiben 0. Das beweist noch keine Fehlerfreiheit des ESP. |

## B — Wallbox eingeschaltet, weiterhin ohne Auto

| Fall | Durchführung und erwarteter Nachweis |
| --- | --- |
| B1 Lesepfad | FFE0/FFE1-Verbindung und neue korrelierte Read-Antworten bestätigen. Schreibabschluss, ACK und Telemetrie getrennt beurteilen. Ein grünes Verbindungsflag allein genügt nicht. |
| B2 Zustände | C300/C20A/C310/C30A sowie passende 11-Geräteinfo- und 55-Metadatenantworten tatsächlich beobachtet und plausibel; fehlende Felder bleiben fehlend. Geräteinfo/Metadaten dürfen weder Messwerte aktualisieren noch einen Ladeauftrag bestätigen. |
| B3 Fehlende Quellen | Betriebsfreigabe als lokale Anforderung sauber definieren und ihre Quelle belegen; ein entsprechendes Herstellerfeld ist bisher nicht nachgewiesen. Geräteinfo und Metadaten brauchen noch die BLE-Geräteabnahme. Solange diese Voraussetzungen fehlen, endet die Freigabe hier; Namen, Netzwerkflag, Einstellungen und vorhandene Schlüssel ersetzen sie nicht. |
| B4 Unterbrechung | Wallbox aus/ein und Funkverlust getrennt prüfen. Alte Antworten dürfen keine neue Verbindung bestätigen. Read-Versuche bleiben begrenzt; kein wiederholter SET-Auftrag. |
| B5 Zähler | Vorher-/Nachherstand und Datenqualitätswarnung über ESP-Neustart vergleichen. Keine Übernahme eines alten Gesamtzählers oder lückenlosen Intervalls behaupten. |
| B6 Stabilität | Mit aktiver BLE-Last mindestens ein festes 24-Stunden-Fenster beobachten. Uptime, neue Read-Antworten und Ressourcen müssen fortschreiten; eingefrorene Flags zählen nicht als Beleg. |

Ein vollständig frischer Preflight-Austausch und ein ausdrücklich geprüftes
Test-Firmware-Paket müssen vor Phase C vorliegen. Das Ändern zweier Konstanten
allein erfüllt diese Voraussetzungen nicht. Eine erfolgreiche reine Lesephase
gibt Ladebefehle nicht automatisch frei.

Die [Gerätetests vom 21. Dezember 2026](hardware-test-status.md) betreffen den
bereits installierten privaten Prototyp. Sie ergänzen die Beobachtungen, ersetzen
aber keine der hier vorgesehenen Abnahmen des öffentlichen Empfängers.

## C — beaufsichtigter Test mit Auto

Die folgenden Fälle benötigen später eine separat geprüfte Testversion und eine
bekannte Installations-Stromgrenze. Werte oberhalb dieser Grenze werden nicht
getestet. Jede Änderung wird einzeln abgeschlossen; kein automatischer Testlauf.

| Fall | Erwarteter Nachweis |
| --- | --- |
| C1 Stromvorgabe | Mit vereinbartem niedrigen Wert beginnen, z. B. 6 A, dann 10 A innerhalb der Installationsgrenze. Jeweils genau ein SET, passende ACK und neuer C20A-Wert. Sollwert und tatsächlicher Fahrzeugstrom getrennt notieren. |
| C2 Start | Genau ein Auftrag, tatsächlicher C300-Zustand und neue C302-Leistung plus Anzeige am Auto. Batterieheizung oder fahrzeugseitige Begrenzung separat festhalten. |
| C3 Stopp | Genau ein Auftrag, ACK, neuer Pausenzustand und wiederholte niedrige Leistung. Zusätzlich bestätigen, dass das Auto wirklich gestoppt hat. |
| C4 Unbestätigt | Wenn die Box quittiert, das Auto aber weiterlädt: Ergebnis unbestätigt, kein automatisches Wiederholen. Test beenden und die Ladung regulär über Auto/Herstellersteuerung beenden. |
| C5 Abbruch/Neustart | Nur im vereinbarten Zustand Verbindung/HA-Monitoring unterbrechen. Kein Auftrags-Replay bei Wiederkehr; aus verlorener Bestätigung keinen Erfolg ableiten. |
| C6 Energie | Reale Sitzung und Neustart separat vergleichen; keine Messgenauigkeit oder Abrechnungstauglichkeit aus einer erfolgreichen Schaltung ableiten. |

Die bisherigen 100-W-/50-W-/Zwei-Sekunden-Grenzen sind vorläufige Softwarewerte.
Erst Gerätebeobachtungen entscheiden, ob sie den tatsächlichen Verlauf abbilden.

## Gezielte Diagnose statt Rohdaten

Der Empfänger erzeugt beim Booten eine reduzierte `diag boot`-Zeile und alle
30 Sekunden zwei `diag`-Zeilen auf INFO-Level:

- Betriebszeit `t` und lokale Verbindungsgeneration `gen`, Link, Writer-Belegung,
  Quarantäne sowie aktuelle Transaktionsphase und Grund.
- Masken `missing`, `stale`, `unsupported`: Bit 0 Produkt, 1 Arbeitszustand,
  2 Betriebsfreigabe, 3 Alarm, 4 Lade-Schreibrecht, 5 Strom-Schreibrecht,
  6 Stromstufen, 7 aktueller Grenzwert. Summen sind Bitmasken. `unsupported`
  beschreibt auch blockierende Werte wie einen aktiven Alarm; es ist keine
  pauschale Entscheidung für jede Aktion, insbesondere nicht für Stopp.
- Verbindungsaufbauten/-verluste, eingereihte Schreibvorgänge, darunter
  Ladebefehle, Schreibfehler, Writer-Timeouts, ACKs und korrelierte Read-Antworten.
  Bestätigte Metadaten-/Geräteinfoantworten werden separat als `metadata`/`info` gezählt.
  ACK-Zähler umfasst auch fremde/negative ACKs und ist kein Erfolgszähler.
- Akzeptierte/abgelehnte Frames, fehlende Schlüssel sowie freier interner Heap,
  größter interner Block und bisheriges Heap-Minimum, jeweils für interne
  8-Bit-fähige Speicherbereiche. Heap-Minimum ist seit Boot, kein exakter Zeitpunkt.

Zähler sättigen statt überzulaufen und beginnen nach einem Neustart neu.
`writes` zählt die Annahme durch den BLE-Stack, nicht Zustellung oder Wirkung.
Eine Diagnosezeile ist kein Heartbeat, wenn ihre Betriebszeit nicht weiterläuft.
Sie enthält keine Frames, Schlüssel, MACs, Konto-/Request-/Boot-IDs oder Rohwerte
von Leistung/Energie. Die reduzierte HA-Diagnose ergänzt Sperrstatus und
Aufrufzähler ohne zusätzliche RPCs. Andere ESPHome-/WLAN-Logs sind damit nicht
automatisch bereinigt; keine vollständigen Konfigurationen öffentlich anhängen.

Für die Fehleranalyse einen kurzen Diagnoseclient verwenden; HA und ein
Diagnoseclient belegen bereits die zwei API-Slots. Wenn der ESP wieder nicht
erreichbar ist, braucht es gegebenenfalls USB-/serielle Aufzeichnung vor einem
Reset. Fehlende Netzwerklogs allein unterscheiden Funk-, Strom-, Firmware- und
Speicherprobleme nicht. Die neuen Zeilen beheben oder beweisen die Ursache nicht.

## Protokoll pro Fall

Festhalten: Fall-ID, Datum/Zeit mit Zeitzone, Commit/Image-Hash, Standort und
Stromversorgung, Ausgangszustand, genau eine Aktion, Erwartung, Beobachtung,
Ergebnis `bestanden / fehlgeschlagen / nicht geprüft` und offene Abweichung.
Messwerte nur im privaten Prüfprotokoll; für öffentliche Fehlerberichte die
reduzierten Zähler/Phasen verwenden. Ein übersprungener Fall gilt nie als bestanden.
