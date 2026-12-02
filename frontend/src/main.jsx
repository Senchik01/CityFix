import React, {useEffect, useMemo, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {MapContainer, TileLayer, Marker, Popup, useMapEvents, useMap, Circle, Polyline, CircleMarker} from 'react-leaflet';
import {Icon, divIcon, circle as lCircle} from 'leaflet';
import {MapPin, Plus, AlertTriangle, CheckCircle2, Clock3, Camera, Search, LayoutDashboard, List, X, ArrowRight, RefreshCw, LogOut, Lock, Trash2} from 'lucide-react';
import 'leaflet/dist/leaflet.css';
import './style.css';

const categories = ['Road','Lighting','Waste','Sidewalk','Other'];
const statuses = ['New','Under Review','In Progress','Resolved'];
const symbols = {Road:'🚧',Lighting:'💡',Waste:'🗑️',Sidewalk:'🚶',Other:'📍'};
const pins = {New:'#ed7754','Under Review':'#5b8bd9','In Progress':'#e2ac45',Resolved:'#2b9e77'};
const dateRanges = {'All time':null,'Last 24 hours':1,'Last 7 days':7,'Last 30 days':30};
const defaultShape = {Road:'line',Sidewalk:'line',Lighting:'point',Waste:'circle',Other:'circle'};
const emptyForm = {title:'',description:'',category:'Road',latitude:43.2389,longitude:76.8897};
const marker = (status) => divIcon({className:'issue-pin',html:`<span style="background:${pins[status]}"></span>`,iconSize:[22,22],iconAnchor:[11,11]});

function PickLocation({onPick}) { useMapEvents({click(e){onPick([e.latlng.lat,e.latlng.lng]);}});return null; }

function FitCircle({center,radius}){
 const map=useMap();
 useEffect(()=>{map.fitBounds(lCircle(center,{radius}).getBounds(),{animate:false})},[radius]);
 return null;
}
const fmtRadius=r=>r>=1000?`${(r/1000).toFixed(1)} km`:`${r} m`;

function IssueShape({issue,onClick}){
 const s=issue.shape; if(!s) return null;
 const color=pins[issue.status];
 const eventHandlers={click:()=>onClick(issue)};
 if(s.type==='circle') return <Circle center={[issue.latitude,issue.longitude]} radius={s.radius} eventHandlers={eventHandlers} pathOptions={{color,fillColor:color,fillOpacity:.2,weight:2}}/>;
 if(s.type==='line') return <Polyline positions={s.points} eventHandlers={eventHandlers} pathOptions={{color,weight:5,opacity:.85}}/>;
 return null;
}

function App() {
 const [issues,setIssues]=useState([]),[loading,setLoading]=useState(true),[error,setError]=useState(''),[page,setPage]=useState('map');
 const [filter,setFilter]=useState('All'),[search,setSearch]=useState(''),[selected,setSelected]=useState(null),[adding,setAdding]=useState(false);
 const [statusFilter,setStatusFilter]=useState('All'),[dateFilter,setDateFilter]=useState('All time');
 const [form,setForm]=useState(emptyForm),[image,setImage]=useState(null),[saving,setSaving]=useState(false);
 const [shape,setShape]=useState({type:'line',radius:50,points:[]});
 const resetShape=(category)=>setShape({type:defaultShape[category]||'point',radius:50,points:[]});
 const pick=([lat,lng])=>{
  if(shape.type==='line'){
   const pts=[...shape.points,[lat,lng]];
   setShape({...shape,points:pts});
   setForm(f=>({...f,latitude:pts[0][0],longitude:pts[0][1]}));
  } else setForm(f=>({...f,latitude:lat,longitude:lng}));
 };
 const refresh=async()=>{setLoading(true);try{let r=await fetch('/api/issues');if(!r.ok)throw Error('API unavailable');setIssues(await r.json());setError('');}catch(e){setError('Cannot reach the backend. Start FastAPI first.')}finally{setLoading(false)}};

 const [token,setToken]=useState(localStorage.getItem('token')||''),[loginOpen,setLoginOpen]=useState(false),[password,setPassword]=useState('');
 const isAdmin=!!token;
 const authHeaders=t=>t?{Authorization:`Bearer ${t}`}:{};
 const logout=()=>{if(token)fetch('/api/auth/logout',{method:'POST',headers:authHeaders(token)});localStorage.removeItem('token');setToken('');setPage(p=>p==='dashboard'?'map':p)};
 const login=async e=>{e.preventDefault();try{const r=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password})});if(!r.ok)throw Error('Wrong password');const d=await r.json();localStorage.setItem('token',d.token);setToken(d.token);setLoginOpen(false);setPassword('');setError('')}catch(e){setError(e.message)}};
 useEffect(()=>{if(token)fetch('/api/auth/me',{headers:authHeaders(token)}).then(r=>{if(!r.ok)logout()}).catch(()=>{})},[]);
 useEffect(()=>{refresh()},[]);
 const visible=useMemo(()=>issues.filter(i=>{const d=dateRanges[dateFilter];return (filter==='All'||i.category===filter)&&(statusFilter==='All'||i.status===statusFilter)&&(!d||Date.now()-new Date(i.created_at)<=d*86400000)&&(`${i.title} ${i.description}`.toLowerCase().includes(search.toLowerCase()))}),[issues,filter,statusFilter,dateFilter,search]);
 const totals={all:issues.length,new:issues.filter(i=>i.status==='New').length,review:issues.filter(i=>i.status==='Under Review').length,progress:issues.filter(i=>i.status==='In Progress').length,resolved:issues.filter(i=>i.status==='Resolved').length};
 const submit=async e=>{
  e.preventDefault();setSaving(true);setError('');
  try{
   if(shape.type==='line'&&shape.points.length<2)throw Error('Draw a line: click at least 2 points on the map');
   const body=new FormData();
   Object.entries(form).forEach(([k,v])=>body.append(k,v));
   if(image)body.append('image',image);
   if(shape.type==='circle')body.append('shape',JSON.stringify({type:'circle',radius:shape.radius}));
   if(shape.type==='line')body.append('shape',JSON.stringify({type:'line',points:shape.points}));
   let r=await fetch('/api/issues',{method:'POST',body});
   if(!r.ok)throw Error((await r.json()).detail||'Cannot save issue');
   await refresh();setAdding(false);setImage(null);setForm(emptyForm);resetShape('Road');
  }catch(e){setError(String(e.message))}finally{setSaving(false)}
 };
 const changeStatus=async(i,status)=>{try{let r=await fetch(`/api/issues/${i.id}/status`,{method:'PATCH',headers:{'Content-Type':'application/json',...authHeaders(token)},body:JSON.stringify({status})});if(r.status===401){logout();throw Error('Session expired, log in again')}if(!r.ok)throw Error('Could not update');let updated=await r.json();setSelected(updated);setIssues(old=>old.map(v=>v.id===updated.id?updated:v));}catch(e){setError(e.message)}};
 const deleteIssue=async i=>{if(!confirm(`Delete report #${i.id}?`))return;try{let r=await fetch(`/api/issues/${i.id}`,{method:'DELETE',headers:authHeaders(token)});if(r.status===401){logout();throw Error('Session expired, log in again')}if(!r.ok)throw Error('Could not delete');setIssues(old=>old.filter(v=>v.id!==i.id));setSelected(null)}catch(e){setError(e.message)}};
 return <div className="app">
  <aside className="sidebar"><div className="brand"><span className="brand-icon">✦</span><span>city<span className="brand-green">fix</span><small>COMMUNITY PLATFORM</small></span></div>
   <div className="nav-title">WORKSPACE</div>
   <button className={'nav '+(page==='map'?'active':'')} onClick={()=>setPage('map')}><MapPin size={19}/> Explore map</button>
   <button className={'nav '+(page==='reports'?'active':'')} onClick={()=>setPage('reports')}><List size={19}/> All reports</button>
   {isAdmin&&<button className={'nav '+(page==='dashboard'?'active':'')} onClick={()=>setPage('dashboard')}><LayoutDashboard size={19}/> Dashboard</button>}
   <div className="side-bottom">{isAdmin?<button className="nav" onClick={logout}><LogOut size={19}/> Log out (admin)</button>:<button className="nav" onClick={()=>setLoginOpen(true)}><Lock size={19}/> Admin login</button>}<div className="side-card"><div>🌱 <b>Better streets, together.</b></div><p>Report issues and help make your neighborhood a better place.</p></div><div className="demo-note">● Classroom demo · Almaty</div></div>
  </aside>
  <main><header><div><div className="eyebrow">CITYFIX / {page.toUpperCase()}</div><h1>{page==='map'?'Explore your city':page==='reports'?'Community reports':'City overview'}</h1><p className="subtitle">See what needs attention and help improve your neighborhood.</p></div><button className="primary" onClick={()=>setAdding(true)}><Plus size={18}/> Report an issue</button></header>
   {error&&<div className="error">{error} <button onClick={()=>setError('')}>Dismiss</button></div>}
   <div className="stats"><div className="stat"><div className="stat-header">Total reports <MapPin size={18}/></div><strong>{totals.all}</strong><small>Community submissions</small></div><div className="stat"><div className="stat-header">New issues <AlertTriangle size={18}/></div><strong>{totals.new}</strong><small>Awaiting attention</small></div><div className="stat"><div className="stat-header">Under review <Search size={18}/></div><strong>{totals.review}</strong><small>Checked by admin</small></div><div className="stat"><div className="stat-header">In progress <Clock3 size={18}/></div><strong>{totals.progress}</strong><small>Being addressed (demo)</small></div><div className="stat"><div className="stat-header">Resolved <CheckCircle2 size={18}/></div><strong>{totals.resolved}</strong><small>Marked completed (demo)</small></div></div>
   {page==='map'?<div className="content"><section className="map-shell"><div className="section-top"><div><h2>Issues near you</h2><p>Almaty, Kazakhstan · Click a pin to learn more</p></div><button className="ghost" onClick={refresh}><RefreshCw size={16}/> Refresh</button></div><div className="map-wrap"><MapContainer center={[43.245,76.942]} zoom={12} scrollWheelZoom={true} style={{height:'100%',width:'100%'}}><TileLayer attribution='&copy; OpenStreetMap contributors' url='https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'/>{visible.map(i=><IssueShape key={'s'+i.id} issue={i} onClick={setSelected}/>)}{visible.map(i=><Marker key={i.id} position={[i.latitude,i.longitude]} icon={marker(i.status)}><Popup><b>{i.title}</b><br/>{i.category} · {i.status}<br/><button className="text-button" onClick={()=>setSelected(i)}>Details →</button></Popup></Marker>)}</MapContainer><div className="legend"><span><i style={{background:pins.New}}/> New</span><span><i style={{background:pins['Under Review']}}/> Under review</span><span><i style={{background:pins['In Progress']}}/> In progress</span><span><i style={{background:pins.Resolved}}/> Resolved</span></div></div></section><section className="recent"><div className="section-top"><h2>Recent reports</h2><button className="text-button" onClick={()=>setPage('reports')}>View all →</button></div>{visible.slice(0,4).map(i=><Report key={i.id} issue={i} select={setSelected}/>)}{!loading&&!visible.length&&<p>No reports found.</p>}</section></div>:page==='reports'?<section className="panel"><div className="tools"><label className="search"><Search size={17}/><input placeholder="Search reports..." value={search} onChange={e=>setSearch(e.target.value)}/></label><select value={filter} onChange={e=>setFilter(e.target.value)}><option>All</option>{categories.map(c=><option key={c}>{c}</option>)}</select><select value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}><option value="All">All statuses</option>{statuses.map(s=><option key={s}>{s}</option>)}</select><select value={dateFilter} onChange={e=>setDateFilter(e.target.value)}>{Object.keys(dateRanges).map(k=><option key={k}>{k}</option>)}</select></div><div className="report-grid">{visible.map(i=><Report key={i.id} issue={i} select={setSelected}/>)}</div>{!visible.length&&<p>No reports match your filters.</p>}</section>:<section className="panel"><h2>Issues by category</h2><p className="muted">This dashboard summarizes demo reports, not official government data.</p>{categories.map(c=><div className="bar-row" key={c}><span>{symbols[c]} {c}</span><div className="bar-track"><div style={{width:`${issues.length?100*issues.filter(i=>i.category===c).length/issues.length:0}%`}}/></div><b>{issues.filter(i=>i.category===c).length}</b></div>)}<h2 style={{marginTop:34}}>Issues by status</h2>{statuses.map(s=><div className="bar-row" key={s}><span>{s}</span><div className="bar-track"><div style={{background:pins[s],width:`${issues.length?100*issues.filter(i=>i.status===s).length/issues.length:0}%`}}/></div><b>{issues.filter(i=>i.status===s).length}</b></div>)}<p className="muted space">Tip: Open a report to update its simulated status or delete it.</p></section>}
   <footer>CityFix prototype · Educational use only · Reports and statuses are not sent to authorities.</footer>
  </main>
  {selected&&<div className="overlay" onClick={()=>setSelected(null)}><div className="modal details" onClick={e=>e.stopPropagation()}><button className="close" onClick={()=>setSelected(null)}><X/></button><div className="eyebrow">REPORT #{selected.id}</div><h2>{selected.title}</h2><span className={'pill '+selected.status.replace(' ','-')}>{selected.status}</span><p>{selected.description}</p>{selected.image_url&&<img className="report-photo" src={selected.image_url} alt="Report attachment"/>}<div className="detail-line"><b>Category</b><span>{symbols[selected.category]} {selected.category}</span></div><div className="detail-line"><b>Location</b><span>{selected.latitude.toFixed(4)}, {selected.longitude.toFixed(4)}</span></div>{selected.shape&&<div className="detail-line"><b>Area</b><span>{selected.shape.type==='circle'?`Circle, radius ${fmtRadius(selected.shape.radius)}`:`Line, ${selected.shape.points.length} points`}</span></div>}{isAdmin?<><label className="field"><b>Change status (admin)</b><select value={selected.status} onChange={e=>changeStatus(selected,e.target.value)}>{statuses.map(s=><option key={s}>{s}</option>)}</select></label><button className="danger" onClick={()=>deleteIssue(selected)}><Trash2 size={16}/> Delete report</button></>:<small className="muted">Only an admin can change the status of a report.</small>}</div></div>}
  {adding&&<div className="overlay" onClick={()=>setAdding(false)}><div className="modal" onClick={e=>e.stopPropagation()}><button className="close" onClick={()=>setAdding(false)}><X/></button><div className="eyebrow">NEW COMMUNITY REPORT</div><h2>Report a city issue</h2><p className="muted">Help your community notice a problem. No reports are submitted to authorities.</p><form onSubmit={submit}><label className="field"><b>Title</b><input required minLength={3} maxLength={100} placeholder="e.g. Broken streetlight" value={form.title} onChange={e=>setForm({...form,title:e.target.value})}/></label><label className="field"><b>Description</b><textarea required minLength={5} maxLength={2000} rows={3} placeholder="Describe what happened..." value={form.description} onChange={e=>setForm({...form,description:e.target.value})}/></label><label className="field"><b>Category</b><select value={form.category} onChange={e=>{setForm({...form,category:e.target.value});resetShape(e.target.value)}}>{categories.map(c=><option key={c}>{c}</option>)}</select></label>
   <div className="field"><b>Location &amp; area</b>
    <div className="shape-tabs">
     {[['point','Point'],['circle','Circle'],['line','Line']].map(([t,l])=>
      <button type="button" key={t} className={shape.type===t?'active':''} onClick={()=>setShape({type:t,radius:shape.radius,points:[]})}>{l}</button>)}
    </div>
    {shape.type==='circle'&&<label>Radius: <b>{fmtRadius(shape.radius)}</b><input type="range" min="10" max="3000" step="10" value={shape.radius} onChange={e=>setShape({...shape,radius:+e.target.value})}/></label>}
    {shape.type==='line'&&<div className="shape-tabs"><button type="button" onClick={()=>setShape({...shape,points:shape.points.slice(0,-1)})}>Undo point</button><button type="button" onClick={()=>setShape({...shape,points:[]})}>Clear</button><small className="muted">{shape.points.length} points</small></div>}
    <div className="pick-map"><MapContainer center={[form.latitude,form.longitude]} zoom={13} style={{height:'100%',width:'100%'}}>
     <TileLayer attribution='&copy; OpenStreetMap' url='https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'/>
     <PickLocation onPick={pick}/>
     {shape.type==='circle'&&<FitCircle center={[form.latitude,form.longitude]} radius={shape.radius}/>}
     {shape.type!=='line'&&<Marker position={[form.latitude,form.longitude]} icon={marker('New')}/>}
     {shape.type==='circle'&&<Circle center={[form.latitude,form.longitude]} radius={shape.radius} pathOptions={{color:pins.New,fillOpacity:.2}}/>}
     {shape.type==='line'&&<>{shape.points.length>1&&<Polyline positions={shape.points} pathOptions={{color:pins.New,weight:5}}/>}{shape.points.map((p,i)=><CircleMarker key={i} center={p} radius={5} pathOptions={{color:pins.New}}/>)}</>}
    </MapContainer></div>
    <small className="muted">{shape.type==='line'?'Click the map to add points of the line':'Click the map to choose the center'}</small>
   </div>
   <label className="field"><b>Photo (optional, max 5 MB)</b><input type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>setImage(e.target.files?.[0]||null)}/></label><button className="primary submit" disabled={saving}>{saving?'Saving...':'Submit report'} <ArrowRight size={17}/></button></form></div></div>}
  {loginOpen&&<div className="overlay" onClick={()=>setLoginOpen(false)}><div className="modal" onClick={e=>e.stopPropagation()}><button className="close" onClick={()=>setLoginOpen(false)}><X/></button><div className="eyebrow">ADMIN MODE</div><h2>Admin login</h2>{error&&<p className="muted">{error}</p>}<form onSubmit={login}><label className="field"><b>Password</b><input type="password" autoFocus required value={password} onChange={e=>setPassword(e.target.value)}/></label><button className="primary submit">Log in <ArrowRight size={17}/></button></form></div></div>}
 </div>
}
function Report({issue:i,select}){return <button className="report" onClick={()=>select(i)}><span className="report-icon">{symbols[i.category]}</span><span className="report-text"><strong>{i.title}</strong><small>{i.category} · #{i.id}</small></span><span className={'pill '+i.status.replace(' ','-')}>{i.status}</span></button>}
createRoot(document.getElementById('root')).render(<App/>);
