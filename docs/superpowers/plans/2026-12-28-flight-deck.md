# Flight Deck Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the selected Flight Deck design as a responsive, accessible evolution of the existing ED Lore archive.

**Architecture:** Preserve Astro routes and content pipelines. Introduce shared design tokens and small React/Astro primitives, then adapt the existing AppShell, Timeline, ContextPanel, and CommandConsole rather than replacing the application.

**Tech Stack:** Astro 6, React 19, TypeScript, scoped/global CSS, native HTML dialog, Firefox WebDriver BiDi for browser verification.

**Spec:** `docs/superpowers/specs/2026-12-28-flight-deck-design.md`

**Constraints:** Keep the already implemented `LanguageToggle.astro`. Add no dependencies and no test scaffold; the project has no test suite. Do not commit or push without an explicit user request.

---

### Task 1: Establish the baseline and Flight Deck tokens

**Files:**
- Modify: `website/src/styles/elite-hud.css:1-80`
- Verify: `website/package.json`

- [ ] **Step 1: Run the baseline build**

Run `pnpm build` in `website/`. Expected: exit 0 and all static pages generated. Record the page count and any pre-existing warnings.

- [ ] **Step 2: Replace the dark and light color tokens**

Replace the color declarations in `:root` and `[data-theme="light"]` with the following values while retaining the existing font variables:

```css
:root {
  --bg-primary: #070b11;
  --bg-panel: #0e1721;
  --bg-elevated: #142131;
  --bg-hover: #1b2b3c;
  --border-default: #344b61;
  --border-glow: #46627d;
  --border-active: #53c8ff;

  --elite-orange: #ff9f2e;
  --elite-orange-glow: #ffbd6b;
  --elite-orange-dim: #d98218;
  --elite-blue: #53c8ff;
  --elite-blue-glow: #9cddff;
  --elite-blue-dim: #238ebf;
  --elite-red: #ff6666;
  --elite-red-glow: #ff9191;
  --elite-green: #68e5a4;
  --elite-green-dim: #39ad76;
  --elite-yellow: #ffd75a;

  --text-primary: #dce8f2;
  --text-secondary: #a8bdd0;
  --text-dim: #8ea6ba;
  --text-muted: #71889b;
}

[data-theme="light"] {
  --bg-primary: #f5f7fa;
  --bg-panel: #ffffff;
  --bg-elevated: #e9eef4;
  --bg-hover: #dfe7ef;
  --border-default: #aab6c4;
  --border-glow: #8294a8;
  --border-active: #006b93;

  --elite-orange: #9a4f00;
  --elite-orange-glow: #7d4100;
  --elite-orange-dim: #9a4f00;
  --elite-blue: #006b93;
  --elite-blue-glow: #00516f;
  --elite-blue-dim: #006b93;
  --elite-red: #b42318;
  --elite-red-glow: #8f1d15;
  --elite-green: #146c4f;
  --elite-green-dim: #146c4f;
  --elite-yellow: #765900;

  --text-primary: #1a202c;
  --text-secondary: #4a5568;
  --text-dim: #59687a;
  --text-muted: #6a7888;
}
```

- [ ] **Step 3: Add shared sizing, focus, and motion rules**

Append to `elite-hud.css`:

```css
:root {
  --header-height: 64px;
  --mobile-nav-height: 64px;
  --target-size: 44px;
  --motion-fast: 150ms;
  --motion-panel: 200ms;
  --ease-standard: cubic-bezier(.2, .7, .2, 1);
}

body {
  min-height: 100dvh;
}

button,
a,
input,
summary {
  touch-action: manipulation;
}

button:focus-visible,
a:focus-visible,
input:focus-visible,
summary:focus-visible,
[tabindex]:focus-visible {
  outline: 2px solid var(--elite-blue);
  outline-offset: 3px;
}

.hud-header {
  height: var(--header-height);
  min-height: var(--header-height);
}

.hud-search-btn {
  min-height: var(--target-size);
}

.timeline-header {
  padding: 16px 20px;
}

.timeline-title {
  font-size: 18px;
}

.timeline-date,
.timeline-badge,
.entity-meta,
.search-result-type {
  font-size: 12px;
}

.audio-play-btn {
  width: var(--target-size);
  height: var(--target-size);
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    scroll-behavior: auto !important;
    animation-duration: .01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: .01ms !important;
  }
}
```

- [ ] **Step 4: Verify tokens and build**

Run `pnpm build` in `website/`. Expected: exit 0. Run the contrast calculation from the spec against the new values. Expected: central text/background pairs remain at or above 4.5:1.

---

### Task 2: Unify headers and introduce the view menu

**Files:**
- Create: `website/src/components/ViewMenu.astro`
- Create: `website/src/components/pages/AppHeader.astro`
- Modify: `website/src/components/pages/HomeHeader.astro`
- Modify: `website/src/components/pages/PageHeader.astro`
- Modify: `website/src/styles/elite-hud.css`

- [ ] **Step 1: Create the view menu**

Create `ViewMenu.astro`:

```astro
---
import ThemeToggle from './ThemeToggle.astro';
import AiModeToggle from './AiModeToggle.astro';
import { t, type Lang } from '../i18n/dict';

interface Props { lang?: Lang }
const { lang = 'en' } = Astro.props;
---

<details class="view-menu">
  <summary class="hud-search-btn">{lang === 'de' ? 'Ansicht' : 'View'}</summary>
  <div class="view-menu-panel">
    <ThemeToggle lang={lang} />
    <AiModeToggle lang={lang} />
  </div>
</details>

<style>
  .view-menu { position: relative; }
  .view-menu summary { list-style: none; }
  .view-menu summary::-webkit-details-marker { display: none; }
  .view-menu-panel {
    position: absolute;
    z-index: 100;
    top: calc(100% + 8px);
    right: 0;
    display: flex;
    gap: 8px;
    padding: 8px;
    border: 1px solid var(--border-default);
    background: var(--bg-panel);
  }
</style>
```

- [ ] **Step 2: Create the shared header**

Create `AppHeader.astro`:

```astro
---
import ViewMenu from '../ViewMenu.astro';
import LanguageToggle from '../i18n/LanguageToggle.astro';
import SearchIsland from '../hud/SearchIsland';
import { t, type Lang } from '../../i18n/dict';

interface Props {
  lang?: Lang;
  articleCount?: string;
  subtitle?: string;
  showSearch?: boolean;
  showMapLink?: boolean;
  homeSearch?: boolean;
  home?: boolean;
}

const {
  lang = 'en', articleCount, subtitle, showSearch = true,
  showMapLink = true, homeSearch = false, home = false,
} = Astro.props;
const baseUrl = (import.meta.env.BASE_URL || '').replace(/\/$/, '');
const pageBase = lang === 'de' ? `${baseUrl}/de` : baseUrl;
---

<header class="hud-header">
  <div class="hud-brand-block">
    <a href={`${pageBase}/`} class="hud-home-link" aria-label="ED Lore">
      <span class="hud-title">{home ? 'ED Lore' : '‹ ED Lore'}</span>
    </a>
    {articleCount && <span class="hud-subtitle">{t(lang, 'entriesCount', { count: articleCount })}</span>}
    {subtitle && <span class="hud-subtitle">{subtitle}</span>}
  </div>
  <div class="hud-actions">
    <span id="audio-portal"></span>
    {showMapLink && <a href={`${pageBase}/map/`} class="hud-search-btn hud-map-btn">{t(lang, 'mapButton')}</a>}
    <ViewMenu lang={lang} />
    <LanguageToggle lang={lang} />
    {homeSearch ? (
      <button class="hud-search-btn hud-primary-action" id="search-trigger" type="button">
        {t(lang, 'search')}<kbd>Ctrl K</kbd>
      </button>
    ) : showSearch && <SearchIsland client:idle baseUrl={baseUrl} />}
  </div>
</header>

{homeSearch && <script is:inline>
  document.getElementById('search-trigger')?.addEventListener('click', () => {
    window.dispatchEvent(new CustomEvent('galnet-open-search'));
  });
</script>}
```

- [ ] **Step 3: Preserve the existing header imports through wrappers**

Replace `HomeHeader.astro` with:

```astro
---
import AppHeader from './AppHeader.astro';
import type { Lang } from '../../i18n/dict';
interface Props { lang?: Lang; articleCount?: string }
const { lang = 'en', articleCount = '0' } = Astro.props;
---
<AppHeader lang={lang} articleCount={articleCount} home homeSearch />
```

Replace `PageHeader.astro` with:

```astro
---
import AppHeader from './AppHeader.astro';
import type { Lang } from '../../i18n/dict';
interface Props { lang?: Lang; showSearch?: boolean; showMapLink?: boolean; subtitle?: string }
const { lang = 'en', showSearch = true, showMapLink = true, subtitle } = Astro.props;
---
<AppHeader lang={lang} showSearch={showSearch} showMapLink={showMapLink} subtitle={subtitle} />
```

- [ ] **Step 4: Add responsive header rules**

Append to `elite-hud.css`:

```css
.hud-brand-block,
.hud-actions,
.hud-home-link {
  display: flex;
  align-items: center;
  min-width: 0;
}

.hud-home-link { text-decoration: none; }
.hud-actions { gap: 8px; flex-shrink: 0; }
.hud-brand-block { gap: 16px; }
.hud-primary-action { background: var(--elite-orange); color: #111820; border-color: var(--elite-orange); }
.hud-primary-action kbd { margin-left: 8px; font: inherit; opacity: .8; }
#audio-portal:empty { display: none; }

@media (max-width: 900px) {
  .hud-header { padding: 0 12px; gap: 8px; }
  .hud-title { font-size: 14px; white-space: nowrap; }
  .hud-subtitle, .view-menu, .hud-primary-action kbd { display: none; }
  .hud-actions { gap: 6px; }
}

@media (max-width: 480px) {
  .hud-actions .hud-search-btn { padding: 0 10px; }
}
```

- [ ] **Step 5: Verify header rendering**

Run `pnpm build` in `website/`. Expected: exit 0. Open `/ed-lore/` and `/ed-lore/de/chronicles/` at 390 and 1440 px. Expected: no clipped controls; locale-preserving home and map links.

---

### Task 3: Add responsive year/month navigation and the Flight Deck grid

**Files:**
- Create: `website/src/components/timeline/YearNavigation.tsx`
- Modify: `website/src/components/AppShell.tsx:163-186,295-334`
- Modify: `website/src/components/timeline/Timeline.tsx:370-391`
- Modify: `website/src/components/context/ContextPanel.tsx`
- Modify: `website/src/styles/elite-hud.css`

- [ ] **Step 1: Create YearNavigation**

Create `YearNavigation.tsx` using `useLanguage()` and `months` from `i18n/dict`. Point `activeRef` at the active month (or active year when no month is active) and center it within the rail on date/year changes and rail resize:

```tsx
interface YearNavigationProps {
  years: string[];
  currentDate: string;
  onYearSelect: (year: string) => void;
  onMonthSelect: (yearMonth: string) => void;
  label: string;
}

export default function YearNavigation({ years, currentDate, onYearSelect, onMonthSelect, label }: YearNavigationProps) {
  const { lang, t } = useLanguage();
  const currentYear = currentDate.split('-')[0];
  const currentMonth = currentDate.split('-')[1];
  return (
    <nav className="year-rail" aria-label={label}>
      <span className="year-rail-label">{label}</span>
      {years.map((year) => {
        const isCurrentYear = year === currentYear;
        const groupId = `year-months-${year}`;
        return (
          <div className="year-entry" key={year}>
            <button type="button" className={`year-button${isCurrentYear ? ' active' : ''}`}
              aria-current={isCurrentYear ? 'date' : undefined} aria-expanded={isCurrentYear}
              aria-controls={groupId} onClick={() => onYearSelect(year)}>
              {year}
            </button>
            {isCurrentYear && (
              <div id={groupId} className="month-rail" role="group" aria-label={`${year}: ${t('jumpToMonth')}`}>
                {months[lang].map((monthLabel, index) => {
                  const month = String(index + 1).padStart(2, '0');
                  const isCurrentMonth = month === currentMonth;
                  return (
                    <button type="button" key={month} className={`month-button${isCurrentMonth ? ' active' : ''}`}
                      aria-current={isCurrentMonth ? 'date' : undefined} onClick={() => onMonthSelect(`${year}-${month}`)}>
                      {monthLabel}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
    </nav>
  );
}
```

- [ ] **Step 2: Integrate the rail into AppShell**

Add the import:

```tsx
import YearNavigation from './timeline/YearNavigation';
```

Immediately before `<Timeline` inside `<main id="main-content" className="main-layout">`, insert:

```tsx
<YearNavigation
  years={allYears}
  currentDate={currentDate}
  onYearSelect={handleYearSelect}
  onMonthSelect={handleMonthSelect}
  label={t('jumpToYear')}
/>
```

- [ ] **Step 3: Remove obsolete date controls**

Delete the `{sliderYears.length > 0 && (...)}` block at `Timeline.tsx:373-391`, including `timeline-slider-bar`, its range input, and tick labels. Remove `handleSliderChange` and `sliderIndex`. Remove the complete Jump to Date panel and its year/month slider state from `ContextPanel.tsx`; remove `allYears`, `onYearSelect`, and `onMonthSelect` from its props because year/month navigation belongs only to `YearNavigation`.

- [ ] **Step 4: Add grid and rail styling**

Append to `elite-hud.css`:

```css
.main-layout {
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr) 340px;
  min-height: 0;
}

.year-rail {
  display: flex;
  flex-direction: column;
  gap: 4px;
  overflow-y: auto;
  padding: 12px 6px;
  border-right: 1px solid var(--border-default);
  background: var(--bg-panel);
}

.year-rail-label {
  margin-bottom: 8px;
  color: var(--text-dim);
  font: 600 11px var(--font-mono);
  text-align: center;
  text-transform: uppercase;
}

.year-entry, .month-rail {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.month-rail { gap: 4px; padding-bottom: 4px; }

.year-rail button {
  min-width: 44px;
  min-height: 44px;
  border: 0;
  border-left: 2px solid transparent;
  background: transparent;
  color: var(--text-secondary);
  font: 500 12px var(--font-mono);
  cursor: pointer;
}

.year-rail .year-button.active,
.year-rail .month-button.active {
  background: var(--bg-elevated);
}
.year-rail .year-button.active { border-left-color: var(--elite-orange); color: var(--elite-orange); }
.year-rail .month-button.active { border-left-color: var(--elite-blue); color: var(--elite-blue); }

.context-pane {
  width: auto;
  min-width: 0;
  max-width: none;
}

@media (max-width: 1099px) {
  .main-layout { grid-template-columns: minmax(0, 1fr); }
  .year-rail {
    flex-direction: row;
    overflow-x: auto;
    padding: 6px 12px;
    border-right: 0;
    border-bottom: 1px solid var(--border-default);
  }
  .year-rail-label { margin: 0 8px 0 0; align-self: center; }
  .year-entry, .month-rail { flex-direction: row; }
  .year-rail button { min-width: 64px; border-left: 0; border-bottom: 2px solid transparent; }
  .year-rail .year-button.active { border-bottom-color: var(--elite-orange); }
  .year-rail .month-button.active { border-bottom-color: var(--elite-blue); }
}
```

- [ ] **Step 5: Verify year/month navigation**

Run `pnpm build` in `website/`. Expected: exit 0. At desktop and tablet widths, only the active year expands 12 localized months. Year and month clicks reach the first matching article without expanding it, and `aria-current="date"` follows the visible year/month.

---

### Task 4: Make timeline and filter interactions accessible

**Files:**
- Modify: `website/src/components/timeline/Timeline.tsx:330-350,408-435,469-479`
- Modify: `website/src/components/context/ContextPanel.tsx:284-313`
- Modify: `website/src/styles/elite-hud.css`

- [ ] **Step 1: Expose category state**

Add to every category button in `Timeline.tsx` and `ContextPanel.tsx`:

```tsx
type="button"
aria-pressed={isActive}
```

For a category badge inside an article, use:

```tsx
type="button"
aria-pressed={activeCategories?.has(art.category || 'galnet') ?? true}
```

- [ ] **Step 2: Replace the clickable article div with a native button**

Replace the clickable preview wrapper at `Timeline.tsx:473` with this structure, preserving the existing date, title, and preview children:

```tsx
<button
  type="button"
  className="timeline-expand"
  aria-expanded={isSelected}
  aria-controls={`article-detail-${art.uuid}`}
  onClick={(e) => handleHeaderClick(e, art)}
>
  <div className="timeline-date">{art.date}</div>
  <div className="timeline-title">{titleText}</div>
  {!isSelected && previewText && (
    <span className="timeline-preview ai-content">{previewText}</span>
  )}
</button>
```

Add to the expanded detail container:

```tsx
id={`article-detail-${art.uuid}`}
```

- [ ] **Step 3: Add button and wrapping styles**

Append to `elite-hud.css`:

```css
.timeline-expand {
  display: block;
  width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.timeline-expand .timeline-preview { display: -webkit-box; }
.mobile-filter-bar > div { flex-wrap: wrap; }
.mobile-filter-bar button,
.holo-panel button[aria-pressed] { min-height: 44px; }
```

- [ ] **Step 4: Respect reduced motion**

Add near the other Timeline helpers:

```tsx
function archiveScrollBehavior(): ScrollBehavior {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
}
```

Replace each `behavior: 'smooth'` in `Timeline.tsx` with:

```tsx
behavior: archiveScrollBehavior()
```

- [ ] **Step 5: Verify keyboard and filter behavior**

Run `pnpm build` in `website/`. Expected: exit 0. Tab to an article and activate it with Enter and Space. Expected: `aria-expanded` changes and the correct detail region opens. Toggle every filter. Expected: visible and `aria-pressed` states match, and the final active category cannot be disabled.

---

### Task 5: Add mobile navigation and a native context sheet

**Files:**
- Create: `website/src/components/context/ContextSheet.tsx`
- Create: `website/src/components/navigation/MobileNavigation.tsx`
- Modify: `website/src/components/AppShell.tsx`
- Modify: `website/src/styles/elite-hud.css`

- [ ] **Step 1: Create ContextSheet**

Create `ContextSheet.tsx`:

```tsx
import { useEffect, useRef, useState } from 'react';

interface Props {
  open: boolean;
  onClose: () => void;
  label: string;
  closeLabel: string;
  children: React.ReactNode;
}

export default function ContextSheet({ open, onClose, label, closeLabel, children }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [isSheet, setIsSheet] = useState(false);

  useEffect(() => {
    const media = window.matchMedia('(max-width: 1099px)');
    const sync = () => setIsSheet(media.matches);
    sync();
    media.addEventListener('change', sync);
    return () => media.removeEventListener('change', sync);
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isSheet && open && !dialog.open) dialog.showModal();
    if ((!isSheet || !open) && dialog.open) dialog.close();
  }, [isSheet, open]);

  if (!isSheet) return children;

  return (
    <dialog ref={dialogRef} className="context-sheet" aria-label={label} onCancel={(e) => { e.preventDefault(); onClose(); }}>
      <div className="context-sheet-head">
        <strong>{label}</strong>
        <button type="button" className="hud-search-btn" onClick={onClose}>{closeLabel}</button>
      </div>
      {children}
    </dialog>
  );
}
```

Add `.sr-only { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0,0,0,0); white-space:nowrap; border:0; }` globally. Add `close: 'Close'` and `archiveLabel: 'Archive'` to the EN dictionary, plus `close: 'Schließen'` and `archiveLabel: 'Archiv'` to the DE dictionary.

- [ ] **Step 2: Create MobileNavigation**

Create `MobileNavigation.tsx`:

```tsx
interface Props {
  archiveLabel: string;
  searchLabel: string;
  contextLabel: string;
  onArchive: () => void;
  onSearch: () => void;
  onContext: () => void;
}

function Icon({ path }: { path: string }) {
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d={path} /></svg>;
}

export default function MobileNavigation({ archiveLabel, searchLabel, contextLabel, onArchive, onSearch, onContext }: Props) {
  return (
    <nav className="mobile-navigation" aria-label={archiveLabel}>
      <button type="button" aria-current="page" onClick={onArchive}><Icon path="M4 5h16v14H4zM8 9h8M8 13h5" />{archiveLabel}</button>
      <button type="button" onClick={onSearch}><Icon path="M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13M16 16l5 5" />{searchLabel}</button>
      <button type="button" onClick={onContext}><Icon path="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" />{contextLabel}</button>
    </nav>
  );
}
```

- [ ] **Step 3: Wire state and events in AppShell**

Add:

```tsx
const [contextOpen, setContextOpen] = useState(false);
```

Import `ContextSheet` and `MobileNavigation`. Replace the existing `<ContextPanel ... />` with:

```tsx
<ContextSheet open={contextOpen} onClose={() => setContextOpen(false)} label={t('contextTitle')} closeLabel={t('close')}>
  <ContextPanel
    currentDate={currentDate}
    entities={entities}
    arcs={arcs}
    visibleArticles={visibleArticles}
    activeCategories={activeCategories}
    onToggleCategory={handleToggleCategory}
    articleCounts={{
      galnet: articles.filter((a) => (a.category || 'galnet') === 'galnet').length,
      chronicle: articles.filter((a) => a.category === 'chronicle').length,
      cmdrLog: articles.filter((a) => a.category === 'cmdr-log').length,
    }}
  />
</ContextSheet>
```

`ContextSheet` only changes how the contextual content is presented. Keep year/month navigation in `YearNavigation`; `ContextPanel` receives no date-navigation props and renders no Jump to Date panel.

After `</main>`, render:

```tsx
<MobileNavigation
  archiveLabel={t('archiveLabel')}
  searchLabel={t('search')}
  contextLabel={t('contextTitle')}
  onArchive={() => setContextOpen(false)}
  onSearch={() => setSearchOpen(true)}
  onContext={() => setContextOpen(true)}
/>
```

- [ ] **Step 4: Add sheet and mobile navigation CSS**

Append to `elite-hud.css`:

```css
.context-sheet {
  width: min(360px, 92vw);
  max-width: none;
  height: 100dvh;
  max-height: none;
  margin: 0 0 0 auto;
  padding: 0;
  border: 0;
  border-left: 1px solid var(--border-default);
  background: var(--bg-panel);
  color: var(--text-primary);
}
.context-sheet::backdrop { background: rgba(0,0,0,.65); }
.context-sheet-head { display: flex; align-items: center; justify-content: space-between; padding: 12px; }
.mobile-navigation { display: none; }

@media (max-width: 1099px) {
  .context-sheet .context-pane { display: block; height: calc(100dvh - 68px); }
}

@media (max-width: 767px) {
  .mobile-navigation {
    position: fixed;
    z-index: 100;
    left: 0;
    right: 0;
    bottom: 0;
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    min-height: var(--mobile-nav-height);
    padding-bottom: env(safe-area-inset-bottom);
    border-top: 1px solid var(--border-default);
    background: var(--bg-panel);
  }
  .mobile-navigation button { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:4px; min-height: 44px; border: 0; background: transparent; color: var(--text-secondary); }
  .mobile-navigation button[aria-current="page"] { color: var(--elite-orange); }
  .timeline-pane { padding-bottom: calc(var(--mobile-nav-height) + 52px); }
  .audio-player-bar { bottom: var(--mobile-nav-height); }
}

@media (min-width: 1100px) {
  .context-sheet { display: none; }
}
```

- [ ] **Step 5: Verify context on all widths**

Run `pnpm build` in `website/`. Expected: exit 0. At 390, 768, and 1440 px, open and close Context. Expected: desktop keeps the normal right column; smaller widths use a modal sheet, Escape closes it, and focus returns to the Kontext button.

---

### Task 6: Convert search into an accessible native dialog

**Files:**
- Modify: `website/src/components/hud/CommandConsole.tsx`
- Modify: `website/src/components/hud/SearchIsland.tsx`
- Modify: `website/src/styles/elite-hud.css`

- [ ] **Step 1: Use dialog semantics and focus management**

Add `const dialogRef = useRef<HTMLDialogElement>(null);` and this effect:

```tsx
useEffect(() => {
  const dialog = dialogRef.current;
  if (!dialog) return;
  dialog.showModal();
  return () => { if (dialog.open) dialog.close(); };
}, []);
```

Replace the outer `<div className="search-overlay">` and `<div className="search-modal">` opening tags with:

```tsx
<dialog
  ref={dialogRef}
  className="search-modal"
  aria-label={t('searchTitle')}
  onCancel={(e) => { e.preventDefault(); onClose(); }}
  onClick={(e) => { if (e.target === dialogRef.current) onClose(); }}
>
```

Replace their two closing `</div>` tags with `</dialog>`. Replace the search input row with:

```tsx
<div className="search-input-wrap">
  <label className="sr-only" htmlFor="archive-search">{t('search')}</label>
  <input
    id="archive-search"
    ref={inputRef}
    className="search-input"
    aria-label={t('search')}
    aria-controls="search-results"
    aria-activedescendant={results[selectedIdx] ? `search-result-${selectedIdx}` : undefined}
    placeholder={aiMode ? t('searchPlaceholderAi') : t('searchPlaceholderRaw')}
    value={query}
    onChange={(e) => setQuery(e.target.value)}
  />
  <button type="button" className="hud-search-btn" onClick={onClose}>{t('close')}</button>
</div>
```

Change the results container opening tag to `<div className="search-results" id="search-results" role="listbox">`; its empty state and result mapping remain in that container.

- [ ] **Step 2: Convert search results to buttons**

Replace each clickable result `div` with:

```tsx
<button
  type="button"
  id={`search-result-${i}`}
  role="option"
  aria-selected={i === selectedIdx}
  key={`${item.type}-${item.id}`}
  className={`search-result ${i === selectedIdx ? 'selected' : ''}`}
  onMouseEnter={() => setSelectedIdx(i)}
  onClick={() => handleSelect(item)}
>
  <span
    className="search-result-type"
    style={{ borderColor: typeColors[item.type] || 'var(--border-glow)', color: typeColors[item.type] || 'var(--text-dim)' }}
  >
    {t(typeLabelKeys[item.type] || 'typeArticle')}
  </span>
  <span style={{ minWidth: 0 }}>
    <span className="search-result-title">{item.title}</span>
    {item.desc && <span className="search-result-desc">{item.desc}</span>}
    {item.date && <span className="search-result-date">{item.date}</span>}
  </span>
</button>
```

- [ ] **Step 3: Style the native dialog and result buttons**

Append to `elite-hud.css`:

```css
.search-modal {
  width: min(700px, 92vw);
  max-width: none;
  max-height: 80dvh;
  margin: 10dvh auto auto;
  padding: 0;
  border: 1px solid var(--border-glow);
  background: var(--bg-panel);
  color: var(--text-primary);
}
.search-modal::backdrop { background: rgba(0,0,0,.72); backdrop-filter: blur(4px); }
.search-result { width: 100%; border: 0; background: transparent; color: inherit; font: inherit; text-align: left; }
.search-result.selected { background: var(--bg-elevated); }
.search-result-title, .search-result-desc, .search-result-date { display: block; }
.search-result-date { margin-top: 2px; color: var(--text-dim); font: 11px var(--font-mono); }
@media (max-width: 767px) {
  .search-modal { width: 100vw; height: 100dvh; max-height: none; margin: 0; }
}
```

- [ ] **Step 4: Support the shared search event in SearchIsland**

Replace the existing keyboard effect with:

```tsx
useEffect(() => {
  const onKey = (e: KeyboardEvent) => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
      e.preventDefault();
      openSearch();
    }
  };
  const onOpen = () => openSearch();
  window.addEventListener('keydown', onKey);
  window.addEventListener('galnet-open-search', onOpen);
  return () => {
    window.removeEventListener('keydown', onKey);
    window.removeEventListener('galnet-open-search', onOpen);
  };
}, [openSearch]);

- [ ] **Step 5: Verify search**

Run `pnpm build` in `website/`. Expected: exit 0. Open search by button and Ctrl/Cmd+K, navigate results with arrows and Enter, close with Escape and the close button. Expected: one modal dialog, visible focus, result `aria-selected`, and focus restored to the trigger.

---

### Task 7: Lazy-load search and add recoverable loading states

**Files:**
- Create: `website/src/components/StateMessage.tsx`
- Modify: `website/src/components/AppShell.tsx:64-107,240-245,278-293`
- Modify: `website/src/components/hud/CommandConsole.tsx`
- Modify: `website/src/i18n/dict.ts`

- [ ] **Step 1: Create the shared state component**

Create `StateMessage.tsx`:

```tsx
interface Props { title: string; body?: string; actionLabel?: string; onAction?: () => void; skeleton?: boolean }
export default function StateMessage({ title, body, actionLabel, onAction, skeleton = false }: Props) {
  if (skeleton) {
    return (
      <div className="archive-skeleton" role="status" aria-label={title}>
        {[0, 1, 2, 3].map((item) => <div className="skeleton-row" key={item}><span /><span /><span /></div>)}
      </div>
    );
  }
  return (
    <div className="state-message" role={onAction ? 'alert' : 'status'}>
      <strong>{title}</strong>
      {body && <p>{body}</p>}
      {actionLabel && onAction && <button type="button" className="hud-search-btn" onClick={onAction}>{actionLabel}</button>}
    </div>
  );
}
```

Add `.state-message { display:grid; place-items:center; gap:12px; min-height:40vh; padding:24px; text-align:center; }` and the following skeleton styles to the stylesheet:

```css
.archive-skeleton { display: grid; gap: 12px; padding: 20px; }
.skeleton-row { display: grid; grid-template-columns: 90px 1fr 120px; gap: 16px; min-height: 88px; padding: 16px; background: var(--bg-panel); }
.skeleton-row span { display: block; height: 14px; background: var(--bg-elevated); }
.skeleton-row span:nth-child(2) { height: 36px; }
``` Import `StateMessage` with `import StateMessage from './StateMessage';` in `AppShell.tsx` and `import StateMessage from '../StateMessage';` in `CommandConsole.tsx`. Add these EN dictionary entries:

```ts
loadError: 'Archive could not be loaded',
loadErrorBody: 'Check your connection and try again.',
retry: 'Retry',
searchLoading: 'Loading search index…',
searchError: 'Search could not be loaded',
```

Add these DE entries:

```ts
loadError: 'Archiv konnte nicht geladen werden',
loadErrorBody: 'Prüfe deine Verbindung und versuche es erneut.',
retry: 'Erneut versuchen',
searchLoading: 'Suchindex wird geladen…',
searchError: 'Suche konnte nicht geladen werden',
```

Task 5 already defines `close` and `archiveLabel` in both languages.

- [ ] **Step 2: Load only metadata initially**

Replace the current render-time `cacheBuster` calculation with a stable value:

```tsx
const cacheBuster = useMemo(() => (
  typeof window !== 'undefined' && (window as any).GALNET_BUILD
    ? `?v=${encodeURIComponent((window as any).GALNET_BUILD)}`
    : `?t=${Date.now()}`
), []);
```

Replace the initial `Promise.all` with a metadata-only request and error states:

```tsx
const [loadError, setLoadError] = useState(false);
const [searchStatus, setSearchStatus] = useState<'idle' | 'loading' | 'ready' | 'error'>('idle');

const loadArchive = useCallback(() => {
  setLoading(true);
  setLoadError(false);
  fetch(`${BASE}/data/galnet-meta.json${cacheBuster}`)
    .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
    .then((meta) => {
      setArticles(meta.articles);
      setEntities(meta.entities);
      setArcs(meta.arcs);
      setLoading(false);
    })
    .catch(() => { setLoadError(true); setLoading(false); });
}, [cacheBuster]);

useEffect(() => { loadArchive(); }, [loadArchive]);
```

- [ ] **Step 3: Load search data when search opens**

Add:

```tsx
const loadSearch = useCallback(() => {
  setSearchStatus('loading');
  fetch(`${BASE}/data/search-index.json${cacheBuster}`)
    .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
    .then((data) => { setSearchIndex(data); setSearchStatus('ready'); })
    .catch(() => setSearchStatus('error'));
}, [cacheBuster]);

useEffect(() => {
  if (searchOpen && searchStatus === 'idle') loadSearch();
}, [searchOpen, searchStatus, loadSearch]);
```

Pass these props to `CommandConsole`:

```tsx
loading={searchStatus === 'loading'}
error={searchStatus === 'error'}
onRetry={loadSearch}
```

Extend `CommandConsoleProps` with `loading: boolean`, `error: boolean`, and `onRetry: () => void`; add those three names to the component's destructured parameters. Render the following above the existing result list:

```tsx
{loading && <StateMessage title={t('searchLoading')} />}
{error && <StateMessage title={t('searchError')} body={t('loadErrorBody')} actionLabel={t('retry')} onAction={onRetry} />}
```

Render the previous no-results message only when `!loading && !error && results.length === 0 && query.trim()`.

Update `SearchIsland` with the same recoverable states. Add `const [searchError, setSearchError] = useState(false);`, change the loader signature to `const load = useCallback(async (force = false) => {`, and replace its guard and catch/finally behavior with:

```tsx
if (loaded && !force) return;
setSearchError(false);
try {
  const [searchData, entityData] = await Promise.all([
    fetch(`${baseUrl}/data/search-index.json`).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); }),
    fetch(`${baseUrl}/data/entities-index.json`).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); }),
  ]);
  setSearchIndex(searchData);
  const ents: EntityMap = {};
  const arcsMap: ArcMap = {};
  for (const item of entityData as { id: string; name: string; type: string }[]) {
    if (item.type === 'arc') arcsMap[item.id] = item;
    else ents[item.id] = item;
  }
  setEntities(ents);
  setArcs(arcsMap);
} catch {
  setSearchError(true);
}
setLoaded(true);
```

Pass `loading={open && !loaded}`, `error={searchError}`, and `onRetry={() => load(true)}` to the `CommandConsole` in `SearchIsland`.

- [ ] **Step 4: Render loading and error states**

Replace the existing loading branch with `if (loading) return <StateMessage title={t('loadingArchive')} skeleton />;`, then add before the normal return:

```tsx
if (loadError) {
  return <StateMessage title={t('loadError')} body={t('loadErrorBody')} actionLabel={t('retry')} onAction={loadArchive} />;
}
```

- [ ] **Step 5: Verify cold loads and failures**

Run `pnpm build` in `website/`. Expected: exit 0. In browser network inspection, reload the archive. Expected: no search-index request before search opens. Open search. Expected: exactly one search-index request. Block the metadata request once. Expected: the localized error and retry button appear; a successful retry renders the archive.

---

### Task 8: Finish state feedback, locale links, scrolling performance, and graph access

**Files:**
- Modify: `website/src/components/audio/AudioPlayer.tsx`
- Modify: `website/src/components/ThemeToggle.astro`
- Modify: `website/src/components/AiModeToggle.astro`
- Modify: `website/src/components/timeline/Timeline.tsx:48-62,101-133,274-328`
- Modify: `website/src/components/graph/EntityGraph.tsx`
- Modify: `website/src/i18n/dict.ts`

- [ ] **Step 1: Add accessible audio and toggle states**

Set the audio button label and size:

```tsx
aria-label={isPlaying ? t('pause') : t('play')}
```

When audio fails, render this retry button beside the player controls:

```tsx
{error && !isLoading && (
  <button
    type="button"
    className="hud-search-btn"
    onClick={() => { clearLoadTimeout(); setError(false); void togglePlay(); }}
  >
    {t('retry')}
  </button>
)}
```

Add `aria-live="polite"` to `.audio-time`. Add `aria-pressed` to theme and AI buttons and update it in their existing `updateIcon()` / `update()` functions:

```js
btn.setAttribute('aria-pressed', String(theme === 'light'));
btn.setAttribute('aria-pressed', String(mode === 'on'));
```

Use each attribute only in its corresponding component.

- [ ] **Step 2: Preserve locale in copied article links**

Inside `CopyLinkButton`, obtain `lang` from `useLanguage()` alongside `t` and replace the URL with:

```tsx
const localeBase = lang === 'de' ? `${baseUrl}/de` : baseUrl;
const url = `${window.location.origin}${localeBase}/?article=${uuid}`;
```

Apply the same locale base in `Timeline.tsx` and `ContextPanel.tsx`:

```tsx
const basePath = (import.meta.env.BASE_URL || '').replace(/\/$/, '');
const baseUrl = lang === 'de' ? `${basePath}/de` : basePath;
```

In `CommandConsole.tsx`, change `useLanguage()` to expose `lang` and use that same `baseUrl` calculation for article, entity, and arc result paths. In `EntityPage.astro`, `ArcPage.astro`, and `MapPage.astro`, pass `baseUrl={pageBase}` to every `EntityGraph`.

- [ ] **Step 3: Replace per-item findIndex and unthrottled scroll writes**

Create the index map with `useMemo`:

```tsx
const articleIndexByUuid = useMemo(() => {
  const map = new Map<string, number>();
  articles.forEach((article, index) => map.set(article.uuid, index));
  return map;
}, [articles]);
```

Inside the center-date loop, replace:

```tsx
idx: articles.findIndex((a) => a.uuid === uuid)
```

with:

```tsx
idx: articleIndexByUuid.get(uuid) ?? 0
```

Wrap the scroll handler with a `requestAnimationFrame` guard:

```tsx
let frame = 0;
const onScroll = () => {
  if (frame) return;
  frame = requestAnimationFrame(() => { frame = 0; update(); });
};
el.addEventListener('scroll', onScroll, { passive: true });
update();
return () => {
  el.removeEventListener('scroll', onScroll);
  if (frame) cancelAnimationFrame(frame);
};
```

Add `articleIndexByUuid` to the effect dependency list.

- [ ] **Step 4: Add the graph list alternative**

Add `graphListLabel: 'Accessible entity list'` and `graphListSummary: 'Open an entity or arc profile. Mention counts are shown in parentheses.'` to EN. Add `graphListLabel: 'Barrierefreie Entitätenliste'` and `graphListSummary: 'Öffne ein Entitäts- oder Arc-Profil. Erwähnungen stehen in Klammern.'` to DE. Immediately after the interactive graph wrapper, render:

```tsx
<details className="graph-list-alternative">
  <summary>{t('graphListLabel')}</summary>
  <p>{t('graphListSummary')}</p>
  <ul>
    {graphData.nodes.map((node) => (
      <li key={node.id}>
        <a href={node.type === 'arc' ? `${baseUrl}/arc/${node.id}/` : `${baseUrl}/entity/${node.id}/`}>
          {node.name} ({node.mentions})
        </a>
      </li>
    ))}
  </ul>
</details>
```

Add:

```css
.graph-list-alternative { padding: 12px 20px 20px; }
.graph-list-alternative summary { min-height: 44px; cursor: pointer; }
.graph-list-alternative ul { max-height: 320px; overflow-y: auto; padding: 0; list-style: none; }
.graph-list-alternative a { display: flex; align-items: center; min-height: 44px; color: var(--elite-blue); overflow-wrap: anywhere; }
```

- [ ] **Step 5: Preserve archive state across navigation**

In `AppShell`, add:

```tsx
const [restoredScrollTop, setRestoredScrollTop] = useState(0);

useEffect(() => {
  if (!articles.length) return;
  try {
    const saved = JSON.parse(sessionStorage.getItem('galnet-archive-ui') || 'null');
    if (!saved) return;
    if (Array.isArray(saved.categories) && saved.categories.length) setActiveCategories(new Set(saved.categories));
    if (saved.selectedUuid) {
      const selected = articles.find((article) => article.uuid === saved.selectedUuid);
      if (selected) setSelectedArticle(selected);
    }
    if (Number.isFinite(saved.scrollTop)) setRestoredScrollTop(saved.scrollTop);
  } catch {
    sessionStorage.removeItem('galnet-archive-ui');
  }
}, [articles]);

useEffect(() => {
  try {
    sessionStorage.setItem('galnet-archive-ui', JSON.stringify({
      categories: [...activeCategories],
      selectedUuid: selectedArticle?.uuid || null,
      scrollTop,
    }));
  } catch {
    // State restoration is optional when storage is unavailable.
  }
}, [activeCategories, selectedArticle, scrollTop]);
```

Pass `restoreScrollTop={restoredScrollTop}` to `Timeline` and add `restoreScrollTop?: number` to `TimelineProps`. After the selected-article scrolling effects, add:

```tsx
useEffect(() => {
  if (!restoreScrollTop || !containerRef.current) return;
  let inner = 0;
  const outer = requestAnimationFrame(() => {
    inner = requestAnimationFrame(() => containerRef.current?.scrollTo({ top: restoreScrollTop, behavior: 'auto' }));
  });
  return () => { cancelAnimationFrame(outer); if (inner) cancelAnimationFrame(inner); };
}, [restoreScrollTop]);
```

- [ ] **Step 6: Remove emoji controls and use consistent labels/SVGs**

In both category-button definitions, delete the `icon` properties and remove `{f.icon} ` from the rendered button text. Change the EN dictionary values to `badgeOfficial: 'Official'`, `badgeChronicle: 'Chronicle'`, `badgeCmdrLog: 'CMDR Log'`, and `link: 'Link'`; use `Offiziell`, `Chronik`, `CMDR-Log`, and `Link` for DE. Remove `▶` from `PlayAudioButton`. In `EntityPage.astro` and `ArcPage.astro`, replace system `◈` with `S`, body `●` with `B`, and region `▩` with `R`. Extend `entityTypeLabel` in `ContextPanel.tsx` to `{ person: 'P', faction: 'F', location: 'L', technology: 'T', system: 'S', station: 'S', body: 'B', region: 'R' }`.

Render the audio button with text instead of Unicode symbols:

```tsx
{isLoading ? t('loading') : isPlaying ? t('pause') : t('play')}
```

Add `.audio-play-btn { width:auto; min-width:44px; padding:0 10px; border-radius:2px; }`.

Replace the ThemeToggle icon span with a static inline SVG and keep the state in `aria-pressed`:

```astro
<span class="theme-icon" aria-hidden="true">
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"></path></svg>
</span>
```

Remove `icon.textContent` assignments and the now-unused `icon` variable from ThemeToggle. Apply the same static-SVG pattern to AiModeToggle using this path and remove both dynamic emoji assignments:

```astro
<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="m12 3 1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6Z"></path><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8Z"></path></svg>
```

- [ ] **Step 7: Verify these behaviors**

Run `pnpm build` in `website/`. Expected: exit 0. Verify audio Play/Pause names and retry, theme/AI `aria-pressed`, DE copied links, graph links by keyboard, and smooth scrolling disabled under reduced motion. Profile one scroll interaction. Expected: no `findIndex` inside the center-date loop and at most one scheduled update per animation frame.

---

### Task 9: End-to-end verification of the delivered design

**Files:**
- Verify all modified files
- Temporary verification only: `/tmp/ed-lore-flight-deck-check.mjs`

- [ ] **Step 1: Run the production build**

Run `pnpm build` in `website/`. Expected: exit 0 with the same route classes as the baseline and no Astro/React errors.

- [ ] **Step 2: Check the actual layouts**

Start `pnpm dev --host 127.0.0.1` in `website/`. For EN and DE, light and dark, inspect `/ed-lore/`, `/ed-lore/chronicles/`, one entity page, one arc page, and `/ed-lore/map/` at 390, 768, 1024, and 1440 px. Expected: `document.documentElement.scrollWidth <= innerWidth`, no clipped header action, and the specified desktop/tablet/mobile navigation model.

- [ ] **Step 3: Exercise real browser interactions**

Using Firefox WebDriver BiDi pointer actions with explicit `origin: 'viewport'`, verify:
- every visible language-switch area toggles the route and `aria-checked`;
- year buttons scroll to the correct first article;
- filters expose matching `aria-pressed` states;
- article buttons expose matching `aria-expanded` states;
- search opens, returns results, and closes;
- context opens as a sheet below 1100 px and closes with its button;
- audio Play/Pause and retry update their accessible labels;
- copied links contain `/de/` in DE mode.

- [ ] **Step 4: Verify keyboard semantics in a normal browser**

With native browser keyboard input, verify Tab, Shift+Tab, Enter, Space, arrows, and Escape across article buttons, filters, search, context sheet, audio, language switch, view menu, and graph list. Expected: logical focus order, visible focus, no keyboard trap, and focus restoration after dialogs. Do not rely on BiDi to synthesize native button activation; its limitation was already established.

- [ ] **Step 5: Verify reduced motion and failures**

Enable reduced motion at operating-system/browser level. Expected: instant article scrolling and no decorative transitions. Block metadata and search requests separately. Expected: localized error messages and successful retries.

- [ ] **Step 6: Inspect the final workspace**

Run `git diff --check` and `git status --short`. Expected: only intended source/spec/plan changes. Remove temporary screenshots or logs created inside the repository; keep `/tmp` verification scripts outside the deliverable.
