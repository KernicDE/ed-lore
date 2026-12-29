# Flight Deck – Design-Spezifikation

## Entscheidung

Der Nutzer hat Variante C, **Flight Deck**, aus vier interaktiven Designrichtungen ausgewählt. Die Umsetzung entwickelt das bestehende Elite-HUD weiter, ohne Archivinhalte, Routen oder Sprachlogik zu ersetzen.

Referenz: `.superpowers/brainstorm/604203-1798490089/content/design-concepts.html` (`data-choice="flight-deck"`).

## Ziele

- Die chronologische Archivnutzung bleibt die primäre Aufgabe.
- Die Kopfzeile funktioniert von 390 px bis zu großen Desktop-Breiten ohne abgeschnittene Aktionen.
- Jahr, Filter und Kontext haben klar getrennte, vorhersehbare Plätze.
- Texte und Funktionsfarben erreichen mindestens 4,5:1 für normalen Text.
- Alle Aktionen sind mit Zeiger und Tastatur bedienbar; Touch-Ziele sind mindestens 44 × 44 CSS px groß.
- EN, DE, helles und dunkles Farbschema, KI-/Rohtextmodus, Audio, Suche und Beziehungskarte bleiben verfügbar.

## Informationsarchitektur

### Desktop ab 1100 px

Drei klar getrennte Bereiche unter einer 64 px hohen Kopfzeile:

1. **Jahresleiste links, 64 px:** Jahre als vertikale Navigation mit sichtbarem aktivem Jahr. Nur das aktive Jahr zeigt darunter alle zwölf lokalisierten Monate; Jahr- und Monatssprünge erfolgen gemeinsam in dieser Leiste. Die Leiste ist unabhängig von der Artikelliste bedienbar und bleibt am Viewport ausgerichtet.
2. **Chronologie mittig, flexibel:** Filter oberhalb der Artikelliste, dann Jahresgruppen und Artikel. Der ausgewählte Artikel erhält eine blaue Linie und dezente Fläche.
3. **Kontext rechts, 320–360 px:** Zeitraum, zugehörige Arcs, Verbindungen und Entitäten. Der Bereich kann unabhängig scrollen und erhält keine schmaleren Karten mehr durch feste Inline-Breiten.

Die Kopfzeile enthält Marke, Karte, primäre Suche und den bestehenden EN/DE-Schalter. Theme und KI-Modus liegen in einem „Ansicht“-Menü mit sichtbarer Beschriftung und programmatischem Zustand. Der Audio-Player erscheint bei Wiedergabe als untere Leiste und verdrängt keine Kopfzeilenaktionen.

### Tablet 768–1099 px

- Die Jahresleiste wird eine horizontale Jahr- und Monatsauswahl oberhalb der Chronologie; nur das aktive Jahr zeigt seine zwölf Monate.
- Der Kontext öffnet als seitliches Sheet über die sichtbare „Kontext“-Aktion.
- Die Artikelliste nutzt die volle verbleibende Breite; keine Aktion wird nur durch Ausblenden entfernt.

### Mobile 390–767 px

- Kopfzeile mit Marke, Karten-Icon und EN/DE-Schalter.
- Untere Drei-Item-Navigation: **Archiv**, **Suche**, **Kontext**.
- Die horizontale Jahresleiste oberhalb der Chronologie enthält auch die Monate des aktiven Jahres und kann intern horizontal scrollen.
- Filter umbrechen auf weitere Zeilen; die Seite selbst erhält kein horizontales Scrollen.
- Die mobile Audio-Leiste liegt oberhalb der unteren Navigation und reserviert ihren Platz im Layout.
- Die Suche öffnet einen vollflächigen Dialog mit sichtbarem Schließen-Button.

## Visuelle Tokens

### Dunkles Farbschema

- Seite: `#070B11`
- Panel: `#0E1721`
- Erhöhte Fläche: `#142131`
- Standardtext: `#DCE8F2`
- Sekundärtext: `#A8BDD0`
- Metadaten: `#8EA6BA`
- Rahmen: `#344B61`
- Orange/Aktion: `#FF9F2E`
- Blau/Kontext: `#53C8FF`
- Grün/Community: `#68E5A4`

### Helles Farbschema

- Seite: `#F5F7FA`
- Panel: `#FFFFFF`
- Erhöhte Fläche: `#E9EEF4`
- Standardtext: `#1A202C`
- Sekundärtext: `#4A5568`
- Metadaten: `#59687A`
- Rahmen: `#AAB6C4`
- Orange/Aktion: `#9A4F00`
- Blau/Kontext: `#006B93`
- Grün/Community: `#146C4F`

Die zentralen Text-/Hintergrundpaare wurden rechnerisch geprüft und liegen zwischen 5,31:1 und 15,84:1. Farbe kennzeichnet Kategorien nur zusammen mit Text und/oder Form.

### Typografie und Abstände

- Bestehende Schriftfamilien bleiben: Orbitron für Marke/HUD-Titel, Exo 2 für UI, JetBrains Mono für Daten, Systemschrift für Fließtext.
- Fließtext: 16 px, Zeilenhöhe 1,6–1,7.
- Artikeltitel: 17–19 px; Metadaten und Labels: 12–13 px statt der bisherigen 9–11 px.
- Abstände folgen einer 4-/8-px-Skala; Artikel erhalten 16 px vertikal und 16–20 px horizontal.
- Rahmen sind 1 px und eckig; Glows bleiben dezent und nur bei Hover/Fokus oder aktiver Auswahl.

## Komponenten und Zustände

- **AppHeader:** geteilte Headerstruktur für Start-, Entity-, Arc-, Karten-, Chronik- und Log-Seiten. Keine doppelten Inline-Flexdefinitionen mehr.
- **YearNavigation:** vertikale Desktop-Leiste und horizontale Leiste für kleinere Breiten mit derselben Jahresquelle. Das aktive Jahr besitzt die einzige geöffnete Monatsgruppe mit zwölf nativen, lokalisierten Monats-Buttons; die Zentrierung hält den aktiven Monat im sichtbaren Leistenbereich.
- **FilterChips:** native Buttons mit `aria-pressed`; aktive Zustände kombinieren Text, Rahmen und Fläche.
- **TimelineItem:** Überschrift mit nativem Button für Auf-/Zuklappen, `aria-expanded` und `aria-controls`.
- **ContextPanel:** Desktop-Spalte und responsives Sheet mit Titel, Schließen-Aktion und Fokus-Rückgabe.
- **MobileNavigation:** maximal drei Ziele, Text plus konsistente Inline-SVGs, sichtbarer aktiver Zustand.
- **SearchDialog:** `role="dialog"`, `aria-modal`, sichtbares Label, Fokusfalle, Escape, Schließen-Button, Fokus-Rückgabe und tastaturbedienbare Ergebnisliste.
- **AudioBar:** Wiedergabe/Pause mit Accessible Name, Ladezustand, Fehler mit Wiederholaktion und 44 px Zielgröße.
- **StateMessage:** gemeinsame Lade-, Leer- und Fehlerzustände; Fehler enthalten eine konkrete Wiederholaktion.

Inline-SVGs ersetzen Emoji und gemischte Unicode-Icons. Dekorative Icons erhalten `aria-hidden="true"`.

## Bewegung und Feedback

- Hover, Auswahl und Panelwechsel verwenden 150–200 ms und einheitliches Easing.
- Nur `transform` und `opacity` werden animiert.
- `prefers-reduced-motion: reduce` deaktiviert nicht notwendige Animationen und ersetzt sanftes Scrollen durch sofortige Positionswechsel.
- Jede Aktion erhält Hover-, Fokus-, Aktiv- und gegebenenfalls Disabled-Zustand.
- Der Fokus ist ein mindestens 2 px starker Outline mit ausreichend Kontrast und wird nicht durch Sticky-Elemente verdeckt.

## Daten, Fehler und Performance

- Die Chronologie lädt weiterhin zuerst ihre Kernmetadaten. Der Suchindex wird erst beim Öffnen der Suche geladen.
- Ladezustände reservieren Platz und verwenden kompakte Skeletons statt eines unbestimmten Text-Ladezustands.
- Fehler beim Laden zeigen eine verständliche Meldung und „Erneut versuchen“.
- Scroll-Updates werden pro Animationsframe gebündelt. Die UUID-zu-Index-Zuordnung wird einmal erstellt, statt pro sichtbarem Artikel die Liste erneut zu durchsuchen.
- Die vorhandene verzögerte Körper- und Übersetzungsladung bleibt erhalten.

## Navigation und Lokalisierung

- Alle bestehenden Deep Links und EN/DE-Gegenstücke bleiben erhalten.
- Home-, Artikel- und Copy-Link verwenden die aktive Locale.
- Zurücknavigation stellt Scrollposition, Filter und geöffneten Artikel wieder her, soweit der Browser dies unterstützt.
- Die Beziehungskarte erhält eine tastaturbedienbare Listenalternative mit denselben Zielprofilen.

## Verifikation

- `pnpm build` in `website/` erzeugt alle statischen Seiten erfolgreich.
- Layoutprüfung bei 390, 768, 1024 und 1440 px in EN und DE sowie in beiden Farbschemata.
- Keine abgeschnittenen Header-Aktionen und kein horizontaler Seitenüberlauf.
- Vollständige Tastaturprüfung von Artikel, Filtern, Jahr, Suche, Kontext-Sheet, Audio und Sprachschalter.
- Programmatische Zustände und Kontrastpaare werden automatisiert oder im Browser bestätigt.
- Reale Zeigerprüfung von Suche, Sprachwechsel, Kontext und Audio; Reduced-Motion-Prüfung mit aktivierter Systemeinstellung.
- Bestehende Deep Links und EN/DE-Routen werden auf Start- und Unterseiten getestet.
