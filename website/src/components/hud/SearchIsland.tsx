import { useState, useEffect, useCallback, useRef } from 'react';
import CommandConsole from './CommandConsole';
import { useLanguage } from '../../i18n/LanguageContext';

type SearchEntry = { uuid: string; title: string; date: string; body_preview: string };
type EntityMap = Record<string, { id: string; name: string; type: string }>;
type ArcMap = Record<string, { id: string; name: string }>;

interface SearchIslandProps {
  baseUrl: string;
}

export default function SearchIsland({ baseUrl }: SearchIslandProps) {
  const { t, lang } = useLanguage();
  const pageBase = lang === 'de' ? `${baseUrl}/de` : baseUrl;
  const [open, setOpen] = useState(false);
  const [searchStatus, setSearchStatus] = useState<'idle' | 'loading' | 'ready' | 'error'>('idle');
  const [searchIndex, setSearchIndex] = useState<SearchEntry[]>([]);
  const [entities, setEntities] = useState<EntityMap>({});
  const [arcs, setArcs] = useState<ArcMap>({});
  const inFlightRef = useRef(false);
  const requestIdRef = useRef(0);

  const load = useCallback(async (force = false) => {
    if (inFlightRef.current || (searchStatus === 'ready' && !force)) return;
    const requestId = ++requestIdRef.current;
    inFlightRef.current = true;
    setSearchStatus('loading');
    try {
      const [searchData, entityData] = await Promise.all([
        fetch(`${baseUrl}/data/search-index.json`).then((r) => {
          if (!r.ok) throw new Error(String(r.status));
          return r.json();
        }),
        fetch(`${baseUrl}/data/entities-index.json`).then((r) => {
          if (!r.ok) throw new Error(String(r.status));
          return r.json();
        }),
      ]);
      if (requestId !== requestIdRef.current) return;
      setSearchIndex(searchData);
      const ents: EntityMap = {};
      const arcsMap: ArcMap = {};
      for (const item of entityData as { id: string; name: string; type: string }[]) {
        if (item.type === 'arc') arcsMap[item.id] = item;
        else ents[item.id] = item;
      }
      setEntities(ents);
      setArcs(arcsMap);
      setSearchStatus('ready');
    } catch {
      if (requestId === requestIdRef.current) setSearchStatus('error');
    } finally {
      if (requestId === requestIdRef.current) inFlightRef.current = false;
    }
  }, [searchStatus, baseUrl]);

  const openSearch = useCallback(() => {
    load();
    setOpen(true);
  }, [load]);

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

  return (
    <>
      <button className="hud-search-btn hud-search-trigger" onClick={openSearch} title={t('searchTitle')} aria-label={t('search')}>
        <svg className="action-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-4-4" />
        </svg>
        <span className="action-text">{t('search')}</span>
      </button>
      {open && (
        <CommandConsole
          searchIndex={searchIndex}
          entities={entities}
          arcs={arcs}
          onArticleNavigate={(uuid) => {
            window.location.href = `${pageBase}/?article=${uuid}`;
          }}
          onClose={() => setOpen(false)}
          loading={searchStatus === 'loading'}
          error={searchStatus === 'error'}
          onRetry={() => load(true)}
        />
      )}
    </>
  );
}
