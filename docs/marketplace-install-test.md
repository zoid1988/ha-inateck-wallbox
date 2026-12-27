# Reale Marketplace-Installationsprobe — 27. Dezember 2026

Planpaket **A1** wurde mit einem eigenständigen HA-Core-Prozess **2026.12.3**
und Frontend **20261125.7** auf macOS geprüft. Die Konfiguration war für diese
Probe neu angelegt, ohne Inateck-Eintrag, ESPHome-Gerät oder Origin-Cache.
Die allgemeine HA-Ersteinrichtung einschließlich eines lokalen Testbesitzers
erfolgte über die normale Onboarding-API. Der eigentliche Marketplace-Ablauf
wurde anschließend in der echten HA-Oberfläche durchgeführt.

Die Instanz war ausschließlich lokal gebunden. Eine produktive HA-Installation,
Wallbox und ESP wurden nicht angesprochen. Es wurden weder Origin-Zugangsdaten
eingegeben noch Bootstrap-Download, Provisionierung oder Ladebefehle ausgeführt.

| Prüfung | Beobachtung |
| --- | --- |
| Repository hinzufügen | Einstellungen → Marketplace → Über Link hinzufügen mit dem öffentlichen GitHub-Repository funktionierte. |
| GitHub-Voraussetzung | Die reguläre Geräteaktivierung wurde nach ausdrücklicher Nutzerfreigabe abgeschlossen. GitHub zeigte nur lesenden Zugriff auf öffentliche Informationen. |
| Erstinstallation | Der Marketplace installierte Commit `2e90308`, Manifest `0.1.0-alpha.11`. Kein manuelles Kopieren von Komponenten oder privater Entwicklerdateien. |
| Paketinhalt | Alle 38 installierten Komponentendateien wurden mit den Dateien des genannten öffentlichen Commits abgeglichen. |
| Einrichtungsdialog | „Verbindung wählen“ öffnete sich ohne Import-/Abhängigkeitsfehler. Ohne ESPHome-Gerät wurde erwartungsgemäß nur der Cloud-Einstieg angeboten; der Dialog wurde abgebrochen. |
| Neustart | Nach Beenden und erneutem Start des HA-Prozesses blieb die Installation erhalten; der Assistent ließ sich erneut öffnen. |
| Gefundene Warnung | HA meldete die veraltete Verwendung von `device_registry.devices.values()`. Commit `952ba7f` verwendet die unterstützte Iteration und öffentliche Entitätsabfragen pro Gerät. |
| Update | „Informationen aktualisieren“ bot `952ba7f` an. Das Update wurde über die normale Update-Entität installiert; erneut stimmten alle 38 Dateien mit dem öffentlichen Commit überein. |
| Update-Neustart | Die reguläre Neustartfunktion wurde in der Testoberfläche ausgelöst, der beendete Core-Prozess erneut gestartet. Der Assistent öffnete sich; die Inateck-Kompatibilitätswarnung trat nicht mehr auf. |
| Deinstallation | Der normale Marketplace-Dialog entfernte die Komponentendateien. Die Oberfläche zeigte wieder „Nicht installiert“. Der erwartete Neustarthinweis für bereits geladenen Code wurde beobachtet; das abschließende Beenden der Testinstanz entfernte diesen Code aus dem laufenden Prozess. |
| Aufräumen | Der ausschließlich für die Probe verwendete Marketplace-Konfigurationseintrag samt lokal gespeichertem GitHub-Zugang wurde über die normale HA-API entfernt. Die gespeicherte Konfiguration enthielt danach weder Marketplace- noch Inateck-Eintrag. Der temporäre API-Zugang wurde entfernt und die Testinstanz beendet. Bestehende globale HACS-App-Freigaben anderer Installationen wurden nicht widerrufen. |

Der Regressionstest prüft die Geräteauswahl mit einer Sammlung ohne veraltete
Dictionary-Methoden. Lokal bestanden **298 HA-Tests** auf 2026.12.0 und .3 sowie
**1.234 Python-/C++-Tests**. Auf `952ba7f` bestanden die GitHub-Workflows für HA
einschließlich .2, Repository-Validierung und Python/native. Der unveränderte
ESP-Build wurde bei dieser reinen HA-Änderung entsprechend A0 nicht gestartet.

## Grenzen des Nachweises

Dies ist ein tatsächlicher Marketplace-/Browser-/Core-Prozesstest, keine
umbenannte Fixture- oder ZIP-Probe. Er ist jedoch kein vollständiger HA-OS-/
Container-Test und kein eingerichteter Wallbox-Betrieb. Es gab keine Quelle,
deren Messwerte oder reale Historie hätten geprüft werden können. Daher bleiben
frischer Origin-Zugang, öffentliche ESP-Provisionierung, BLE-Kommunikation,
Messwerte und Langzeitstabilität eigene offene Abnahmen. Die native macOS-
Testumgebung meldete außerdem systembezogene Hinweise zur Installationsmethode
und nicht benötigten Medienbibliotheken; diese wurden nicht als Inateck-Fehler
oder als Betriebsfreigabe interpretiert.

Private Pfade, Kontodaten, Gerätecodes, Token und vollständige Protokolle gehören
nicht zu diesem öffentlichen Nachweis. Es wurde kein Release veröffentlicht und
keine allgemeine Katalogaufnahme beantragt.
