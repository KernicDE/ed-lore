interface Props {
  archiveLabel: string;
  searchLabel: string;
  contextLabel: string;
  contextOpen: boolean;
  onArchive: () => void;
  onSearch: () => void;
  onContext: () => void;
}
function Icon({ path }: { path: string }) {
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d={path} /></svg>;
}
export default function MobileNavigation({ archiveLabel, searchLabel, contextLabel, contextOpen, onArchive, onSearch, onContext }: Props) {
  return (
    <nav className="mobile-navigation" aria-label={archiveLabel}>
      <button type="button" aria-current="page" onClick={onArchive}><Icon path="M4 5h16v14H4zM8 9h8M8 13h5" />{archiveLabel}</button>
      <button type="button" onClick={onSearch}><Icon path="M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13M16 16l5 5" />{searchLabel}</button>
      <button type="button" aria-haspopup="dialog" aria-controls="context-sheet-dialog" aria-expanded={contextOpen} onClick={onContext}><Icon path="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7H4z" />{contextLabel}</button>
    </nav>
  );
}
