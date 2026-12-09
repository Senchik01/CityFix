import {useEffect, useState} from 'react';
import {AlertTriangle, Check, Sparkles} from 'lucide-react';
import {jsonOptions, request} from '../lib/api.js';
import {categorySymbols} from '../lib/domain.js';

// Below this confidence the model is guessing; showing such a hint would only mislead.
const MIN_CONFIDENCE = 0.45;
const DEBOUNCE_MS = 500;

function useSuggestion(title, description) {
  const [suggestion, setSuggestion] = useState(null);

  useEffect(() => {
    if (`${title} ${description}`.trim().length < 5) {
      setSuggestion(null);
      return undefined;
    }
    let active = true;
    const timer = setTimeout(() => {
      request('/api/ml/suggest', jsonOptions('POST', {title, description}))
        .then(result => { if (active) setSuggestion(result.suggestion); })
        .catch(() => { if (active) setSuggestion(null); });
    }, DEBOUNCE_MS);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [title, description]);

  return suggestion;
}

const percent = value => `${Math.round(value * 100)}%`;

export default function SmartSuggestion({title, description, category, onApplyCategory}) {
  const suggestion = useSuggestion(title, description);
  if (!suggestion) return null;
  const {category: guess, urgency} = suggestion;
  const confident = guess.confidence >= MIN_CONFIDENCE;
  if (!confident && !urgency.urgent) return null;

  return (
    <div className="smart-suggestion" role="status" aria-live="polite">
      {confident && (guess.label === category
        ? <p><Check size={15} aria-hidden="true"/>
          <span>Category <b>{guess.label}</b> matches the description ({percent(guess.confidence)}).</span></p>
        : <p>
          <Sparkles size={15} aria-hidden="true"/>
          <span>Looks like <b>{categorySymbols[guess.label]} {guess.label}</b> ({percent(guess.confidence)})
            {guess.keywords.length > 0 && <> based on “{guess.keywords.join('”, “')}”</>}.</span>
          <button type="button" className="ghost" onClick={() => onApplyCategory(guess.label)}>Use {guess.label}</button>
        </p>)}
      {urgency.urgent && <p className="urgent-hint">
        <AlertTriangle size={15} aria-hidden="true"/>
        <span>This may be <b>urgent</b>{urgency.keywords.length > 0 && <> (“{urgency.keywords.join('”, “')}”)</>}.
          It will be raised in the admin review queue.</span>
      </p>}
      <small className="muted">Automatic suggestion from a small classroom model; it can be wrong.</small>
    </div>
  );
}
