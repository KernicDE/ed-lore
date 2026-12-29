# Design: Vollständige redaktionelle Prüfung der deutschen Übersetzungen

Datum: 2026-12-29

## Kontext und Ziel

Die deutschen Inhalte wurden überwiegend automatisch erstellt. Stichproben zeigen wörtliche oder unnatürliche Formulierungen („Untergrundrenner“, „Untergrundrennzirkus“, „Frachtregal“, „Vertriebssilo“) sowie typografische Fehler. Zusätzlich kann ein archivierter englischer Datensatz selbst widersprüchlich sein: `Archive/3301/02/08_underground_racers_spotted_in_and_around_sol.md` kombiniert einen Renntitel mit einem Artikeltext über einen Kampfclub.

Ziel ist eine vollständige, textweise Prüfung aller deutschen Inhalte gegen die jeweilige englische Quelle. Gute Passagen bleiben erhalten; schwache Passagen werden gezielt überarbeitet. Englische Kanontexte werden im Rahmen dieser Prüfung nicht verändert. Quellfehler werden separat erfasst, damit die deutsche Fassung sie nicht kaschiert.

## Umfang

- GalNet-Artikel: `title_de`, `summary_de`, `player_impact_de`, `modern_impact_de`, `body_de`
- Entities: `bio_de`
- Arcs: `description_de`, `summary_de`, `outcome_de`
- Deutsche Oberflächentexte im Website-Wörterbuch und verbleibende fest codierte deutsche Texte
- Referenzfälle zuerst: die beiden Sol-Artikel vom 8. und 14. Februar 3301

## Qualitätsmaßstab

Jede überarbeitete Fassung muss:

1. alle Aussagen, Zahlen, Namen und Zitate des englischen Originals vollständig wiedergeben;
2. natürliches, enzyklopädisches Deutsch verwenden statt englischer Satzstrukturen oder wörtlicher Falschfreunde;
3. Eigennamen unverändert lassen und Elite-Terminologie konsistent verwenden;
4. deutsche Anführungszeichen („…“, ‚…‘), Gedankenstriche und Zeichensetzung korrekt einsetzen;
5. weder kürzen noch zusätzliche Fakten, Wertungen oder Erklärungen erfinden;
6. im Kontext der jeweiligen Oberfläche verständlich und stilistisch konsistent sein.

Ein kurzes, gepflegtes Glossar sammelt verbindliche Entscheidungen aus der Prüfung. Ausgangsbeispiele sind `Frameshiftantrieb`, `Flottenträger`, `Sternenhafen`, `Megaschiff`, `unabhängige Piloten`, `Community-Goal` sowie kontextabhängig `Frachtgestell` für „cargo rack“ und `inoffizielle Rennserie` für „underground racing circuit“. Neue Einträge werden nur nach Prüfung im tatsächlichen Satzkontext übernommen.

## Vorgehen und Komponenten

### 1. Referenzkorrektur

Die beiden Sol-Artikel werden vollständig von Hand überarbeitet. Beim Artikel vom 8. Februar bleibt die deutsche Übersetzung dem jeweiligen englischen Feld treu; der Widerspruch zwischen Titel und Text wird als Quellfehler registriert. Der tatsächliche Rennbericht vom 14. Februar dient zusätzlich als stilistischer Referenzfall.

### 2. Bestandsaufnahme und Vorsortierung

Ein Prüfwerkzeug erfasst jeden übersetzten Datensatz und speichert Fingerabdrücke von englischer Quelle und deutscher Fassung in einem versionierten Prüfzustand. Dadurch sind Batches fortsetzbar, und spätere Änderungen an einem Text machen dessen Prüfung erneut fällig.

Automatische Regeln melden unter anderem fehlende Felder, auffällige Längenverhältnisse, Reste von JSON/Markdown, falsche Anführungszeichen, nicht übersetzte Passagen und bekannte Problemformulierungen. Diese Regeln priorisieren die Arbeit, gelten aber nicht als Ersatz für den Vergleich mit dem Original.

### 3. Textweise KI-Prüfung in Batches

Ein eigenes Review-Skript nutzt die vorhandene Kimi-Infrastruktur (`call_kimi`, QuotaGuard, Fehlerprotokoll und atomare Schreibvorgänge), ohne die bisherige Anreicherung unübersetzter Artikel zu verändern. Pro Aufruf werden vollständige Einheiten geprüft: ein Artikel mit allen deutschen Feldern, eine Biografie oder ein Arc. Das Modell erhält Quelle und aktuelle Übersetzung und liefert nur tatsächlich verbesserte deutsche Felder sowie kurze Änderungsgründe zurück.

Vor dem Speichern werden Feldstruktur, Vollständigkeit, Längenplausibilität, Zahlenerhalt, Typografie und das Verbot neuer YAML-/JSON-Wrapper geprüft. Fehlgeschlagene Einheiten werden verworfen und protokolliert; erfolgreiche Einheiten derselben Batch bleiben erhalten. `--dry-run` zeigt Kandidaten und geplante API-Aufrufe ohne Schreibzugriffe.

Die Prüfung wird als optionaler, manuell ausgelöster Modus in den bestehenden Unified Workflow integriert. Normale stündliche Anreicherungsläufe bleiben unverändert. Review-Änderungen laufen vor der Audioerzeugung, damit geänderte `body_de`-Texte im selben Lauf über ihren neuen Manifest-Hash erkannt und anschließend auf R2 aktualisiert werden.

### 4. Oberflächentexte

UI-Texte werden direkt im bestehenden Wörterbuch gegen ihre englischen Schlüssel geprüft. Länge und Zweck der Bedienelemente werden berücksichtigt; kurze Bezeichnungen werden nicht durch unnötig lange erklärende Übersetzungen ersetzt. Nach der manuellen Prüfung erhält jeder UI-Schlüssel ebenfalls einen Prüfzustand mit Quell- und Übersetzungsfingerabdruck.

### 5. Abschluss und Fortsetzung

Der Prüfzustand enthält je Einheit den Status, die betrachteten Fingerabdrücke und gegebenenfalls einen Quellfehlerhinweis. Die Prüfung ist vollständig, wenn jeder damals vorhandene deutsche Inhalt mit aktuellem Quell- und Übersetzungsfingerabdruck als geprüft gilt und keine neuen oder den geprüften Übersetzungen zugeordneten Validierungsfehler offen sind. Neu oder geändert hinzukommende Übersetzungen werden anschließend nach demselben Verfahren erneut fällig.

## Fehlerbehandlung

- Ungültige oder unvollständige Modellantworten verändern keine Datei.
- Quell- und Übersetzungstexte werden vor jedem Schreibvorgang erneut gelesen; bei zwischenzeitlicher Änderung wird die Einheit übersprungen.
- Der vorhandene resiliente Commit-/Push-Mechanismus wird wiederverwendet.
- Lokale TTS-Erzeugung ist ausgeschlossen; Audio bleibt Aufgabe des Workflows.
- Der Titel-/Textkonflikt vom 8. Februar wird im Prüfzustand und Abschlussbericht ausgewiesen und nicht durch eine freie deutsche Neufassung verdeckt.

## Verifikation

Nach jeder Batch:

1. YAML aller geänderten Markdown-Dateien erneut einlesen und die erwarteten `*_de`-Werte bestätigen.
2. `python scripts/validate_enrichment.py` ausführen und neue, auf die Änderungen zurückzuführende Fehler beheben.
3. `python scripts/build_graph.py` ausführen und die geänderten Texte in den erzeugten JSON-Daten nachweisen.
4. Bei UI-Änderungen `cd website && pnpm build` ausführen und die betroffenen deutschen Seiten prüfen.
5. Referenzartikel und eine Stichprobe jeder Batch vollständig gegen das englische Original lesen.
6. Prüfen, dass nur vorgesehene deutsche Inhalte, Prüfzustand und zugehörige Pipeline-Dateien geändert wurden.

Für den Abschluss werden außerdem die Gesamtzahl geprüfter Einheiten, offene Quellfehler und verbleibende ungeprüfte Fingerabdrücke ausgegeben.
