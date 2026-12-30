# Vorabversion vorbereiten oder veröffentlichen

Der manuell gestartete Workflow **Prepare or publish prerelease** erzeugt ein
prüfbares Paket und kann es auf ausdrückliche Auswahl als GitHub-Vorabversion
veröffentlichen. Er veröffentlicht keine stabile Version und keinen
Marketplace-Katalogeintrag. Die reguläre Gerätefreigabe bleibt im
[Entwicklungsplan](entwicklungsplan.md) separat offen.

## Vorbereiten

Alle Versionsangaben und die Datei `docs/releases/<Version>.md` zusammen committen.
Manifest: `0.1.0-beta.1`; Python-Paket: `0.1.0b1`; GitHub-Tag: `v0.1.0-beta.1`.
Nur kanonische Beta-/RC-Versionen werden akzeptiert. Die beiden Kontrollsperren
müssen im Quellcode weiterhin gesetzt sein.
Release-Notizen verwenden absolute Links, damit sie auch als Download und im
GitHub-Release-Text funktionieren.

Für genau diesen Commit auf `main` müssen **Protocol tests**, **HA integration
tests**, **ESPHome decoded receiver** und **Repository validation** erfolgreich
abgeschlossen sein. Ein älterer grüner Lauf oder ein PR-Lauf reicht nicht.
Ein neuerer fehlgeschlagener/noch laufender Versuch blockiert die Vorbereitung.
Wenn ein Workflow wegen Pfadfiltern ausgelassen wurde, ihn auf demselben
`main`-Stand manuell starten. Der Release-Workflow wartet oder pollt nicht.

Unter **Actions → Prepare or publish prerelease → Run workflow**:

- Branch `main`, Tag `v0.1.0-beta.1`.
- `publish` zunächst **false** lassen.

Das Ergebnis ist das 30 Tage verfügbare Actions-Artefakt
`inateck-prerelease-<Commit>`. Es enthält genau fünf Dateien: Komponenten-ZIP,
`RELEASE-NOTES.md`, `release.json`, `ci.json`, `SHA256SUMS`. Der letzte Dateiname
enthält die SHA-256-Werte der vier anderen Dateien. Das Komponentenarchiv hat
denselben Installationsaufbau wie die bisherigen HA-Prüfarchive.

Lokal ist eine Vorbereitung ohne GitHub-Zugriff möglich:

```sh
python tools/prepare_prerelease.py --tag v0.1.0-beta.1 --output dist/prerelease-local
python tools/prepare_prerelease.py --tag v0.1.0-beta.1 --output dist/prerelease-local --verify
```

Der Quellbaum muss vollständig committet und sauber sein. Die lokale Offlineprobe
enthält ausdrücklich `checked: false` in `ci.json` und ist keine CI-Freigabe.
Jeder neue Kandidat benötigt ein leeres Zielverzeichnis. Verifikation baut das
Archiv aus dem ausgewählten Quellstand erneut und vergleicht auch die Notizen;
neu berechnete Prüfsummen allein machen veränderte Dateien nicht passend.

## Bewusst veröffentlichen

Den Workflow erneut für denselben geprüften Stand und Tag starten, diesmal
`publish: true`. Nur der davon abhängige Veröffentlichungsjob erhält
`contents: write`. Er lädt ausschließlich das Artefakt seines eigenen Laufs,
prüft Quelle/Hashes/aktuelle CI erneut und lehnt einen vorhandenen Tag oder ein
vorhandenes Release ab. Eingabewerte gelangen über Umgebungsvariablen und
quotierte Argumente in die Werkzeuge.

Anschließend erstellt der Job einen Tag auf dem vollständigen geprüften Commit,
lädt alle Dateien in einen Entwurf und veröffentlicht diesen ausdrücklich als
**Prerelease**, mit `latest=false`. Er überschreibt oder verschiebt keine Tags,
ersetzt keine vorhandenen Assets und startet keine Diskussion. Bei einem
abgebrochenen Upload kann ein Entwurf beziehungsweise ein unbenutzter Tag
zurückbleiben; das wird manuell geprüft und nicht automatisch bereinigt.

Der Ablauf benutzt den kurzlebigen `GITHUB_TOKEN` des Workflows; ein eigener
persönlicher Token ist nicht nötig. Vorbereitung und Offline-Verifikation
erstellen selbst niemals einen Tag oder ein GitHub-Release.

Die zugrunde liegenden GitHub-Mechanismen sind in der
[Workflow-Syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onworkflow_dispatchinputs),
[`gh release create`](https://cli.github.com/manual/gh_release_create) und
[`gh release edit`](https://cli.github.com/manual/gh_release_edit) dokumentiert.
