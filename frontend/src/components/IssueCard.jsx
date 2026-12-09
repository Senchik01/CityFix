import {Check, Eye, MessageCircle, Star} from 'lucide-react';
import {categorySymbols} from '../lib/domain.js';

export default function IssueCard({issue, onSelect}) {
  return (
    <button
      type="button"
      className="report"
      onClick={() => onSelect(issue)}
      aria-label={`Open report ${issue.title}, status ${issue.status}`}
    >
      <span className="report-icon" aria-hidden="true">{categorySymbols[issue.category]}</span>
      <span className="report-text">
        <strong>{issue.title}</strong>
        <small>
          {issue.category} · #{issue.id} · <Eye size={13} aria-hidden="true"/> {issue.seen_count || 0}
          {' · '}<Check size={13} aria-hidden="true"/> {issue.fixed_count || 0}
          {' · '}<MessageCircle size={13} aria-hidden="true"/> {issue.comment_count || 0}
          {issue.duplicate_count > 1 ? ` · ${issue.duplicate_count} nearby` : ''}
          {issue.linked_issue_ids?.length ? ` · ${issue.linked_issue_ids.length} linked` : ''}
          {issue.user_following ? <><span aria-hidden="true"> · </span><Star size={13} aria-label="Following"/></> : null}
        </small>
      </span>
      {issue.urgent && issue.status !== 'Resolved' && <span className="pill urgent">Urgent</span>}
      <span className={`pill ${issue.status.replaceAll(' ', '-')}`}>{issue.status}</span>
      {issue.priority_score > 0 && <span className="sr-only"> Priority score {issue.priority_score}</span>}
    </button>
  );
}