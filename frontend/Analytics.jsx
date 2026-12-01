import React, { useState } from 'react';
import { Activity, BarChart3, CircleAlert, Clock3, Target, TrendingUp, Users, Zap } from 'lucide-react';

const closed = lead => ['Won','Lost'].includes(lead.stage);
const qualified = lead => ['Assigned','Ready','Unassigned'].includes(lead.status);
const duration = (rows,field) => {
  const valid=rows.filter(lead=>lead[field]);
  if(!valid.length) return '—';
  return (valid.reduce((sum,lead)=>sum+Math.max(0,Date.parse(lead[field])-Date.parse(lead.created_at)),0)/valid.length/3600000).toFixed(1)+' h';
};
const percent = (numerator,denominator) => denominator?Math.round(numerator/denominator*100)+'%':'—';

function performance(rows) {
  const won=rows.filter(lead=>lead.stage==='Won');
  return {leads:rows.length,qualified:rows.filter(qualified).length,opportunities:rows.filter(lead=>lead.opportunity_at).length,
    won:won.length,winRate:percent(won.length,rows.filter(closed).length),wonValue:won.reduce((sum,lead)=>sum+lead.value,0)};
}

function PerformanceTable({title,description,groups,formatMoney,addWorkload=false}) {
  return <section className="card coverage-results">
    <div className="panel-title"><div><h2>{title}</h2><p>{description}</p></div></div>
    <div className="coverage-table performance-table"><table>
      <thead><tr><th>Name</th><th>Leads</th><th>Qualified</th><th>Opportunities</th><th>Won</th><th>Win rate</th><th>Won value</th>{addWorkload&&<th>Workload</th>}</tr></thead>
      <tbody>{groups.map(group=><tr key={group.name}>
        <td>{group.name}</td><td>{group.leads}</td><td>{group.qualified}</td><td>{group.opportunities}</td>
        <td>{group.won}</td><td>{group.winRate}</td><td>{formatMoney(group.wonValue)}</td>{addWorkload&&<td>{group.load} / {group.capacity}</td>}
      </tr>)}</tbody>
    </table></div>
    {!groups.length&&<div className="empty"><span>No records match this selection.</span></div>}
  </section>;
}

export default function Analytics({leads,reps,openLead,formatMoney}) {
  const [territory,setTerritory]=useState('');
  const [source,setSource]=useState('');
  const allTerritories=[...new Set(leads.map(lead=>lead.city||'Unknown territory'))].sort();
  const allSources=[...new Set(leads.map(lead=>lead.source||'Unknown source'))].sort();
  const filtered=leads.filter(lead=>(!territory||(lead.city||'Unknown territory')===territory)&&(!source||(lead.source||'Unknown source')===source));
  const report=performance(filtered);
  const active=filtered.filter(lead=>lead.opportunity_at&&!closed(lead));
  const risk=filtered.filter(lead=>!closed(lead)&&lead.risk_reasons?.length);
  const needsAssignment=filtered.filter(lead=>['Ready','Unassigned'].includes(lead.status)).length;
  const review=filtered.filter(lead=>lead.status==='Review').length;
  const openExpected=active.reduce((sum,lead)=>sum+lead.conversion*lead.value,0);
  const tiles=[
    {label:'Leads captured',value:report.leads,Icon:Users},
    {label:'Qualified',value:report.qualified,Icon:Target},
    {label:'Unqualified',value:report.leads-report.qualified,Icon:Activity},
    {label:'High priority',value:filtered.filter(lead=>lead.priority==='High').length,Icon:Zap},
    {label:'Pending assignment',value:needsAssignment,Icon:Clock3},
    {label:'In review',value:review,Icon:CircleAlert},
    {label:'Opportunities created',value:report.opportunities,Icon:BarChart3},
    {label:'Closed-opportunity win rate',value:report.winRate,Icon:TrendingUp},
    {label:'Lead-to-opportunity rate',value:percent(report.opportunities,report.leads),Icon:Activity},
    {label:'Average assignment time',value:duration(filtered,'assigned_at'),Icon:Clock3},
    {label:'Average time to opportunity',value:duration(filtered,'opportunity_at'),Icon:Clock3},
    {label:'Expected open pipeline',value:formatMoney(openExpected),Icon:TrendingUp},
    {label:'Stalled opportunities',value:active.filter(lead=>lead.stalled).length,Icon:CircleAlert},
    {label:'Needs attention',value:risk.length,Icon:Zap},
  ];
  const groups=(label,values)=>values.filter(value=>filtered.some(lead=>label(lead)===value))
    .map(name=>({name,...performance(filtered.filter(lead=>label(lead)===name))}));

  return <>
    <div className="view-title"><div><h1>Management analytics</h1><p>Track how leads progress by territory, source, and representative.</p></div></div>
    <div className="analytics-filters">
      <label>Territory<select aria-label="Analytics territory" value={territory} onChange={event=>setTerritory(event.target.value)}><option value="">All territories</option>{allTerritories.map(name=><option key={name}>{name}</option>)}</select></label>
      <label>Lead source<select aria-label="Analytics lead source" value={source} onChange={event=>setSource(event.target.value)}><option value="">All sources</option>{allSources.map(name=><option key={name}>{name}</option>)}</select></label>
    </div>
    <div className="analytics-tiles coverage-stats">{tiles.map(({label,value,Icon})=><div key={label}><Icon size={17}/><strong>{value}</strong><span>{label}</span></div>)}</div>
    <div className="analytics-panels">
      <section className="card coverage-results">
        <div className="panel-title"><div><h2>Needs attention</h2><p>Stalled deals, overdue follow-ups, low estimates, and high-priority leads awaiting an owner.</p></div></div>
        {risk.length?<div className="coverage-table"><table><thead><tr><th>Lead</th><th>Stage</th><th>Conversion estimate</th><th>Signals</th></tr></thead>
          <tbody>{risk.map(lead=><tr key={lead.id}><td><button className="text-button" onClick={()=>openLead(lead.id)}>{lead.organization}</button></td>
            <td>{lead.stage}</td><td>{percent(lead.conversion,1)}</td><td>{lead.risk_reasons.join(' · ')}</td></tr>)}</tbody></table></div>
          :<div className="empty"><span>No attention signals in this view.</span></div>}
      </section>
      <PerformanceTable title="Territory performance" description="Lead, opportunity and win counts by city." groups={groups(lead=>lead.city||'Unknown territory',allTerritories)} formatMoney={formatMoney}/>
      <PerformanceTable title="Lead source effectiveness" description="Compare qualified leads, opportunities and wins by acquisition channel." groups={groups(lead=>lead.source||'Unknown source',allSources)} formatMoney={formatMoney}/>
      <PerformanceTable title="Representative performance" description="Outcomes by current owner. Workload reflects each rep’s full queue." groups={reps.filter(rep=>!territory||rep.city===territory||rep.coverage_cities?.includes(territory)||filtered.some(lead=>lead.rep_id===rep.id))
        .map(rep=>({name:rep.name,load:rep.load,capacity:rep.capacity,...performance(filtered.filter(lead=>lead.rep_id===rep.id))}))} formatMoney={formatMoney} addWorkload/>
    </div>
    <p className="analytics-note">Win rate is wins divided by closed opportunities. Expected pipeline uses conversion estimates from the demo model.</p>
  </>;
}
