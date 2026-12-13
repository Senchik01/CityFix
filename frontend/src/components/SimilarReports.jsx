import {useEffect, useState} from 'react';
import {Check, Eye, Users} from 'lucide-react';
import {jsonOptions, request} from '../lib/api.js';
import {categorySymbols, formatDistance} from '../lib/domain.js';

const DEBOUNCE_MS = 400;
// Mirrors the backend's cross-category threshold for showing "similar description".
const SIMILAR_TEXT = 0.45;

export function useSimilarReports({latitude, longitude, category, title, description, voterId}) {
  const [reports, setReports] = useState([]);

  useEffect(() => {
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
      setReports([]);
      return undefined;
    }
    let active = true;
    const timer = setTimeout(() => {
      request('/api/issues/similar', jsonOptions('POST', {
        latitude, longitude, category, title, description, voter_id: voterId,
      }))
        .then(result => { if (active) setReports(result); })
        .catch(() => { if (active) setReports([]); });
    }, DEBOUNCE_MS);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [latitude, longitude, category, title, description, voterId]);

  return reports;
}

export default function SimilarReports({reports, onConfirm}) {
  const [working, setWorking] = useState(null);
  if (!reports.length) return null;

  const confirm = async report => {
    setWorking(report.id);
    try {
      await onConfirm(report);
    } finally {
      setWorking(null);
    }
  };

  return (
    <section className="similar-reports" aria-labelledby="similar-heading" aria-live="polite">
      <h3 id="similar-heading"><Users size={16} aria-hidden="true"/> Someone may have reported this already ({reports.length})</h3>
      <p className="muted">If one of these is your problem, confirm it instead: one report with more sightings gets attention faster.</p>
      <ul>{reports.map(report => (
        <li key={report.id}>
          <span className="similar-icon" aria-hidden="true">{categorySymbols[report.category]}</span>
          <span className="similar-text">
            <b>#{report.id} · {report.title}</b>
            <small>
              {formatDistance(report.distance_m)} away · {report.status}
              {' · '}<Eye size={12} aria-hidden="true"/> {report.seen_count}
              {report.text_similarity >= SIMILAR_TEXT && ' · similar description'}
              {!report.same_category && ` · filed as ${report.category}`}
            </small>
          </span>
          {report.user_seen
            ? <span className="similar-done"><Check size={14} aria-hidden="true"/> You confirmed this</span>
            : <button type="button" className="ghost" disabled={working !== null} onClick={() => confirm(report)}>
              {working === report.id ? 'Confirming…' : 'Same problem — confirm'}
            </button>}
        </li>
      ))}</ul>
    </section>
  );
}
