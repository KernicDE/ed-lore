# Sprachschalter – Design

## Kontext

`website/src/components/i18n/LanguageToggle.astro` rendert derzeit zwei getrennte Links für EN und DE. Dadurch muss die Zielsprache bewusst getroffen werden; die sichtbaren Klickflächen sind klein. Der Nutzer wünscht einen Schalter, dessen gesamte Fläche zwischen den Sprachen wechselt.

## Gewählte Lösung

Ein einzelnes natives `<button type="button">` im Stil eines zweistufigen Schalters. EN steht links, DE rechts. Ein beweglicher Thumb markiert die aktive Sprache. Ein Klick oder Tastendruck auf einer beliebigen Stelle des Buttons wählt jeweils die andere Sprache.

Alternativen:
- Range-Input mit zwei Stufen: bietet die gewünschte Zeigerbedienung, vermittelt aber die Semantik eines kontinuierlichen Werts und erschwert die Tastaturerklärung.
- Zwei Segmente: gute Sprachauswahl, erfordert aber weiterhin das Treffen eines bestimmten Segments und erfüllt die Anforderung daher nicht.

## Verhalten und Datenfluss

- Die aktuelle Sprache wird aus `<html data-lang>` gelesen; EN ist der Fallback.
- `aria-checked="true"` bedeutet Deutsch, `false` bedeutet Englisch. Der Button erhält `role="switch"` und den vorhandenen lokalisierten Namen `langToggleLabel`.
- Bei Aktivierung werden `galnet-lang` in `localStorage`, `<html lang>`, `<html data-lang>` und das bestehende `galnet-lang-change`-Ereignis aktualisiert.
- Die vorhandene `counterpartPath()`-Logik navigiert anschließend zur Entsprechung der aktuellen Seite. Query-String und Hash bleiben wie bisher außer Betracht.
- Der Schalter wird auf EN- und DE-Seiten serverseitig mit dem passenden Ausgangszustand gerendert und nach dem Laden mit dem Dokumentzustand synchronisiert.

## Visuelles und responsives Design

- Gesamtgröße etwa 88 × 44 px; die gesamte Fläche ist interaktiv.
- EN und DE bleiben dauerhaft sichtbar. Der aktive Text erhält zusätzlich Farbe und Schriftgewicht, damit der Zustand nicht nur durch Position oder Farbe vermittelt wird.
- Der Thumb bewegt sich ausschließlich mit `transform`; Dauer und Easing folgen dem vorhandenen HUD-Stil.
- Bei `prefers-reduced-motion: reduce` entfällt die Bewegung.
- `:focus-visible` erhält einen klaren, mindestens 2 px starken Outline mit Abstand.
- Hover und aktives Drücken erhalten dezente Rückmeldung; die Bedienung hängt nicht von Hover ab.

## Fehlerfälle

- Nicht verfügbarer `localStorage` verhindert den Sprachwechsel nicht.
- Fehlt eine lokalisierte Zielseite, gilt weiterhin das bisherige Routing-Verhalten.
- Ohne JavaScript bleibt der Schalter als nicht funktionsfähiger Button sichtbar; wie bisher ist der Wechsel auf die clientseitige Navigation angewiesen.

## Verifikation

- Astro-Produktionsbuild erfolgreich.
- EN → DE und DE → EN auf der Startseite, jeweils durch Klick auf Beschriftung, Thumb und freie Buttonfläche.
- Gleiche Prüfung auf einer Unterseite, damit das Gegenstück unter `/de/` erhalten bleibt.
- Bedienung mit Enter und Leertaste; sichtbarer Fokus und korrekter `aria-checked`-Zustand.
- Sichtprüfung bei 390 px und 1440 px sowie in beiden Farbschemata.
- Prüfung von `prefers-reduced-motion` und des gespeicherten Sprachzustands.

## Audit-Kontext

Der separate Gesamt-Audit priorisiert mobile Header-Überläufe, unzureichende Textkontraste, fehlende oder unterdrückte Fokusdarstellung, zu kleine Bedienflächen, nicht vollständig tastaturbedienbare Timeline- und Suchinteraktionen, Dialog-Fokusmanagement, Emoji-Icons, Reduced Motion sowie Lade- und Fehlerzustände. Diese Befunde werden gemeldet; die vorliegende Implementierung betrifft den Sprachschalter.
