import {useEffect} from 'react';
import {Circle, CircleMarker, MapContainer, Marker, Polyline, TileLayer, useMap} from 'react-leaflet';
import {divIcon} from 'leaflet';
import {statusColors} from '../lib/domain.js';

function MapFocus({center}) {
  const map = useMap();
  useEffect(() => {
    if (center) map.flyTo(center, Math.max(map.getZoom(), 13), {duration: 0.4});
  }, [center, map]);
  return null;
}

function marker(status, selected) {
  const color = statusColors[status] || statusColors.New;
  const border = selected ? '#18392e' : '#fff';
  return divIcon({
    className: 'issue-pin',
    html: `<span style="background:${color};border-color:${border}"></span>`,
    iconSize: [26, 26],
    iconAnchor: [13, 13],
  });
}

function IssueGeometry({issue, onSelect, selected}) {
  const position = [issue.latitude, issue.longitude];
  const eventHandlers = {click: () => onSelect(issue)};
  const color = statusColors[issue.status] || statusColors.New;
  return (
    <>
      <Marker
        position={position}
        icon={marker(issue.status, selected)}
        eventHandlers={eventHandlers}
        title={`${issue.title} — ${issue.status}`}
        keyboard
      />
      {issue.shape?.type === 'circle' && (
        <Circle center={position} radius={issue.shape.radius} eventHandlers={eventHandlers}
          pathOptions={{color, fillColor: color, fillOpacity: 0.16, weight: 2}}/>
      )}
      {issue.shape?.type === 'line' && (
        <Polyline positions={issue.shape.points} eventHandlers={eventHandlers}
          pathOptions={{color, weight: 5, opacity: 0.8}}/>
      )}
    </>
  );
}

export default function IssueMap({issues, hotspots, center, userLocation, selectedId, onSelect}) {
  return (
    <div className="map-frame" aria-label="Map of community reports">
      <MapContainer center={center} zoom={13} scrollWheelZoom aria-label="Interactive issue map">
        <TileLayer
          attribution="&copy; OpenStreetMap contributors"
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <MapFocus center={center}/>
        {issues.map(issue => (
          <IssueGeometry key={issue.id} issue={issue} onSelect={onSelect} selected={issue.id === selectedId}/>
        ))}
        {hotspots.map((hotspot, index) => {
          const issue = issues.find(item => hotspot.issue_ids.includes(item.id));
          if (!issue) return null;
          return (
            <CircleMarker
              key={`hotspot-${index}`}
              center={[hotspot.latitude, hotspot.longitude]}
              radius={18}
              eventHandlers={{click: () => onSelect(issue)}}
              pathOptions={{color: '#c94938', fillColor: '#f5745a', fillOpacity: 0.24, weight: 2}}
            />
          );
        })}
        {userLocation && <CircleMarker center={userLocation} radius={7} pathOptions={{color: '#2568c9', fillColor: '#4f95ff', fillOpacity: 0.9}}/>}
      </MapContainer>
      <p className="sr-only">Map pins are keyboard-focusable. Select a pin to open its report details.</p>
    </div>
  );
}