import {categories, categoryFilters, dateRanges, statusFilters} from '../lib/domain.js';

export default function IssueFilters({filters, onChange, distanceEnabled}) {
  return (
    <div className="filter-toolbar" role="search" aria-label="Filter reports">
      <label className="filter-search">
        <span>Search reports</span>
        <input
          type="search"
          value={filters.search}
          onChange={event => onChange('search', event.target.value)}
          placeholder="Search title or description"
        />
      </label>
      <label>
        <span>Category</span>
        <select value={filters.category} onChange={event => onChange('category', event.target.value)}>
          {categoryFilters.map(category => <option key={category}>{category}</option>)}
        </select>
      </label>
      <label>
        <span>Status</span>
        <select value={filters.status} onChange={event => onChange('status', event.target.value)}>
          {statusFilters.map(status => <option key={status}>{status}</option>)}
        </select>
      </label>
      <label>
        <span>Date range</span>
        <select value={filters.date} onChange={event => onChange('date', event.target.value)}>
          {Object.keys(dateRanges).map(range => <option key={range}>{range}</option>)}
        </select>
      </label>
      <label>
        <span>Distance</span>
        <select
          value={filters.distance}
          onChange={event => onChange('distance', event.target.value)}
          disabled={!distanceEnabled && filters.distance !== 'All distances'}
          aria-describedby={!distanceEnabled ? 'distance-help' : undefined}
        >
          <option>All distances</option>
          <option value="1000">Within 1 km</option>
          <option value="3000">Within 3 km</option>
          <option value="5000">Within 5 km</option>
          <option value="10000">Within 10 km</option>
        </select>
      </label>
      {!distanceEnabled && <span id="distance-help" className="sr-only">Use your location to enable distance filtering.</span>}
      <span className="sr-only">Available categories: {categories.join(', ')}.</span>
    </div>
  );
}