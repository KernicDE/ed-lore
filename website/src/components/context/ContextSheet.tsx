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
    <dialog id="context-sheet-dialog" ref={dialogRef} className="context-sheet" aria-label={label} onCancel={(e) => { e.preventDefault(); onClose(); }}>
      <div className="context-sheet-head">
        <strong>{label}</strong>
        <button type="button" className="hud-search-btn" onClick={onClose}>{closeLabel}</button>
      </div>
      {open ? children : null}
    </dialog>
  );
}
