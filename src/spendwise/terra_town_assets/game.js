// The DOM owns the controls and accessibility. Only the canvas draws scenery.
const townGlyphs = {
  book:"M2 3h5v1h2V3h5v11H9v1H7v-1H2z M4 5v7h3V5z M9 5v7h3V5z",
  pin:"M5 1h6v1h2v2h1v5h-2v2h-2v2H9v2H7v-2H6v-2H4V9H2V4h1V2h2z M6 4v4h4V4z",
  pause:"M3 2h4v12H3z M9 2h4v12H9z",
  leaf:"M2 9h1V6h3V4h4V2h5v5h-1v3h-2v2H8v1H5v2H3v-2H1v-2h2v-1h2V8H4v1z",
  coin:"M5 2h6v1h2v2h1v6h-1v2h-2v1H5v-1H3v-2H2V5h1V3h2z M6 5v6h2V8h2V5z",
  arrow:"M3 7h7V4h2v2h2v2h1v1h-1v1h-2v2h-2V9H3z",
  moon:"M8 1h2v2H8v3H7v3h2v2h3v1h3v1h-2v1H7v-1H4v-2H2V6h1V4h2V2h3z"
};
const townNumber = new Intl.NumberFormat('ko-KR');
const townWon = (n) => townNumber.format(n) + '원';
function scheduleAmount(day) {
  if(day.eventBudget===null) return '금액 미정';
  return townWon(day.eventBudget)+(day.pending?' + 미정 '+day.pending+'건':'');
}
const townTime = {day:'낮',dusk:'노을',night:'밤'};
function tn(tag, cls, value) {
  const e=document.createElement(tag);
  if(cls) e.className=cls;
  if(value!==undefined && value!==null) e.textContent=value;
  return e;
}
function ti(name) {
  const ns='http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg'), path=document.createElementNS(ns,'path');
  svg.setAttribute('viewBox','0 0 16 16');svg.setAttribute('class','icon');svg.setAttribute('aria-hidden','true');
  path.setAttribute('d',townGlyphs[name]);path.setAttribute('fill','currentColor');path.setAttribute('fill-rule','evenodd');svg.append(path);return svg;
}
function tb(label,act,cls='control') {
  const b=tn('button',cls,label);b.type='button';b.onclick=act;return b;
}
function pref(key, value) {
  try {
    if(value!==undefined) localStorage.setItem('spendnote-town-'+key,value?'1':'0');
    return localStorage.getItem('spendnote-town-'+key)==='1';
  } catch (_) { return false; }
}
function townApp(mount) {
  const wrap=tn('section','town'), frame=tn('div','frame'), hud=tn('div','hud');
  wrap.tabIndex=-1;
  const bar=tn('header','bar'), brand=tn('div','brand');
  const pause=tb('게임 메뉴',()=>openMenu('main'));
  pause.prepend(ti('pause'));pause.title='일시정지 · 달력 · 저장 · 설정';
  brand.append(ti('book'),tn('h1',null,'한 달 살림'));bar.append(brand,pause);
  const stageArt=tn('div','scene'), canvas=tn('canvas'), place=tn('div','place'), sky=tn('div','weather'), delta=tn('span','delta');
  canvas.width=480;canvas.height=160;canvas.setAttribute('role','img');
  stageArt.append(canvas,place,sky,delta);
  const panel=tn('section','stage'), foot=tn('div','footline'), alert=tn('div','flash');
  alert.setAttribute('role','status'); const overlay=tn('div','overlay'), sheet=tn('section','sheet');
  sheet.setAttribute('role','dialog');sheet.setAttribute('aria-modal','true');sheet.tabIndex=-1;
  overlay.hidden=true;overlay.append(sheet);frame.append(bar,hud,stageArt,panel,foot);wrap.append(frame,overlay);mount.replaceChildren(wrap);
  const layer=document.createElement('canvas');layer.width=480;layer.height=160;
  const cx=canvas.getContext('2d'), bg=layer.getContext('2d');
  let d, send, key='', artKey='', menu='', locked=false, visible=true, busyTimer=0;
  let cachedUrl='', audio=null, observer=null, watching=false, media=null;
  let snd=pref('sound'), reduce=pref('reduce'), start=0, frameId=0, lastPaint=0, elapsed=0;
  let localError='', textareaValue='', lastButton=null, requestFocus=false, confirmFile=null;
  let calendarMode='plan';
  let player=null, confirmed=0, sentThrough=0, syncTimer=0;
  function sound(type) {
    if(!snd || document.hidden) return;
    try {
      const Audio=window.AudioContext || window.webkitAudioContext;
      if(!Audio) return;
      if(!audio) audio=new Audio();
      if(audio.state==='suspended') audio.resume().catch(()=>{});
      const notes=type==='buy'?[640,852]:type==='next'?[418,555]:[510];
      const t=audio.currentTime;
      notes.forEach((hz,i)=>{
        const o=audio.createOscillator(), g=audio.createGain(), when=t+i*.06;
        o.type='sine';o.frequency.value=hz;g.gain.setValueAtTime(.0001,when);
        g.gain.exponentialRampToValueAtTime(.035,when+.009);g.gain.exponentialRampToValueAtTime(.0001,when+.08);
        o.connect(g);g.connect(audio.destination);o.start(when);o.stop(when+.09);
      });
    } catch (_) { /* Browser sound is optional. */ }
  }
  function still() { return reduce || Boolean(media && media.matches); }
  function draw(t) {
    if(!d || !cx || !bg) return;
    cx.imageSmoothingEnabled=false;cx.drawImage(layer,0,0);
    drawTownLife(cx,d.scene,t,still());
  }
  function stopLoop() { if(frameId) cancelAnimationFrame(frameId);frameId=0;lastPaint=0; }
  function loop(now) {
    if(!watching || !visible || document.hidden || menu || still()) {stopLoop();return;}
    if(!lastPaint || now-lastPaint>=67) {
      if(lastPaint) elapsed+=Math.min((now-lastPaint)/1000,.12);
      lastPaint=now;draw(elapsed);
    }
    frameId=requestAnimationFrame(loop);
  }
  function syncMotion() {
    wrap.classList.toggle('reduce',still());stopLoop();
    if(!d) return;
    draw(elapsed);
    if(watching && visible && !document.hidden && !menu && !still()) frameId=requestAnimationFrame(loop);
  }
  function onVisibility() {syncMotion();}
  function watch() {
    if(watching) return;
    watching=true;media=window.matchMedia('(prefers-reduced-motion: reduce)');
    media.addEventListener('change',syncMotion);document.addEventListener('visibilitychange',onVisibility);
    observer=new IntersectionObserver((entries)=>{visible=entries[0].isIntersecting;syncMotion();});
    observer.observe(wrap);syncMotion();
  }
  function cleanup() {
    watching=false;stopLoop();observer?.disconnect();observer=null;
    media?.removeEventListener('change',syncMotion);document.removeEventListener('visibilitychange',onVisibility);
    clearTimeout(busyTimer);clearTimeout(syncTimer);
    if(cachedUrl) URL.revokeObjectURL(cachedUrl);
    cachedUrl='';
    if(audio && audio.state!=='closed') audio.close().catch(()=>{});
    audio=null;
  }
  function syncPlay(retry=false) {
    clearTimeout(syncTimer);
    const packet=player?.packet();
    if(!packet || locked) return;
    const newest=packet.actions[packet.actions.length-1].step+1;
    if(retry || newest>sentThrough) {
      sentThrough=newest;
      send('action',packet);
    }
    syncTimer=setTimeout(()=>{if(watching) syncPlay(true);},4000);
  }
  function sendAction(kind,fields={}) {
    if(locked || !d.run) return;
    requestFocus=!menu;localError='';
    sound(kind==='choose'?'buy':kind==='next'?'next':'tap');
    if(player && ['choose','continue','next','stop'].includes(kind)){
      const next=player.move(kind,fields);
      if(next) {paint(next);syncPlay();}
      return;
    }
    locked=true;
    panel.querySelectorAll('button').forEach(b=>{b.disabled=true;});
    if(menu) sheet.querySelectorAll('button[data-submit]').forEach(b=>{b.disabled=true;});
    wrap.setAttribute('aria-busy','true');
    const command=Object.assign({kind,run:d.run,step:d.step,day:d.day},fields);
    if(kind==='save' && d.phase==='event' && !d.sourceType.includes('GPT 장면')) command.localVisible=d.eventId;
    send('action',player?player.packet(command):command);
    clearTimeout(busyTimer);
    busyTimer=setTimeout(()=>{
      if(!locked) return;
      locked=false;wrap.removeAttribute('aria-busy');
      localError='응답을 기다리고 있어요. 연결을 확인한 뒤 같은 선택을 다시 시도할 수 있어요.';
      paintPanel();if(menu) paintMenu(false);
    },6500);
  }
  function showMessage() {
    const msg=localError || d.message || '';
    alert.hidden=!msg;alert.textContent=msg;
  }
  function renderHud() {
    const m=d.money, month=Number(d.month.slice(-2)), low=m.spendable===0;
    function cell(cls,label,value,sub) {
      const el=tn('div','hud-cell '+cls);
      el.append(tn('span','kicker',label),tn('strong',null,value));
      if(sub) el.append(tn('span','smalltext',sub));
      return el;
    }
    const date=cell('','게임 날짜',month+'월 '+d.day+'일',d.day+' / '+d.days+'일');
    const bal=cell('balance'+(low?' low':''),'남은 게임 예산',townWon(m.remaining));
    const meter=tn('div','meter'), fill=tn('i');fill.style.width=Math.max(0,Math.min(100,m.remaining/d.budget*100))+'%';meter.append(fill);bal.append(meter);
    const flex=cell(low?'low':'','자유롭게 쓸 금액',townWon(m.spendable),low?'자유 예산 소진':'필수 지출·예비비 확보 후');
    const orig=cell('','시작 예산',townWon(d.budget),'가상 한 달 예산');
    hud.replaceChildren(date,bal,flex,orig);
    let dailyGuide='하루 권장 선택 소비 '+townWon(m.daily);
    if(d.calendarPlan) {
      const today=d.calendarPlan.days[d.day-1];
      dailyGuide=today.kinds.length ? '오늘 일정 예산 '+scheduleAmount(today) : '오늘 등록한 일정 없음';
    }
    foot.replaceChildren(tn('span',null,'예비비 '+townWon(m.reserve_left)+'  ·  준비 여력 '+d.effort+'회'),
                         tn('span',null,dailyGuide));
  }
  function paintArt() {
    const s=d.scene;
    const art=[s.place,s.light,s.weather,s.variant,s.prop].join('/');
    const change=artKey!==art;
    if(change && bg) {drawNeighborhood(bg,s);artKey=art;}
    place.replaceChildren(ti('pin'),document.createTextNode(s.name));
    sky.textContent=townTime[s.light]+' · '+(s.weather==='rain'?'비':'맑음');
    canvas.setAttribute('aria-label',s.name+' 도트 풍경 · '+sky.textContent);
    delta.hidden=d.phase!=='receipt';
    if(!delta.hidden) {
      delta.textContent=d.delta===0?'0원 지출':'−'+townWon(d.delta);
      if(change || start!==d.step) {delta.style.animation='none';void delta.offsetWidth;delta.style.animation='';}
    }
    start=d.step;syncMotion();
  }
  function addAction(line,label,kind,fields={}) {
    const b=tb(label,()=>sendAction(kind,fields),'control primary');b.disabled=locked;b.append(ti('arrow'));line.append(b);
  }
  function paintPanel() {
    panel.replaceChildren();const phase=d.phase;
    const badgeText=phase==='event'?d.sourceType+' · '+d.category:
      phase==='receipt'?'선택 영수증 · '+d.category:phase==='evening'?'하루 마무리':phase==='complete'?'월말 결산':'중간 결산';
    const tag=tn('div','scene-tag');tag.append(ti(phase==='receipt'?'coin':phase==='evening'?'moon':'leaf'),document.createTextNode(badgeText));
    const heading=tn('h2',null,phase==='receipt'?d.receiptLabel:d.title);heading.tabIndex=-1;
    panel.append(tag,heading,tn('p',null,d.body));
    if(d.calendarPlan && ['event','receipt','evening'].includes(phase)) {
      const today=d.calendarPlan.days[d.day-1];
      if(today.kinds.length) panel.append(tn('div','schedule-note','오늘 일정 · '+today.kinds.join(' · ')+'　|　'+scheduleAmount(today)));
    }
    if(phase==='event') {
      const evidence=tn('div','evidence',d.source);panel.append(evidence);
      const options=tn('div','options');
      d.options.forEach((o,i)=>{
        const b=tb('',()=>sendAction('choose',{event:d.eventId,option:o.id}),'choice');
        b.dataset.option=o.id;b.disabled=Boolean(o.reason)||locked;
        const k=tn('span','keycap',i+1);k.setAttribute('aria-hidden','true');
        b.append(k,tn('strong',null,o.label),tn('span','money',townWon(o.cost)));
        if(o.effort) b.append(tn('small',null,'준비 여력 '+o.effort+'회 사용'));
        if(o.reason || o.reserve) b.append(tn('span','why',o.reason || '예비비 '+townWon(o.reserve)+' 사용'));
        options.append(b);
      });
      panel.append(options);
      if(d.canStop) {
        panel.append(tn('p','flash','필수 지출을 확보하면 지금 가능한 선택이 없어요.'));
        const line=tn('div','action-line');addAction(line,'여기까지 회고하기','stop',{event:d.eventId});panel.append(line);
      }
    } else if(phase==='receipt') {
      const line=tn('div','action-line');
      addAction(line,d.pending?'다음 상황으로':'오늘 정리하기','continue',{event:d.eventId});
      line.append(tn('strong',null,'이번 지출 '+townWon(d.delta)+' · 잔여 '+townWon(d.money.remaining)));panel.append(line);
    } else if(phase==='complete' || phase==='insufficient') {
      panel.append(metric('이번 달 게임 지출',townWon(d.budget-d.money.remaining)),metric('남긴 예산',townWon(d.money.remaining)));
    } else if(phase==='evening') {
      const tags=tn('div','note-list');
      tags.append(tn('span',null,'오늘 지출 '+townWon(d.today)));
      if(d.weekEnd) tags.append(tn('span',null,d.weekStart+'~'+d.day+'일 주간 지출 '+townWon(d.weekTotal)));
      const auto=d.ledger.filter(x=>x.day===d.day && x.automatic);
      if(auto.length) tags.append(tn('span',null,'자동 반영 '+townWon(auto.reduce((n,x)=>n+x.cost,0))));
      panel.append(tags);const line=tn('div','action-line');
      addAction(line,d.day===d.days?'한 달 결과 확인':'다음 날로','next');panel.append(line);
    }
    panel.append(alert);showMessage();
    if(requestFocus && !menu) {heading.focus({preventScroll:true});requestFocus=false;}
  }
  function metric(label,value) {
    const row=tn('div','stat-line');row.append(tn('span',null,label),tn('b',null,value));return row;
  }
  function closeMenu() {
    menu='';overlay.hidden=true;frame.inert=false;localError='';if(cachedUrl){URL.revokeObjectURL(cachedUrl);cachedUrl='';}
    textareaValue='';confirmFile=null;syncMotion();(lastButton && lastButton.isConnected?lastButton:pause).focus({preventScroll:true});
  }
  function openMenu(name) {
    if(locked) return;
    if(!menu) lastButton=pause;
    menu=name;localError='';overlay.hidden=false;frame.inert=true;paintMenu(true);syncMotion();
  }
  function submit(label,fn) {
    const b=tb(label,fn,'control primary');b.dataset.submit='true';b.disabled=locked;return b;
  }
  function savePane() {
    sheet.append(tn('p',null,'JSON 파일을 받으면 다음 실행 때 같은 자리에서 이어갈 수 있어요. 저장 파일에는 소비 범주별 집계가 들어가요. 일정을 등록했다면 직접 쓴 일정 이름도 함께 저장돼요.'));
    if(d.download) {
      if(cachedUrl) URL.revokeObjectURL(cachedUrl);
      cachedUrl=URL.createObjectURL(new Blob([d.download],{type:'application/json;charset=utf-8'}));
      const a=tn('a','control primary','저장 파일 내려받기');a.href=cachedUrl;a.download='소비노트_'+d.month+'_'+d.day+'일차.json';sheet.append(a);
      const saved=tn('span','saved-hint');saved.setAttribute('role','status');sheet.append(saved);
      a.onclick=()=>{saved.textContent='다운로드를 시작했어요.';};
      const det=tn('details'),code=tn('textarea');code.readOnly=true;code.value=d.download;code.setAttribute('aria-label','현재 게임 저장 코드');code.onfocus=()=>code.select();
      det.append(tn('summary',null,'저장 코드 보기'),code);sheet.append(det);
    } else {sheet.append(submit('현재 게임 저장 준비',()=>sendAction('save')));}
    sheet.append(tn('hr'),tn('p',null,'저장한 파일을 불러오면 현재 플레이가 교체됩니다.'));
    const label=tn('label','file-line','소비노트 저장 파일 (.json)'),input=tn('input');
    input.type='file';input.accept='.json,application/json';label.append(input);
    input.onchange=()=>{confirmFile=input.files[0] || null;restore.disabled=!confirmFile;};
    const restore=submit('선택한 파일로 이어하기',async()=>{
      try {
        if(!confirmFile || confirmFile.size>1500000) throw new Error('1.5 MB 이하의 JSON 파일을 선택해 주세요.');
        const content=await confirmFile.text();sendAction('restore',{content});
      } catch(e){localError=e.message;paintMenu(false);}
    });
    restore.disabled=!confirmFile || locked;
    sheet.append(label,restore);
    const det=tn('details');const area=tn('textarea');
    area.setAttribute('aria-label','붙여넣을 저장 코드');area.maxLength=1500000;area.spellcheck=false;area.value=textareaValue;
    const apply=submit('붙여넣은 코드로 이어하기',()=>sendAction('restore',{content:area.value}));
    area.oninput=()=>{textareaValue=area.value;apply.disabled=!area.value.trim();};
    apply.disabled=!textareaValue.trim() || locked;det.open=Boolean(textareaValue);
    det.append(tn('summary',null,'저장 코드로 이어하기'),area,apply);sheet.append(det);
  }
  function paintMenu(focus) {
    sheet.replaceChildren();const names={main:'잠시 쉬어가기',records:'달력과 지출 기록',settings:'게임 설정',save:'저장 · 이어하기',exit:'게임을 나갈까요?'};
    const header=tn('div','sheet-head'),h=tn('h2',null,names[menu]);sheet.setAttribute('aria-label',names[menu]);header.append(h);
    const back=tb(menu==='main'?'계속하기':'뒤로',()=>menu==='main'?closeMenu():openMenu('main'));header.append(back);sheet.append(header);
    if(menu==='main'){
      const grid=tn('div','menu-grid');
      [['달력과 지출 기록','records'],['저장 · 이어하기','save'],['소리 · 동작 설정','settings'],['예산 설정으로 나가기','exit']].forEach(([n,k])=>grid.append(tb(n,()=>openMenu(k))));
      sheet.append(grid);
    } else if(menu==='records'){
      sheet.append(metric('앞으로의 필수 지출',townWon(d.money.required)),metric(d.weekStart+'일~'+d.day+'일 주간 지출',townWon(d.weekTotal)));
      const withPlan=Boolean(d.calendarPlan);
      if(withPlan) {
        const tabs=tn('div','calendar-tabs');
        for(const [mode,label] of [['plan','일정 예산'],['paid','기록한 지출']]) {
          const button=tb(label,()=>{calendarMode=mode;paintMenu(false);sheet.querySelector('[data-view="'+mode+'"]').focus();});
          button.dataset.view=mode;button.setAttribute('aria-pressed',String(mode===calendarMode));tabs.append(button);
        }
        sheet.append(tabs);
      }
      const showPlan=withPlan && calendarMode==='plan';
      const cal=tn('div','calendar');
      for(const c of '월화수목금토일') cal.append(tn('span','weekday',c));
      for(let i=0;i<d.startWeekday;i++)cal.append(tn('span'));
      d.daily.forEach((v,i)=>{
        const date=tn('span','date'+(i+1===d.day?' active':''));
        const schedule=withPlan ? d.calendarPlan.days[i] : null;
        if(schedule && schedule.kinds.length) {
          date.classList.add('scheduled');date.title=schedule.kinds.join(' · ');
        }
        date.append(tn('b',null,i+1));
        if(showPlan) {
          if(schedule.kinds.length) date.append(tn('small',null,scheduleAmount(schedule)));
        } else {
          date.append(tn('small',null,i<d.day?townNumber.format(v):'·'));
        }
        cal.append(date);
      });
      sheet.append(cal,tn('p',null,showPlan?'일정을 적은 날에만 추천 예산이 보여요.':'달력 금액은 게임 지출 합계(원)입니다.'));
      if(showPlan) {
        const details=tn('details');details.append(tn('summary',null,'등록한 일정과 권장액'));
        for(const row of d.calendarPlan.days.filter(r=>r.kinds.length)) details.append(metric(row.day+'일 · '+row.kinds.join(' · '),scheduleAmount(row)));
        sheet.append(details);
        if(d.calendarPlan.shortfall) sheet.append(tn('p','flash','남은 일정 예상액이 선택 예산보다 '+townWon(d.calendarPlan.shortfall)+' 많아 권장액을 줄여 배정했어요.'));
      }
      const list=tn('ul','log-list');
      d.ledger.slice().reverse().forEach(r=>{const row=tn('li');row.append(tn('span',null,r.day+'일 · '+r.label+(r.automatic?' (자동)':'')),tn('b',null,townWon(r.cost)));list.append(row);});
      if(!d.ledger.length)list.append(tn('li',null,'기록한 지출이 아직 없어요.'));
      sheet.append(list);
      for(const g of d.goals)sheet.append(metric(g.goal,g.detail));
    } else if(menu==='settings'){
      const sndButton=tb(snd?'효과음 켜짐':'효과음 꺼짐',()=>{snd=!snd;pref('sound',snd);sound('tap');paintMenu(false);sheet.querySelector('[data-pref=sound]').focus();});
      sndButton.dataset.pref='sound';sndButton.setAttribute('aria-pressed',String(snd));
      const motionButton=tb(reduce?'동작 줄이기 켜짐':'동작 줄이기 꺼짐',()=>{reduce=!reduce;pref('reduce',reduce);syncMotion();paintMenu(false);sheet.querySelector('[data-pref=motion]').focus();});
      motionButton.dataset.pref='motion';motionButton.setAttribute('aria-pressed',String(reduce));
      const grid=tn('div','menu-grid');grid.append(sndButton,motionButton);sheet.append(grid,tn('p',null,media?.matches?'기기의 동작 줄이기 설정이 적용 중입니다.':'기기의 동작 줄이기 설정도 자동으로 적용됩니다.'));
      sheet.append(tn('p',null,'게임에 포커스가 있을 때 1·2·3으로 선택할 수 있어요. Tab으로 버튼 이동, Enter로 선택, Esc로 메뉴를 여닫습니다.'));
    } else if(menu==='save') {savePane();}
    else if(menu==='exit') {
      sheet.append(tn('p',null,'지금 게임을 닫고 시작 화면으로 돌아가요. 다음에 이어하려면 먼저 저장 파일을 받아 두세요.'),
                   tb('먼저 저장하기',()=>openMenu('save')),document.createTextNode(' '),
                   submit('진행을 닫고 나가기',()=>sendAction('exit',{confirmed:true})));
    }
    const msg=localError || d.message; if(msg) {const box=tn('p','flash',msg);box.setAttribute('role','status');sheet.append(box);}
    if(focus) back.focus({preventScroll:true});
  }
  overlay.onmousedown=e=>{if(e.target===overlay && !locked)closeMenu();};
  wrap.onkeydown=e=>{
    if(e.key==='Escape' && !locked && d.phase!=='intro') {
      e.preventDefault();if(menu) {if(menu==='main')closeMenu();else openMenu('main');} else openMenu('main');return;
    }
    if(menu && e.key==='Tab'){
      const nodes=[...sheet.querySelectorAll('button:enabled,a[href],summary,textarea,input')].filter(x=>x.getClientRects().length);
      if(!nodes.length) return;
      const focused=mount.getRootNode().activeElement;
      if(e.shiftKey && focused===nodes[0]){e.preventDefault();nodes.at(-1).focus();}
      else if(!e.shiftKey && focused===nodes.at(-1)){e.preventDefault();nodes[0].focus();}
    }
    if(menu || locked || e.altKey || e.ctrlKey || e.metaKey || e.repeat) return;
    if(/^[123]$/.test(e.key) && d.phase==='event'){
      const b=panel.querySelectorAll('.choice')[Number(e.key)-1];if(b && !b.disabled){e.preventDefault();b.click();}
    }
  };
  function paint(data) {
    const nextKey=[data.run,data.step,data.phase,data.eventId].join('/');
    const changed=nextKey!==key, newRun=Boolean(d && d.run!==data.run);
    if(newRun) {calendarMode='plan';if(menu) closeMenu();}
    d=data;watch();
    if(changed) {
      locked=false;clearTimeout(busyTimer);wrap.removeAttribute('aria-busy');localError='';
      const nextStage=[d.run,d.day,d.phase,d.eventId].join('/');
      if(wrap.dataset.stage!==nextStage) elapsed=0;
      wrap.dataset.stage=nextStage;key=nextKey;
    }
    const intro=d.phase==='intro';wrap.classList.toggle('intro',intro);
    bar.hidden=intro;hud.hidden=intro;panel.hidden=intro;pause.disabled=locked;
    if(intro) foot.replaceChildren(tn('span',null,'느티 공원 산책로'),tn('span',null,d.month?d.month+' · 출발 전':'출발 전'));
    else {renderHud();paintPanel();}
    paintArt();
    if(menu && !intro) paintMenu(false);
  }
  function update(data,trigger) {
    send=trigger;
    const fresh=!player || d?.run!==data.run;
    if(data.deck) {
      if(!fresh && data.step<confirmed) return;
      if(fresh || !player.receive(data)){
        player=townPlayback(data);sentThrough=data.step;
      }
      confirmed=data.step;
      paint(player.view);syncPlay();
    } else {
      clearTimeout(syncTimer);player=null;confirmed=0;sentThrough=0;paint(data);
    }
  }
  return {update,cleanup};
}
export default function(component) {
  const mount=component.parentElement.querySelector('.town-mount');
  if(!mount || !component.data) return;
  if(!mount.townApp) mount.townApp=townApp(mount);
  mount.townApp.update(component.data,component.setTriggerValue);
  return ()=>mount.townApp.cleanup();
}
