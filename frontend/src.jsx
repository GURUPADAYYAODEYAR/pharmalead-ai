import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Activity, BarChart3, Bot, ArrowDown, ArrowRight, ArrowUpRight, Bell, BookOpen, Building2, CalendarOff, Check, ChevronDown, ChevronRight, CircleHelp, Clock3, Compass, Database, FileUp, FlaskConical, LayoutDashboard, ListFilter, LogOut, Menu, Plus, Radio, Search, ShieldCheck, Sparkles, Target, TrendingUp, UserRound, Users, X, Zap } from 'lucide-react';
import Chatbot from './Chatbot.jsx';
import Analytics from './Analytics.jsx';
import {readBusinessCard} from './cardOCR.js';
import CoverageSimulator from './CoverageSimulator.jsx';
import LeaveChallenge from './LeaveChallenge.jsx';
import publicSample from '../demo/lead-batch.csv?url';
import publicCard from '../demo/sample-business-card.png?url';
import './style.css';

const sections = [
  {name:'Workspace', links:[['Overview',LayoutDashboard],['Management analytics',BarChart3],['Lead inbox',ListFilter],['Opportunities',Target],['Representatives',Users]]},
  {name:'Intelligence', links:[['Agent activity',Sparkles],['Coverage simulator',FlaskConical],['Leave challenge',CalendarOff],['Sales chatbot',Bot],['Organization directory',BookOpen]]},
];
const stages = ['New','Qualified','Engaged','Proposal','Won','Lost'];
const money = amount => new Intl.NumberFormat('en-IN', {style:'currency',currency:'INR',notation:'compact',maximumFractionDigits:1}).format(amount || 0);
const readableDate = value => new Intl.DateTimeFormat('en-IN',{day:'numeric',month:'short',timeZone:'Asia/Kolkata'}).format(new Date(value));
const timestamp = value => new Intl.DateTimeFormat('en-IN',{day:'numeric',month:'short',hour:'numeric',minute:'2-digit',timeZone:'Asia/Kolkata'}).format(new Date(value));
const initials = label => (label || '?').split(/\s+/).slice(0,2).map(n => n[0]).join('').toUpperCase();
const territoryCities = ['Bengaluru','Mysuru','Shivamogga','Mangaluru','Hubballi','Hyderabad','Mumbai','Delhi'];
const colors = ['mint','purple','blue','amber','rose'];
const blank = {department:'',specialty:'',business_need:'',relationship_rep_id:null,organization:'',city:'',segment:'Other',product:'',intent:'Unknown',source:'Manual',engagement:0,value:0,consent:'Unknown',notes:'',prior_relationship:false};
const options = {
  segment:['Hospital','Clinic','Laboratory','Distributor','Pharmacy','HCP','Research institution','Other'],
  product:['Oncology diagnostics','Cardiology','Diagnostics','Vaccines','General portfolio'],
  intent:['Quote request','Demo request','Product inquiry','Partnership','Newsletter','Unknown'],
  source:['Manual','Website','Landing page','Conference','Exhibition','Campaign','Field team','Distributor','Partner','Webinar','CRM','Digital','Hospital inquiry','Lab inquiry'],
  consent:['Unknown','Allowed','Withdrawn'],
};

const pagesMode = import.meta.env.MODE === 'pages';
const pagesWorkspace = () => import('./browser-workspace.js');
const sampleHref = pagesMode ? publicSample : '/api/v1/sample';

async function request(path, body) {
  if (pagesMode) return (await pagesWorkspace()).browserRequest(path, body);
  const params = body === undefined ? {} : {method:'POST',body:body instanceof FormData ? body : JSON.stringify(body),headers:body instanceof FormData ? {} : {'Content-Type':'application/json'}};
  const response = await fetch('/api/v1' + path, params);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = Array.isArray(data.detail) ? data.detail.map(item => item.loc.at(-1) + ': ' + item.msg).join(' · ') : data.detail;
    throw Object.assign(new Error(message || 'The request could not be completed.'), {status:response.status});
  }
  return data;
}

function Brand() {
  return <div className="brand"><span className="brand-mark"><Activity size={21}/></span><div>PharmaLead <span>AI</span><small>SALES INTELLIGENCE</small></div></div>;
}
function Pill({value}) { return <span className={'pill ' + String(value).toLowerCase().replaceAll(' ','-')}><i/>{value}</span>; }
function Empty({icon:Icon=Target, title, text}) {return <div className="empty"><Icon size={26}/><strong>{title}</strong><span>{text}</span></div>;}
function Avatar({label, index=0}) {return <span aria-hidden="true" className={'avatar '+colors[index%colors.length]}>{initials(label)}</span>;}
function Modal({label,children,close,className=''}) {
  useEffect(() => {
    const key = event => { if (event.key === 'Escape') close(); };
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  },[close]);
  return <div className={'overlay '+className} onMouseDown={event=>{if (event.target === event.currentTarget) close();}}><section className="dialog" role="dialog" aria-modal="true" aria-label={label}><header><h2>{label}</h2><button className="icon-button" onClick={close} aria-label="Close"><X size={20}/></button></header>{children}</section></div>;
}

const teamMembers=['Poorvika','Hithashini','Annu Singh','Ananya'];
function TeamCredit() {
  return <section className="team-credit" aria-label="Hackathon team"><strong>WITTY BYTES</strong><ul>{teamMembers.map(name=><li key={name}>{name}</li>)}</ul></section>;
}

function SignIn({config,onLogin}) {
  const [role,setRole]=useState('manager'), [password,setPassword]=useState(''), [error,setError]=useState(''), [busy,setBusy]=useState(false);
  async function login(event, quickRole) {
    event?.preventDefault();
    setBusy(true);setError('');
    try {await request('/auth/login',{role:quickRole || role,password:quickRole ? quickRole+'-demo' : password}); await onLogin();}
    catch(error){setError(error.message);} finally {setBusy(false);}
  }
  return <main className="login"><div className="login-art"><Brand/><div><span className="hero-kicker"><Sparkles size={14}/> AUTONOMOUS LEAD ROUTING</span><h1>Put the right lead<br/>in the right hands.</h1><p>Qualify, prioritize and route pharmaceutical sales leads from one workspace.</p></div><div className="login-footer"><ShieldCheck size={17}/> Fictional sales data for demonstration</div></div><section className="login-card"><div className="login-form"><h2>{config.browser_demo?'Open demo workspace':'Sign in'}</h2><p>{config.browser_demo?'Choose a demo role. Your leads and changes are saved in this browser.':'Choose how you want to use the workspace.'}</p>{!config.browser_demo&&<form onSubmit={login}><label>Role<select value={role} onChange={event=>setRole(event.target.value)}><option value="manager">Sales manager</option><option value="rep">Sales representative</option></select></label><label>Password<input type="password" autoComplete="current-password" value={password} onChange={event=>setPassword(event.target.value)} required/></label>{error && <p className="form-error" role="alert">{error}</p>}<button className="button primary" disabled={busy}>Sign in <ArrowRight size={17}/></button></form>}{config.local_demo && <div className="quick"><button className="button secondary" disabled={busy} onClick={()=>login(null,'manager')}>Open manager demo</button><button className="button secondary" disabled={busy} onClick={()=>login(null,'rep')}>Open rep demo</button></div>}<TeamCredit/></div></section></main>;
}

function Sidebar({page,go,role,open,close,onLogout}) {
  return <aside className={'sidebar '+(open?'sidebar-open':'')}><div className="sidebar-brand"><Brand/><button className="icon-button mobile-only" onClick={close} aria-label="Close menu"><X size={19}/></button></div><nav>{sections.map(section=><div className="nav-group" key={section.name}><div>{section.name}</div>{section.links.filter(l=>role==='manager'||!['Representatives','Management analytics','Coverage simulator','Leave challenge'].includes(l[0])).map(([name,Icon])=><button className={page===name?'active':''} key={name} onClick={()=>{go(name);close();}}><Icon size={18}/>{name}{page===name && <ChevronRight size={15} className="nav-chevron"/>}</button>)}</div>)}</nav><div className="sidebar-end"><div className="environment"><span><Radio size={18}/></span><div><b>Demo workspace</b><small>{pagesMode?'Saved in this browser':'Fictional sales records'}</small></div></div><button className="signout" onClick={onLogout}><LogOut size={17}/> Sign out</button></div></aside>;
}
function Metric({icon:Icon,label,value,note,tone}) { return <div className="metric card"><div className={'metric-icon '+tone}><Icon size={19}/></div><p>{label}</p><strong>{value}</strong><small>{note}</small></div>; }

function LeadsTable({leads,open}) {
  return <div className="table-scroll"><table><thead><tr><th>Organization</th><th>Priority <ArrowDown size={13}/></th><th>Score</th><th>Status</th><th>Assigned to</th><th><span className="sr-only">Open lead</span></th></tr></thead>
   <tbody>{leads.map((lead,index)=><tr key={lead.id}><td><button className="org-name" onClick={()=>open(lead.id)}><Avatar label={lead.organization} index={index}/><span><strong>{lead.organization}</strong><small>{lead.segment} · {lead.city || 'City unknown'}</small></span></button></td><td><Pill value={lead.priority}/></td><td><div className="score"><span><i style={{width:lead.score+'%'}}/></span><b>{lead.score}</b></div></td><td><Pill value={lead.status}/></td><td className="owner">{lead.owner || '—'}</td><td><button className="icon-button" aria-label={'Open '+lead.organization} onClick={()=>open(lead.id)}><ChevronRight size={17}/></button></td></tr>)}</tbody>
  </table>{!leads.length && <Empty icon={ListFilter} title="No matching leads" text="Change your search or clear a filter."/>}</div>;
}

function Overview({leads,go,open,manager}) {
  const available = leads.filter(lead=>lead.status!=='Merged');
  const high = available.filter(lead=>lead.priority==='High').length;
  const review = available.filter(lead=>['Review','Unassigned'].includes(lead.status)).length;
  const active = available.filter(lead=>lead.opportunity_at && !['Won','Lost'].includes(lead.stage));
  const expected = active.reduce((sum,lead)=>sum+lead.conversion*lead.value,0);
  const pipeline = ['Qualified','Engaged','Proposal','Won'].map((name,index)=>({name,count:available.filter(lead=>lead.stage===name).length,tone:['#7a67e9','#578eed','#2faeaa','#29a276'][index]}));
  const max = Math.max(1,...pipeline.map(item=>item.count));
  return <>
    <section className="hero"><div className="hero-copy"><span className="hero-kicker"><Sparkles size={14}/> LEAD INTELLIGENCE</span><h1>{manager?'Sales overview':'Your sales workspace'}</h1><p>Track priority leads, review agent decisions and keep opportunities moving.</p><button className="button hero-button" onClick={()=>go('Lead inbox')}>Open lead inbox <ArrowRight size={16}/></button></div><div className="hero-art" aria-hidden="true"><i className="orbit one"/><i className="orbit two"/><i className="orbit three"/><i className="node n1"/><i className="node n2"/><i className="node n3"/><i className="node n4"/><span className="hero-symbol"><Activity size={57} strokeWidth={1.45}/></span></div></section>
    <div className="metrics"><Metric icon={Users} label="Total leads" value={available.length} note="Across all lead sources" tone="purple"/><Metric icon={Zap} label="High priority" value={high} note="Highest scoring prospects" tone="amber"/><Metric icon={Clock3} label="Awaiting review or routing" value={review} note="Duplicates or unavailable reps" tone="blue"/><Metric icon={TrendingUp} label="Expected pipeline" value={money(expected)} note="Weighted by estimate · demo data" tone="mint"/></div>
    <div className="overview-grid"><section className="card priority-card"><div className="panel-title"><div><h2>Priority leads</h2><p>Ranked by qualification score</p></div><button className="text-button" onClick={()=>go('Lead inbox')}>View all <ArrowRight size={15}/></button></div><LeadsTable leads={available.slice(0,5)} open={open}/></section>
      <section className="card pipeline-card"><div className="panel-title"><div><h2>Opportunity pipeline</h2><p>Lead distribution by stage</p></div><span className="sub-icon"><Target size={19}/></span></div><div className="chart">{pipeline.map(item=><div className="chart-item" key={item.name}><div>{item.name}<b>{item.count}</b></div><div className="chart-line"><span style={{width:item.count/max*100+'%',background:item.tone}}/></div></div>)}</div><button className="text-button pipeline-link" onClick={()=>go('Opportunities')}>Explore pipeline <ArrowRight size={16}/></button></section></div>
    <div className="overview-grid lower-grid"><section className="card"><div className="panel-title"><div><h2>Lead source performance</h2><p>Number captured and qualified by channel</p></div></div><div className="source-list">{[...new Set(available.map(lead=>lead.source))].map(source=>{const rows=available.filter(lead=>lead.source===source);return <div key={source}><span>{source}</span><b>{rows.filter(lead=>['Assigned','Ready','Unassigned'].includes(lead.status)).length} / {rows.length}</b></div>;})}</div></section><section className="card"><div className="panel-title"><div><h2>On the radar</h2><p>Qualification and follow-up metrics</p></div></div><div className="source-list"><div><span>Qualified leads</span><b>{available.filter(lead=>['Assigned','Ready','Unassigned'].includes(lead.status)).length} / {available.length}</b></div><div><span>Stalled opportunities</span><b>{active.filter(lead=>lead.stalled).length}</b></div><div><span>Win rate</span><b>{winRate(available)}</b></div><div><span>Average time to assign</span><b>{duration(available,'assigned_at')}</b></div><div><span>Average time to opportunity</span><b>{duration(available,'opportunity_at')}</b></div></div></section></div>
  </>;
}
function winRate(leads) { const closed=leads.filter(lead=>['Won','Lost'].includes(lead.stage));return closed.length ? Math.round(closed.filter(lead=>lead.stage==='Won').length/closed.length*100)+'%' : '—'; }
function duration(leads,key) { const values=leads.filter(lead=>lead[key]).map(lead=>Math.max(0,(Date.parse(lead[key])-Date.parse(lead.created_at))/3600000));return values.length ? (values.reduce((a,b)=>a+b,0)/values.length).toFixed(1)+' h' : '—'; }

function LeadInbox({leads,open,add,manager}) {
  const [query,setQuery]=useState(''),[priority,setPriority]=useState(''),[status,setStatus]=useState(''),[source,setSource]=useState('');
  const filtered=leads.filter(lead=>(!query||[lead.organization,lead.product,lead.city].join(' ').toLowerCase().includes(query.toLowerCase()))&&(!priority||lead.priority===priority)&&(!status||lead.status===status)&&(!source||lead.source===source));
  return <><div className="view-title"><div><h1>Lead inbox</h1><p>Review scores, ownership, and leads that need attention.</p></div>{manager&&<button className="button primary" onClick={()=>add('batch')}><FileUp size={17}/> Import leads</button>}</div><section className="card"><div className="filters"><label className="search"><Search size={17}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search leads" aria-label="Search leads"/></label><select aria-label="Filter by priority" value={priority} onChange={e=>setPriority(e.target.value)}><option value="">All priorities</option>{['High','Medium','Low'].map(item=><option key={item}>{item}</option>)}</select><select aria-label="Filter by status" value={status} onChange={e=>setStatus(e.target.value)}><option value="">All statuses</option>{['Assigned','Unassigned','Review','Nurture'].map(item=><option key={item}>{item}</option>)}</select><select aria-label="Filter by source" value={source} onChange={e=>setSource(e.target.value)}><option value="">All sources</option>{[...new Set(leads.map(lead=>lead.source))].map(item=><option key={item}>{item}</option>)}</select></div><LeadsTable leads={filtered} open={open}/><footer className="table-footer">{filtered.length} of {leads.length} leads</footer></section></>;
}

function Opportunities({leads,open}) {
  const [city,setCity]=useState(''),[stage,setStage]=useState(''),[risk,setRisk]=useState(false);
  const filtered=leads.filter(lead=>lead.opportunity_at&&(!city||lead.city===city)&&(!risk||lead.stalled));
  return <><div className="view-title"><div><h1>Opportunities</h1><p>Follow sales progress and spot opportunities that need attention.</p></div></div><div className="filters card"><select aria-label="Filter by territory" value={city} onChange={e=>setCity(e.target.value)}><option value="">All territories</option>{[...new Set(leads.map(lead=>lead.city).filter(Boolean))].map(name=><option key={name}>{name}</option>)}</select><select aria-label="Filter by stage" value={stage} onChange={e=>setStage(e.target.value)}><option value="">All stages</option>{stages.map(name=><option key={name}>{name}</option>)}</select><label className="checkbox"><input type="checkbox" checked={risk} onChange={e=>setRisk(e.target.checked)}/> Stalled only</label></div><div className="kanban">{(stage?[stage]:stages.slice(1)).map(name=>{const rows=filtered.filter(lead=>lead.stage===name);return <section className="kanban-lane" key={name}><h2>{name} <span>{rows.length}</span></h2>{rows.map(lead=><button onClick={()=>open(lead.id)} className="opportunity card" key={lead.id}><strong>{lead.organization}</strong><span>{lead.product}</span><div><b>{money(lead.value)}</b>{lead.stalled?<Pill value="Stalled"/>:<Pill value={lead.priority}/>}</div><small>{Math.round(lead.conversion*100)}% conversion estimate</small></button>)}{!rows.length&&<div className="lane-empty">No opportunities</div>}</section>;})}</div></>;
}

function ScoringPolicy({fail}) {
  const [policy,setPolicy]=useState(null),[saved,setSaved]=useState(''),[busy,setBusy]=useState(false);
  useEffect(()=>{request('/policy').then(setPolicy).catch(error=>fail(error.message));},[]);
  if(!policy)return null;
  const total=Object.values(policy.weights).reduce((sum,value)=>sum+value,0);
  async function save(event){
    event.preventDefault();setBusy(true);setSaved('');
    try{const output=await request('/policy',{weights:policy.weights,threshold:policy.threshold});setPolicy({...policy,version:output.version});setSaved('Policy saved. New leads use version '+output.version+'.');}
    catch(error){fail(error.message);}finally{setBusy(false);}
  }
  return <section className="card policy-card"><div className="panel-title"><div><h2>Qualification rules</h2><p>Adjust how incoming leads qualify. Current version {policy.version}.</p></div></div><form className="intake-form" onSubmit={save}><div className="form-grid">{Object.entries(policy.weights).map(([name,value])=><label key={name}>{name}<input type="number" min="1" max="100" value={value} onChange={event=>{setSaved('');setPolicy({...policy,weights:{...policy.weights,[name]:Number(event.target.value)}});}} required/></label>)}<label>Minimum score to qualify<input type="number" min="1" max="100" value={policy.threshold} onChange={event=>setPolicy({...policy,threshold:Number(event.target.value)})} required/></label></div><footer><span className="muted">Total weights {total} / 100</span><button className="button primary" disabled={busy||total!==100}>Save policy</button></footer>{saved&&<p className="success" role="status">{saved}</p>}</form></section>;
}
function RepresentativeTerritory({rep,update,fail}) {
  const current=rep.coverage_cities||[];
  const [chosen,setChosen]=useState(current);
  const [saving,setSaving]=useState(false);

  async function save(event) {
    event.preventDefault();
    setSaving(true);
    try {
      await request('/reps/'+rep.id,{available:rep.available,capacity:rep.capacity,coverage_cities:chosen});
      await update();
    } catch(error) {
      fail(error.message);
    } finally {
      setSaving(false);
    }
  }

  return <details className="rep-territory">
    <summary>{current.length?'Additional coverage · '+current.join(', '):'Additional territory coverage'}</summary>
    <form onSubmit={save}>
      <fieldset className="coverage-options">
        <legend>Choose additional cities</legend>
        {territoryCities.filter(city=>city!==rep.city).map(city=><label className="checkbox" key={city}>
          <input type="checkbox" checked={chosen.includes(city)} disabled={saving}
            onChange={event=>setChosen(event.target.checked?[...chosen,city]:chosen.filter(value=>value!==city))}/>
          {city}
        </label>)}
      </fieldset>
      <button type="submit" className="button secondary" disabled={saving||(chosen.length===current.length&&chosen.every(city=>current.includes(city)))}>Save coverage</button>
    </form>
  </details>;
}
function Representatives({reps,update,fail}) {
  return <><div className="view-title"><div><h1>Representatives</h1><p>See who can take the next lead and manage routing capacity.</p></div></div><div className="people-grid">{reps.map(rep=><section className="card person" key={rep.id}><div className="person-head"><Avatar label={rep.name} index={rep.id}/><div><h2>{rep.name}</h2><p>{rep.city} · {rep.specialty}</p></div><Pill value={rep.available?'Available':'Unavailable'}/></div><div className="chart-item"><div>Active workload<b>{rep.load} / {rep.capacity}</b></div><div className="chart-line"><span style={{width:Math.min(100,rep.load/rep.capacity*100)+'%'}}/></div></div><button className="button secondary" onClick={async()=>{try{await request('/reps/'+rep.id,{available:!rep.available,capacity:rep.capacity});await update();}catch(error){fail(error.message);}}}>{rep.available?'Mark unavailable':'Make available'}</button><RepresentativeTerritory rep={rep} update={update} fail={fail}/></section>)}</div><ScoringPolicy fail={fail}/></>;
}
function Directory({rows}) {
  const [query,setQuery]=useState('');
  const results=rows.filter(row=>[row.name,row.city,row.type].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  return <><div className="view-title"><div><h1>Organization directory</h1><p>Public reference data from Wikidata. Sales activity in this workspace is fictional.</p></div></div><div className="directory-search"><label className="search"><Search size={17}/><input aria-label="Search public organizations" value={query} onChange={event=>setQuery(event.target.value)} placeholder="Search by name, city or type"/></label></div><div className="people-grid">{results.map((row,i)=><section className="card person" key={row.source}><div className="person-head"><Avatar label={row.name} index={i}/><div><h2>{row.name}</h2><p>{row.city} · {row.type}</p></div></div><a className="text-button" href={row.source} target="_blank" rel="noreferrer">View source <ArrowUpRight size={15}/></a></section>)}</div></>;
}
function AgentActivity({leads,model,open,configured}) {
  return <><div className="view-title"><div><h1>Agent activity</h1><p>Inspect qualification, review, and automatic routing outcomes.</p></div><Pill value={configured?'Model configured':'Rules fallback'}/></div><div className="metrics agent-metrics"><Metric icon={Sparkles} label="Prototype model" value={model?.name || '—'} note="Conversion estimates from synthetic data" tone="purple"/><Metric icon={Database} label="Holdout examples" value={model?.holdout_rows ?? '—'} note={'ROC AUC ' + (model?.roc_auc ?? '—') + ' · Brier ' + (model?.brier ?? '—')} tone="blue"/><Metric icon={ShieldCheck} label="Flagged for review" value={leads.filter(lead=>lead.status==='Review').length} note="A manager can inspect each decision" tone="mint"/></div><section className="card"><div className="panel-title"><div><h2>Recent lead decisions</h2><p>Open any lead to see its event timeline and score factors.</p></div></div><LeadsTable leads={[...leads].sort((a,b)=>b.id-a.id).slice(0,12)} open={open}/></section></>;
}

function IntakeDialog({mode,close,done,reps}) {
  const [tab,setTab]=useState(mode),[data,setData]=useState(blank),[file,setFile]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[result,setResult]=useState(null),[preview,setPreview]=useState(null);
  function field(name,value){setData(previous=>({...previous,[name]:value}));}
  async function capture(event){
    event.preventDefault();setBusy(true);setError('');
    try {
      if(tab==='manual'){
        const row=await request('/leads',data);await done(row.id);close();return;
      }
      const payload=new FormData();payload.append('file',file);
      const image=tab==='document'&&/\.(jpe?g|png|webp)$/i.test(file.name);
      let output;
      if(image){
        const text=await readBusinessCard(file);
        output=await request('/import/extracted-text',{text});
        output.fields.mode='Business card OCR · '+output.fields.mode;
      } else {
        output=await request(tab==='batch'?(preview?'/import/csv':'/import/csv?preview=true'):'/import/document',payload);
      }
      if(tab==='batch'&&!preview){setPreview(output);setResult(null);}
      else if(tab==='batch'){setPreview(null);setResult(output);await done();}
      else {setData(previous=>({...previous,...Object.fromEntries(Object.entries(output.fields).filter(([key])=>key!=='mode')),notes:output.excerpt,source:'Document'}));setTab('manual');setResult({mode:output.fields.mode,reference:output.reference_url});}
    } catch(error){setError(error.message);} finally{setBusy(false);}
  }
  return <Modal label="Capture leads" close={close}><div className="tabs">{[['manual','Manual entry'],['batch','CSV import'],['document','Document']].map(([value,label])=><button key={value} className={tab===value?'selected':''} onClick={()=>{setTab(value);setFile(null);setError('');setResult(null);setPreview(null);}}>{label}</button>)}</div><form onSubmit={capture} className="intake-form">
    {tab==='manual'?<><p className="muted">{result?.mode?'Review the extracted fields before saving. Extraction: '+result.mode+'.':'Use fictional customer information. Inquiries with missing details can be qualified from the notes.'} {result?.reference&&<a href={result.reference} target="_blank" rel="noreferrer">View public reference</a>}</p><div className="form-grid"><label>Organization<input value={data.organization} onChange={e=>field('organization',e.target.value)} maxLength={120} required placeholder="e.g. Ambergate Hospital"/></label><label>City<input value={data.city} onChange={e=>field('city',e.target.value)} maxLength={65} placeholder="e.g. Bengaluru"/></label>{['segment','product','intent','source','consent'].map(name=><label key={name}>{name==='consent'?'Promotional email consent':name[0].toUpperCase()+name.slice(1)}<select value={data[name]} onChange={e=>field(name,e.target.value)}>{name==='product'&&<option value="">Select a product</option>}{name==='source'&&data.source==='Document'&&<option>Document</option>}{options[name].map(value=><option key={value}>{value}</option>)}</select></label>)}<label>Estimated value (₹)<input type="number" min="0" max="100000000" value={data.value} onChange={e=>field('value',Number(e.target.value))}/></label><label>Engagement count<input type="number" min="0" max="20" value={data.engagement} onChange={e=>field('engagement',Number(e.target.value))}/></label><label className="checkbox"><input type="checkbox" checked={data.prior_relationship} onChange={e=>field('prior_relationship',e.target.checked)}/> Prior relationship</label><label>Department<input value={data.department} onChange={e=>field('department',e.target.value)} maxLength={100} placeholder="e.g. Procurement"/></label><label>Specialty<input value={data.specialty} onChange={e=>field('specialty',e.target.value)} maxLength={100} placeholder="e.g. Molecular oncology"/></label><label>Existing relationship owner<select aria-label="Existing relationship owner" value={data.relationship_rep_id||''} onChange={e=>field('relationship_rep_id',Number(e.target.value)||null)}><option value="">None recorded</option>{reps.map(rep=><option key={rep.id} value={rep.id}>{rep.name}</option>)}</select></label><label className="wide">Business requirement<textarea value={data.business_need} onChange={e=>field('business_need',e.target.value)} rows={2} maxLength={320} placeholder="e.g. Evaluate a diagnostics demo for two sites"/></label><label className="wide">Inquiry notes<textarea rows="3" value={data.notes} onChange={e=>field('notes',e.target.value)} maxLength={1000} placeholder="Summarize the fictional business inquiry"/></label></div></>:<><p className="muted">{tab==='batch'?'Import a UTF-8 CSV. Valid rows are qualified and routed in priority order.':'Extract lead facts from a fictional business card, text PDF, TXT or vCard and review the result before saving.'}</p><label className="drop"><FileUp size={25}/><strong>{file?.name || 'Select a file'}</strong><small>{tab==='batch'?'CSV · up to 100 rows':'JPG, PNG, WebP, PDF, TXT or VCF'}</small><input type="file" accept={tab==='batch'?'.csv':'.pdf,.txt,.vcf,.png,.jpg,.jpeg,.webp'} onChange={e=>{setFile(e.target.files[0]);setResult(null);setPreview(null);}} required/></label>{tab==='batch'&&<a className="text-button" href={sampleHref} download={pagesMode?"lead-batch.csv":undefined}>Download fictional sample CSV <ArrowDown size={15}/></a>}{tab==='document'&&<a className="text-button" href={publicCard} download="sample-business-card.png">Download a fictional business card <ArrowDown size={15}/></a>}</>}
    {error&&<div className="form-error" role="alert">{error}</div>}{preview&&<section className="import-preview" aria-label="Import preview"><h3>{preview.count} valid {preview.count===1?'row':'rows'} ready to import</h3>{preview.sample.map((row,index)=><div className="candidate" key={index}><strong>{row.organization}</strong><span>{[row.city,row.product,row.intent].filter(Boolean).join(' · ')}</span></div>)}{preview.errors.map(item=><div className="form-error" key={item.row}>Row {item.row} · {item.message}</div>)}</section>}{result?.count!==undefined&&<div className="success" role="status">{result.replay?'This file was already processed.':result.count+' lead rows processed.'}{result.errors.map(item=><div key={item.row}>Row {item.row} · {item.message}</div>)}</div>}
    <footer><button type="button" className="button secondary" onClick={close}>Close</button><button className="button primary" disabled={busy||(tab!=='manual'&&!file)||preview?.count===0}>{busy?'Processing…':tab==='manual'?'Qualify and route':tab==='batch'?(preview?'Import and route':'Preview CSV'):'Extract fields'} <ArrowRight size={16}/></button></footer>
  </form></Modal>;
}

function QualificationReview({lead,busy,save}) {
  const [details,setDetails]=useState({city:lead.city,product:lead.product,intent:lead.intent==='Unknown'?'':lead.intent});
  const fieldLabels={city:'city',product:'product interest',intent:'purchase intent'};
  return <section className="notice qualification-review">
    <h3>Complete this lead to rerun qualification</h3>
    <p>Missing {lead.missing_qualification_fields.map(field=>fieldLabels[field]).join(', ')}. Saving will check for duplicates, update the score, and route the lead if it qualifies.</p>
    <form className="form-grid" onSubmit={event=>{event.preventDefault();save(details);}}>
      <label>City<input name="city" value={details.city} onChange={event=>setDetails({...details,city:event.target.value})} maxLength={65} required placeholder="e.g. Bengaluru"/></label>
      <label>Product interest<input name="product" list={'review-products-'+lead.id} value={details.product} onChange={event=>setDetails({...details,product:event.target.value})} maxLength={80} required/><datalist id={'review-products-'+lead.id}>{options.product.map(product=><option key={product} value={product}/>)}</datalist></label>
      <label>Purchase intent<select name="intent" value={details.intent} onChange={event=>setDetails({...details,intent:event.target.value})} required><option value="">Select an intent</option>{options.intent.filter(intent=>intent!=='Unknown').map(intent=><option key={intent}>{intent}</option>)}</select></label>
      <div className="review-action"><button className="button primary" disabled={busy}>{busy?'Rerunning…':'Save and rerun qualification'}</button></div>
    </form>
  </section>;
}

function InteractionHistory({lead,run,busy}) {
  const [channel,setChannel]=useState('Email');
  const [outcome,setOutcome]=useState('');
  const history=[...(lead.interactions||[])].reverse();
  return <>
    <div className="detail-section"><h3>Organization profile</h3>
      <p>{[lead.segment,lead.department,lead.specialty].filter(Boolean).join(' · ')}</p>
      {lead.business_need&&<p><strong>Business requirement</strong> {lead.business_need}</p>}
      {Boolean(lead.merged_sources?.length)&&<p><strong>Lead sources</strong> {lead.merged_sources.join(', ')}</p>}
    </div>
    <div className="detail-section"><h3>Interaction history</h3>
      <p>Logged interactions update engagement and refresh the qualification and conversion estimates.</p>
      <form className="inline-form" onSubmit={event=>{event.preventDefault();run('/interactions',{channel,outcome},async()=>setOutcome(''));}}>
        <label>Engagement channel<select aria-label="Engagement channel" value={channel} onChange={event=>setChannel(event.target.value)}>
          {['Email','Phone','Meeting','Webinar','Event','Website','Partner','CRM'].map(item=><option key={item}>{item}</option>)}
        </select></label>
        <label>Interaction outcome<input value={outcome} onChange={event=>setOutcome(event.target.value)} minLength={2} maxLength={280} required placeholder="e.g. Requested a sample workflow"/></label>
        <button className="button primary" disabled={busy}>Log interaction</button>
      </form>
    </div>
    {history.length?<div className="timeline">{history.map((item,index)=><div key={item.time+'-'+index}><i/><section><b>{item.channel}</b><p>{item.outcome}</p><small>{timestamp(item.time)}</small></section></div>)}</div>:<p className="muted">No interactions recorded for this lead.</p>}
  </>;
}

function LeadDetail({id,close,manager,changed,showLead}) {
  const [lead,setLead]=useState(null),[error,setError]=useState(''),[tab,setTab]=useState('Decision'),[busy,setBusy]=useState(false),[advice,setAdvice]=useState(null),[action,setAction]=useState('next_action'),[question,setQuestion]=useState(''),[override,setOverride]=useState(''),[reason,setReason]=useState(''),[task,setTask]=useState(''),[due,setDue]=useState(''),[rerunResult,setRerunResult]=useState('');
  const path='/leads/'+id;
  const load=()=>request(path).then(setLead);
  useEffect(()=>{load().catch(error=>setError(error.message));},[id]);
  async function run(suffix,body,callback){
    setBusy(true);setError('');
    try {const result=await request(suffix.startsWith('/tasks/')?suffix:path+suffix,body);if(callback) await callback(result);else await Promise.all([load(),changed()]);}
    catch(error){setError(error.message);}finally{setBusy(false);}
  }
  const next=lead&&stages[stages.indexOf(lead.stage)+1];
  const canAdvance=lead?.status==='Assigned'&&!['Won','Lost'].includes(lead.stage);
  return <Modal label={lead?.organization || 'Lead details'} close={close} className="drawer">
    {error&&<div className="form-error" role="alert">{error}</div>}
    {!lead&&!error&&<div className="loading">Loading lead details…</div>}
    {lead&&<><div className="detail-top"><p>{lead.segment} · {lead.city || 'Unknown city'} · {lead.product || 'Product unknown'}</p><div><Pill value={lead.priority}/><Pill value={lead.status}/></div></div><div className="tabs">{['Decision','Timeline','Interactions','Follow-up','Copilot'].map(name=><button key={name} onClick={()=>setTab(name)} className={tab===name?'selected':''}>{name}</button>)}</div><div className="detail-body">
    {tab==='Decision'&&<>
      {rerunResult&&<div className="success" role="status">{rerunResult}</div>}
      {manager&&lead.status==='Review'&&!lead.duplicate_id&&lead.missing_qualification_fields?.length>0&&
        <QualificationReview lead={lead} busy={busy} save={details=>run('/complete-qualification',details,async updated=>{
          setAdvice(null);
          setRerunResult(updated.owner?'Qualification rerun. Assigned to '+updated.owner+'.':'Qualification rerun. Status: '+updated.status+'.');
          await Promise.all([load(),changed()]);
        })}/>}
      <div className="detail-metrics"><div><small>Qualification score</small><strong>{lead.score}<span> / 100</span></strong></div><div><small>Conversion estimate</small><strong>{Math.round(lead.conversion*100)}%</strong></div><div><small>Current owner</small><strong>{lead.owner||'Unassigned'}</strong></div></div>
      <div className="detail-section"><h3>Qualification breakdown</h3>{lead.factors.map(factor=><div className="factor" key={factor.label}><span>{factor.label}</span><div className="chart-line"><span style={{width:(factor.max ? factor.points/factor.max*100 : 0)+'%'}}/></div><b>{factor.points}/{factor.max}</b></div>)}</div>
      {lead.duplicate_id && manager && <div className="notice"><h3>Potential duplicate</h3><p>Matches lead #{lead.duplicate_id} by organization, city and product. Compare the original before deciding.</p><div className="actions"><button className="button secondary" onClick={()=>showLead(lead.duplicate_id)}>Open original</button><button className="button secondary" disabled={busy} onClick={()=>run('/review',{decision:'keep'})}>Keep separate</button><button className="button primary" disabled={busy} onClick={()=>run('/review',{decision:'merge'},async result=>{await changed();showLead(result.id);})}>Merge into original</button></div></div>}
      {lead.notes&&<div className="detail-section"><h3>Inquiry notes</h3><p>{lead.notes}</p></div>}
      {manager&&<div className="detail-section"><h3>Routing candidates</h3>{lead.candidates.map(rep=><div className="candidate" key={rep.id}><div><strong>{rep.name}</strong><small>{rep.city} · {rep.specialty}{rep.eligible&&rep.territory_fit==='Additional coverage'?' · Additional coverage':''} · {rep.load}/{rep.capacity} active</small></div><b>{rep.eligible?rep.match+'/100':rep.reason}</b></div>)}{['Assigned','Unassigned'].includes(lead.status)&&!['Won','Lost'].includes(lead.stage)&&<form className="inline-form" onSubmit={event=>{event.preventDefault();run('/assign',{rep_id:Number(override),reason});}}><label>Reassign<select value={override} onChange={e=>setOverride(e.target.value)} required><option value="">Select eligible rep</option>{lead.candidates.filter(rep=>rep.eligible&&rep.id!==lead.rep_id).map(rep=><option key={rep.id} value={rep.id}>{rep.name}</option>)}</select></label><label>Reason<input value={reason} onChange={e=>setReason(e.target.value)} required minLength={5} maxLength={200}/></label><button className="button secondary" disabled={busy}>Save change</button></form>}</div>}
    </>}
    {tab==='Timeline'&&<div className="timeline">{lead.timeline.map((event,index)=><div key={index}><i/><section><b>{event.kind}</b><p>{event.detail}</p><small>{event.actor} · {timestamp(event.time)}</small></section></div>)}</div>}
    {tab==='Interactions'&&<InteractionHistory lead={lead} busy={busy} run={(suffix,body,clear)=>run(suffix,body,async()=>{
      await Promise.all([load(),changed()]);await clear();
    })}/>}
    {tab==='Follow-up'&&<><div className="detail-section"><h3>Opportunity <Pill value={lead.stage}/></h3><p>Estimated deal value {money(lead.value)}{lead.stalled?' · Stalled, with no activity for over seven days':''}</p>{canAdvance&&<div className="actions"><button className="button primary" disabled={busy} onClick={()=>run('/stage',{stage:next})}>Move to {next}</button><button className="button secondary" disabled={busy} onClick={()=>run('/stage',{stage:'Lost'})}>Close as lost</button></div>}</div><div className="detail-section"><h3>Promotional email consent</h3>{manager?<select aria-label="Promotional email consent" value={lead.consent} disabled={busy} onChange={e=>{setAdvice(null);run('/consent',{consent:e.target.value});}}>{options.consent.map(name=><option key={name}>{name}</option>)}</select>:<Pill value={lead.consent}/>}</div><div className="detail-section"><h3>Follow-up tasks</h3>{lead.tasks.map(item=><div className="candidate" key={item.id}><div><strong>{item.title}</strong><small>Due {item.due}</small></div>{item.done?<Pill value="Done"/>:<button className="button secondary" disabled={busy} onClick={()=>run('/tasks/'+item.id+'/complete',{})}><Check size={15}/> Complete</button>}</div>)}{!lead.tasks.length&&<p>No follow-ups scheduled.</p>}{canAdvance&&<form className="inline-form" onSubmit={event=>{event.preventDefault();run('/tasks',{title:task,due},async()=>{setTask('');setDue('');await load();await changed();});}}><label>Task title<input value={task} onChange={e=>setTask(e.target.value)} required minLength={3} maxLength={120}/></label><label>Due date<input value={due} onChange={e=>setDue(e.target.value)} required type="date"/></label><button className="button primary" disabled={busy}>Add task</button></form>}</div></>}
    {tab==='Copilot'&&<div className="detail-section"><h3><Sparkles size={19}/> Sales copilot</h3><p>Review suggestions before using them. This tool is not a substitute for clinical advice.</p><form onSubmit={event=>{event.preventDefault();run('/copilot',{action,question},setAdvice);}} className="copilot-form"><label>What do you need?<select value={action} disabled={busy} onChange={e=>{setAction(e.target.value);setAdvice(null);}}><option value="next_action">Next best action</option><option value="summarize">Lead summary</option><option value="meeting_brief">Meeting brief</option><option value="draft">Promotional email draft</option><option value="question">Ask a lead question</option></select></label>{action==='question'&&<label>Question<input value={question} onChange={e=>setQuestion(e.target.value)} maxLength={300} required/></label>}<button className="button primary" disabled={busy}><Sparkles size={16}/> {busy?'Preparing…':'Generate'}</button></form>{advice&&<div className={advice.blocked?'notice advice':'advice'}><Pill value={advice.blocked?'Blocked':advice.mode}/>{advice.mode==='OpenRouter'?<><h3>{{next_action:'Recommended next action',summarize:'Lead summary',meeting_brief:'Meeting brief',question:'Answer'}[action]||'Sales guidance'}</h3><p className="next-action-text">{advice.action}</p><small>Model: {advice.model}</small></>:<><h3>{advice.action}</h3><p>{advice.summary}</p><p>{advice.reason}</p></>}{advice.provider_notice&&<p role="status">Showing a template. {advice.provider_notice}</p>}{advice.follow_up?<div className="follow-up-recommendation"><small>Recommended channel</small><strong>{advice.follow_up.channel}</strong><small>Recommended by {advice.follow_up.due}</small>{canAdvance&&<button className="text-button" onClick={()=>{setTask(advice.follow_up.channel==='Internal review'?'Review lead internally':'Plan '+advice.follow_up.channel.toLowerCase());setDue(advice.follow_up.due);setTab('Follow-up');}}>Prepare follow-up task</button>}</div>:!advice.blocked&&advice.suggested_due_date&&<small>Suggested follow-up: {advice.suggested_due_date}</small>}</div>}</div>}
    </div></>}
  </Modal>;
}

function Notifications({alerts,close,open,refresh,fail}) {
  return <Modal label="Notifications" close={close}><div className="notifications">{alerts.map(alert=><button key={alert.id} className={alert.read?'read':''} onClick={async()=>{try{await request('/alerts/'+alert.id+'/read',{});await refresh();close();open(alert.lead_id);}catch(error){fail(error.message);}}}><span><Bell size={18}/></span><div><strong>{alert.message}</strong><small>{timestamp(alert.time)}</small></div><ChevronRight size={16}/></button>)}{!alerts.length&&<Empty icon={Bell} title="You’re all caught up" text="Assignment and follow-up alerts will appear here."/>}</div></Modal>;
}

function App(){
  const [config,setConfig]=useState(null),[user,setUser]=useState(null),[page,setPage]=useState('Overview'),[leads,setLeads]=useState([]),[reps,setReps]=useState([]),[alerts,setAlerts]=useState([]),[model,setModel]=useState(null),[directory,setDirectory]=useState([]),[error,setError]=useState(''),[init,setInit]=useState(true),[busy,setBusy]=useState(false),[intake,setIntake]=useState(''),[selected,setSelected]=useState(null),[notifications,setNotifications]=useState(false),[menu,setMenu]=useState(false);
  const manager=user?.role==='manager';
  const latestLoad=useRef(0);
  function fail(message){setError(message);}
  async function loadData(role){
    const load=++latestLoad.current;
    const [leadRows,alertRows,info,organizationRows,repRows]=await Promise.all([request('/leads'),request('/alerts'),request('/model'),request('/directory'),role==='manager'?request('/reps'):Promise.resolve([])]);
    if(load!==latestLoad.current) return;
    setLeads(leadRows);setAlerts(alertRows);setModel(info);setDirectory(organizationRows);setReps(repRows);
  }
  async function start(){
    try{const [configuration,identity]=await Promise.all([request('/config'),request('/auth/me').catch(error=>{if(error.status===401)return null;throw error;})]);setConfig(configuration);setUser(identity);if(identity){setBusy(true);await loadData(identity.role);}}
    catch(error){fail(error.message);}finally{setInit(false);setBusy(false);}
  }
  useEffect(()=>{start();},[]);
  useEffect(()=>{if (!user) return;const timer=setInterval(()=>request('/alerts').then(setAlerts).catch(()=>{}),30000);return ()=>clearInterval(timer);},[user]);
  async function switchDemo(role,repId) {
    if(!config?.local_demo||busy) return;
    latestLoad.current++;
    setBusy(true);
    setError('');
    try {
      await request('/auth/login',{role,password:role+'-demo',...(repId?{rep_id:repId}:{})});
      setPage('Overview');setSelected(null);setNotifications(false);setIntake('');setMenu(false);
      await start();
    } catch(error){fail(error.message);}finally{setBusy(false);}
  }
  async function logout(){
    latestLoad.current++;
    try{await request('/auth/logout',{});setUser(null);setPage('Overview');setLeads([]);setError('');}
    catch(error){fail(error.message);}
  }
  const refresh=async()=>{if(user)await loadData(user.role);};
  const go=name=>{setPage(name);window.scrollTo(0,0);};
  const view = {
    Overview: <Overview leads={leads} go={go} open={setSelected} manager={manager}/>,
    'Management analytics': <Analytics leads={leads} reps={reps} openLead={setSelected} formatMoney={money}/>,
    'Lead inbox': <LeadInbox leads={leads} open={setSelected} add={setIntake} manager={manager}/>,
    Opportunities: <Opportunities leads={leads} open={setSelected}/>,
    Representatives: <Representatives reps={reps} update={refresh} fail={fail}/>,
    'Coverage simulator': <CoverageSimulator reps={reps} request={request} openLead={setSelected} formatMoney={money}/>,
    'Leave challenge': <LeaveChallenge reps={reps} request={request} refresh={refresh} openLead={setSelected} switchDemo={config?.local_demo?switchDemo:null}/>,
    'Sales chatbot': <Chatbot leads={leads} config={config?.chat} request={request} openLead={setSelected}/>,
    'Agent activity': <AgentActivity leads={leads} model={model} open={setSelected} configured={config?.model_configured}/>,
    'Organization directory': <Directory rows={directory}/>,
  }[page];
  if(init)return <div className="loading splash"><Activity size={25}/> Loading PharmaLead AI…</div>;
  if(!config)return <div className="loading splash" role="alert">{error}<button className="button primary" onClick={start}>Retry</button></div>;
  if(!user)return <SignIn config={config} onLogin={start}/>;
  return <div className="app-shell">
    {menu&&<button className="nav-cover" onClick={()=>setMenu(false)} aria-label="Dismiss menu"/>}
    <Sidebar role={user.role} page={page} go={go} open={menu} close={()=>setMenu(false)} onLogout={logout}/>
    <div className="workspace"><header className="topbar"><div><button className="icon-button mobile-only" aria-label="Open menu" onClick={()=>setMenu(true)}><Menu size={21}/></button><span className="breadcrumb">Workspace <ChevronRight size={14}/> <b>{page}</b></span></div><div className="toolbar"><button className="icon-button top-search" aria-label="Find a lead" onClick={()=>go('Lead inbox')}><Search size={19}/></button><button className="icon-button bell" aria-label="Notifications" onClick={()=>setNotifications(true)}><Bell size={20}/>{alerts.some(alert=>!alert.read)&&<i/>}</button><span className="toolbar-line"/><Avatar label={user.name}/>{config.local_demo?<select className="demo-switch" aria-label="Demo view" disabled={busy} value={user.role==='manager'?'manager':'rep:'+user.rep_id}
      onChange={event=>{const [role,id]=event.target.value.split(':');switchDemo(role,id?Number(id):undefined);}}>
      <option value="manager">Manager demo</option>
      {(config.demo_reps||[]).map(rep=><option key={rep.id} value={'rep:'+rep.id}>{rep.id===1?'Representative demo':rep.name+' · Rep demo'}</option>)}
    </select>:<span className="role-label">{user.role==='manager'?'Sales manager':'Sales rep'}</span>}{manager&&<button className="button primary new-lead" aria-label="New lead" onClick={()=>setIntake('manual')}><Plus size={18}/> <span>New lead</span></button>}</div></header>
    <main className="content">{error&&<div className="form-error app-error" role="alert">{error}<button className="icon-button" onClick={()=>setError('')} aria-label="Dismiss error"><X size={17}/></button></div>}{busy?<div className="loading">Loading workspace…</div>:view}{!busy&&page==='Overview'&&<TeamCredit/>}<footer className="app-footer"><ShieldCheck size={15}/> This tool is not a substitute for clinical advice.</footer></main></div>
    {intake&&<IntakeDialog mode={intake} reps={reps} close={()=>setIntake('')} done={async id=>{await refresh();go('Lead inbox');if(id)setSelected(id);}}/>}
    {selected&&<LeadDetail key={selected} id={selected} close={()=>setSelected(null)} showLead={setSelected} manager={manager} changed={refresh}/>}
    {notifications&&<Notifications alerts={alerts} close={()=>setNotifications(false)} open={setSelected} refresh={refresh} fail={fail}/>}
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
