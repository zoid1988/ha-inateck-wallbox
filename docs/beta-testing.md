# Beta 1 installieren und testen

Beta 1 richtet sich an Nutzer, die die lesende Integration ausprobieren und
konkrete Rückmeldungen geben möchten. Unterstützter Softwarestand ist HA
2026.12.0+. Betrachteter Gerätetyp ist die untersuchte VCS-Z4-22S-Variante;
der öffentliche ESP-Empfänger und aktuelle Cloud-Messwerte stehen noch zur
Bestätigung aus. Start/Stopp und Stromänderungen bleiben gesperrt.

## Download wählen

Veröffentlichte Vorabversionen stehen unter
[GitHub Releases](https://github.com/zoid1988/ha-inateck-wallbox/releases).
Ein Stand auf `main` kann noch unveröffentlicht sein. Wenn noch kein Beta-Release
vorhanden ist, ist das vorbereitete Paket zunächst nur ein Prüfkandidat.

Für die Installation über den Marketplace/HACS das Repository wie in der
[bestehenden Installationsanleitung](marketplace.md) hinzufügen. Bei einem
veröffentlichten Beta-Release die gewünschte Vorabversion ausdrücklich auswählen;
eine Betaversion ist keine automatische stabile Aktualisierung.

Für eine manuelle Installation `inateck-wallbox-ha-0.1.0-beta.1.zip` und
`SHA256SUMS` aus derselben Vorabversion herunterladen. Der ZIP-Hash muss mit seiner
Zeile in `SHA256SUMS` übereinstimmen. Unter macOS/Linux beispielsweise:

```sh
shasum -a 256 inateck-wallbox-ha-0.1.0-beta.1.zip
```

Das ZIP enthält `custom_components/inateck_wallbox/`. Diesen vollständigen Ordner
nach `/config/custom_components/inateck_wallbox/` kopieren. Nicht noch einmal ein
äußeres `custom_components` in den Zielordner verschachteln. Danach HA neu starten
und Inateck Wallbox unter **Geräte & Dienste → Integration hinzufügen** einrichten.
Auf HA werden keine Python-Entwicklungswerkzeuge benötigt.

## Aktualisieren und zurückkehren

1. Vor dem Update eine vollständige HA-Sicherung erstellen. Bei manueller
   Installation außerdem den bisherigen Komponentenordner sichern.
2. Den neuen Komponentenordner vollständig ersetzen und HA neu starten. Den
   vorhandenen Integrationseintrag behalten; nicht für ein Update löschen.
3. Vorhandene Geräte/Entitäten, deren Namen, Zuordnungen und ein gegebenenfalls
   aktiviertes Journal prüfen. Fehlende frische Daten müssen unverfügbar bleiben.
4. Bei einem Problem den gesicherten Alpha-17-Komponentenordner wiederherstellen
   und HA neu starten. Die separate [Speicherprobe](upgrade-rehearsal.md) prüft
   diesen Versionswechsel mit synthetischen Daten. Für frühere Alphas die dort
   beschriebenen Grenzen beachten und gegebenenfalls die volle Sicherung laden.

Firmware und gespeicherte ESP-Zähler sind ein eigener Updatevorgang. Ein HA-Update
führt keine Übertragung auf den ESP aus.

## Gezielte Rückmeldung

Einen passenden Weg wählen: vorhandener lokaler ESPHome-Empfänger, Origin Cloud
oder lokal bevorzugt. Für die Cloud wird das eigene Origin-Konto benötigt; bei
der ersten Einrichtung fragt HA die dokumentierte Download-Zustimmung ab.
Für lokale Daten müssen bereits dekodierte Wallbox-Entitäten vorhanden sein.

Interessante Beobachtungen sind: gelingt der Assistent, erscheinen neue plausible
Messwerte, stimmen die Namen/Einheiten, bleibt nach Neustart die Zuordnung
erhalten und sind Diagnosehinweise bei einer tatsächlichen Störung hilfreich?
Notieren, welcher Weg und welche Version verwendet wurden und welche einzelne
Aktion zu welchem Ergebnis führte. Den passenden
[Fehlerbericht](https://github.com/zoid1988/ha-inateck-wallbox/issues/new/choose)
oder die [reduzierten Diagnosehelfer](community-diagnostics.md) verwenden.
Passwörter, Kontodaten, Netzwerkschlüssel und Rohmitschnitte gehören nicht in
öffentliche Rückmeldungen. Es ist kein neuer Ladeversuch nötig, um einen
Einrichtungs- oder Anzeigefehler zu melden.
