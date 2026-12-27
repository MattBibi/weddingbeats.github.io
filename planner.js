(() => {
  'use strict';
  const root=document.querySelector('#plan');
  const field=name=>root.elements.namedItem(name);
  const find=s=>document.getElementById(s);
  const steps=['day','moments','review'];
  const cues=Array.from(root.querySelectorAll('.cue'), node=>({
    node, id:node.dataset.key, label:node.querySelector('.cue-name').textContent
  }));
  const draftKey='wb.plan.v1', handoffKey='wb.enquiry.v1';
  const inputs=Array.from(root.querySelectorAll('input,textarea'));
  const status=find('save-status');
  function unavailable(){
    status.textContent='Browser storage is off. Keep this page open and download your PDF before leaving.';
  }
  function save(){
    try {
      const draft=inputs.map(el=>el.type==='checkbox'?el.checked:el.value);
      sessionStorage.setItem(draftKey,JSON.stringify(draft));
    } catch {unavailable();}
  }
  try {
    const draft=JSON.parse(sessionStorage.getItem(draftKey));
    if(Array.isArray(draft)&&draft.length===inputs.length)inputs.forEach((el,i)=>{
      const value=draft[i];
      if(el.type==='checkbox')el.checked=value===true;
      else if(typeof value==='string')el.value=value.slice(0,el.maxLength>0?el.maxLength:10);
    });
  } catch {unavailable();}
  const text=key=>field(key)?.value.trim()||'';
  const checked=key=>field(key)?.checked||false;
  const formatDate=value=>value?new Date(value+'T12:00:00Z').toLocaleDateString('en-CA',{month:'long',day:'numeric',year:'numeric',timeZone:'UTC'}):'';
  function read(){
    const plan={couple:text('couple'),date:text('date'),venue:text('venue'),styles:text('styles'),notes:text('notes'),
      mood:Array.from(root.querySelectorAll('[name=mood]:checked'),el=>el.value).join(', '),moments:[]};
    if(plan.date.length!==10)plan.date='';
    for(const {id,label,node} of cues){
      const skip=checked(id+'Skip'),dj=checked(id+'DJ');
      const song=dj?'DJ’s choice':text(id+'Song');
      const note=text(id+'Note');
      const title=text(id+'Title')||label;
      field(id+'Song').disabled=skip||dj;
      field(id+'Note').disabled=skip;
      if(field(id+'Title'))field(id+'Title').disabled=skip;
      if(field(id+'DJ'))field(id+'DJ').disabled=skip;
      node.querySelector('.cue-name').textContent=title;
      node.querySelector('.status').textContent=skip?'Left out':song||note?'Added':'';
      if(!skip)plan.moments.push({title,song,note});
    }
    return plan;
  }
  function preview(plan){
    find('inscription').textContent=plan.couple||'Our wedding';
    find('stamp').textContent=formatDate(plan.date)||'Vancouver, BC';
    find('inscription').classList.toggle('small',plan.couple.length>24);
  }
  function message(p) {
    const list=[
      p.mood&&'Atmosphere: '+p.mood,
      p.styles&&'Music: '+p.styles,
      ...p.moments.filter(m=>m.song||m.note).map(m=>m.title+': '+[m.song,m.note].filter(Boolean).join(' / ')),
      p.notes
    ].filter(Boolean);
    const full=list.join('\n');
    if(full.length<=1500)return full;
    const lines=['Music highlights from our longer PDF plan'];
    for(const line of list)if(lines.join('\n').length+line.length<1500)lines.push(line);
    return lines.join('\n');
  }
  function review(p){
    const panel=find('proof');
    panel.replaceChildren();
    const row=(title,value)=>{
      const block=document.createElement('p'),heading=document.createElement('span'),detail=document.createElement('span');
      heading.textContent=title; detail.textContent=value||'Open';
      block.append(heading,detail); panel.append(block);
    };
    if(p.couple)row('Names',p.couple);
    if(p.date)row('Date',formatDate(p.date));
    if(p.venue)row('Venue',p.venue);
    if(p.mood)row('Atmosphere',p.mood);
    if(p.styles)row('Music',p.styles);
    p.moments.forEach(m=>row(m.title,[m.song,m.note].filter(Boolean).join(' • ')));
    if(p.notes)row('Notes',p.notes);
    const n=p.moments.length;
    find('review-intro').textContent=n===0?'You’ve left out every music moment. Add one back or download just your notes.':
      n+' music '+(n===1?'moment':'moments')+' included. Any open choices will be blank on the PDF.';
    find('handoff').textContent=(message(p).startsWith('Music highlights from')?
      'Your plan is longer than the enquiry form allows. We’ll bring across a shorter summary. Keep the PDF for the full version. ':
      'Bring your details and music summary into our enquiry form. ')+'You can review and edit everything before you send it.';
    find('result').textContent='';
  }
  function show(step,move=true){
    if(!steps.includes(step))step='day';
    const plan=read();
    preview(plan);
    if(step==='review')review(plan);
    for(const id of steps)find(id).hidden=id!==step;
    root.querySelectorAll('.steps button').forEach(btn=>{
      if(btn.dataset.step===step)btn.setAttribute('aria-current','step');
      else btn.removeAttribute('aria-current');
    });
    find('confirm').hidden=true;
    if(move){
      find(step).querySelector('h2').focus({preventScroll:true});
      root.scrollIntoView({block:'start'});
    }
  }
  root.addEventListener('submit',e=>e.preventDefault());
  root.addEventListener('input',()=>{preview(read());save();});
  root.querySelectorAll('[data-step]').forEach(button=>button.addEventListener('click',()=>{
    const step=button.dataset.step;
    if(location.hash!=='#'+step)history.pushState(null,'','#'+step);
    show(step);
  }));
  window.addEventListener('popstate',()=>show(location.hash.slice(1)));
  find('download').addEventListener('click',()=>{
    try {
      window.WeddingPlanPDF.download(read());
      find('result').textContent='Your PDF is ready. Check your downloads or save it from the PDF viewer.';
    }catch{find('result').textContent='Unable to create the PDF. Please try again or print this review from your browser.';}
  });
  find('transfer').addEventListener('click',()=>{
    const p=read();
    const song=p.moments.find(m=>m.title==='First dance'&&m.song&&m.song!=='DJ’s choice')?.song||'';
    try {
      sessionStorage.setItem(handoffKey,JSON.stringify({created:Date.now(),names:p.couple,venue:p.venue,date:p.date,song,message:message(p)}));
    } catch {
      find('handoff').textContent='Storage is unavailable. You can still download your plan and enter the details in our enquiry form.';
      find('direct').hidden=false;
      return;
    }
    location.assign('/#enquire');
  });
  find('clear-request').onclick=()=>{find('confirm').hidden=false;find('keep').focus();};
  find('keep').onclick=()=>{find('confirm').hidden=true;find('clear-request').focus();};
  find('clear').onclick=()=>{
    root.reset();
    try {sessionStorage.removeItem(draftKey);sessionStorage.removeItem(handoffKey);} catch {unavailable();}
    cues.forEach(({node},i)=>node.open=i===0);
    history.replaceState(null,'','#day');
    show('day');
  };
  root.hidden=false;
  show(location.hash.slice(1),steps.includes(location.hash.slice(1)));
})();
