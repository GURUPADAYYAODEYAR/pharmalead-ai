const entries = [
  {name:'Blueoak Clinic', city:'Bengaluru', components:[9,15,.3,3,4,10,0], order:0},
  {name:'Ambergate Hospital', city:'Bengaluru', components:[12,15,9,12,20,10,4], order:1},
  {name:'Ambergate Hospital · repeat', city:'Bengaluru', components:[12,15,9,9,20,10,0], order:2, duplicate:true},
  {name:'Stonemill Labs', city:'Mysuru', components:[12,15,11,12,20,0,0], order:3},
];
const available = document.querySelector('#available');
const tbody = document.querySelector('#leads');
const result = document.querySelector('#result');
const routeButton = document.querySelector('#route');

function run() {
  const sorted = entries.map(lead => ({...lead, score:Math.round(lead.components.reduce((sum,points)=>sum+points,0))}))
    .sort((left,right)=>right.score-left.score||left.order-right.order);
  let hasSlot = available.checked;
  let assigned = 0;
  tbody.replaceChildren(...sorted.map(lead=>{
    const priority = lead.score>=75 ? 'High' : lead.score>=50 ? 'Medium' : 'Low';
    let outcome = 'Nurture · below qualification threshold';
    if(lead.duplicate) outcome='Review · possible duplicate';
    else if(lead.score>=65 && lead.city!=='Bengaluru') outcome='Unassigned · territory uncovered';
    else if(lead.score>=65 && hasSlot){
      outcome='Assigned to Ananya Rao · oncology expertise';
      hasSlot=false;
      assigned+=1;
    } else if(lead.score>=65) outcome='Unassigned · representative unavailable';
    const row = document.createElement('tr');
    for(const [index,value] of [lead.name,String(lead.score),priority,outcome].entries()){
      const cell=row.insertCell();
      if(index===2){
        const badge=document.createElement('span');
        badge.className='badge '+value.toLowerCase();
        badge.textContent=value;
        cell.append(badge);
      } else cell.textContent=value;
    }
    return row;
  }));
  result.textContent=assigned ? '4 leads ranked · 1 assigned · 1 duplicate flagged for review.' : '4 leads ranked · 0 assigned · 1 duplicate flagged for review.';
  routeButton.textContent='Run again';
}
routeButton.addEventListener('click',run);
