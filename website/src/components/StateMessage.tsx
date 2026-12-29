interface Props {
  title: string;
  body?: string;
  actionLabel?: string;
  onAction?: () => void;
  skeleton?: boolean;
}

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
