export const categories = ['Road', 'Lighting', 'Waste', 'Sidewalk', 'Other'];
export const statuses = ['New', 'Under Review', 'In Progress', 'Resolved'];
export const categorySymbols = {Road: '🚧', Lighting: '💡', Waste: '🗑️', Sidewalk: '🚶', Other: '📍'};
export const statusColors = {New: '#ed7754', 'Under Review': '#5b8bd9', 'In Progress': '#e2ac45', Resolved: '#2b9e77'};
export const statusFilters = ['All', ...statuses];
export const categoryFilters = ['All', ...categories];
export const dateRanges = {'All time': null, 'Last 24 hours': 1, 'Last 7 days': 7, 'Last 30 days': 30};
export const initialMapCenter = [43.2389, 76.8897];
export const defaultShape = {Road: 'line', Sidewalk: 'line', Lighting: 'point', Waste: 'circle', Other: 'circle'};

export function createVoterId() {
  try {
    const saved = window.localStorage.getItem('cityfix-voter-id');
    if (saved && /^[a-zA-Z0-9_-]{16,80}$/.test(saved)) return saved;
    const id = window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`;
    window.localStorage.setItem('cityfix-voter-id', id);
    return id;
  } catch {
    return window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  }
}

export function distanceMeters(origin, point) {
  const radians = value => value * Math.PI / 180;
  const [lat1, lon1] = origin;
  const lat2 = point.latitude;
  const lon2 = point.longitude;
  const dLat = radians(lat2 - lat1);
  const dLon = radians(lon2 - lon1);
  const value = Math.sin(dLat / 2) ** 2
    + Math.cos(radians(lat1)) * Math.cos(radians(lat2)) * Math.sin(dLon / 2) ** 2;
  return 6371000 * 2 * Math.atan2(Math.sqrt(value), Math.sqrt(1 - value));
}

export function formatDistance(meters) {
  return meters >= 1000 ? `${(meters / 1000).toFixed(1)} km` : `${Math.round(meters)} m`;
}

export function formatDate(value) {
  return new Date(value).toLocaleString();
}