import React, { useState } from 'react';
import { ArrowRight, CalendarOff, Check, CircleAlert, Users } from 'lucide-react';

export default function LeaveChallenge({reps,request,refresh,openLead,switchDemo}) {
  const eligible=reps.filter(rep=>rep.available);
  const preferred=[1,3].filter(id=>eligible.some(rep=>rep.id===id));
  const defaults=[...new Set([...preferred,...eligible.map(rep=>rep.id)])];
  const [selected,setSelected]=useState([defaults[0]??'',defaults[1]??'']);
  const [result,setResult]=useState(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const assigned=result?.rows.filter(row=>row.after).length??0;
  const canRun=selected[0]!==selected[1]&&selected.every(id=>eligible.some(rep=>rep.id===id));

  async function apply(event) {
    event.preventDefault();
    if(!canRun||busy) return;
    setBusy(true);
    setError('');
    try {
      const response=await request('/routing/leave-challenge',{rep_ids:selected});
      setResult(response);
      await refresh();
    } catch(error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <div className="view-title"><div><h1>Leave challenge</h1><p>Two representatives have gone on leave. Route high-priority leads to suitable backups.</p></div></div>
    <div className="coverage-layout">
      <section className="card coverage-input">
        <div className="panel-title"><span className="sub-icon"><CalendarOff size={18}/></span><div><h2>Select reps going on leave</h2><p>Both are removed from routing in one action.</p></div></div>
        <form onSubmit={apply}><fieldset disabled={busy}>
          {selected.map((id,index)=><label key={index}>Representative {index+1}<select aria-label={'Representative '+(index+1)} value={id} onChange={event=>{
            setSelected(current=>current.map((value,position)=>position===index?Number(event.target.value)||'':value));
            setError('');
          }}><option value="">Select an available rep</option>{reps.map(rep=><option key={rep.id} value={rep.id} disabled={!rep.available||rep.id===selected[1-index]}>{rep.name}{rep.available?' · '+rep.city:' · unavailable'}</option>)}</select></label>)}
          <p className="muted">The agent checks territory, product fit and capacity, then assigns the highest-scoring leads first. Leads without a suitable backup stay in the queue.</p>
          <button className="button primary" disabled={!canRun} type="submit">{busy?'Routing…':'Mark on leave and route'} <ArrowRight size={16}/></button>
        </fieldset></form>
        {error&&<div className="form-error" role="alert">{error}</div>}
      </section>
      <section className="card coverage-results" aria-label="Leave challenge results" aria-busy={busy}>
        <div className="panel-title"><div><h2>High-priority routing</h2><p>{result?'On leave · '+result.on_leave.join(' and '):'Assignments and coverage gaps will appear here.'}</p></div></div>
        {result?<>
          <div className="coverage-stats">
            <div><Check size={17}/><strong>{assigned}</strong><span>Assigned to backups</span></div>
            <div><CircleAlert size={17}/><strong>{result.rows.length-assigned}</strong><span>Awaiting coverage</span></div>
            <div><Users size={17}/><strong>{result.other_released}</strong><span>Other leads released to queue</span></div>
          </div>
          {result.rows.length?<div className="coverage-table"><table>
            <thead><tr><th>High-priority lead</th><th>Previous owner</th><th>New owner</th><th>Routing reason</th></tr></thead>
            <tbody>{result.rows.map(row=><tr key={row.id}>
              <td><button className="text-button" onClick={()=>openLead(row.id)}>{row.organization}</button><small>{row.city} · {row.score}/100</small></td>
              <td>{row.before||'Unassigned'}</td><td><span className={row.after?'coverage-owner':'coverage-unassigned'}>{row.after||'Unassigned'}</span>
              {row.rep_id&&switchDemo&&<small><button className="text-button" disabled={busy} onClick={()=>switchDemo('rep',row.rep_id)}>View rep demo</button></small>}</td>
              <td>{row.reason}</td>
            </tr>)}</tbody>
          </table></div>:<div className="empty"><strong>No high-priority leads needed reassignment</strong><span>The selected representatives are unavailable for new leads.</span></div>}
        </>:<div className="empty coverage-empty"><CalendarOff size={27}/><strong>Ready for the challenge</strong><span>Choose two available representatives to see what gets reassigned.</span></div>}
      </section>
    </div>
  </>;
}
