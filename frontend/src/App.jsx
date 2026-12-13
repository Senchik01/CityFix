import {useEffect, useMemo, useState} from 'react';
import {
  AlertTriangle, CheckCircle2, Clock3, LayoutDashboard, List, Lock, LogOut,
  MapPin, Plus, RefreshCw, Search, Star, X,
} from 'lucide-react';
import IssueCard from './components/IssueCard.jsx';
import IssueDetails from './components/IssueDetails.jsx';
import IssueFilters from './components/IssueFilters.jsx';
import IssueMap from './components/IssueMap.jsx';
import LoginDialog from './components/LoginDialog.jsx';
import ReportForm from './components/ReportForm.jsx';
import TrendChart from './components/TrendChart.jsx';
import {authHeaders, jsonOptions, request} from './lib/api.js';
import {
  categories, categorySymbols, createVoterId, dateRanges, distanceMeters,
  formatDate, formatDistance, initialMapCenter,
} from './lib/domain.js';

const pages = {
  map: 'Explore your city',
  reports: 'Community reports',
  following: 'Following & updates',
  queue: 'Priority review queue',
  dashboard: 'City overview',
};

function readToken() {
  try {
    return window.localStorage.getItem('token') || '';
  } catch {
    return '';
  }
}

function App() {
  const [issues, setIssues] = useState([]);
  const [hotspots, setHotspots] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [page, setPage] = useState('map');
  const [selected, setSelected] = useState(null);
  const [adding, setAdding] = useState(false);
  const [voterId] = useState(createVoterId);
  const [token, setToken] = useState(readToken);
  const [loginOpen, setLoginOpen] = useState(false);
  const [history, setHistory] = useState([]);
  const [comments, setComments] = useState([]);
  const [updates, setUpdates] = useState([]);
  const [trends, setTrends] = useState([]);
  const [mapCenter, setMapCenter] = useState(initialMapCenter);
  const [userLocation, setUserLocation] = useState(null);
  const [filters, setFilters] = useState({search: '', category: 'All', status: 'All', date: 'All time', distance: 'All distances'});
  const [detailRevision, setDetailRevision] = useState(0);

  const isAdmin = Boolean(token);

  const refresh = async () => {
    setLoading(true);
    try {
      const [reportList, hotspotList] = await Promise.all([
        request(`/api/issues?voter_id=${encodeURIComponent(voterId)}`),
        request('/api/hotspots'),
      ]);
      setIssues(reportList);
      setHotspots(hotspotList);
      setSelected(current => current ? reportList.find(issue => issue.id === current.id) || null : null);
      setError('');
      return reportList;
    } catch (requestError) {
      setError(requestError.message === 'Failed to fetch'
        ? 'Cannot reach the backend. Start FastAPI first.' : requestError.message);
      throw requestError;
    } finally {
      setLoading(false);
    }
  };

  const loadFollowedUpdates = async () => {
    try {
      setUpdates(await request(`/api/updates?voter_id=${encodeURIComponent(voterId)}`));
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const signOut = () => {
    if (token) fetch('/api/auth/logout', {method: 'POST', headers: authHeaders(token)}).catch(() => {});
    try {
      window.localStorage.removeItem('token');
    } catch {
      // The app remains usable for public reports when browser storage is unavailable.
    }
    setToken('');
    setPage(current => current === 'dashboard' || current === 'queue' ? 'map' : current);
  };

  const handleAdminError = requestError => {
    if (requestError.status === 401) signOut();
    setError(requestError.message);
  };

  useEffect(() => {
    refresh().catch(() => {});
  }, []);

  useEffect(() => {
    if (!token) return;
    request('/api/auth/me', {headers: authHeaders(token)}).catch(() => signOut());
  }, []);

  useEffect(() => {
    if (!selected) {
      setHistory([]);
      setComments([]);
      return undefined;
    }
    let active = true;
    Promise.all([
      request(`/api/issues/${selected.id}/history`),
      request(`/api/issues/${selected.id}/comments`),
    ]).then(([statusHistory, issueComments]) => {
      if (active) {
        setHistory(statusHistory);
        setComments(issueComments);
      }
    }).catch(requestError => {
      if (active) setError(requestError.message);
    });
    return () => { active = false; };
  }, [selected?.id, detailRevision]);

  useEffect(() => {
    if (page === 'following') loadFollowedUpdates();
  }, [page]);

  useEffect(() => {
    if (page !== 'dashboard' || !isAdmin) return;
    request('/api/admin/analytics/trends?weeks=12', {headers: authHeaders(token)})
      .then(setTrends)
      .catch(handleAdminError);
  }, [page, isAdmin, token]);

  const visibleIssues = useMemo(() => {
    const ageDays = dateRanges[filters.date];
    return issues.filter(issue => {
      if (filters.category !== 'All' && issue.category !== filters.category) return false;
      if (filters.status !== 'All' && issue.status !== filters.status) return false;
      if (ageDays && Date.now() - new Date(issue.created_at).getTime() > ageDays * 86400000) return false;
      if (filters.search && !`${issue.title} ${issue.description}`.toLowerCase().includes(filters.search.toLowerCase())) return false;
      if (page === 'following' && !issue.user_following) return false;
      if (page === 'queue' && issue.status === 'Resolved') return false;
      if (filters.distance !== 'All distances' && userLocation
        && distanceMeters(userLocation, issue) > Number(filters.distance)) return false;
      return true;
    }).sort((left, right) => page === 'queue'
      ? right.priority_score - left.priority_score || right.open_days - left.open_days || left.id - right.id
      : right.id - left.id);
  }, [issues, filters, userLocation, page]);

  const totals = useMemo(() => ({
    all: issues.length,
    new: issues.filter(issue => issue.status === 'New').length,
    review: issues.filter(issue => issue.status === 'Under Review').length,
    progress: issues.filter(issue => issue.status === 'In Progress').length,
    resolved: issues.filter(issue => issue.status === 'Resolved').length,
  }), [issues]);

  const changeFilter = (key, value) => {
    setFilters(current => ({...current, [key]: value}));
    if (key === 'distance' && value !== 'All distances' && !userLocation) {
      setError('Use your location before filtering by distance.');
    }
  };

  const selectIssue = issue => {
    setMapCenter([issue.latitude, issue.longitude]);
    setSelected(issue);
  };

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      setError('Location access is not available in this browser.');
      return;
    }
    navigator.geolocation.getCurrentPosition(position => {
      const location = [position.coords.latitude, position.coords.longitude];
      setUserLocation(location);
      setMapCenter(location);
      setFilters(current => ({...current, distance: '3000'}));
      setError('');
    }, () => setError('Could not access your location. Check browser permission and try again.'), {
      enableHighAccuracy: false,
      timeout: 10000,
      maximumAge: 60000,
    });
  };

  const submitReport = async body => {
    try {
      await request('/api/issues', {method: 'POST', body});
      setAdding(false);
      setPage('reports');
      await refresh();
    } catch (requestError) {
      setError(requestError.message);
      throw requestError;
    }
  };

  const confirmExisting = async report => {
    try {
      if (!report.user_seen) {
        await request(`/api/issues/${report.id}/confirmations/seen`, jsonOptions('PUT', {voter_id: voterId}));
      }
      setAdding(false);
      const reportList = await refresh();
      const issue = reportList.find(item => item.id === report.id);
      if (issue) selectIssue(issue);
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const toggleConfirmation = async (issue, kind) => {
    const active = issue[`user_${kind}`];
    const endpoint = `/api/issues/${issue.id}/confirmations/${kind}`;
    const path = active ? `${endpoint}?voter_id=${encodeURIComponent(voterId)}` : endpoint;
    try {
      await request(path, jsonOptions(active ? 'DELETE' : 'PUT', active ? undefined : {voter_id: voterId}));
      await refresh();
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const toggleFollow = async issue => {
    const path = `/api/issues/${issue.id}/follow`;
    const url = issue.user_following ? `${path}?voter_id=${encodeURIComponent(voterId)}` : path;
    try {
      await request(url, jsonOptions(issue.user_following ? 'DELETE' : 'PUT', issue.user_following ? undefined : {voter_id: voterId}));
      await refresh();
      if (page === 'following') await loadFollowedUpdates();
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const updateStatus = async (issue, status) => {
    try {
      await request(`/api/issues/${issue.id}/status`, jsonOptions('PATCH', {status}, token));
      await refresh();
      setDetailRevision(revision => revision + 1);
    } catch (requestError) {
      handleAdminError(requestError);
    }
  };

  const updateUrgency = async (issue, urgent) => {
    try {
      await request(`/api/issues/${issue.id}/urgency`, jsonOptions('PATCH', {urgent}, token));
      await refresh();
    } catch (requestError) {
      handleAdminError(requestError);
    }
  };

  const linkDuplicates = async (issue, duplicate) => {
    try {
      await request(`/api/admin/issues/${issue.id}/duplicates/${duplicate}`, {method: 'POST', headers: authHeaders(token)});
      await refresh();
    } catch (requestError) {
      handleAdminError(requestError);
    }
  };

  const unlinkDuplicates = async (issue, duplicate) => {
    try {
      await request(`/api/admin/issues/${issue.id}/duplicates/${duplicate.id}`, {
        method: 'DELETE', headers: authHeaders(token),
      });
      await refresh();
    } catch (requestError) {
      handleAdminError(requestError);
    }
  };

  const addComment = async (issue, body) => {
    try {
      await request(`/api/issues/${issue.id}/comments`, jsonOptions('POST', {voter_id: voterId, body}));
      setDetailRevision(revision => revision + 1);
      await loadFollowedUpdates();
      return true;
    } catch (requestError) {
      setError(requestError.message);
      return false;
    }
  };

  const deleteComment = async (issue, comment) => {
    try {
      await request(`/api/issues/${issue.id}/comments/${comment.id}`, {method: 'DELETE', headers: authHeaders(token)});
      setDetailRevision(revision => revision + 1);
      await loadFollowedUpdates();
    } catch (requestError) {
      handleAdminError(requestError);
    }
  };

  const uploadResolutionPhoto = async (issue, file) => {
    const body = new FormData();
    body.append('image', file);
    try {
      await request(`/api/issues/${issue.id}/resolution-photo`, {
        method: 'POST', headers: authHeaders(token), body,
      });
      setDetailRevision(revision => revision + 1);
    } catch (requestError) {
      handleAdminError(requestError);
      throw requestError;
    }
  };

  const deleteIssue = async issue => {
    if (!window.confirm(`Delete report #${issue.id}?`)) return;
    try {
      await request(`/api/issues/${issue.id}`, {method: 'DELETE', headers: authHeaders(token)});
      setSelected(null);
      await refresh();
    } catch (requestError) {
      handleAdminError(requestError);
    }
  };

  const login = async password => {
    try {
      const result = await request('/api/auth/login', jsonOptions('POST', {password}));
      let storageError = '';
      try {
        window.localStorage.setItem('token', result.token);
      } catch {
        storageError = 'Browser storage is disabled; the admin session will not survive reload.';
      }
      setToken(result.token);
      setLoginOpen(false);
      setError(storageError);
    } catch (requestError) {
      setError(requestError.message);
    }
  };

  const openPage = nextPage => {
    if ((nextPage === 'queue' || nextPage === 'dashboard') && !isAdmin) return;
    setPage(nextPage);
  };

  const followedCount = issues.filter(issue => issue.user_following).length;
  const pageIssues = visibleIssues;

  return (
    <div className="app">
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <aside className="sidebar">
        <div className="brand"><span className="brand-icon" aria-hidden="true">✦</span>
          <span>city<span className="brand-green">fix</span><small>COMMUNITY PLATFORM</small></span>
        </div>
        <div className="nav-title">WORKSPACE</div>
        <nav aria-label="Main navigation">
          <button type="button" className={`nav ${page === 'map' ? 'active' : ''}`} aria-current={page === 'map' ? 'page' : undefined} onClick={() => openPage('map')}>
            <MapPin size={19} aria-hidden="true"/> Explore map
          </button>
          <button type="button" className={`nav ${page === 'reports' ? 'active' : ''}`} aria-current={page === 'reports' ? 'page' : undefined} onClick={() => openPage('reports')}>
            <List size={19} aria-hidden="true"/> All reports
          </button>
          <button type="button" className={`nav ${page === 'following' ? 'active' : ''}`} aria-current={page === 'following' ? 'page' : undefined} onClick={() => openPage('following')}>
            <Star size={19} aria-hidden="true"/> Following <span className="nav-count">{followedCount}</span>
          </button>
          {isAdmin && <>
            <button type="button" className={`nav ${page === 'queue' ? 'active' : ''}`} aria-current={page === 'queue' ? 'page' : undefined} onClick={() => openPage('queue')}>
              <AlertTriangle size={19} aria-hidden="true"/> Review queue
            </button>
            <button type="button" className={`nav ${page === 'dashboard' ? 'active' : ''}`} aria-current={page === 'dashboard' ? 'page' : undefined} onClick={() => openPage('dashboard')}>
              <LayoutDashboard size={19} aria-hidden="true"/> Dashboard
            </button>
          </>}
        </nav>
        <div className="side-bottom">
          {isAdmin
            ? <button type="button" className="nav" onClick={signOut}><LogOut size={19} aria-hidden="true"/> Log out (admin)</button>
            : <button type="button" className="nav" onClick={() => setLoginOpen(true)}><Lock size={19} aria-hidden="true"/> Admin login</button>}
          <div className="side-card"><div>🌱 <b>Better streets, together.</b></div><p>Report issues and help make your neighborhood a better place.</p></div>
          <div className="demo-note">● Classroom demo · Almaty</div>
        </div>
      </aside>

      <main id="main-content" tabIndex="-1">
        <header className="page-header">
          <div>
            <div className="eyebrow">CITYFIX / {page.toUpperCase()}</div>
            <h1>{pages[page]}</h1>
            <p className="subtitle">See what needs attention and help improve your neighborhood.</p>
          </div>
          <button type="button" className="primary" onClick={() => setAdding(true)}><Plus size={18} aria-hidden="true"/> Report an issue</button>
        </header>

        {error && <div className="error" role="alert"><span>{error}</span><button type="button" onClick={() => setError('')} aria-label="Dismiss message"><X size={17}/></button></div>}

        <section className="stats" aria-label="Report totals">
          <div className="stat"><div className="stat-header">Total reports <MapPin size={18} aria-hidden="true"/></div><strong>{totals.all}</strong><small>Community submissions</small></div>
          <div className="stat"><div className="stat-header">New issues <AlertTriangle size={18} aria-hidden="true"/></div><strong>{totals.new}</strong><small>Awaiting attention</small></div>
          <div className="stat"><div className="stat-header">Under review <Search size={18} aria-hidden="true"/></div><strong>{totals.review}</strong><small>Checked by admin</small></div>
          <div className="stat"><div className="stat-header">In progress <Clock3 size={18} aria-hidden="true"/></div><strong>{totals.progress}</strong><small>Being addressed (demo)</small></div>
          <div className="stat"><div className="stat-header">Resolved <CheckCircle2 size={18} aria-hidden="true"/></div><strong>{totals.resolved}</strong><small>Marked completed (demo)</small></div>
        </section>

        {page !== 'dashboard' && <IssueFilters filters={filters} onChange={changeFilter} distanceEnabled={Boolean(userLocation)}/>}

        {page === 'map' && <div className="map-layout">
          <section className="map-shell" aria-labelledby="map-heading">
            <div className="section-top"><div><h2 id="map-heading">Issues near you</h2><p>Almaty, Kazakhstan · Confirmed hotspots are outlined in red.</p></div>
              <div className="map-actions">
                <button type="button" className="ghost" onClick={useMyLocation}><MapPin size={16} aria-hidden="true"/> Use my location</button>
                <button type="button" className="ghost" onClick={() => refresh().catch(() => {})} disabled={loading} aria-label="Refresh reports">
                  <RefreshCw size={16} aria-hidden="true"/> Refresh
                </button>
              </div>
            </div>
            <IssueMap issues={pageIssues} hotspots={hotspots} center={mapCenter} userLocation={userLocation}
              selectedId={selected?.id} onSelect={selectIssue}/>
            <p className="muted map-note">{userLocation ? `Your location is used only in this browser. Nearest report filter: ${filters.distance === 'All distances' ? 'off' : `within ${formatDistance(Number(filters.distance))}`}.` : 'Location is optional and is never saved to report data.'}</p>
          </section>
          <aside className="panel map-report-list" aria-labelledby="map-list-heading">
            <div className="section-top"><div><h2 id="map-list-heading">Visible reports</h2><p>{pageIssues.length} match the current filters</p></div></div>
            {pageIssues.length ? <div className="report-list">{pageIssues.map(issue => <IssueCard key={issue.id} issue={issue} onSelect={selectIssue}/>)}</div>
              : <p className="muted empty-state">No reports match these filters.</p>}
          </aside>
        </div>}

        {(page === 'reports' || page === 'following' || page === 'queue') && <section className="panel page-list" aria-labelledby="list-heading">
          <div className="section-top"><div><h2 id="list-heading">{page === 'following' ? 'Reports you follow' : page === 'queue' ? 'Open reports ranked for review' : 'All community reports'}</h2>
            <p>{pageIssues.length} {pageIssues.length === 1 ? 'report' : 'reports'}</p></div>
            {loading && <span role="status">Loading…</span>}
          </div>
          {pageIssues.length ? <div className="report-list">{pageIssues.map((issue, index) => (
            <div className={page === 'queue' ? 'queue-entry' : ''} key={issue.id}>
              {page === 'queue' && <span className="queue-rank" aria-label={`Priority rank ${index + 1}`}>{index + 1}</span>}
              <div className={page === 'queue' ? 'queue-report' : ''}>
                <IssueCard issue={issue} onSelect={selectIssue}/>
                {page === 'queue' && <small>Priority {issue.priority_score} · {issue.seen_count} sightings · {issue.open_days} open days{issue.urgent ? ' · urgent +10' : ''}</small>}
              </div>
            </div>
          ))}</div> : <p className="muted empty-state">{page === 'following'
            ? 'You are not following any reports yet. Open a report and choose “Follow this report”.'
            : page === 'queue' ? 'There are no open reports in this queue.' : 'No reports match these filters.'}</p>}
        </section>}

        {page === 'following' && <section className="panel updates-panel" aria-labelledby="updates-heading">
          <div className="section-top"><div><h2 id="updates-heading">Your updates feed</h2><p>Recent status changes and community notes from reports you follow.</p></div>
            <button type="button" className="ghost" onClick={loadFollowedUpdates}><RefreshCw size={16} aria-hidden="true"/> Refresh feed</button>
          </div>
          {updates.length ? <ol className="updates-feed">{updates.map((update, index) => (
            <li key={`${update.issue_id}-${update.type}-${update.created_at}-${index}`}>
              <button type="button" onClick={() => {
                const issue = issues.find(item => item.id === update.issue_id);
                if (issue) selectIssue(issue);
              }}>
                <b>{update.title}</b><span>{update.type === 'status' ? `Status changed to ${update.status}` : update.body}</span>
                <time dateTime={update.created_at}>{formatDate(update.created_at)}</time>
              </button>
            </li>
          ))}</ol> : <p className="muted empty-state">No updates yet. Changes and community notes for followed reports appear here.</p>}
        </section>}

        {page === 'dashboard' && isAdmin && <div className="dashboard-grid">
          <section className="panel" aria-labelledby="category-heading"><h2 id="category-heading">Reports by category</h2>
            <ul className="category-stats">{categories.map(category => {
              const count = issues.filter(issue => issue.category === category).length;
              return <li key={category}><span>{categorySymbols[category]} {category}</span><b>{count}</b>
                <span className="category-bar"><span style={{width: `${issues.length ? count / issues.length * 100 : 0}%`}}/></span>
              </li>;
            })}</ul>
          </section>
          <section className="panel" aria-labelledby="hotspots-heading"><h2 id="hotspots-heading">Confirmed unresolved hotspots</h2>
            {hotspots.length ? hotspots.map((hotspot, index) => <div className="hotspot-row" key={`${hotspot.latitude}-${hotspot.longitude}-${index}`}>
              <b>{hotspot.report_count} reports · {hotspot.confirmations} sightings</b>
              <span>{hotspot.latitude.toFixed(3)}, {hotspot.longitude.toFixed(3)}</span>
            </div>) : <p className="muted">No confirmed unresolved clusters yet.</p>}
            <p className="muted">Clusters are classroom signals, not proof.</p>
          </section>
          {trends.length ? <TrendChart trends={trends}/> : <section className="panel" role="status">Loading weekly trends…</section>}
        </div>}

        <footer>CityFix prototype · Educational use only · Reports and statuses are not sent to authorities.</footer>
      </main>

      {selected && <IssueDetails
        issue={selected} allIssues={issues} history={history} comments={comments} isAdmin={isAdmin}
        onClose={() => setSelected(null)} onFollow={toggleFollow} onConfirmation={toggleConfirmation}
        onStatus={updateStatus} onUrgency={updateUrgency} onDelete={deleteIssue} onLink={linkDuplicates} onUnlink={unlinkDuplicates}
        onAddComment={addComment} onDeleteComment={deleteComment} onUploadPhoto={uploadResolutionPhoto}
      />}
      {adding && <ReportForm voterId={voterId} onClose={() => setAdding(false)} onSubmit={submitReport}
        onConfirmExisting={confirmExisting}/>}
      {loginOpen && <LoginDialog error={error} onClose={() => setLoginOpen(false)} onLogin={login}/>}
    </div>
  );
}

export default App;