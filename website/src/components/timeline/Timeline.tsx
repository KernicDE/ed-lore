import { useState, useRef, useCallback, useEffect, useMemo, memo } from 'react';
import { useLanguage } from '../../i18n/LanguageContext';
import { useTranslations } from '../../i18n/TranslationsContext';

interface Article {
  uuid: string;
  title: string;
  slug: string;
  date: string;
  arc_id: string | null;
  significance: string;
  modern_impact: string;
  body_preview: string;
  entities: string[];
  groups: string[];
  locations: string[];
  topics: string[];
  legacy_weight: number;
  persons?: string[];
  technologies?: string[];
  player_impact?: string;
  summary?: string;
  related_uuids?: string[];
  has_audio?: boolean;
  audio_hash?: string;
  category?: string;
  source_type?: string;
  author?: string;
}

interface TimelineProps {
  articles: Article[];
  bodies: Record<string, string> | null;
  bodiesError: boolean;
  onNeedBodies: () => void;
  onRetryBodies: () => void;
  bodiesDe?: Record<string, string> | null;
  onNeedBodiesDe?: () => void;
  onCenterDateChange: (date: string) => void;
  onArticleSelect: (article: Article | null) => void;
  selectedArticle: Article | null;
  onScrollUpdate?: (scrollTop: number, viewportHeight: number) => void;
  onVisibleArticlesChange?: (visibleUuids: string[]) => void;
  scrollToUuid?: string | null;
  selectScrolledArticle?: boolean;
  restoreScrollTop: number | null;
  onRestorationComplete: () => void;
  activeCategories?: Set<string>;
  onToggleCategory?: (category: string) => void;
  articleCounts?: { galnet: number; chronicle: number; cmdrLog: number };
}

function wikiLinkToHtml(text: string, baseUrl: string): string {
  return text.replace(/\[\[([^\]]+)\]\]/g, (_match, name) => {
    const eid = makeEntityId(name);
    return `<a href="${baseUrl}/entity/${eid}/" class="wiki-link">${name}</a>`;
  });
}

function makeEntityId(name: string): string {
  return name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/\s+/g, '-')
    .replace(/[^\w-]/g, '');
}

function archiveScrollBehavior(): ScrollBehavior {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
}

function TagList({ items, color, baseUrl }: { items: string[]; color: string; baseUrl: string }) {
  if (!items.length) return null;
  return (
    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
      {items.map((item) => {
        const eid = makeEntityId(item);
        return (
          <a
            key={item}
            href={`${baseUrl}/entity/${eid}/`}
            className="article-tag interactive-action"
            style={{
              fontFamily: 'var(--font-mono)',
              fontSize: 11,
              color,
              border: `1px solid ${color}`,
              padding: '2px 8px',
              opacity: 1,
              textDecoration: 'none',
              transition: 'all 0.15s',
            }}
            onMouseEnter={(e) => {
              (e.currentTarget as HTMLElement).style.background = color.replace(')', ', 0.15)').replace('rgb', 'rgba');
            }}
            onMouseLeave={(e) => {
              (e.currentTarget as HTMLElement).style.background = 'transparent';
            }}
          >
            {item}
          </a>
        );
      })}
    </div>
  );
}

function CopyLinkButton({ uuid }: { uuid: string }) {
  const [copied, setCopied] = useState(false);
  const { t, lang } = useLanguage();
  const baseUrl = (import.meta.env.BASE_URL || '').replace(/\/$/, '');
  const localeBase = lang === 'de' ? `${baseUrl}/de` : baseUrl;

  const handleClick = useCallback((e: React.MouseEvent) => {
    e.stopPropagation();
    const url = `${window.location.origin}${localeBase}/?article=${uuid}`;
    navigator.clipboard.writeText(url).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  }, [uuid, localeBase]);

  return (
    <button
      onClick={handleClick}
      title={t('copyLinkTitle')}
      className="interactive-action"
      style={{
        background: 'transparent',
        border: '1px solid var(--border-glow)',
        color: copied ? 'var(--elite-green)' : 'var(--text-secondary)',
        fontFamily: 'var(--font-mono)',
        fontSize: 11,
        padding: '4px 10px',
        cursor: 'pointer',
        transition: 'all 0.15s',
        flexShrink: 0,
      }}
    >
      {copied ? t('copied') : t('link')}
    </button>
  );
}

function PlayAudioButton({ uuid, title }: { uuid: string; title: string }) {
  const { t } = useLanguage();
  const handleClick = useCallback((e: React.MouseEvent) => {
    e.stopPropagation();
    window.dispatchEvent(new CustomEvent('galnet-audio-play', { detail: { uuid, title } }));
  }, [uuid, title]);

  return (
    <button
      onClick={handleClick}
      title={t('playAudioTitle')}
      className="interactive-action"
      style={{
        background: 'transparent',
        border: '1px solid var(--elite-orange-dim)',
        color: 'var(--elite-orange)',
        fontFamily: 'var(--font-mono)',
        fontSize: 11,
        padding: '4px 10px',
        cursor: 'pointer',
        transition: 'all 0.15s',
        flexShrink: 0,
        marginTop: 6,
      }}
      onMouseEnter={(e) => {
        (e.currentTarget as HTMLElement).style.background = 'var(--elite-orange)';
        (e.currentTarget as HTMLElement).style.color = 'var(--bg-primary)';
      }}
      onMouseLeave={(e) => {
        (e.currentTarget as HTMLElement).style.background = 'transparent';
        (e.currentTarget as HTMLElement).style.color = 'var(--elite-orange)';
      }}
    >
      {t('audio')}
    </button>
  );
}

const categoryButtons: { key: string; labelKey: string; borderColor: string; activeBg: string; activeColor: string; count?: number }[] = [
  { key: 'galnet', labelKey: 'categoryGalnet', borderColor: 'var(--elite-orange-dim)', activeBg: 'var(--bg-elevated)', activeColor: 'var(--elite-orange)' },
  { key: 'chronicle', labelKey: 'categoryChronicles', borderColor: 'var(--elite-blue-dim)', activeBg: 'var(--bg-elevated)', activeColor: 'var(--elite-blue)' },
  { key: 'cmdr-log', labelKey: 'categoryCmdrLogs', borderColor: 'var(--elite-green-dim)', activeBg: 'var(--bg-elevated)', activeColor: 'var(--elite-green)' },
];

function Timeline({
  articles,
  bodies,
  bodiesError,
  onNeedBodies,
  onRetryBodies,
  bodiesDe,
  onNeedBodiesDe,
  onCenterDateChange,
  onArticleSelect,
  selectedArticle,
  onScrollUpdate,
  onVisibleArticlesChange,
  scrollToUuid,
  selectScrolledArticle = true,
  restoreScrollTop,
  onRestorationComplete,
  activeCategories,
  onToggleCategory,
  articleCounts,
}: TimelineProps) {
  const { lang, t } = useLanguage();
  const { articles: deArticles } = useTranslations();
  const containerRef = useRef<HTMLDivElement>(null);
  const itemRefs = useRef<Map<string, HTMLDivElement>>(new Map());

  const basePath = (import.meta.env.BASE_URL || '').replace(/\/$/, '');
  const baseUrl = lang === 'de' ? `${basePath}/de` : basePath;

  const articleIndexByUuid = useMemo(() => {
    const map = new Map<string, number>();
    articles.forEach((article, index) => map.set(article.uuid, index));
    return map;
  }, [articles]);

  const prevSelectedUuid = useRef<string | null>(null);
  const restorationRef = useRef<{
    value: number;
    selectedUuid: string | null;
    status: 'pending' | 'applied' | 'cancelled';
    notified: boolean;
    released: boolean;
  } | null>(null);
  if (restoreScrollTop === null) {
    restorationRef.current = null;
  } else if (restorationRef.current?.value !== restoreScrollTop) {
    restorationRef.current = {
      value: restoreScrollTop,
      selectedUuid: selectedArticle?.uuid ?? null,
      status: 'pending',
      notified: false,
      released: false,
    };
  }

  // Scroll to article on mount when ?article=uuid is present
  useEffect(() => {
    if (!scrollToUuid) return;
    const el = itemRefs.current.get(scrollToUuid);
    const container = containerRef.current;
    if (!el || !container) return;
    if (!selectScrolledArticle && selectedArticle) return;

    el.scrollIntoView({ behavior: selectScrolledArticle ? archiveScrollBehavior() : 'auto', block: 'center' });
    const art = articles.find((a) => a.uuid === scrollToUuid);
    if (selectScrolledArticle) {
      if (art) onArticleSelect(art);
      return;
    }

    let cancelled = false;
    const resizeObserver = new ResizeObserver(() => {
      if (!cancelled) el.scrollIntoView({ behavior: 'auto', block: 'center' });
    });
    const cancelCorrection = () => {
      cancelled = true;
      resizeObserver.disconnect();
      container.removeEventListener('wheel', cancelCorrection);
      container.removeEventListener('touchstart', cancelCorrection);
      container.removeEventListener('pointerdown', cancelCorrection);
      container.removeEventListener('keydown', cancelCorrection);
    };
    container.addEventListener('wheel', cancelCorrection, { passive: true });
    container.addEventListener('touchstart', cancelCorrection, { passive: true });
    container.addEventListener('pointerdown', cancelCorrection, { passive: true });
    container.addEventListener('keydown', cancelCorrection);
    Array.from(container.children).forEach((child) => resizeObserver.observe(child));
    return cancelCorrection;
  }, [scrollToUuid, articles, onArticleSelect, selectScrolledArticle, selectedArticle?.uuid]);

  useEffect(() => {
    const restoration = restorationRef.current;
    if (!restoration || restoration.released || selectedArticle?.uuid === restoration.selectedUuid) return;
    restoration.released = true;
    if (restoration.status === 'pending') {
      restoration.status = 'cancelled';
      if (!restoration.notified) {
        restoration.notified = true;
        onRestorationComplete();
      }
    }
  }, [selectedArticle?.uuid, onRestorationComplete]);

  // When a new article is selected, scroll it to the top of the viewport
  useEffect(() => {
    if (!selectedArticle) {
      prevSelectedUuid.current = null;
      return;
    }
    if (prevSelectedUuid.current === selectedArticle.uuid) return;
    prevSelectedUuid.current = selectedArticle.uuid;

    const el = itemRefs.current.get(selectedArticle.uuid);
    const container = containerRef.current;
    if (!el || !container) return;

    // If bodies aren't loaded yet, wait for them to avoid layout-shift jump
    if (bodies === null) {
      onNeedBodies();
      return;
    }
    if (!restorationRef.current?.released && restorationRef.current?.selectedUuid === selectedArticle.uuid) return;

    requestAnimationFrame(() => {
      const containerRect = container.getBoundingClientRect();
      const elRect = el.getBoundingClientRect();
      const stickyHeaderOffset = 52; // account for sticky year header
      const targetScroll = container.scrollTop + (elRect.top - containerRect.top) - stickyHeaderOffset;
      container.scrollTo({ top: Math.max(0, targetScroll), behavior: archiveScrollBehavior() });
    });
  }, [selectedArticle, bodies, onNeedBodies]);

  // After bodies load, scroll selected article into position (avoids jump)
  useEffect(() => {
    if (!selectedArticle || bodies === null) return;
    if (!restorationRef.current?.released && restorationRef.current?.selectedUuid === selectedArticle.uuid) return;
    if (prevSelectedUuid.current !== selectedArticle.uuid) return;

    const el = itemRefs.current.get(selectedArticle.uuid);
    const container = containerRef.current;
    if (!el || !container) return;

    requestAnimationFrame(() => {
      const containerRect = container.getBoundingClientRect();
      const elRect = el.getBoundingClientRect();
      const stickyHeaderOffset = 52;
      const targetScroll = container.scrollTop + (elRect.top - containerRect.top) - stickyHeaderOffset;
      container.scrollTo({ top: Math.max(0, targetScroll), behavior: 'auto' });
    });
  }, [bodies, selectedArticle]);

  useEffect(() => {
    const container = containerRef.current;
    const restoration = restorationRef.current;
    if (restoreScrollTop === null || !container || !restoration || restoration.status !== 'pending') return;

    let outer = 0;
    let inner = 0;
    const cleanup = () => {
      if (outer) cancelAnimationFrame(outer);
      if (inner) cancelAnimationFrame(inner);
      outer = 0;
      inner = 0;
      container.removeEventListener('wheel', cancelRestoration);
      container.removeEventListener('touchstart', cancelRestoration);
      container.removeEventListener('pointerdown', cancelRestoration);
      container.removeEventListener('keydown', cancelRestoration);
    };
    const notifyComplete = () => {
      if (restoration.notified) return;
      restoration.notified = true;
      onRestorationComplete();
    };
    const cancelRestoration = () => {
      if (restoration.status !== 'pending') return;
      restoration.status = 'cancelled';
      cleanup();
      notifyComplete();
    };
    const applyRestoration = () => {
      if (restoration.status !== 'pending' || restoration.released) return;
      restoration.status = 'applied';
      container.scrollTo({ top: restoreScrollTop, behavior: 'auto' });
      onScrollUpdate?.(container.scrollTop, container.clientHeight);
      cleanup();
      notifyComplete();
    };

    container.addEventListener('wheel', cancelRestoration, { passive: true });
    container.addEventListener('touchstart', cancelRestoration, { passive: true });
    container.addEventListener('pointerdown', cancelRestoration, { passive: true });
    container.addEventListener('keydown', cancelRestoration);
    if (bodiesError) {
      cancelRestoration();
    } else if (restoration.selectedUuid === null || bodies !== null) {
      outer = requestAnimationFrame(() => {
        inner = requestAnimationFrame(applyRestoration);
      });
    }
    return cleanup;
  }, [restoreScrollTop, bodies, bodiesError, onRestorationComplete, onScrollUpdate, selectedArticle?.uuid]);

  // Report scroll position + compute visible articles and center date
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const visibleItems = new Map<string, HTMLDivElement>();

    const update = () => {
      onScrollUpdate?.(el.scrollTop, el.clientHeight);
      const containerRect = el.getBoundingClientRect();
      const viewportCenter = el.clientHeight / 2;
      let closest: { idx: number; dist: number } | null = null;

      visibleItems.forEach((itemEl, uuid) => {
        const rect = itemEl.getBoundingClientRect();
        const top = rect.top - containerRect.top;
        const bottom = rect.bottom - containerRect.top;
        const containsCenter = top <= viewportCenter && bottom >= viewportCenter;
        const itemCenter = top + rect.height / 2;
        const dist = containsCenter ? 0 : Math.abs(itemCenter - viewportCenter);
        if (!closest || dist < closest.dist) {
          closest = { idx: articleIndexByUuid.get(uuid) ?? 0, dist };
        }
      });

      if (closest) {
        const art = articles[(closest as { idx: number }).idx];
        if (art) onCenterDateChange(art.date);
      }
    };

    const intersectionObserver = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        const uuid = (entry.target as HTMLElement).dataset.uuid;
        if (!uuid) return;
        if (entry.isIntersecting) visibleItems.set(uuid, entry.target as HTMLDivElement);
        else visibleItems.delete(uuid);
      });
      const visibleUuids = Array.from(visibleItems.keys())
        .sort((a, b) => (articleIndexByUuid.get(a) ?? 0) - (articleIndexByUuid.get(b) ?? 0));
      onVisibleArticlesChange?.(visibleUuids);
      update();
    }, { root: el, rootMargin: '200px 0px', threshold: 0 });

    itemRefs.current.forEach((itemEl) => intersectionObserver.observe(itemEl));

    let frame = 0;
    const scheduleUpdate = () => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        update();
      });
    };
    el.addEventListener('scroll', scheduleUpdate, { passive: true });
    const resizeObserver = new ResizeObserver(scheduleUpdate);
    Array.from(el.children).forEach((child) => resizeObserver.observe(child));
    update();

    return () => {
      el.removeEventListener('scroll', scheduleUpdate);
      if (frame) cancelAnimationFrame(frame);
      intersectionObserver.disconnect();
      resizeObserver.disconnect();
    };
  }, [articles, articleIndexByUuid, onCenterDateChange, onScrollUpdate, onVisibleArticlesChange, selectedArticle?.uuid]);

  const handleHeaderClick = useCallback((e: React.MouseEvent, art: Article) => {
    const target = e.target as HTMLElement;
    if (target.closest('.timeline-badge, a')) return;
    onArticleSelect(selectedArticle?.uuid === art.uuid ? null : art);
  }, [onArticleSelect, selectedArticle]);

  // Group articles by year for rendering
  const yearGroups = useMemo(() => {
    const groups: { year: string; articles: Article[] }[] = [];
    let currentYear = '';
    articles.forEach((art) => {
      const year = art.date?.split('-')[0] ?? 'Unknown';
      if (year !== currentYear) {
        groups.push({ year, articles: [art] });
        currentYear = year;
      } else {
        groups[groups.length - 1].articles.push(art);
      }
    });
    return groups;
  }, [articles]);

  return (
    <div ref={containerRef} className="timeline-pane">
      {/* Mobile category filter bar */}
      {onToggleCategory && activeCategories && (
        <div className="mobile-filter-bar">
          <div style={{
            display: 'flex',
            gap: 6,
          }}>
            {categoryButtons.map((f) => {
              const isActive = activeCategories.has(f.key);
              const count = articleCounts
                ? f.key === 'galnet' ? articleCounts.galnet
                : f.key === 'chronicle' ? articleCounts.chronicle
                : articleCounts.cmdrLog
                : undefined;
              return (
                <button
                  key={f.key}
                  type="button"
                  aria-pressed={isActive}
                  onClick={() => onToggleCategory(f.key)}
                  style={{
                    fontFamily: 'var(--font-mono)',
                    fontSize: 11,
                    padding: '5px 8px',
                    border: `1px solid ${isActive ? f.borderColor : 'var(--border-glow)'}`,
                    background: isActive ? f.activeBg : 'transparent',
                    color: isActive ? f.activeColor : 'var(--text-dim)',
                    cursor: 'pointer',
                    opacity: 1,
                    transition: 'all 0.15s',
                    flex: 1,
                    minWidth: 0,
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                  title={`${t(f.labelKey)} (${count ?? 0})`}
                >
                  {t(f.labelKey)}
                  {count !== undefined && (
                    <span style={{ marginLeft: 4, opacity: 1 }}>{count}</span>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {yearGroups.map((group) => (
        <div key={group.year}>
          <div
            className="timeline-year-header"
            data-year={group.year}
          >
            {group.year}
          </div>
          {group.articles.map((art) => {
            const isSelected = selectedArticle?.uuid === art.uuid;
            // Collapsed-card preview: German summary when available, else English
            const previewTr = lang === 'de' ? deArticles[art.uuid] : undefined;
            const previewText = previewTr?.summary_de || art.summary;
            const titleText = previewTr?.title_de || art.title;
            return (
              <div
                key={art.uuid}
                ref={(el) => {
                  if (el) itemRefs.current.set(art.uuid, el);
                  else itemRefs.current.delete(art.uuid);
                }}
                className={`timeline-item ${isSelected ? 'active' : ''}`}
                data-uuid={art.uuid}
              >
                {/* Clickable header */}
                <div
                  className="timeline-header"
                >
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <button
                      type="button"
                      className="timeline-expand"
                      aria-expanded={isSelected}
                      aria-controls={`article-detail-${art.uuid}`}
                      onClick={(e) => handleHeaderClick(e, art)}
                    >
                      <span className="timeline-date">{art.date}</span>
                      <span className="timeline-title">{titleText}</span>
                      {!isSelected && previewText && (
                        <span className="timeline-preview ai-content">{previewText}</span>
                      )}
                    </button>
                    <div className="timeline-meta ai-content-flex">
                      {art.category && art.category !== 'galnet' && (
                        <button
                          type="button"
                          className={`timeline-badge ${art.category} interactive-action`}
                          aria-pressed={activeCategories?.has(art.category || 'galnet') ?? true}
                          onClick={(e) => {
                            e.stopPropagation();
                            onToggleCategory?.(art.category!);
                          }}
                          style={{
                            background: 'transparent',
                            cursor: onToggleCategory ? 'pointer' : 'default',
                          }}
                        >
                          {art.category === 'chronicle' ? t('badgeChronicle') : art.category === 'cmdr-log' ? t('badgeCmdrLog') : art.category}
                        </button>
                      )}
                      {art.arc_id && (
                        <a
                          href={`${baseUrl}/arc/${art.arc_id}/`}
                          className="timeline-badge arc interactive-action"
                          onClick={(e) => e.stopPropagation()}
                          style={{ textDecoration: 'none' }}
                        >
                          {art.arc_id.replace(/-/g, ' ')}
                        </a>
                      )}
                      {art.topics.slice(0, 2).map((t) => (
                        <span
                          key={t}
                          className="timeline-badge topic"
                          style={{ background: 'transparent' }}
                        >
                          {t}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', marginLeft: 'auto', flexShrink: 0 }}>
                    {art.sources && art.sources.length > 0 && art.sources[0].url && (
                      <a
                        href={art.sources[0].url}
                        target="_blank"
                        rel="noopener"
                        title={art.sources[0].name || t('sourceFallback')}
                        className="interactive-action"
                        onClick={(e) => e.stopPropagation()}
                        style={{
                          height: 28,
                          display: 'flex',
                          alignItems: 'center',
                          gap: 4,
                          padding: '0 8px',
                          border: '1px solid var(--border-glow)',
                          color: 'var(--text-dim)',
                          textDecoration: 'none',
                          fontSize: 11,
                          fontFamily: 'var(--font-mono)',
                          marginBottom: 4,
                          transition: 'all 0.15s',
                          whiteSpace: 'nowrap',
                        }}
                        onMouseEnter={(e) => {
                          (e.currentTarget as HTMLElement).style.borderColor = 'var(--elite-blue)';
                          (e.currentTarget as HTMLElement).style.color = 'var(--elite-blue)';
                        }}
                        onMouseLeave={(e) => {
                          (e.currentTarget as HTMLElement).style.borderColor = 'var(--border-glow)';
                          (e.currentTarget as HTMLElement).style.color = 'var(--text-dim)';
                        }}
                      >
                        {t('sourceLink')}
                      </a>
                    )}
                    <CopyLinkButton uuid={art.uuid} />
                    {art.has_audio && (
                      <span className="ai-content-inline">
                        <PlayAudioButton uuid={art.uuid} title={titleText} />
                      </span>
                    )}
                  </div>
                </div>

                {/* Expanded detail view — NOT clickable */}
                {isSelected && (() => {
                  if (bodies === null && !bodiesError) { onNeedBodies(); }
                  if (lang === 'de' && bodiesDe === null) { onNeedBodiesDe?.(); }
                  const enBody = bodies ? bodies[art.uuid] ?? '' : null;
                  // German body when available (DE mode only); otherwise English.
                  const deBody = lang === 'de' && bodiesDe ? bodiesDe[art.uuid] : undefined;
                  const bodyHtml = (lang === 'de' && deBody) ? deBody : enBody;
                  // German translations apply per field; missing/empty DE fields fall back to English.
                  const tr = lang === 'de' ? deArticles[art.uuid] : undefined;
                  const summaryText = tr?.summary_de || art.summary;
                  const playerImpactText = tr?.player_impact_de || art.player_impact;
                  const modernImpactText = tr?.modern_impact_de || art.modern_impact;
                  return (
                  <div id={`article-detail-${art.uuid}`} className="detail-view" onClick={(e) => e.stopPropagation()}>
                    {summaryText && (
                      <div className="detail-summary ai-content">
                        <div className="detail-summary-label">{t('aiSummary')}</div>
                        <div className="detail-summary-text">{summaryText}</div>
                      </div>
                    )}
                    {bodyHtml === null ? (
                      bodiesError ? (
                        <div className="detail-body" role="alert">
                          <p>{t('bodyLoadError')}</p>
                          <p style={{ color: 'var(--text-dim)' }}>{t('loadErrorBody')}</p>
                          <button type="button" className="hud-search-btn" onClick={onRetryBodies}>
                            {t('retry')}
                          </button>
                        </div>
                      ) : (
                        <div className="detail-body" style={{ color: 'var(--text-dim)', fontStyle: 'italic' }}>
                          {t('loading')}
                        </div>
                      )
                    ) : (
                    <div
                      className="detail-body"
                      dangerouslySetInnerHTML={{
                        __html: wikiLinkToHtml(bodyHtml, baseUrl),
                      }}
                    />
                    )}
                    {(playerImpactText || modernImpactText) && (
                      <div className="detail-analysis ai-content">
                        <div className="detail-analysis-label">{t('aiAnalysis')}</div>
                        {playerImpactText && (
                          <div className="detail-analysis-section">
                            <div className="detail-analysis-section-label" style={{ color: 'var(--elite-blue)' }}>
                              {t('playerImpact')}
                            </div>
                            <div className="detail-analysis-section-text">{playerImpactText}</div>
                          </div>
                        )}
                        {modernImpactText && (
                          <div className="detail-analysis-section">
                            <div className="detail-analysis-section-label" style={{ color: 'var(--elite-orange)' }}>
                              {t('futureImpact')}
                            </div>
                            <div className="detail-analysis-section-text">{modernImpactText}</div>
                          </div>
                        )}
                      </div>
                    )}
                    {/* Community source info */}
                    {(art.author || (art.sources && art.sources.length > 0)) && (
                      <div style={{ marginTop: 12, paddingTop: 8, borderTop: '1px solid var(--border-default)' }}>
                        {art.author && (
                          <div style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-dim)' }}>
                            {t('authorLabel')} <span style={{ color: 'var(--text-secondary)' }}>{art.author}</span>
                          </div>
                        )}
                        {art.sources && art.sources.length > 0 && (
                          <div style={{ marginTop: 4 }}>
                            <div style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-dim)' }}>{t('sourcesLabel')}</div>
                            {art.sources.map((s: any, i: number) => (
                              <a
                                key={i}
                                href={s.url}
                                target="_blank"
                                rel="noopener"
                                style={{
                                  display: 'block',
                                  fontSize: 12,
                                  color: 'var(--elite-blue)',
                                  textDecoration: 'none',
                                  marginTop: 2,
                                }}
                              >
                                {s.name || s.url} ↗
                              </a>
                            ))}
                          </div>
                        )}
                        {art.curated_by && (
                          <div style={{ fontFamily: 'var(--font-mono)', fontSize: 10, color: 'var(--text-dim)', marginTop: 4, opacity: 0.6 }}>
                            {t('curatedBy')} {art.curated_by}{art.curated_date ? ` ${t('curatedOn')} ${art.curated_date}` : ''}
                          </div>
                        )}
                      </div>
                    )}
                    <div className="ai-content">
                      <TagList items={art.persons || []} color="var(--elite-blue)" baseUrl={baseUrl} />
                      <TagList items={art.groups || []} color="var(--elite-orange)" baseUrl={baseUrl} />
                      <TagList items={art.technologies || []} color="var(--elite-green)" baseUrl={baseUrl} />
                      <TagList items={art.entities || []} color="var(--elite-yellow)" baseUrl={baseUrl} />
                    </div>
                  </div>
                  );
                })()}
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}

export default memo(Timeline);
