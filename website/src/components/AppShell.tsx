import { useState, useCallback, useMemo, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import Timeline from './timeline/Timeline';
import YearNavigation from './timeline/YearNavigation';
import ContextPanel from './context/ContextPanel';
import ContextSheet from './context/ContextSheet';
import MobileNavigation from './navigation/MobileNavigation';
import CommandConsole from './hud/CommandConsole';
import StateMessage from './StateMessage';
import AudioPlayer from './audio/AudioPlayer';
import { LanguageProvider, useLanguage } from '../i18n/LanguageContext';
import { TranslationsProvider } from '../i18n/TranslationsContext';

interface Article {
  uuid: string;
  title: string;
  date: string;
  arc_id: string | null;
  summary: string;
  player_impact: string;
  modern_impact: string;
  entities: string[];
  groups: string[];
  locations: string[];
  topics: string[];
  has_audio: boolean;
  audio_hash?: string;
  persons?: string[];
  technologies?: string[];
  category?: string;
  source_type?: string;
  author?: string;
  sources?: { name: string; url: string; type?: string; author?: string }[];
}

interface Entity {
  id: string;
  name: string;
  type: string;
  first_seen_date: string;
  last_seen_date: string;
  mention_count: number;
  related_entities?: { id: string; mentions: number; shared: number }[];
}

interface Arc {
  id: string;
  name: string;
  first_seen_date: string;
  last_seen_date: string;
  mention_count: number;
  key_entities: { id: string; mentions: number }[];
}

const BASE = (import.meta.env.BASE_URL || '/').replace(/\/$/, '');

export default function AppShell() {
  return (
    <LanguageProvider>
      <TranslationsProvider>
        <AppShellInner />
      </TranslationsProvider>
    </LanguageProvider>
  );
}

function AppShellInner() {
  const { lang, t } = useLanguage();
  const [articles, setArticles] = useState<Article[]>([]);
  const [entities, setEntities] = useState<Record<string, Entity>>({});
  const [arcs, setArcs] = useState<Record<string, Arc>>({});
  const [searchIndex, setSearchIndex] = useState<{ uuid: string; title: string; date: string; body_preview: string }[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [searchStatus, setSearchStatus] = useState<'idle' | 'loading' | 'ready' | 'error'>('idle');

  // Lazy body cache: null = not loaded, {} = loading started, {...} = loaded
  const [bodies, setBodies] = useState<Record<string, string> | null>(null);
  const bodiesLoading = useRef(false);
  const [bodiesError, setBodiesError] = useState(false);
  // Lazy German body cache, same pattern; fetched on demand in DE mode only
  const [bodiesDe, setBodiesDe] = useState<Record<string, string> | null>(null);
  const bodiesDeLoading = useRef(false);

  const [currentDate, setCurrentDate] = useState('3312-12-31');
  const [selectedArticle, setSelectedArticle] = useState<Article | null>(null);
  const [audioArticle, setAudioArticle] = useState<Article | null>(null);
  const scrollTop = useRef(0);
  const [restoredScrollTop, setRestoredScrollTop] = useState<number | null>(null);
  const [restorationReady, setRestorationReady] = useState(false);
  const viewportHeight = useRef(800);
  const [scrollToUuid, setScrollToUuid] = useState<string | null>(null);
  const [selectScrolledArticle, setSelectScrolledArticle] = useState(true);
  const [visibleUuids, setVisibleUuids] = useState<string[]>([]);
  const [searchOpen, setSearchOpen] = useState(false);
  const [contextOpen, setContextOpen] = useState(false);
  const openSearch = useCallback(() => {
    setContextOpen(false);
    setSearchOpen(true);
  }, []);
  const [audioPortalEl, setAudioPortalEl] = useState<HTMLElement | null>(null);
  const [activeCategories, setActiveCategories] = useState<Set<string>>(new Set(['galnet', 'chronicle', 'cmdr-log']));
  const explicitArticleDeepLink = useRef(false);
  const restoringCategories = useRef(false);
  const visibleUuidsRef = useRef<string[]>([]);
  const pendingVisibleUuids = useRef<string[]>([]);
  const pendingCenterDate = useRef('3312-12-31');
  const contextUpdateTimer = useRef<number | null>(null);
  const scrollPersistTimer = useRef<number | null>(null);
  const persistStateRef = useRef<() => void>(() => {});

  const cacheBuster = useMemo(() => (
    typeof window !== 'undefined' && (window as any).GALNET_BUILD
      ? `?v=${encodeURIComponent((window as any).GALNET_BUILD)}`
      : `?t=${Date.now()}`
  ), []);

  const loadArchive = useCallback(() => {
    setLoading(true);
    setLoadError(false);
    fetch(`${BASE}/data/galnet-meta.json${cacheBuster}`)
      .then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      })
      .then((meta) => {
        setArticles(meta.articles);
        setEntities(meta.entities);
        setArcs(meta.arcs);
        setLoading(false);
      })
      .catch(() => {
        setLoadError(true);
        setLoading(false);
      });
  }, [cacheBuster]);

  useEffect(() => {
    loadArchive();
  }, [loadArchive]);

  const loadSearch = useCallback(() => {
    setSearchStatus('loading');
    fetch(`${BASE}/data/search-index.json${cacheBuster}`)
      .then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      })
      .then((data) => {
        setSearchIndex(data);
        setSearchStatus('ready');
      })
      .catch(() => setSearchStatus('error'));
  }, [cacheBuster]);

  useEffect(() => {
    if (searchOpen && searchStatus === 'idle') loadSearch();
  }, [searchOpen, searchStatus, loadSearch]);

  const loadBodies = useCallback(() => {
    if (bodies !== null || bodiesLoading.current) return;
    bodiesLoading.current = true;
    setBodiesError(false);
    fetch(`${BASE}/data/galnet-bodies.json${cacheBuster}`)
      .then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      })
      .then((data) => setBodies(data))
      .catch(() => {
        bodiesLoading.current = false;
        setBodiesError(true);
      });
  }, [bodies]);

  // German article bodies; no-ops unless the active language is DE
  const loadBodiesDe = useCallback(() => {
    if (lang !== 'de') return;
    if (bodiesDe !== null || bodiesDeLoading.current) return;
    bodiesDeLoading.current = true;
    fetch(`${BASE}/data/galnet-bodies-de.json${cacheBuster}`)
      .then((r) => r.json())
      .then((data) => setBodiesDe(data))
      .catch((err) => {
        console.error('Failed to load German bodies:', err);
        bodiesDeLoading.current = false;
      });
  }, [bodiesDe, lang]);

  useEffect(() => {
    const hasDeepLink = new URLSearchParams(window.location.search).has('article');
    if (hasDeepLink) explicitArticleDeepLink.current = true;
    if (hasDeepLink || explicitArticleDeepLink.current) {
      setRestorationReady(true);
      return;
    }

    let saved;
    try {
      saved = JSON.parse(sessionStorage.getItem('galnet-archive-ui') || 'null');
    } catch {
      setRestorationReady(true);
      return;
    }
    if (!saved) {
      setRestorationReady(true);
      return;
    }
    if (!articles.length) return;

    if (Array.isArray(saved.categories) && saved.categories.length) {
      restoringCategories.current = true;
      setActiveCategories(new Set(saved.categories));
    }
    if (saved.selectedUuid) {
      const selected = articles.find((article) => article.uuid === saved.selectedUuid);
      if (selected) setSelectedArticle(selected);
    }
    if (Number.isFinite(saved.scrollTop)) setRestoredScrollTop(saved.scrollTop);
    else setRestorationReady(true);
  }, [articles]);

  const handleRestorationComplete = useCallback(() => {
    setRestorationReady(true);
  }, []);

  const cancelRestoration = useCallback(() => {
    setRestoredScrollTop(null);
    setRestorationReady(true);
  }, []);

  const persistState = useCallback(() => {
    if (!restorationReady || !articles.length) return;
    try {
      sessionStorage.setItem('galnet-archive-ui', JSON.stringify({
        categories: [...activeCategories],
        selectedUuid: selectedArticle?.uuid || null,
        scrollTop: scrollTop.current,
      }));
    } catch {
      // State restoration is optional when storage is unavailable.
    }
  }, [articles.length, activeCategories, selectedArticle, restorationReady]);
  persistStateRef.current = persistState;

  useEffect(() => {
    if (scrollPersistTimer.current !== null) {
      clearTimeout(scrollPersistTimer.current);
      scrollPersistTimer.current = null;
    }
    persistStateRef.current();
  }, [persistState]);

  useEffect(() => {
    const flush = () => {
      if (scrollPersistTimer.current !== null) {
        clearTimeout(scrollPersistTimer.current);
        scrollPersistTimer.current = null;
      }
      persistStateRef.current();
    };
    window.addEventListener('pagehide', flush);
    return () => {
      window.removeEventListener('pagehide', flush);
      if (scrollPersistTimer.current !== null) clearTimeout(scrollPersistTimer.current);
      scrollPersistTimer.current = null;
    };
  }, []);

  // Handle ?article=uuid query param on mount (for navigation from entity/arc pages)
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const targetUuid = params.get('article');
    if (targetUuid) {
      setSelectScrolledArticle(true);
      setScrollToUuid(targetUuid);
      window.history.replaceState({}, '', window.location.pathname);
    }
  }, []);

  // Toggle category in the active set
  const handleToggleCategory = useCallback((category: string) => {
    cancelRestoration();
    setActiveCategories((prev) => {
      const next = new Set(prev);
      if (next.has(category)) {
        // Don't allow unchecking the last one
        if (next.size > 1) {
          next.delete(category);
        }
      } else {
        next.add(category);
      }
      return next;
    });
  }, [cancelRestoration]);

  // Filter articles by active categories
  const filteredArticles = useMemo(() => {
    if (activeCategories.size === 3) return articles;
    return articles.filter((a) => activeCategories.has(a.category || 'galnet'));
  }, [articles, activeCategories]);

  // Newest first (descending)
  const sortedArticles = useMemo(() => {
    return [...filteredArticles].sort((a, b) => (b.date || '').localeCompare(a.date || ''));
  }, [filteredArticles]);

  // Extract all unique years from articles, sorted descending
  const allYears = useMemo(() => {
    const yearSet = new Set<string>();
    sortedArticles.forEach((a) => {
      const year = a.date?.split('-')[0];
      if (year) yearSet.add(year);
    });
    return Array.from(yearSet).sort((a, b) => b.localeCompare(a));
  }, [sortedArticles]);

  // Reset selected article when filter changes
  useEffect(() => {
    if (restoringCategories.current) {
      restoringCategories.current = false;
      return;
    }
    setSelectedArticle(null);
  }, [activeCategories]);

  const scheduleContextUpdate = useCallback(() => {
    if (contextUpdateTimer.current !== null) return;
    contextUpdateTimer.current = window.setTimeout(() => {
      contextUpdateTimer.current = null;
      setCurrentDate(pendingCenterDate.current);
      const next = pendingVisibleUuids.current;
      const previous = visibleUuidsRef.current;
      if (previous.length !== next.length || next.some((uuid, index) => uuid !== previous[index])) {
        visibleUuidsRef.current = next;
        setVisibleUuids(next);
      }
    }, 80);
  }, []);

  useEffect(() => () => {
    if (contextUpdateTimer.current !== null) clearTimeout(contextUpdateTimer.current);
  }, []);

  const handleCenterDateChange = useCallback((date: string) => {
    pendingCenterDate.current = date;
    scheduleContextUpdate();
  }, [scheduleContextUpdate]);

  const handleArticleSelect = useCallback((article: Article | null) => {
    cancelRestoration();
    setSelectedArticle(article);
  }, [cancelRestoration]);

  // Listen for audio play button clicks from timeline articles
  useEffect(() => {
    const handler = (e: CustomEvent<{ uuid: string; title: string }>) => {
      const art = articles.find((a) => a.uuid === e.detail.uuid);
      if (art) setAudioArticle(art);
    };
    window.addEventListener('galnet-audio-play', handler as EventListener);
    return () => window.removeEventListener('galnet-audio-play', handler as EventListener);
  }, [articles]);

  const handleScrollUpdate = useCallback((st: number, vh: number) => {
    scrollTop.current = st;
    viewportHeight.current = vh;
    if (scrollPersistTimer.current !== null) clearTimeout(scrollPersistTimer.current);
    scrollPersistTimer.current = window.setTimeout(() => {
      scrollPersistTimer.current = null;
      persistStateRef.current();
    }, 200);
  }, []);

  const handleVisibleArticlesChange = useCallback((uuids: string[]) => {
    pendingVisibleUuids.current = uuids;
    scheduleContextUpdate();
  }, [scheduleContextUpdate]);

  const handleArticleNavigate = useCallback((uuid: string) => {
    cancelRestoration();
    setSelectScrolledArticle(true);
    setScrollToUuid(uuid);
    setSearchOpen(false);
    setTimeout(() => setScrollToUuid(null), 1000);
  }, [cancelRestoration]);

  const handleYearSelect = useCallback((year: string) => {
    cancelRestoration();
    const idx = sortedArticles.findIndex((a) => a.date?.startsWith(year));
    if (idx !== -1) {
      const art = sortedArticles[idx];
      setSelectScrolledArticle(false);
      setScrollToUuid(art.uuid);
      setSelectedArticle(null);
      setTimeout(() => setScrollToUuid(null), 1000);
    }
  }, [sortedArticles, cancelRestoration]);

  const handleMonthSelect = useCallback((yearMonth: string) => {
    cancelRestoration();
    const idx = sortedArticles.findIndex((a) => a.date?.startsWith(yearMonth));
    if (idx !== -1) {
      const art = sortedArticles[idx];
      setSelectScrolledArticle(false);
      setScrollToUuid(art.uuid);
      setSelectedArticle(null);
      setTimeout(() => setScrollToUuid(null), 1000);
    }
  }, [sortedArticles, cancelRestoration]);

  useEffect(() => {
    setAudioPortalEl(document.getElementById('audio-portal'));
  }, []);

  // Listen for header search button click
  useEffect(() => {
    window.addEventListener('galnet-open-search', openSearch);
    return () => window.removeEventListener('galnet-open-search', openSearch);
  }, [openSearch]);

  // Keyboard: Cmd+K opens search, ESC closes it
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        openSearch();
      }
      if (e.key === 'Escape' && searchOpen) {
        e.preventDefault();
        setSearchOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [searchOpen, openSearch]);

  const visibleArticles = useMemo(() => {
    const uuidSet = new Set(visibleUuids);
    return sortedArticles
      .filter((a) => uuidSet.has(a.uuid))
      .map((a) => ({
        arc_id: a.arc_id,
        entities: a.entities,
        groups: a.groups,
        locations: a.locations,
        topics: a.topics,
        persons: a.persons || [],
        technologies: a.technologies || [],
      }));
  }, [sortedArticles, visibleUuids]);

  const articleCounts = useMemo(() => ({
    galnet: articles.filter((a) => (a.category || 'galnet') === 'galnet').length,
    chronicle: articles.filter((a) => a.category === 'chronicle').length,
    cmdrLog: articles.filter((a) => a.category === 'cmdr-log').length,
  }), [articles]);

  if (loading) return <StateMessage title={t('loadingArchive')} skeleton />;

  if (loadError) {
    return <StateMessage title={t('loadError')} body={t('loadErrorBody')} actionLabel={t('retry')} onAction={loadArchive} />;
  }

  return (
    <>
      <main id="main-content" className="main-layout">
        <YearNavigation years={allYears} currentDate={currentDate} onYearSelect={handleYearSelect} onMonthSelect={handleMonthSelect} label={t('jumpToYear')} />
        <Timeline
          articles={sortedArticles}
          bodies={bodies}
          bodiesError={bodiesError}
          onNeedBodies={loadBodies}
          onRetryBodies={loadBodies}
          bodiesDe={bodiesDe}
          onNeedBodiesDe={loadBodiesDe}
          onCenterDateChange={handleCenterDateChange}
          onArticleSelect={handleArticleSelect}
          selectedArticle={selectedArticle}
          onScrollUpdate={handleScrollUpdate}
          onVisibleArticlesChange={handleVisibleArticlesChange}
          scrollToUuid={scrollToUuid}
          selectScrolledArticle={selectScrolledArticle}
          restoreScrollTop={restoredScrollTop}
          onRestorationComplete={handleRestorationComplete}
          activeCategories={activeCategories}
          onToggleCategory={handleToggleCategory}
          articleCounts={articleCounts}
        />
        <ContextSheet open={contextOpen} onClose={() => setContextOpen(false)} label={t('contextTitle')} closeLabel={t('close')}>
          <ContextPanel
            currentDate={currentDate}
            entities={entities}
            arcs={arcs}
            visibleArticles={visibleArticles}
            activeCategories={activeCategories}
            onToggleCategory={handleToggleCategory}
            articleCounts={articleCounts}
          />
        </ContextSheet>
      </main>
      <MobileNavigation
        archiveLabel={t('archiveLabel')}
        searchLabel={t('search')}
        contextLabel={t('contextTitle')}
        contextOpen={contextOpen}
        onArchive={() => setContextOpen(false)}
        onSearch={openSearch}
        onContext={() => setContextOpen(true)}
      />
      <button
        type="button"
        className="tablet-context-trigger hud-search-btn"
        aria-haspopup="dialog"
        aria-controls="context-sheet-dialog"
        aria-expanded={contextOpen}
        onClick={() => setContextOpen(true)}
      >
        {t('contextTitle')}
      </button>
      {audioArticle && audioPortalEl && createPortal(
      <div className="audio-player-bar ai-content">
        <AudioPlayer article={audioArticle} />
      </div>,
      audioPortalEl
    )}
      {searchOpen && (
        <CommandConsole
          searchIndex={searchIndex}
          entities={entities}
          arcs={arcs}
          onArticleNavigate={handleArticleNavigate}
          onClose={() => setSearchOpen(false)}
          loading={searchStatus === 'loading'}
          error={searchStatus === 'error'}
          onRetry={loadSearch}
        />
      )}
    </>
  );
}
