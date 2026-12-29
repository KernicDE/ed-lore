import { useEffect, useRef } from 'react';
import { useLanguage } from '../../i18n/LanguageContext';
import { months } from '../../i18n/dict';

interface YearNavigationProps {
  years: string[];
  currentDate: string;
  onYearSelect: (year: string) => void;
  onMonthSelect: (yearMonth: string) => void;
  label: string;
}

export default function YearNavigation({ years, currentDate, onYearSelect, onMonthSelect, label }: YearNavigationProps) {
  const { lang, t } = useLanguage();
  const navRef = useRef<HTMLElement>(null);
  const activeRef = useRef<HTMLButtonElement>(null);
  const currentYear = currentDate.split('-')[0];
  const currentMonth = currentDate.split('-')[1];
  const monthNumber = Number(currentMonth);
  const hasActiveMonth = Number.isInteger(monthNumber) && monthNumber >= 1 && monthNumber <= 12;
  const monthEntries = months[lang]
    .map((label, index) => ({ label, month: String(index + 1).padStart(2, '0') }))
    .reverse();

  useEffect(() => {
    const nav = navRef.current;
    const active = activeRef.current;
    if (!nav || !active) return;

    const centerActive = () => {
      const navRect = nav.getBoundingClientRect();
      const activeRect = active.getBoundingClientRect();
      const left = nav.scrollLeft + activeRect.left - navRect.left - (nav.clientWidth - activeRect.width) / 2;
      const top = nav.scrollTop + activeRect.top - navRect.top - (nav.clientHeight - activeRect.height) / 2;
      nav.scrollTo({ left, top, behavior: 'auto' });

      const focused = document.activeElement;
      if (!(focused instanceof HTMLButtonElement) || !nav.contains(focused)) return;
      const focusedRect = focused.getBoundingClientRect();
      const focusedStyle = getComputedStyle(focused);
      const outline = parseFloat(focusedStyle.outlineWidth) + parseFloat(focusedStyle.outlineOffset);
      let revealLeft = nav.scrollLeft;
      let revealTop = nav.scrollTop;
      if (focusedRect.left - outline < navRect.left) {
        revealLeft -= navRect.left - (focusedRect.left - outline);
      } else if (focusedRect.right + outline > navRect.right) {
        revealLeft += focusedRect.right + outline - navRect.right;
      }
      if (focusedRect.top - outline < navRect.top) {
        revealTop -= navRect.top - (focusedRect.top - outline);
      } else if (focusedRect.bottom + outline > navRect.bottom) {
        revealTop += focusedRect.bottom + outline - navRect.bottom;
      }
      if (revealLeft !== nav.scrollLeft || revealTop !== nav.scrollTop) {
        nav.scrollTo({ left: revealLeft, top: revealTop, behavior: 'auto' });
      }
    };
    centerActive();
    const resizeObserver = new ResizeObserver(centerActive);
    resizeObserver.observe(nav);
    return () => resizeObserver.disconnect();
  }, [currentYear, currentMonth, years]);

  return (
    <nav ref={navRef} className="year-rail" aria-label={label}>
      <span className="year-rail-label">{label}</span>
      {years.map((year) => {
        const isCurrentYear = year === currentYear;
        const monthGroupId = `year-months-${year}`;
        return (
          <div className="year-entry" key={year}>
            <button
              ref={isCurrentYear && !hasActiveMonth ? activeRef : undefined}
              type="button"
              className={`year-button${isCurrentYear ? ' active' : ''}`}
              aria-current={isCurrentYear ? 'date' : undefined}
              aria-expanded={isCurrentYear}
              aria-controls={monthGroupId}
              onClick={() => onYearSelect(year)}
            >
              {year}
            </button>
            {isCurrentYear && (
              <div id={monthGroupId} className="month-rail" role="group" aria-label={`${year}: ${t('jumpToMonth')}`}>
                {monthEntries.map(({ label: monthLabel, month }) => {
                  const isCurrentMonth = hasActiveMonth && monthNumber === Number(month);
                  return (
                    <button
                      ref={isCurrentMonth ? activeRef : undefined}
                      type="button"
                      key={month}
                      className={`month-button${isCurrentMonth ? ' active' : ''}`}
                      aria-current={isCurrentMonth ? 'date' : undefined}
                      onClick={() => onMonthSelect(`${year}-${month}`)}
                    >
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
