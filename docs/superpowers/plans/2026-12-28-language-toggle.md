# Language Toggle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the two-language links with one fully clickable, keyboard-accessible EN/DE switch.

**Architecture:** Keep the existing Astro component and counterpart-route logic. Replace only its markup, styling, and click handling with a native button using switch semantics.

**Tech Stack:** Astro 6, inline browser JavaScript, scoped CSS.

---

### Task 1: Accessible language switch

**Files:**
- Modify: `website/src/components/i18n/LanguageToggle.astro`
- Reference: `docs/superpowers/specs/2026-12-28-language-toggle-design.md`
- Verify: `website/package.json`

- [ ] **Step 1: Establish the current verification baseline**

Run `pnpm build` in `website/` before editing. Expected: the existing Astro production build completes successfully; if it fails, record the pre-existing failure before continuing.

- [ ] **Step 2: Replace the component with the switch implementation**

Replace the complete contents of `website/src/components/i18n/LanguageToggle.astro` with:

```astro
---
import { t, type Lang } from '../../i18n/dict';

interface Props {
  lang?: Lang;
}

const { lang = 'en' } = Astro.props;
const base = (import.meta.env.BASE_URL || '').replace(/\/$/, '');
---

<button
  type="button"
  class="lang-toggle hud-search-btn"
  role="switch"
  aria-checked={lang === 'de'}
  aria-label={t(lang, 'langToggleLabel')}
  data-lang-toggle
>
  <span class="lang-thumb" aria-hidden="true"></span>
  <span class="lang-option" data-lang-option="en" aria-hidden="true">EN</span>
  <span class="lang-option" data-lang-option="de" aria-hidden="true">DE</span>
</button>

<style>
  .lang-toggle {
    position: relative;
    isolation: isolate;
    display: inline-grid;
    grid-template-columns: repeat(2, 1fr);
    align-items: center;
    width: 80px;
    min-width: 80px;
    height: 44px;
    padding: 3px;
    user-select: none;
    touch-action: manipulation;
  }

  .lang-thumb {
    position: absolute;
    z-index: 0;
    top: 3px;
    left: 3px;
    width: calc(50% - 3px);
    height: calc(100% - 6px);
    background: var(--bg-hover);
    border: 1px solid var(--elite-orange-dim);
    transition: transform 0.18s ease-out, background 0.18s ease-out;
    pointer-events: none;
  }

  .lang-toggle.is-de .lang-thumb {
    transform: translateX(100%);
  }

  .lang-option {
    position: relative;
    z-index: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    height: 100%;
    color: var(--text-secondary);
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 400;
    line-height: 1;
    transition: color 0.15s ease-out;
    pointer-events: none;
  }

  .lang-toggle[aria-checked="false"] [data-lang-option="en"],
  .lang-toggle[aria-checked="true"] [data-lang-option="de"] {
    color: var(--elite-orange);
    font-weight: 700;
  }

  .lang-toggle:hover {
    border-color: var(--elite-orange);
    box-shadow: var(--glow-orange);
  }

  .lang-toggle:focus-visible {
    outline: 2px solid var(--elite-blue);
    outline-offset: 3px;
  }

  .lang-toggle:active {
    background: var(--bg-hover);
  }

  @media (max-width: 900px) {
    .lang-toggle {
      width: 72px;
      min-width: 72px;
      height: 44px;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .lang-thumb,
    .lang-option {
      transition: none;
    }
  }
</style>

<script is:inline define:vars={{ base }}>
  (function() {
    var root = document.documentElement;
    var toggles = document.querySelectorAll('[data-lang-toggle]');

    function currentLang() {
      return root.getAttribute('data-lang') === 'de' ? 'de' : 'en';
    }

    function paint() {
      var isDe = currentLang() === 'de';
      toggles.forEach(function(toggle) {
        toggle.classList.toggle('is-de', isDe);
        toggle.setAttribute('aria-checked', String(isDe));
      });
    }

    function counterpartPath(target) {
      var path = window.location.pathname;
      var dePrefix = base + '/de';
      var inDe = path === dePrefix || path.indexOf(dePrefix + '/') === 0;
      if (inDe) {
        if (target === 'de') return '';
        var rest = path.slice(dePrefix.length);
        return base + (rest === '' ? '/' : rest);
      }
      if (target === 'en') return '';
      var tail = path.slice(base.length);
      if (tail === '' || tail === '/') return base + '/de/';
      return base + '/de' + tail;
    }

    toggles.forEach(function(toggle) {
      toggle.addEventListener('click', function() {
        var target = currentLang() === 'de' ? 'en' : 'de';
        try { localStorage.setItem('galnet-lang', target); } catch (err) {}
        root.setAttribute('data-lang', target);
        root.setAttribute('lang', target);
        window.dispatchEvent(new CustomEvent('galnet-lang-change', { detail: { lang: target } }));
        paint();
        var url = counterpartPath(target);
        if (url && url !== window.location.pathname) window.location.href = url;
      });
    });

    paint();
  })();
</script>
```

- [ ] **Step 3: Verify the production build**

Run `pnpm build` in `website/`. Expected: Astro completes all static pages without TypeScript, template, or CSS errors.

- [ ] **Step 4: Exercise the switch in the running site**

With `pnpm dev --host 127.0.0.1` running in `website/`, open `http://127.0.0.1:4321/ed-lore/` and `http://127.0.0.1:4321/ed-lore/de/chronicles/` in a browser. Verify:
- Clicking EN, DE, the thumb, and padding all toggle to the opposite language.
- `/ed-lore/` maps to `/ed-lore/de/` and `/ed-lore/de/chronicles/` maps to `/ed-lore/chronicles/`.
- Enter and Space activate the native button; `aria-checked` tracks the visible language.
- Focus is visible, the thumb respects reduced motion, and the control is fully visible at 390 px and 1440 px.

- [ ] **Step 5: Inspect the final workspace**

Run `git status --short`. Expected: only the requested component, design/plan documents, and pre-existing intended changes are listed; remove generated verification artifacts that are not deliverables.
