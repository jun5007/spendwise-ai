// Prices, options, mandatory payments and stories come from the Python plan.
// Keep the play loop in this tab. The server receives only actions and independently validates them.
function townAllocate(budget, needs) {
  const total=needs.reduce((a,b)=>a+b,0);
  budget=Math.max(0,budget);
  if(total<=budget) return needs.slice();
  const denominator=BigInt(total), pot=BigInt(budget);
  const products=needs.map(n=>pot*BigInt(n));
  const result=products.map(n=>Number(n/denominator));
  const order=products.map((n,i)=>({i,remainder:n%denominator}))
    .sort((a,b)=>a.remainder===b.remainder?a.i-b.i:(a.remainder>b.remainder?-1:1));
  const missing=budget-result.reduce((a,b)=>a+b,0);
  for(let i=0;i<missing;i++) result[order[i].i]++;
  return result;
}

function townCalendar(plan, flexible, day, payment=0) {
  const days=plan.days.map(r=>({...r}));
  const needs=days.map(r=>r.expected), today=day-1;
  days[today].spent+=payment;
  let available=Math.max(0,flexible);
  function assign(i,value) {
    const r=days[i], credit=r.eventBudget===null?null:r.eventBudget-r.target;
    r.target=value;r.eventBudget=credit===null?null:value+credit;
  }
  for(let i=0;i<today;i++){
    assign(i,townAllocate(available,needs.slice(i))[0]);
    available=Math.max(0,available-days[i].spent);
  }
  const target=townAllocate(available,needs.slice(today))[0];
  assign(today,target);
  const tail=needs.slice(today+1), spent=days[today].spent;
  townAllocate(available-Math.max(target,spent),tail).forEach((n,i)=>assign(today+1+i,n));
  const shortfall=Math.max(0,tail.reduce((a,b)=>a+b,0)+Math.max(0,needs[today]-spent)-Math.max(0,available-spent));
  return {days,todayTarget:target,todayLeft:Math.max(0,target-spent),shortfall};
}

function townPlayback(initial) {
  let view=initial;
  const deck=initial.deck, events=deck.events, chosen={...initial.chosen};
  const stories={...initial.stories}, fixed=new Map();
  const queue=[];
  const eventById=new Map(events.map(e=>[e.id,e]));
  const own=(obj,key)=>Object.prototype.hasOwnProperty.call(obj,key);
  function freeze(id) {
    if(!fixed.has(id)) fixed.set(id,stories[id] || null);
    return fixed.get(id);
  }
  if(initial.eventId) freeze(initial.eventId);
  function storyAt(event) {
    const base=event.story, ai=freeze(event.id), labels={...base.labels}, receipts={...base.receipts};
    let title=base.title, body=base.body;
    if(ai) {
      const content=ai.scene;
      title=content.title;body=content.body;
      for(const key of Object.keys(labels)){
        labels[key]=content[key].label;receipts[key]=content[key].receipt;
      }
      const branch=ai.branches?.[chosen[ai.previous]];
      if(branch && (!fixed.has(ai.previous) || fixed.get(ai.previous))){
        body=branch.opening+' '+body;
        labels.small=branch.small.label;receipts.small=branch.small.receipt;
      }
    } else {
      const opening=base.openings?.[chosen[base.previous]];
      if(opening) body=opening+' '+body;
    }
    return {title,body,labels,receipts,generated:Boolean(ai)};
  }
  function balance(v) {
    const m=v.money, available=Math.max(0,m.remaining-m.required);
    const reserve_left=Math.min(deck.reserve,available), spendable=available-reserve_left;
    const days=['complete','insufficient'].includes(v.phase)?0:v.days-v.day+1;
    v.money={...m,available,reserve_left,spendable,days,daily:days?Math.floor(spendable/days):0};
  }
  function goals(v) {
    const kept=events.filter(e=>deck.keep.includes(e.category));
    const earned=kept.reduce((sum,e)=>sum+(e.options.find(o=>o.id===chosen[e.id])?.enjoyment || 0),0);
    const possible=2*kept.filter(e=>e.kind==='choice').length;
    return v.goals.map(g=>{
      if(g.goal==='예산 안에서 완주') return {...g,passed:v.phase==='complete' && v.money.remaining>=0};
      if(g.goal==='예비비 유지') return {...g,passed:v.money.reserve_left>=deck.reserve,
        detail:'예비비 '+v.money.reserve_left.toLocaleString('ko-KR')+' / '+deck.reserve.toLocaleString('ko-KR')+'원'};
      return {...g,passed:possible>0 && earned>=Math.ceil(possible*.5),
        detail:possible?'유지 항목 경험 점수 '+earned+' / '+possible+' (목표 50%)':'해당 선택 상황이 없어 평가하지 않음'};
    });
  }
  function move(kind,fields={}) {
    const v={...view,step:view.step+1,message:'',download:null,options:[],receiptLabel:'',delta:null,canStop:false};
    const action={kind,day:view.day,step:view.step,...fields};
    let payment=0, receipt='', ending='';
    const current=eventById.get(view.eventId);
    if(kind==='choose' && view.phase==='event' && fields.event===view.eventId) {
      const option=view.options.find(o=>o.id===fields.option);
      if(!option || option.reason || own(chosen,current.id)) return null;
      chosen[current.id]=option.id;receipt=current.id;payment=option.cost;
      action.usedLocalStory=!freeze(current.id);
      v.effort-=option.effort;
      v.money={...v.money,remaining:v.money.remaining-payment};
      v.ledger=[...v.ledger,{day:v.day,label:option.label,category:current.category,cost:payment,automatic:false}];
      v.daily=v.daily.slice();v.daily[v.day-1]+=payment;
    } else if(kind==='continue' && view.phase==='receipt' && fields.event===view.eventId) {
      // The receipt has already been recorded.
    } else if(kind==='next' && view.phase==='evening') {
      if(v.day===v.days) ending='complete';
      else {
        v.day++;
        if((v.day-1)%7===0) v.effort=deck.effort;
        const bills=deck.mandatory.filter(b=>b.day===v.day);
        const paid=bills.reduce((sum,b)=>sum+b.cost,0);
        v.ledger=[...v.ledger,...bills];v.daily=v.daily.slice();v.daily[v.day-1]+=paid;
        v.money={...v.money,remaining:v.money.remaining-paid,required:v.money.required-paid};
      }
    } else if(kind==='stop' && view.phase==='event' && view.canStop && fields.event===view.eventId) ending='insufficient';
    else return null;
    const pending=events.filter(e=>e.day===v.day && !own(chosen,e.id));
    v.phase=ending || (receipt?'receipt':pending.length?'event':'evening');
    v.pending=pending.length;v.eventId='';v.category='';v.source='';v.sourceType='';
    v.weekStart=1+7*Math.floor((v.day-1)/7);v.weekEnd=v.day%7===0 || v.day===v.days;
    v.today=v.daily[v.day-1];v.weekTotal=v.daily.slice(v.weekStart-1,v.day).reduce((a,b)=>a+b,0);
    balance(v);v.goals=goals(v);
    if(v.calendarPlan) v.calendarPlan=townCalendar(v.calendarPlan,deck.flexible,v.day,payment);
    if(ending){
      const complete=ending==='complete';
      v.title=complete?'한 달의 가계부를 완성했어요':'여기까지의 선택을 돌아봐요';
      v.body=complete?'아래에서 계획과 실제 게임 지출을 비교해 보세요.':'남은 필수 지출을 확보하면 다음 선택을 하기 어려워요. 예산을 바꿔 다시 시도할 수 있어요.';
      v.scene={place:complete?'home':'workshop',name:complete?'다락방':'골목 작업실',phase:ending,light:'dusk',prop:'book',weather:'clear',variant:v.day,optionId:''};
    } else if(v.phase==='evening') Object.assign(v,deck.evenings[v.day-1]);
    else {
      const e=receipt?current:pending[0], story=storyAt(e);
      v.eventId=e.id;v.category=e.category;v.source=e.source;v.surprise=e.kind==='surprise';
      v.sourceType=e.sourceType+(story.generated?' · GPT 장면':'');
      v.title=story.title;v.body=story.body;
      v.scene={...e.art,phase:v.phase,optionId:receipt?chosen[e.id]:''};
      if(receipt){
        const pick=chosen[e.id];v.receiptLabel=story.labels[pick];v.body=story.receipts[pick];v.delta=payment;
      } else {
        v.options=e.options.map(o=>{
          const reason=o.effort>v.effort?'이번 주 준비 여력이 부족합니다. 다른 선택을 비교해 보세요.':
            o.cost>v.money.available?'남은 필수 지출을 확보하면 이 금액을 쓸 수 없습니다.':'';
          return {id:o.id,label:story.labels[o.id],cost:o.cost,effort:o.effort,reason,
                  reserve:reason?0:Math.max(0,o.cost-v.money.spendable)};
        });
        v.canStop=v.options.every(o=>o.reason);
      }
    }
    queue.push(action);view=v;return v;
  }
  function receive(data) {
    for(const [id,s] of Object.entries(data.stories || {})) if(!fixed.has(id)) stories[id]=s;
    while(queue.length && queue[0].step<data.step) queue.shift();
    if(data.message || data.step>view.step) return false; // Restore or rejection needs a fresh authoritative view.
    if(data.step===view.step) view={...view,download:data.download,message:data.message};
    return true;
  }
  function packet(command) {
    const actions=command?[...queue,command]:queue.slice();
    return actions.length?{kind:'playback',run:initial.run,actions}:null;
  }
  return {move,receive,packet,get view(){return view;}};
}
