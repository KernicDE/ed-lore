import { useMemo } from 'react';
import EntityGraph from '../graph/EntityGraph';
import type { MiniGraphData } from '../graph/EntityGraph';
import { useLanguage } from '../../i18n/LanguageContext';
import { months as monthNames } from '../../i18n/dict';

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

interface ContextPanelProps {
  currentDate: string;
  entities: Record<string, Entity>;
  arcs: Record<string, Arc>;
  visibleArticles: { arc_id: string | null; entities: string[]; groups: string[]; locations: string[]; topics: string[]; persons: string[]; technologies: string[] }[];
  allYears: string[];
  onYearSelect?: (year: string) => void;
  onMonthSelect?: (yearMonth: string) => void;
  activeCategories: Set<string>;
  onToggleCategory: (category: string) => void;
  articleCounts?: { galnet: number; chronicle: number; cmdrLog: number };
}

function makeEid(name: string): string {
  return name
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/\s+/g, '-')
    .replace(/[^\w-]/g, '');
}

/** Exclude sentence-fragment false positives from entity extraction */
function isGarbageName(name: string): boolean {
  const lower = name.toLowerCase();
  const badPrefixes = [
    'a ', 'an ', 'the ', 'his ', 'her ', 'their ', 'our ', 'we ', 'it ',
    'this ', 'that ', 'these ', 'those ', 'authorities', 'spokesperson',
    'representative', 'observers', 'competitors', 'citizens', 'many ',
    'several ', 'hundreds', 'dozens', 'those ', 'these ', 'there ',
    'here ', 'when ', 'where ', 'why ', 'how ', 'what ', 'who ', 'which ',
    'under ', 'over ', 'into ', 'onto ', 'upon ', 'within ', 'without ',
    'across ', 'along ', 'around ', 'behind ', 'beside ', 'beyond ',
    'despite ', 'during ', 'except ', 'inside ', 'outside ', 'through ',
    'toward ', 'towards ', 'until ', 'via ', 'with ', 'within ', 'according ',
    'following ', 'regarding ', 'concerning ', 'considering ', 'including ',
    'assuming ', 'based ', 'according ', 'thanks ', 'due ', 'owing ', 'prior ',
    'subsequent ', 'regardless ', 'notwithstanding ', 'after ', 'before ',
    'since ', 'while ', 'whereas ', 'although ', 'though ', 'unless ', 'whether ',
    'because ', 'as ', 'once ', 'until ', 'till ', 'than ', 'then ', 'now ',
    'later ', 'soon ', 'earlier ', 'recently ', 'currently ', 'previously ',
    'originally ', 'initially ', 'finally ', 'eventually ', 'ultimately ',
    'suddenly ', 'gradually ', 'immediately ', 'shortly ', 'frequently ',
    'often ', 'sometimes ', 'rarely ', 'never ', 'always ', 'usually ',
    'generally ', 'typically ', 'normally ', 'commonly ', 'partly ',
    'mostly ', 'almost ', 'nearly ', 'approximately ', 'roughly ', 'about ',
    'exactly ', 'precisely ', 'specifically ', 'particularly ', 'especially ',
    'notably ', 'mainly ', 'primarily ', 'essentially ', 'basically ',
    'effectively ', 'potentially ', 'likely ', 'probably ', 'possibly ',
    'perhaps ', 'maybe ', 'certainly ', 'definitely ', 'absolutely ',
    'clearly ', 'obviously ', 'evidently ', 'apparently ', 'seemingly ',
    'presumably ', 'allegedly ', 'reportedly ', 'supposedly ', 'arguably ',
    'admittedly ', 'fortunately ', 'unfortunately ', 'luckily ', 'regrettably ',
    'sadly ', 'happily ', 'strangely ', 'oddly ', 'curiously ', 'interestingly ',
    'significantly ', 'importantly ', 'crucially ', 'vitally ', 'critically ',
    'seriously ', 'severely ', 'extremely ', 'highly ', 'strongly ', 'weakly ',
    'deeply ', 'greatly ', 'considerably ', 'substantially ', 'markedly ',
    'noticeably ', 'remarkably ', 'strikingly ', 'dramatically ', 'radically ',
    'fundamentally ', 'thoroughly ', 'completely ', 'totally ', 'entirely ',
    'fully ', 'wholly ', 'partly ', 'partially ', 'half ', 'quarter ',
    'third ', 'twice ', 'double ', 'triple ', 'single ', 'multiple ',
    'various ', 'several ', 'numerous ', 'countless ', 'infinite ', 'endless ',
    'limitless ', 'boundless ', 'vast ', 'huge ', 'massive ', 'enormous ',
    'immense ', 'gigantic ', 'colossal ', 'tremendous ', 'immense ', 'great ',
    'large ', 'big ', 'small ', 'tiny ', 'little ', 'miniature ', 'microscopic ',
    'short ', 'long ', 'brief ', 'extended ', 'lasting ', 'temporary ',
    'permanent ', 'constant ', 'continuous ', 'ongoing ', 'intermittent ',
    'sporadic ', 'occasional ', 'regular ', 'irregular ', 'frequent ',
    'infrequent ', 'periodic ', 'seasonal ', 'annual ', 'monthly ', 'weekly ',
    'daily ', 'hourly ', 'nightly ', 'weekly ', 'yearly ', 'decadal ',
  ];
  if (badPrefixes.some(p => lower.startsWith(p))) return true;
  if (/\b(in|of|to|from|at|on|with|by|for|about|into|onto|upon|within|without|across|along|around|behind|beside|beyond|despite|during|except|inside|outside|through|toward|towards|until|via|regarding|concerning|considering|including|according|following|thanks|due|owing|prior|subsequent|regardless|notwithstanding)\s+the\b/.test(name)) return true;
  return false;
}

function isQualityEntity(name: string, count: number): boolean {
  if (count < 2) return false;
  return !isGarbageName(name);
}

export default function ContextPanel({
  currentDate,
  entities,
  arcs,
  visibleArticles,
  allYears,
  onYearSelect,
  onMonthSelect,
  activeCategories,
  onToggleCategory,
  articleCounts,
}: ContextPanelProps) {
  const { lang, t } = useLanguage();
  const isUnlocked = (firstSeen: string | null | undefined) => {
    if (!firstSeen) return true;
    return firstSeen <= currentDate;
  };

  const activeArcs = useMemo(() => {
    const arcSet = new Set<string>();
    visibleArticles.forEach((a) => {
      if (a.arc_id) arcSet.add(a.arc_id);
    });
    return Array.from(arcSet)
      .map((id) => arcs[id])
      .filter(Boolean)
      .sort((a, b) => b.mention_count - a.mention_count);
  }, [visibleArticles, arcs, currentDate]);

  const contextEntities = useMemo(() => {
    const counts = new Map<string, number>();
    visibleArticles.forEach((a) => {
      [...a.persons, ...a.technologies, ...a.groups, ...a.locations].forEach((name) => {
        const eid = makeEid(name);
        counts.set(eid, (counts.get(eid) || 0) + 1);
      });
      a.entities.forEach((name) => {
        if (name.includes(' ')) return;
        const eid = makeEid(name);
        counts.set(eid, (counts.get(eid) || 0) + 1);
      });
    });
    return Array.from(counts.entries())
      .map(([eid, count]) => ({ ...entities[eid], count }))
      .filter((e) => e && e.id && isUnlocked(e.first_seen_date))
      .filter((e) => !isGarbageName(e.name))
      .sort((a, b) => b.count - a.count)
      .slice(0, 10);
  }, [visibleArticles, entities, currentDate]);

  const contextGraphData = useMemo((): MiniGraphData | null => {
    if (contextEntities.length < 3) return null;
    const nodes: MiniGraphData['nodes'] = [];
    const links: MiniGraphData['links'] = [];
    const nodeIds = new Set<string>();
    const entityIds = new Set<string>();

    // Primary context entity nodes (depth=1)
    for (const e of contextEntities) {
      nodes.push({ id: e.id, name: e.name, type: e.type, mentions: e.count, depth: 1 });
      nodeIds.add(e.id);
      entityIds.add(e.id);
    }

    // Direct entity-entity edges from related_entities
    const addedLinks = new Set<string>();
    for (const e of contextEntities) {
      const full = entities[e.id];
      if (!full?.related_entities) continue;
      for (const rel of full.related_entities) {
        if (!entityIds.has(rel.id)) continue;
        const key = [e.id, rel.id].sort().join('|');
        if (!addedLinks.has(key)) {
          addedLinks.add(key);
          links.push({ source: e.id, target: rel.id, weight: rel.shared || rel.mentions });
        }
      }
    }

    // Bridge nodes: entities in related_entities of ≥2 context entities (not already shown)
    const bridgeCounts = new Map<string, string[]>();
    for (const e of contextEntities) {
      const full = entities[e.id];
      if (!full?.related_entities) continue;
      for (const rel of full.related_entities.slice(0, 6)) {
        if (nodeIds.has(rel.id) || !entities[rel.id]) continue;
        const entry = bridgeCounts.get(rel.id) || [];
        entry.push(e.id);
        bridgeCounts.set(rel.id, entry);
      }
    }
    const bridges = Array.from(bridgeCounts.entries())
      .filter(([, v]) => v.length >= 2)
      .sort((a, b) => b[1].length - a[1].length)
      .slice(0, 6);
    for (const [bid, connectedTo] of bridges) {
      const be = entities[bid];
      if (!be) continue;
      nodes.push({ id: bid, name: be.name, type: be.type, mentions: be.mention_count, depth: 2 });
      nodeIds.add(bid);
      for (const cid of connectedTo) {
        const key = [bid, cid].sort().join('|');
        if (!addedLinks.has(key)) {
          addedLinks.add(key);
          links.push({ source: bid, target: cid, weight: 1 });
        }
      }
    }

    // Arc nodes and arc-entity edges
    for (const arc of activeArcs.slice(0, 4)) {
      nodes.push({ id: arc.id, name: arc.name, type: 'arc', mentions: arc.mention_count, depth: 0 });
      nodeIds.add(arc.id);
      for (const ke of arc.key_entities) {
        if (!nodeIds.has(ke.id)) continue;
        const key = [arc.id, ke.id].sort().join('|');
        if (!addedLinks.has(key)) {
          addedLinks.add(key);
          links.push({ source: arc.id, target: ke.id, weight: ke.mentions });
        }
      }
    }

    if (links.length === 0) return null;
    return { nodes, links };
  }, [contextEntities, activeArcs, entities]);

  const currentYear = currentDate?.split('-')[0] || '';
  const currentMonth = currentDate?.split('-')[1] || '01';

  // Slider: left = past (oldest), right = present (newest)
  const sliderYears = useMemo(() => [...allYears].sort((a, b) => a.localeCompare(b)), [allYears]);
  const sliderIndex = sliderYears.indexOf(currentYear);

  const handleSliderChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const idx = parseInt(e.target.value, 10);
    const year = sliderYears[idx];
    if (year) onYearSelect?.(year);
  };

  const months = ['01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12'];
  const monthLabels = monthNames[lang];
  const monthIndex = months.indexOf(currentMonth);

  const handleMonthSliderChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const idx = parseInt(e.target.value, 10);
    const month = months[idx];
    if (month && currentYear) {
      onMonthSelect?.(`${currentYear}-${month}`);
    }
  };

  const entityTypeLabel: Record<string, string> = {
    person: 'P',
    faction: 'F',
    location: 'L',
    technology: 'T',
  };

  const baseUrl = (import.meta.env.BASE_URL || '').replace(/\/$/, '');

  const categoryButtons: { key: string; labelKey: string; icon: string; borderColor: string; activeBg: string; activeColor: string; count?: number }[] = [
    { key: 'galnet', labelKey: 'categoryGalnet', icon: '◈', borderColor: '#cc5500', activeBg: 'rgba(204, 85, 0, 0.15)', activeColor: '#ff6600', count: articleCounts?.galnet },
    { key: 'chronicle', labelKey: 'categoryChronicles', icon: '📖', borderColor: '#0088aa', activeBg: 'rgba(0, 136, 170, 0.15)', activeColor: '#00bfff', count: articleCounts?.chronicle },
    { key: 'cmdr-log', labelKey: 'categoryCmdrLogs', icon: '✎', borderColor: '#33cc66', activeBg: 'rgba(51, 204, 102, 0.15)', activeColor: '#44ff88', count: articleCounts?.cmdrLog },
  ];

  return (
    <div className="context-pane">
      {/* Category Filter Toggles */}
      {onToggleCategory && (
        <div className="holo-panel" style={{ padding: '12px 16px' }}>
          <div style={{
            display: 'flex',
            flexWrap: 'nowrap',
            gap: 6,
          }}>
            {categoryButtons.map((f) => {
              const isActive = activeCategories.has(f.key);
              return (
                <button
                  key={f.key}
                  onClick={() => onToggleCategory(f.key)}
                  style={{
                    fontFamily: 'var(--font-mono)',
                    fontSize: 10,
                    padding: '5px 6px',
                    border: `1px solid ${isActive ? f.borderColor : 'var(--border-glow)'}`,
                    background: isActive ? f.activeBg : 'transparent',
                    color: isActive ? f.activeColor : 'var(--text-dim)',
                    cursor: 'pointer',
                    opacity: isActive ? 1 : 0.6,
                    transition: 'all 0.15s',
                    flex: 1,
                    minWidth: 0,
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                  title={`${t(f.labelKey)} (${f.count ?? 0})`}
                >
                  {f.icon} {t(f.labelKey)}
                  {f.count !== undefined && (
                    <span style={{ marginLeft: 4, opacity: 0.6 }}>{f.count}</span>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Year Slider */}
      {sliderYears.length > 0 && (
        <div className="holo-panel">
          <div className="holo-title">{t('jumpToDate')}</div>
          <div style={{ padding: '10px 0' }}>
            {/* Year */}
            <input
              type="range"
              min={0}
              max={sliderYears.length - 1}
              value={Math.max(0, sliderIndex)}
              onChange={handleSliderChange}
              className="year-range-input"
              aria-label={t('jumpToYear')}
              title={t('jumpToYear')}
              style={{
                width: '100%',
                height: 4,
                WebkitAppearance: 'none',
                appearance: 'none',
                background: 'var(--border-glow)',
                borderRadius: 2,
                outline: 'none',
                cursor: 'pointer',
              }}
            />
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                marginTop: 8,
                fontFamily: 'var(--font-mono)',
                fontSize: 10,
                color: 'var(--text-secondary)',
              }}
            >
              {sliderYears.map((year) => (
                <span
                  key={year}
                  style={{
                    color: year === currentYear ? 'var(--elite-orange)' : 'var(--text-secondary)',
                    fontWeight: year === currentYear ? 700 : 400,
                  }}
                >
                  {year.slice(-2)}
                </span>
              ))}
            </div>

            {/* Month */}
            <input
              type="range"
              min={0}
              max={11}
              value={Math.max(0, monthIndex)}
              onChange={handleMonthSliderChange}
              aria-label={t('jumpToMonth')}
              title={t('jumpToMonth')}
              style={{
                width: '100%',
                height: 4,
                marginTop: 12,
                WebkitAppearance: 'none',
                appearance: 'none',
                background: 'var(--border-glow)',
                borderRadius: 2,
                outline: 'none',
                cursor: 'pointer',
              }}
            />
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                marginTop: 6,
                fontFamily: 'var(--font-mono)',
                fontSize: 9,
                color: 'var(--text-secondary)',
              }}
            >
              {monthLabels.map((label, i) => (
                <span
                  key={label}
                  style={{
                    color: i === monthIndex ? 'var(--elite-blue)' : 'var(--text-secondary)',
                    fontWeight: i === monthIndex ? 700 : 400,
                  }}
                >
                  {label}
                </span>
              ))}
            </div>
            <div
              style={{
                textAlign: 'center',
                marginTop: 6,
                fontFamily: 'var(--font-hud)',
                fontSize: 14,
                color: 'var(--elite-orange)',
                letterSpacing: 2,
              }}
            >
              {currentYear || sliderYears[sliderYears.length - 1]}-{currentMonth}
            </div>
          </div>
        </div>
      )}

      {/* Related Arcs */}
      {activeArcs.length > 0 && (
        <div className="holo-panel blue ai-content">
          <div className="holo-title blue">{t('relatedArcs')}</div>
          {activeArcs.map((arc) => (
            <a
              key={arc.id}
              href={`${(import.meta.env.BASE_URL || '').replace(/\/$/, '')}/arc/${arc.id}/`}
              style={{
                display: 'block',
                padding: '10px 0',
                borderBottom: '1px solid var(--border-default)',
                textDecoration: 'none',
                color: 'inherit',
              }}
            >
              <div style={{ fontSize: 15, fontWeight: 500, color: 'var(--text-primary)' }}>
                {arc.name}
              </div>
              <div style={{ fontFamily: 'var(--font-mono)', fontSize: 11, color: 'var(--text-secondary)', marginTop: 2 }}>
                {t('arcArticleRange', { from: arc.first_seen_date, to: arc.last_seen_date, count: arc.mention_count })}
              </div>
            </a>
          ))}
        </div>
      )}

      {/* Context mini-graph */}
      {contextGraphData && (
        <div className="holo-panel ai-content" style={{ padding: 0, overflow: 'hidden' }}>
          <div style={{ padding: '14px 16px 0' }}><div className="holo-title">{t('activeConnections')}</div></div>
          <EntityGraph mode="mini" miniData={contextGraphData} baseUrl={baseUrl} height={220} />
        </div>
      )}

      {/* Context */}
      {contextEntities.length > 0 && (
        <div className="holo-panel ai-content">
          <div className="holo-title">{t('contextTitle')}</div>
          {contextEntities.map((fig) => {
            const classified = !isUnlocked(fig.first_seen_date);
            return (
              <a
                key={fig.id}
                href={`${(import.meta.env.BASE_URL || '').replace(/\/$/, '')}/entity/${fig.id}/`}
                className={`entity-card ${classified ? 'classified' : ''}`}
                style={{ textDecoration: 'none' }}
              >
                <div className={`entity-icon ${fig.type || 'person'}`}>
                  {entityTypeLabel[fig.type] || '?'}
                </div>
                <div style={{ minWidth: 0 }}>
                  <div className="entity-name">{fig.name}</div>
                  <div className="entity-meta">
                    {t('dateMentions', { date: fig.first_seen_date, count: fig.count })}
                  </div>
                </div>
              </a>
            );
          })}
        </div>
      )}

      {activeArcs.length === 0 && contextEntities.length === 0 && (
        <div className="holo-panel" style={{ textAlign: 'center', padding: 40 }}>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: 13, color: 'var(--text-secondary)' }}>
            {t('noDataForPeriod')}
          </div>
        </div>
      )}

      <div style={{ padding: '4px 8px 10px', fontFamily: 'var(--font-mono)', fontSize: 10, lineHeight: 1.5, color: 'var(--text-secondary)', opacity: 0.75 }}>
        {lang === 'de' ? 'Stimmen:' : 'Voices:'}{' '}
        <a href="https://gradium.ai/phonon" target="_blank" rel="noopener noreferrer" style={{ color: 'inherit', textDecoration: 'underline' }}>Phonon</a>{' '}
        by Gradium (Maeve / Mika) · DE: phonon-40m-de{' '}
        <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener noreferrer" style={{ color: 'inherit', textDecoration: 'underline' }}>CC BY-NC 4.0</a>
        {' '}(MP3)
      </div>
    </div>
  );
}
