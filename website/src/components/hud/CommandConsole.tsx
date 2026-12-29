import { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import Fuse from 'fuse.js';
import StateMessage from '../StateMessage';
import { useLanguage } from '../../i18n/LanguageContext';

interface SearchItem {
  id: string;
  title: string;
  type: 'article' | 'entity' | 'arc' | 'location';
  date?: string;
  desc?: string;
  body_full?: string;
  path: string;
  isArticle: boolean;
}

interface CommandConsoleProps {
  searchIndex: { uuid: string; title: string; date: string; body_preview: string; body_full?: string }[];
  entities: Record<string, { id: string; name: string; type: string }>;
  arcs: Record<string, { id: string; name: string }>;
  onArticleNavigate: (uuid: string) => void;
  onClose: () => void;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
}

export default function CommandConsole({ searchIndex, entities, arcs, onArticleNavigate, onClose, loading, error, onRetry }: CommandConsoleProps) {
  const { t, lang } = useLanguage();
  const [query, setQuery] = useState('');
  const [selectedIdx, setSelectedIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const basePath = (import.meta.env.BASE_URL || '').replace(/\/$/, '');
  const baseUrl = lang === 'de' ? `${basePath}/de` : basePath;

  const [aiMode, setAiMode] = useState(() => {
    if (typeof document === 'undefined') return true;
    return document.documentElement.getAttribute('data-ai-mode') !== 'off';
  });

  useEffect(() => {
    const observer = new MutationObserver(() => {
      setAiMode(document.documentElement.getAttribute('data-ai-mode') !== 'off');
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-ai-mode'] });
    return () => observer.disconnect();
  }, []);

  const fuse = useMemo(() => {
    const items: SearchItem[] = [
      ...searchIndex.map((a) => ({
        id: a.uuid,
        title: a.title,
        type: 'article' as const,
        date: a.date,
        desc: a.body_preview?.slice(0, 120) + '...',
        body_full: a.body_full || '',
        path: `${baseUrl}/?article=${a.uuid}`,
        isArticle: true,
      })),
      ...(aiMode ? Object.values(entities).map((e) => ({
        id: e.id,
        title: e.name,
        type: 'entity' as const,
        desc: `${t('typePrefix')} ${e.type}`,
        path: `${baseUrl}/entity/${e.id}/`,
        isArticle: false,
      })) : []),
      ...(aiMode ? Object.values(arcs).map((a) => ({
        id: a.id,
        title: a.name,
        type: 'arc' as const,
        desc: `${a.id.replace(/-/g, ' ')}`,
        path: `${baseUrl}/arc/${a.id}/`,
        isArticle: false,
      })) : []),
    ];
    return new Fuse(items, {
      keys: aiMode ? ['title', 'desc'] : ['title', 'body_full'],
      threshold: 0.3,
      includeScore: true,
    });
  }, [searchIndex, entities, arcs, baseUrl, aiMode, t]);

  const results = useMemo(() => {
    if (!query.trim()) return [];
    let searchQuery = query.trim();
    let categoryFilter: string | null = null;
    // Parse category filters: official:, community:, chronicle:, cmdr:
    const filterMatch = searchQuery.match(/^(official|community|chronicle|cmdr):\s*/i);
    if (filterMatch) {
      categoryFilter = filterMatch[1].toLowerCase();
      searchQuery = searchQuery.slice(filterMatch[0].length).trim();
    }
    let items = fuse.search(searchQuery, { limit: 20 }).map((r) => r.item);
    if (categoryFilter) {
      items = items.filter((item) => {
        if (!item.isArticle) return false;
        const art = searchIndex.find((a) => a.uuid === item.id);
        if (!art) return false;
        // Map filter aliases
        const cat = art.category || 'galnet';
        if (categoryFilter === 'official') return cat === 'galnet';
        if (categoryFilter === 'community') return cat === 'chronicle' || cat === 'cmdr-log';
        if (categoryFilter === 'chronicle') return cat === 'chronicle';
        if (categoryFilter === 'cmdr') return cat === 'cmdr-log';
        return true;
      });
    }
    return items;
  }, [fuse, query, searchIndex]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const previousFocus = document.activeElement as HTMLElement | null;
    dialog.showModal();
    return () => {
      if (dialog.open) dialog.close();
      previousFocus?.focus();
    };
  }, []);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    setSelectedIdx(0);
  }, [query]);

  useEffect(() => {
    const activeOption = dialogRef.current?.querySelector(`#search-result-${selectedIdx}`);
    activeOption?.scrollIntoView({ block: 'nearest' });
  }, [selectedIdx, results]);

  const handleSelect = useCallback((item: SearchItem) => {
    if (item.isArticle) {
      onArticleNavigate(item.id);
    } else {
      window.location.href = item.path;
    }
  }, [onArticleNavigate]);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLInputElement>) => {
      if (results.length === 0) return;

      if (e.key === 'ArrowDown') {
        e.preventDefault();
        setSelectedIdx((i) => (i + 1) % results.length);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        setSelectedIdx((i) => (i - 1 + results.length) % results.length);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        const item = results[selectedIdx];
        if (item) handleSelect(item);
      }
    },
    [results, selectedIdx, handleSelect]
  );

  const typeColors: Record<string, string> = {
    article: 'var(--elite-blue)',
    entity: 'var(--elite-orange)',
    arc: 'var(--elite-green)',
    location: 'var(--elite-yellow)',
  };

  const typeLabelKeys: Record<string, string> = {
    article: 'typeArticle',
    entity: 'typeEntity',
    arc: 'typeArc',
    location: 'typeLocation',
  };

  return (
    <dialog
      ref={dialogRef}
      className="search-modal"
      aria-label={t('searchTitle')}
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onClick={(e) => { if (e.target === dialogRef.current) onClose(); }}
    >
      <div className="search-input-wrap">
        <label className="sr-only" htmlFor="archive-search">{t('search')}</label>
        <input
          id="archive-search"
          ref={inputRef}
          className="search-input"
          role="combobox"
          aria-label={t('search')}
          aria-autocomplete="list"
          aria-expanded={results.length > 0}
          aria-haspopup="listbox"
          aria-controls="search-results"
          aria-activedescendant={results[selectedIdx] ? `search-result-${selectedIdx}` : undefined}
          placeholder={aiMode ? t('searchPlaceholderAi') : t('searchPlaceholderRaw')}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
        />
        <button type="button" className="hud-search-btn" onClick={onClose}>{t('close')}</button>
      </div>
      {!aiMode && (
        <div style={{ padding: '6px 24px', fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-dim)', borderBottom: '1px solid var(--border-default)' }}>
          {t('rawModeHint')}
        </div>
      )}
      {loading && <StateMessage title={t('searchLoading')} />}
      {error && <StateMessage title={t('searchError')} body={t('loadErrorBody')} actionLabel={t('retry')} onAction={onRetry} />}
      {!loading && !error && results.length === 0 && query.trim() && (
        <div role="status" style={{ padding: 24, textAlign: 'center', color: 'var(--text-dim)', fontSize: 15 }}>
          {t('noResults')}
        </div>
      )}
      <div className="search-results" id="search-results" role="listbox" aria-label={t('searchResultsLabel')}>
        {results.map((item, i) => (
          <button
            type="button"
            id={`search-result-${i}`}
            role="option"
            aria-selected={i === selectedIdx}
            tabIndex={-1}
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
        ))}
      </div>
    </dialog>
  );
}
