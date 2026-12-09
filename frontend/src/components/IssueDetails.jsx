import {useState} from 'react';
import {Camera, Link2, Star, Trash2, X} from 'lucide-react';
import {formatDate, formatDistance, statuses} from '../lib/domain.js';
import useModalAccessibility from '../hooks/useModalAccessibility.js';

export default function IssueDetails({
  issue, allIssues, history, comments, isAdmin, onClose, onFollow, onConfirmation,
  onStatus, onUrgency, onDelete, onLink, onUnlink, onAddComment, onDeleteComment, onUploadPhoto,
}) {
  const [comment, setComment] = useState('');
  const [duplicateId, setDuplicateId] = useState('');
  const [resolutionFile, setResolutionFile] = useState(null);
  const [working, setWorking] = useState(false);
  const {dialogRef, closeRef} = useModalAccessibility(onClose);

  const handleComment = async event => {
    event.preventDefault();
    if (!comment.trim()) return;
    setWorking(true);
    try {
      if (await onAddComment(issue, comment.trim())) setComment('');
    } finally {
      setWorking(false);
    }
  };

  const handlePhoto = async () => {
    if (!resolutionFile) return;
    setWorking(true);
    try {
      await onUploadPhoto(issue, resolutionFile);
      setResolutionFile(null);
    } catch {
      // The parent displays the upload error in the application alert.
    } finally {
      setWorking(false);
    }
  };

  const linkedIssues = allIssues.filter(item => issue.linked_issue_ids?.includes(item.id));
  const linkableIssues = allIssues.filter(item => item.id !== issue.id
    && item.category === issue.category && !issue.linked_issue_ids?.includes(item.id));

  return (
    <div className="overlay" onMouseDown={event => event.target === event.currentTarget && onClose()}>
      <section ref={dialogRef} className="modal details" role="dialog" aria-modal="true" aria-labelledby="issue-detail-title">
        <button ref={closeRef} type="button" className="close" onClick={onClose} aria-label="Close report details"><X/></button>
        <div className="eyebrow">REPORT #{issue.id}</div>
        <h2 id="issue-detail-title">{issue.title}</h2>
        <span className={`pill ${issue.status.replaceAll(' ', '-')}`} role="status" aria-live="polite">
          {issue.status} · simulated
        </span>
        <p>{issue.description}</p>
        {issue.image_url && <img className="report-photo" src={issue.image_url} alt={`Photo attached to ${issue.title}`}/>}

        <dl className="details-list">
          <div className="detail-line"><dt>Category</dt><dd>{issue.category}</dd></div>
          <div className="detail-line"><dt>Location</dt><dd>{issue.latitude.toFixed(5)}, {issue.longitude.toFixed(5)}</dd></div>
          {issue.shape && <div className="detail-line"><dt>Area</dt><dd>{issue.shape.type === 'circle'
            ? `Circle, radius ${formatDistance(issue.shape.radius)}` : `Line, ${issue.shape.points.length} points`}</dd></div>}
          <div className="detail-line"><dt>Reported</dt><dd>{formatDate(issue.created_at)}</dd></div>
        </dl>

        <section className="confirmations" aria-label="Community confirmations">
          <button type="button" className={issue.user_seen ? 'confirmation active' : 'confirmation'}
            aria-pressed={issue.user_seen} onClick={() => onConfirmation(issue, 'seen')}>
            I see this too <b aria-live="polite">{issue.seen_count || 0}</b>
          </button>
          <button type="button" className={issue.user_fixed ? 'confirmation active' : 'confirmation'}
            aria-pressed={issue.user_fixed} onClick={() => onConfirmation(issue, 'fixed')}>
            This seems fixed <b aria-live="polite">{issue.fixed_count || 0}</b>
          </button>
        </section>
        <p className="muted">These are anonymous classroom signals, not proof or official action.</p>
        <button type="button" className={issue.user_following ? 'confirmation active follow-button' : 'confirmation follow-button'}
          aria-pressed={issue.user_following} onClick={() => onFollow(issue)}>
          <Star size={16} aria-hidden="true"/>{issue.user_following ? 'Following this report' : 'Follow this report'}
        </button>

        <div className="priority-note">
          <b>{issue.status === 'Resolved' ? 'Resolved — excluded from queue' : `Priority ${issue.priority_score}`}</b>
          {issue.status !== 'Resolved' && <> = 2 × sightings + open days (capped at 30) + 10 if urgent.</>}
          {issue.urgent && <span> Flagged urgent {issue.urgency_source === 'admin' ? 'by an admin' : 'automatically from the report text'}.</span>}
          {issue.fixed_count > 0 && <span> {issue.fixed_count} community “seems fixed” confirmation{issue.fixed_count === 1 ? '' : 's'}.</span>}
          {issue.duplicate_count > 1 && <span> {issue.duplicate_count} nearby similar reports are automatically grouped.</span>}
        </div>

        <section className="linked-reports" aria-labelledby="linked-heading">
          <h3 id="linked-heading"><Link2 size={17} aria-hidden="true"/> Linked duplicates</h3>
          <p className="muted">Linked reports share status progress. Nearby matches above are suggestions only.</p>
          {linkedIssues.length > 0 ? <ul>{linkedIssues.map(linked => (
            <li key={linked.id}>
              <span>#{linked.id} · {linked.title} <span className="pill">{linked.status}</span></span>
              {isAdmin && <button type="button" className="text-button" onClick={() => onUnlink(issue, linked)}>Unlink</button>}
            </li>
          ))}</ul> : <p className="muted">No reports linked yet.</p>}
          {isAdmin && <div className="link-controls">
            <label htmlFor="duplicate-report">Link another report</label>
            <select id="duplicate-report" value={duplicateId} onChange={event => setDuplicateId(event.target.value)}>
              <option value="">Choose same-category report</option>
              {linkableIssues.map(item => <option key={item.id} value={item.id}>#{item.id} · {item.title}</option>)}
            </select>
            <button type="button" className="ghost" disabled={!duplicateId}
              onClick={async () => { await onLink(issue, Number(duplicateId)); setDuplicateId(''); }}>
              <Link2 size={16} aria-hidden="true"/> Link as duplicate
            </button>
          </div>}
        </section>

        <section className="timeline" aria-labelledby="timeline-heading">
          <h3 id="timeline-heading">Status timeline</h3>
          {history.map((event, index) => (
            <div className="timeline-event" key={`${event.status}-${event.changed_at}-${index}`}>
              <span className="timeline-dot" aria-hidden="true"/>
              <div><b>{event.status} <span className="muted">(simulated)</span></b>
                <time dateTime={event.changed_at}>{formatDate(event.changed_at)}</time>
                {event.photo_url && <img className="report-photo" src={event.photo_url} alt="Optional resolution photo"/>}
              </div>
            </div>
          ))}
          {!history.length && <p className="muted">No status history yet.</p>}
        </section>

        <section className="comments-section" aria-labelledby="comments-heading" aria-live="polite" aria-relevant="additions removals">
          <h3 id="comments-heading">Community updates <span className="muted">({comments.length})</span></h3>
          <form onSubmit={handleComment}>
            <label htmlFor="community-comment">Add a short update</label>
            <textarea id="community-comment" rows={3} maxLength={500} required value={comment}
              placeholder="For example: The path is still blocked today."
              onChange={event => setComment(event.target.value)}/>
            <div className="comment-form-footer"><small>{comment.length}/500</small>
              <button type="submit" className="primary" disabled={working || !comment.trim()}>Post update</button>
            </div>
          </form>
          {comments.length ? <ul className="comment-list">{comments.map(item => (
            <li key={item.id}>
              <div><b>Community member</b><time dateTime={item.created_at}>{formatDate(item.created_at)}</time></div>
              <p>{item.body}</p>
              {isAdmin && <button type="button" className="text-button" onClick={() => onDeleteComment(issue, item)}>Remove update</button>}
            </li>
          ))}</ul> : <p className="muted">No community updates yet.</p>}
        </section>

        {isAdmin ? <section className="admin-controls" aria-label="Administrator controls">
          <label htmlFor="issue-status"><b>Change status (admin)</b>
            <select id="issue-status" value={issue.status} onChange={event => onStatus(issue, event.target.value)}>
              {statuses.map(status => <option key={status}>{status}</option>)}
            </select>
          </label>
          <label className="urgency-toggle" htmlFor="issue-urgent">
            <input id="issue-urgent" type="checkbox" checked={issue.urgent}
              onChange={event => onUrgency(issue, event.target.checked)}/>
            <b>Urgent</b> <span className="muted">(overrides the automatic flag)</span>
          </label>
          {issue.status === 'Resolved' && <div className="field">
            <label htmlFor="resolution-photo"><b>Resolution photo (optional)</b></label>
            <input id="resolution-photo" type="file" accept="image/png,image/jpeg,image/webp"
              onChange={event => setResolutionFile(event.target.files?.[0] || null)}/>
            <button type="button" className="ghost" disabled={!resolutionFile || working} onClick={handlePhoto}>
              <Camera size={16} aria-hidden="true"/> Upload resolution photo
            </button>
          </div>}
          <button type="button" className="danger" onClick={() => onDelete(issue)}>
            <Trash2 size={16} aria-hidden="true"/> Delete report
          </button>
        </section> : <p className="muted">Only an admin can change status, link duplicates, or moderate updates.</p>}
      </section>
    </div>
  );
}