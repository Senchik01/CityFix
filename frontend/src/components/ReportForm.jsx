import {useEffect, useState} from 'react';
import {Circle, CircleMarker, MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap, useMapEvents} from 'react-leaflet';
import {ArrowRight, X} from 'lucide-react';
import {categories, defaultShape, initialMapCenter, statusColors} from '../lib/domain.js';
import useModalAccessibility from '../hooks/useModalAccessibility.js';
import SimilarReports, {useSimilarReports} from './SimilarReports.jsx';
import SmartSuggestion from './SmartSuggestion.jsx';

const emptyForm = {title: '', description: '', category: 'Road', latitude: initialMapCenter[0], longitude: initialMapCenter[1]};

function MapPicker({onPick}) {
  useMapEvents({click: event => onPick([event.latlng.lat, event.latlng.lng])});
  return null;
}

function PickerCenter({center}) {
  const map = useMap();
  useEffect(() => {
    if (map.getCenter().lat !== center[0] || map.getCenter().lng !== center[1]) {
      map.setView(center, map.getZoom(), {animate: false});
    }
  }, [center, map]);
  return null;
}

function formatRadius(radius) {
  return radius >= 1000 ? `${(radius / 1000).toFixed(1)} km` : `${radius} m`;
}

export default function ReportForm({voterId, onClose, onSubmit, onConfirmExisting}) {
  const [form, setForm] = useState(emptyForm);
  const [shapeType, setShapeType] = useState(defaultShape.Road);
  const [radius, setRadius] = useState(50);
  const [points, setPoints] = useState([]);
  const [image, setImage] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const {dialogRef, closeRef} = useModalAccessibility(onClose);
  const center = [form.latitude, form.longitude];
  const similarReports = useSimilarReports({...form, voterId});

  const setCoordinate = (key, value) => {
    setForm(current => ({...current, [key]: Number(value)}));
  };

  const pick = ([latitude, longitude]) => {
    setForm(current => ({...current, latitude, longitude}));
    if (shapeType === 'line') {
      if (points.length >= 200) {
        setError('A line can contain no more than 200 points.');
      } else {
        setPoints(current => [...current, [latitude, longitude]]);
        setError('');
      }
    }
  };

  const addPoint = () => {
    if (points.length >= 200) {
      setError('A line can contain no more than 200 points.');
      return;
    }
    setPoints(current => [...current, center]);
    setError('');
  };

  const changeShape = nextShape => {
    setShapeType(nextShape);
    setPoints([]);
    setError('');
  };

  const changeCategory = category => {
    setForm(current => ({...current, category}));
    changeShape(defaultShape[category] || 'point');
  };

  const submit = async event => {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      if (shapeType === 'line' && points.length < 2) throw new Error('Add at least two points for a line.');
      const body = new FormData();
      Object.entries(form).forEach(([key, value]) => body.append(key, value));
      if (image) body.append('image', image);
      if (shapeType === 'circle') body.append('shape', JSON.stringify({type: 'circle', radius}));
      if (shapeType === 'line') body.append('shape', JSON.stringify({type: 'line', points}));
      await onSubmit(body);
    } catch (submitError) {
      setError(submitError.message || 'Could not submit report.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="overlay" onMouseDown={event => event.target === event.currentTarget && onClose()}>
      <section ref={dialogRef} className="modal report-form-modal" role="dialog" aria-modal="true" aria-labelledby="report-form-heading">
        <button ref={closeRef} type="button" className="close" onClick={onClose} aria-label="Close report form"><X/></button>
        <div className="eyebrow">NEW COMMUNITY REPORT</div>
        <h2 id="report-form-heading">Report a city issue</h2>
        <p className="muted">This classroom prototype does not submit reports to city authorities.</p>
        {error && <p className="error" role="alert">{error}</p>}
        <form onSubmit={submit}>
          <label className="field" htmlFor="report-title"><b>Title</b>
            <input id="report-title" required minLength={3} maxLength={100} value={form.title}
              placeholder="e.g. Broken streetlight" onChange={event => setForm({...form, title: event.target.value})}/>
          </label>
          <label className="field" htmlFor="report-description"><b>Description</b>
            <textarea id="report-description" required minLength={5} maxLength={2000} rows={3}
              value={form.description} placeholder="Describe what happened..."
              onChange={event => setForm({...form, description: event.target.value})}/>
          </label>
          <SmartSuggestion title={form.title} description={form.description} category={form.category}
            onApplyCategory={changeCategory}/>
          <label className="field" htmlFor="report-category"><b>Category</b>
            <select id="report-category" value={form.category} onChange={event => changeCategory(event.target.value)}>
              {categories.map(category => <option key={category}>{category}</option>)}
            </select>
          </label>

          <fieldset className="field location-field">
            <legend>Location and area</legend>
            <div className="shape-tabs" role="group" aria-label="Report geometry">
              {['point', 'circle', 'line'].map(type => (
                <button type="button" key={type} className={shapeType === type ? 'active' : ''}
                  aria-pressed={shapeType === type} onClick={() => changeShape(type)}>
                  {type[0].toUpperCase() + type.slice(1)}
                </button>
              ))}
            </div>
            {shapeType === 'circle' && <label className="field" htmlFor="report-radius">
              <span>Radius: <b>{formatRadius(radius)}</b></span>
              <input id="report-radius" type="range" min="10" max="3000" step="10" value={radius}
                onChange={event => setRadius(Number(event.target.value))}/>
            </label>}
            {shapeType === 'line' && <div className="shape-tabs" aria-label="Line points">
              <button type="button" onClick={() => setPoints(current => current.slice(0, -1))} disabled={!points.length}>Undo point</button>
              <button type="button" onClick={() => setPoints([])} disabled={!points.length}>Clear points</button>
              <button type="button" onClick={addPoint} disabled={points.length >= 200}>Add coordinate</button>
              <span className="muted">{points.length} / 200 points</span>
            </div>}
            <div className="coordinate-fields">
              <label htmlFor="report-latitude">Latitude
                <input id="report-latitude" type="number" min="-90" max="90" step="any" required
                  value={form.latitude} onChange={event => setCoordinate('latitude', event.target.value)}/>
              </label>
              <label htmlFor="report-longitude">Longitude
                <input id="report-longitude" type="number" min="-180" max="180" step="any" required
                  value={form.longitude} onChange={event => setCoordinate('longitude', event.target.value)}/>
              </label>
            </div>
            <div className="pick-map" aria-label="Choose report location on the map">
              <MapContainer center={center} zoom={13} scrollWheelZoom aria-label="Location picker map">
                <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/>
                <MapPicker onPick={pick}/>
                <PickerCenter center={center}/>
                {shapeType !== 'line' && <Marker position={center} title="Selected report location"/>}
                {shapeType === 'circle' && <Circle center={center} radius={radius}
                  pathOptions={{color: statusColors.New, fillColor: statusColors.New, fillOpacity: 0.18}}/>}
                {shapeType === 'line' && points.length > 1 && <Polyline positions={points} pathOptions={{color: statusColors.New, weight: 5}}/>}
                {shapeType === 'line' && points.map((point, index) => <CircleMarker key={`${point[0]}-${point[1]}-${index}`}
                  center={point} radius={5} pathOptions={{color: statusColors.New}}/>)}
                {similarReports.map(report => (
                  <CircleMarker key={`similar-${report.id}`} center={[report.latitude, report.longitude]} radius={7}
                    pathOptions={{color: '#6f7f75', fillColor: '#a7b4ac', fillOpacity: 0.8, weight: 2}}>
                    <Tooltip>#{report.id} · {report.title}</Tooltip>
                  </CircleMarker>
                ))}
              </MapContainer>
            </div>
            <small className="muted">Click the map to set the location{shapeType === 'line' ? ' and add a line point' : ''}; coordinates can also be typed directly.{similarReports.length > 0 && ' Grey dots are existing reports nearby.'}</small>
            <SimilarReports reports={similarReports} onConfirm={onConfirmExisting}/>
          </fieldset>

          <label className="field" htmlFor="report-image"><b>Photo (optional, max 5 MB)</b>
            <input id="report-image" type="file" accept="image/png,image/jpeg,image/webp"
              onChange={event => setImage(event.target.files?.[0] || null)}/>
          </label>
          <button type="submit" className="primary submit" disabled={saving}>
            {saving ? 'Saving…' : 'Submit report'} <ArrowRight size={17} aria-hidden="true"/>
          </button>
        </form>
      </section>
    </div>
  );
}