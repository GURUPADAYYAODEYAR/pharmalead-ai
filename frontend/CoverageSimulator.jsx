import React, { useState } from 'react';
import { ArrowRight, CircleAlert, FlaskConical, Shuffle, TrendingDown, Users } from 'lucide-react';

export default function CoverageSimulator({reps,request,openLead,formatMoney}) {
  const initial = reps.find(rep=>rep.available && rep.load>0) || reps[0];
  const [repId,setRepId]=useState(initial?.id ?? '');
  const [available,setAvailable]=useState(false);
  const [capacity,setCapacity]=useState(initial?.capacity ?? 1);
  const [includeAssigned,setIncludeAssigned]=useState(true);
  const [result,setResult]=useState(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const current=reps.find(rep=>rep.id===repId);
  const rows=result?.rows ?? [];
  const newlyUnassigned=rows.filter(row=>row.before&&!row.after);
  const stats=[
    {label:'Would change owner',value:rows.filter(row=>row.after&&row.before!==row.after).length,Icon:Shuffle},
    {label:'Would be unassigned',value:rows.filter(row=>!row.after).length,Icon:CircleAlert},
    {label:'Newly unassigned lead value',value:formatMoney(newlyUnassigned.reduce((sum,row)=>sum+row.value,0)),Icon:TrendingDown},
  ];

  function change(update,value) {
    update(value);
    setResult(null);
    setError('');
  }

  async function simulate(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const preview=await request('/routing/preview',{rep_id:repId,available,capacity:Number(capacity),include_assigned:includeAssigned});
      setResult(preview);
    } catch(error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <div className="view-title"><div><h1>Coverage simulator</h1><p>Preview how a rep’s absence or a capacity change affects lead routing.</p></div></div>
    <div className="coverage-layout">
      <section className="card coverage-input">
        <div className="panel-title"><span className="sub-icon"><FlaskConical size={18}/></span><div><h2>Scenario</h2><p>Simulated changes stay in this preview.</p></div></div>
        <form onSubmit={simulate}>
          <fieldset disabled={busy||!initial}>
            <label>Representative<select value={repId} onChange={event=>{
              const id=Number(event.target.value);
              change(setRepId,id);
              setCapacity(reps.find(item=>item.id===id).capacity);
            }}>{reps.map(rep=><option key={rep.id} value={rep.id}>{rep.name} · {rep.city}</option>)}</select></label>
            {current&&<div className="coverage-current"><Users size={15}/><span>{current.available?'Currently available':'Currently unavailable'} · {current.load}/{current.capacity} open leads</span></div>}
            <label>Scenario availability<select value={available?'available':'unavailable'} onChange={event=>change(setAvailable,event.target.value==='available')}><option value="unavailable">Unavailable</option><option value="available">Available</option></select></label>
            <label>Scenario lead capacity<input type="number" min="1" max="50" required value={capacity} onChange={event=>change(setCapacity,event.target.value)}/></label>
            <label className="checkbox"><input type="checkbox" checked={includeAssigned} onChange={event=>change(setIncludeAssigned,event.target.checked)}/> Include the rep’s assigned open leads</label>
            <p className="muted">The simulation keeps higher-priority leads with the rep when capacity drops, then considers the rest for reassignment.</p>
            <button className="button primary" type="submit">{busy?'Simulating…':'Simulate coverage'} <ArrowRight size={16}/></button>
          </fieldset>
        </form>
        {error&&<div className="form-error" role="alert">{error}</div>}
      </section>
      <section className="card coverage-results" aria-label="Simulation results" aria-busy={busy}>
        <div className="panel-title"><div><h2>Routing impact</h2><p>{result?result.released+' assigned open lead'+(result.released===1?'':'s')+' reconsidered for '+result.representative:'Compare current ownership with the proposed routing.'}</p></div></div>
        {result?<>
          <div className="coverage-stats">{stats.map(({label,value,Icon})=><div key={label}><Icon size={17}/><strong>{value}</strong><span>{label}</span></div>)}</div>
          {rows.length?<div className="coverage-table"><table><thead><tr><th>Lead</th><th>Current owner</th><th>Simulated owner</th><th>Routing reason</th></tr></thead>
            <tbody>{rows.map(row=><tr key={row.id}>
              <td><button className="text-button" type="button" onClick={()=>openLead(row.id)}>{row.organization}</button><small>{row.city} · {row.priority} · {row.score}/100</small></td>
              <td>{row.before||'Unassigned'}</td><td><span className={row.after?'coverage-owner':'coverage-unassigned'}>{row.after||'Unassigned'}</span></td><td>{row.reason}</td>
            </tr>)}</tbody>
          </table></div>:<div className="empty"><strong>No leads need rerouting in this scenario</strong><span>Try a different rep or lower their capacity.</span></div>}
        </>:<div className="empty coverage-empty"><FlaskConical size={26}/><strong>Run a coverage scenario</strong><span>See who would take the affected leads and where coverage would be missing.</span></div>}
      </section>
    </div>
  </>;
}
