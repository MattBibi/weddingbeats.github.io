/* Wedding Beats song requests. Guest, host and DJ sessions are deliberately isolated. */
(() => {
'use strict';
const $ = id => document.getElementById(id);
const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
})[c]);
const normalize = value => value.normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase();
const plural = (n, word='request') => n+' '+word+(n === 1 ? '' : 's');
const displayNames = value => escape(value).replace(/ &amp; /g,' <i>&amp;</i> ');
const timezone = 'America/Vancouver';
const locale = 'en-CA';
const dateFormatter = new Intl.DateTimeFormat(locale, {month:'long', day:'numeric', year:'numeric', timeZone:'UTC'});
const clockFormatter = new Intl.DateTimeFormat(locale, {timeZone:timezone, month:'short', day:'numeric', year:'numeric', hour:'numeric', minute:'2-digit', timeZoneName:'short'});
function today() {
  if (preview?.today) return preview.today;
  const parts = new Intl.DateTimeFormat(locale, {timeZone:timezone, year:'numeric', month:'2-digit', day:'2-digit'}).formatToParts();
  const pick = type => parts.find(item => item.type === type).value;
  return pick('year')+'-'+pick('month')+'-'+pick('day');
}
function longDate(str) { return dateFormatter.format(new Date(str+'T12:00:00Z')); }
function plusMonths(str, count) {
  const [year, month, day] = str.split('-').map(Number);
  const last = new Date(Date.UTC(year, month+count, 0));
  last.setUTCDate(Math.min(last.getUTCDate(), day));
  return last.toISOString().slice(0,10);
}
function timestamp(value) {
  if (typeof value === 'number') return value < 1e11 ? value*1000 : value;
  return Date.parse(value);
}
function elapsed(ms) {
  const seconds = Math.max(0, Math.floor(((preview?.now?.() ?? Date.now())-ms)/1000));
  if (seconds < 10) return 'just now';
  if (seconds < 60) return seconds+'s ago';
  if (seconds < 3600) return Math.floor(seconds/60)+'m ago';
  if (seconds < 86400) return Math.floor(seconds/3600)+'h ago';
  return Math.floor(seconds/86400)+'d ago';
}
function timeTag(value) {
  const ms = timestamp(value);
  if (!Number.isFinite(ms)) return '';
  return '<time class="ago" datetime="'+new Date(ms).toISOString()+'" data-ms="'+ms+'" title="'+escape(clockFormatter.format(ms))+'">'+elapsed(ms)+'</time>';
}
function refreshTimes() {
  document.querySelectorAll('time[data-ms]').forEach(el => {
    const next = elapsed(Number(el.dataset.ms));
    if (el.textContent !== next) el.textContent = next;
  });
}
const iconQR = '<svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M1 1h6v6H1zM13 1h6v6h-6zM1 13h6v6H1zM10 0v4m0 3v6h4v-3h6m-3 2v4h-4v3h-3v-4m7 4h3M0 10h7"/></svg>';
const brand = '<a class="brand" href="https://weddingbeats.ca/">Wedding Beats</a>';
let toastTimer;
function toast(message) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => $('toast').hidden = true, 4800);
}
function popup(label, content) {
  $('modal').innerHTML = '<div class="flex"><div id="dialogtitle" class="eyebrow">'+escape(label)+'</div><button aria-label="Close dialog" class="close" data-act="close">×</button></div>'+content;
  if (!$('modal').open) $('modal').showModal();
  $('modal').scrollTop=0;
}
function showQR(page) {
  const link = publicURL(page.slug);
  const qr = new QRCode(-1,0);
  qr.addData(link);
  qr.make();
  const size = qr.getModuleCount();
  let path = '';
  for(let row=0;row<size;row++) for(let col=0;col<size;col++)
    if(qr.isDark(row,col)) path+='M'+(col+4)+' '+(row+4)+'h1v1h-1z';
  const svg = '<svg width="222" height="222" viewBox="0 0 '+(size+8)+' '+(size+8)+'" role="img" aria-label="QR code for the request page" shape-rendering="crispEdges"><path d="'+path+'" fill="#000"/></svg>';
  popup('Share the guest page','<div class="center" id="card"><div class="eyebrow">Song requests</div><h2>'+displayNames(page.names)+'</h2><div>What gets you dancing?</div>'+svg+'<p class="address">'+escape(link.slice(8))+'</p><div class="brand">Wedding Beats</div></div><div class="flex wrap"><button class="alt" data-act="copy">Copy address</button><button class="action" data-act="print">Print table card</button></div><p id="copyresult" role="status" class="hint"></p>');
}

const preview = window.WB_PREVIEW;
const domain = 'weddingbeats.ca';
const central = 'requests.'+domain;
const publicURL = slug => 'https://'+slug+'.'+domain;
const slugPattern = /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/;
const slugOnSite = () => {
  if (preview) return preview.slug || '';
  if (location.hostname === central || !location.hostname.endsWith('.'+domain)) return '';
  return location.hostname.slice(0,-domain.length-1);
};
const isCentral = () => preview ? !preview.slug : location.hostname === central;
const app = $('app');
const nav = $('navigation');
const storageKey = 'wb-request-access-v1';
let auth = null;
let epoch = 0;
let view = '', page = null, pages = [], serverDate;
let polling = false, writing = false, debounce;
let sort = 'queue', onlyUnplayed = false, query = '';
let newEntries = new Set();
let observedEntries = new Set();
let pendingMove = null;
const listRoute = () => auth?.role === 'dj' ? '#dj' : '#manage';
function saveAuth(current) {
  auth = current ? {role:current.role, session:current.session} : null;
  if (preview || !isCentral()) return;
  try {
    if (auth) sessionStorage.setItem(storageKey,JSON.stringify(auth));
    else sessionStorage.removeItem(storageKey);
  } catch { /* An in-memory session also works when storage is disabled. */ }
}
if (isCentral() && !preview) {
  try { auth = JSON.parse(sessionStorage.getItem(storageKey)); } catch { auth = null; }
}
function navigate(hash='',slug='') {
  if (preview) { preview.navigate(slug,hash); return; }
  const target = slug ? slug+'.'+domain : central;
  if (target !== location.hostname) location.href='https://'+target+'/'+hash;
  else if (location.hash !== hash) location.hash=hash;
  else route();
}
function replace(hash) {
  try { history.replaceState(null,'',location.pathname+hash); }
  catch { location.replace(hash || '#'); }
}
class ServiceError extends Error {
  constructor(status,message) { super(message); this.status=status; }
}
async function api(path, data=null, secure=false, pdf=false) {
  const headers = {Accept:pdf?'application/pdf':'application/json'};
  if (secure) {
    if (!auth?.session || !isCentral()) throw new ServiceError(401,'Please request another sign-in link.');
    headers.Authorization='Bearer '+auth.session;
  }
  if(data) headers['Content-Type']='application/json';
  const options = {method:data?'POST':'GET',headers,credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'};
  if(data) options.body=JSON.stringify(data);
  const controller = new AbortController();
  options.signal=controller.signal;
  const limit = setTimeout(()=>controller.abort(),pdf?45000:20000);
  try {
    const response = await fetch('/api/'+path,options);
    if (pdf && response.ok) {
      const blob=await response.blob();
      if (!blob.type.startsWith('application/pdf')) throw new Error();
      return blob;
    }
    const result = await response.json().catch(()=>null);
    if (!response.ok) throw new ServiceError(response.status,result?.error||'This action could not be completed. Please try again.');
    if (!result) throw new Error();
    return result;
  } catch (error) {
    if(error instanceof ServiceError)throw error;
    throw new ServiceError(0,'We couldn’t reach Wedding Beats. Check your connection and try again.');
  } finally { clearTimeout(limit); }
}
function navbar() {
  const privateView = ['host','dj','pages'].includes(view);
  const button=(hash,label) => '<button data-route="'+hash+'" '+(location.hash===hash?'aria-current="page"':'')+'>'+label+'</button>';
  nav.hidden = view==='guest';
  nav.innerHTML = privateView
    ? '<span>'+(auth.role==='dj'?'DJ access':'Host access')+'</span><div>'+button(listRoute(),auth.role==='dj'?'All weddings':'My pages')+(auth.role==='host'?button('#create','Create page'):'')+'<button data-act="logout">Sign out</button></div>'
    : '<span>Free song requests</span><div>'+button('#create','Create page')+button('#manage','Manage page')+button('#dj','DJ access')+(auth?'<button data-act="logout">Sign out</button>':'')+'</div>';
  document.body.classList.toggle('guest',view==='guest');
}
function shareButton(item) {
  return '<button class="share" data-act="share" aria-label="Show link and QR code">'+iconQR+'<span>'+escape(publicURL(item.slug).slice(8))+'</span></button>';
}
function aside(item=null) {
  const label=item?longDate(item.date):'Free song requests';
  const title=item?displayNames(item.names):'Every song<br><i>has a story.</i>';
  const bottom=item?shareButton(item):'<p>One link for your guests and your DJ.</p>';
  return '<aside>'+brand+'<div><div class="eyebrow">'+escape(label)+'</div><div class="names'+(item?.names.length>25?' long':'')+'">'+title+'</div>'+bottom+'</div></aside>';
}
function split(content,item=null) {
  return '<div class="two">'+aside(item)+'<section>'+content+'</section></div>';
}
function present(html,title) {
  document.title = title+' | Wedding Beats';
  navbar();
  app.innerHTML=html;
}
function fallback(message,missing=false) {
  view='error';
  present(split('<h1>'+(missing?'Page <i>unavailable.</i>':'One <i>moment.</i>')+'</h1><p class="lead" role="alert">'+escape(message)+'</p><div class="fields"><button class="action" data-act="retry">Try again</button><button class="link" data-route="#create">Create a free request page</button></div>'),'Song requests');
}
function sessionEnded(message) {
  const hash=listRoute();
  saveAuth(null);
  replace(hash);
  route().then(()=>toast(message || 'Your session has ended. Request a new link to continue.'));
}
function access(role,warning='') {
  const dj=role==='dj';
  view='access';
  const heading=dj?'DJ <i>access.</i>':'Manage <i>your page.</i>';
  const copy=dj?'Use the Wedding Beats DJ email to open the wedding calendar and song queues.':'Enter the email you used to create your page. We’ll send a private link so you can edit it.';
  present(split(`<h1>${heading}</h1>
    ${warning?'<p role="alert" class="note">'+escape(warning)+'</p>':''}
    <p class="lead">${copy}</p>
    <form id="access" data-role="${role}">
      <label>${dj?'DJ email':'Your email'}<input required type="email" name="email" maxlength="254" inputmode="email" autocomplete="email" autocapitalize="none" spellcheck="false"></label>
      <div class="hint">The link can be used once and expires in 15 minutes. No password required.</div>
      <button class="action">Email me a magic link</button>
      <div role="alert" class="error" hidden></div>
    </form>`),dj?'DJ access':'Manage your page');
}
function checkInbox(created,role) {
  view='sent';
  const content=created?'We’ve sent a private link to confirm your address and create your request page.':'If the address matches, a private link will arrive shortly.';
  present(split(`<h1>Check your <i>inbox.</i></h1>
    <p class="lead" role="status">${content}</p>
    <p class="note">Open the link within 15 minutes. It works once. Please don’t share it.</p>
    <button class="link" data-route="${created?'#create':role==='dj'?'#dj':'#manage'}">Try again</button>`),'Check your inbox');
}
function lifecycle(day,expires) {
  if(!day || !/^\d{4}-\d\d-\d\d$/.test(day)) return 'The day after your wedding we’ll email your keepsake PDF. Your page and song requests are deleted two calendar months after the wedding.';
  const limit=expires||plusMonths(day,2);
  return 'We’ll email your keepsake PDF the day after the wedding. Your page and requests will be deleted at midnight at the start of '+longDate(limit)+' (Vancouver time).';
}
function create() {
  view='create';
  present(split(`<h1>Your own<br><i>request page.</i></h1>
    <p class="lead">Choose a web address, then confirm your email. Share one link or QR code before the wedding and on the night.</p>
    <form id="create">
      <label>Names or wedding title<input name="names" required maxlength="52" placeholder="Alex & Jordan" autocomplete="off"></label>
      <div>
        <label for="slug">Public address</label>
        <div class="urlbox"><input name="slug" id="slug" required maxlength="40" placeholder="alexandjordan" autocomplete="off" spellcheck="false" autocapitalize="none" aria-describedby="avail"><span>.weddingbeats.ca</span></div>
        <div id="avail" aria-live="polite" class="hint">Use letters, numbers or hyphens.</div>
      </div>
      <label>Wedding date <span>(required, public)</span><input name="date" required type="date" min="${today()}" max="9998-12-31" aria-describedby="retention"></label>
      <label>Email <span>(private)</span><input required type="email" maxlength="254" name="email" autocomplete="email" autocapitalize="none" spellcheck="false"></label>
      <div class="hint">Your wedding title, date and guest requests will be public. Your email stays private. We send one daily summary only when new requests arrive.</div>
      <div id="retention" class="hint">${lifecycle()}</div>
      <button class="action">Email my confirmation link</button>
      <div role="alert" class="error" hidden></div>
    </form>
    <div class="line">Already have a page? <button class="link" data-route="#manage">Manage your page</button></div>`),'Create a request page');
  const form=$('create'), slug=$('slug');
  let custom=false;
  form.elements.names.oninput=()=>{
    if(custom)return;
    slug.value=normalize(form.elements.names.value).normalize('NFD').replace(/&/g,'and').replace(/[^a-z0-9]/g,'').slice(0,40);
    validate();
  };
  slug.oninput=()=>{custom=true;slug.value=slug.value.toLowerCase();validate()};
  form.elements.date.oninput=()=>{ $('retention').textContent=lifecycle(form.elements.date.value); };
  function status(message,type='') {
    if(!$('avail'))return;
    $('avail').textContent=message;
    $('avail').className='hint '+type;
    slug.setCustomValidity(type==='err'?message:'');
  }
  function validate() {
    clearTimeout(debounce);
    const input=slug.value;
    if(!input)return status('Use letters, numbers or hyphens.');
    if(!slugPattern.test(input)||input.startsWith('xn--'))return status('Use letters or numbers, with hyphens only in the middle.','err');
    status('Checking availability…');
    debounce=setTimeout(async()=>{
      try {
        const response=await api('availability?slug='+encodeURIComponent(input));
        if(!slug.isConnected || slug.value!==input)return;
        if(response.available) status('Available','ok');
        else status('That address is unavailable. Try adding your wedding year.','err');
      } catch {
        if(slug.isConnected && slug.value===input)status('We’ll check this address when you submit.');
      }
    },350);
  }
}
function disc(index) {
  return '<span aria-hidden="true" class="record disc'+(index%4)+'"></span>';
}
function heading(song) {
  return '<div class="title">'+escape(song.title)+'</div><div class="artist">'+escape(song.artist)+'</div>';
}
function story(entry,dj=false) {
  const note=entry.why?'<p class="comment">“'+escape(entry.why)+'”</p>':'';
  const owner=entry.who?'From '+escape(entry.who):'Anonymous guest';
  return '<div class="story">'+note+'<div class="hint">'+owner+(dj?' &nbsp;·&nbsp; '+timeTag(entry.createdAt)+(newEntries.has(entry.id)?' <span class="badge">New</span>':''):'')+'</div></div>';
}
function latest(song) {
  return song.entries.reduce((max,r)=>Math.max(max,timestamp(r.createdAt)||0),0);
}
function requestList(manage=false) {
  const songs=page.songs.slice().sort((a,b)=>latest(b)-latest(a));
  if(!songs.length) return '<p class="empty">'+(page.enabled&&!manage?'No requests yet. Be the first to add a song.':'No requests yet.')+'</p>';
  return '<ul>'+songs.map((song,index)=>{
    const entries=song.entries.map(entry=>manage
      ? '<div class="flex moderation"><div class="'+(entry.hidden?'off':'')+'">'+story(entry)+'</div><button class="link" data-act="hide" data-id="'+escape(entry.id)+'">'+(entry.hidden?'Restore':'Hide')+'</button></div>'
      : story(entry)).join('');
    return '<li>'+disc(index)+'<div class="track">'+heading(song)+
      (song.entries.length>1?'<div class="hint">'+plural(song.entries.length)+'</div>':'')+entries+
      (!manage&&page.enabled?'<button class="link" data-act="same" data-id="'+escape(song.id)+'">Request this too</button>':'')+
      '</div></li>';
  }).join('')+'</ul>';
}
function guestForm() {
  return page.enabled?`<form id="request">
    <div class="duo">
      <label>Song title<input required maxlength="100" name="title" placeholder="Name of the song" autocomplete="off"></label>
      <label>Artist<input required maxlength="80" name="artist" placeholder="Who sings it?" autocomplete="off"></label>
    </div>
    <label>Why this song? <span>(optional)</span><textarea name="why" maxlength="280" rows="2" placeholder="A memory, a dedication or someone you want on the dance floor…"></textarea></label>
    <label>Your name <span>(optional)</span><input name="who" maxlength="45" placeholder="First name or nickname" autocomplete="off"></label>
    <div class="submitline"><p class="hint">Your request, note and name will be public. Please keep it kind.</p><button class="action">Request a song</button></div>
    <div role="alert" class="error" hidden></div>
  </form>`:'<p class="note">Requests are closed. Thanks for sharing your songs with us.</p>';
}
function guest() {
  view='guest';
  present(split(`<h1>What gets you<br><i>dancing?</i></h1>
    <div id="guestform">${guestForm()}</div>
    <div id="requests" class="line">
      <div class="flex"><h2>Guest requests</h2><span class="count" id="songcount">${plural(page.songs.length,'song')}</span></div>
      <div id="results">${requestList()}</div>
    </div>
    <footer class="foot">
      <div id="expiry">This page will be deleted on ${longDate(page.expires)} (Vancouver time).</div>
      <a class="link" href="https://weddingbeats.ca/#enquire">Report a concern to Wedding Beats</a>
      <div class="flex wrap"><button class="link" data-route="#create">Create a free request page</button><button class="link" data-route="#manage">Manage this page</button></div>
    </footer>`,page),page.names+' song requests');
}
function setting(name,title,description,value) {
  return '<label class="setting"><span><strong>'+title+'</strong><span class="hint">'+description+'</span></span>'+
    '<input class="toggle" type="checkbox" role="switch" name="'+name+'" aria-label="'+title+'" '+(value?'checked':'')+'></label>';
}
function host() {
  view='host';
  const day=today(),past=page.date<day;
  const date=past?'':'min="'+day+'"';
  const retention=past?'Your wedding date has passed. Your page and requests will be deleted at midnight at the start of '+longDate(page.expires)+' (Vancouver time).':lifecycle(page.date,page.expires);
  present(split(`<h1>Your <i>page.</i></h1>
    <div class="flex wrap actions">
      <button class="action" data-act="share">${iconQR} Share &amp; QR card</button>
      <button class="alt" data-act="visit">Guest page</button>
    </div>
    <form id="edit">
      <label>Names or wedding title<input required name="names" maxlength="52" value="${escape(page.names)}"></label>
      <label>Wedding date <span>(required, public)</span><input required name="date" type="date" ${date} max="9998-12-31" value="${escape(page.date)}" ${past?'readonly':''} aria-describedby="retention"></label>
      <div id="retention" class="hint">${escape(retention)}</div>
      ${setting('enabled','Accept requests','Turning this off keeps the list visible and closes submissions.',page.enabled)}
      ${setting('mail','Daily summary','One email on days when guests add requests.',page.mail)}
      <button class="action">Save changes</button>
      <div role="alert" class="error" hidden></div>
    </form>
    <div class="line">
      <h2>The soundtrack of <i>our wedding</i></h2>
      <p class="lead">Keep your song list and the stories your guests shared. Hidden requests stay out of your PDF.</p>
      <button class="link" data-act="download">Download keepsake PDF</button>
    </div>
    <div class="line">
      <h2>Manage requests</h2>
      <p class="lead">Hide or restore individual requests and notes. Changes apply immediately to the guest page and DJ queue.</p>
      <div id="results">${requestList(true)}</div>
    </div>`,page),'Manage '+page.names);
  $('edit').elements.date.oninput=()=>{$('retention').textContent=lifecycle($('edit').elements.date.value)};
}
function weddingRows() {
  const found=pages.filter(p=>normalize([p.names,p.slug,p.date,longDate(p.date)].join(' ')).includes(normalize(query)));
  const next=found.filter(p=>p.date>=serverDate).sort((a,b)=>a.date.localeCompare(b.date)||a.names.localeCompare(b.names));
  const past=found.filter(p=>p.date<serverDate).sort((a,b)=>b.date.localeCompare(a.date)||a.names.localeCompare(b.names));
  const group=(arr,label,upcoming)=>!arr.length?'':'<div class="group"><h2>'+label+'</h2><ul>'+arr.map((item,i)=>{
    const accent=item.date===serverDate?'Today':upcoming&&!i&&!query?'Up next':'';
    return '<li><button class="wedding-row" data-route="'+listRoute()+'/'+escape(item.slug)+'">'+
      '<span class="when">'+longDate(item.date)+(accent?'<span class="badge">'+accent+'</span>':'')+'</span>'+
      '<span class="wedding"><span class="title">'+escape(item.names)+'</span><span class="hint">'+escape(item.slug)+'.'+domain+'</span></span>'+
      '<span class="total">'+plural(item.requestCount)+'<span class="hint">'+(item.enabled?'Open':'Closed')+'</span></span>'+
      '</button></li>';
  }).join('')+'</ul></div>';
  if(!found.length)return '<p class="empty">'+(query?'No weddings match that search.':'No active pages yet.')+'</p>';
  return group(next,'Upcoming',true)+group(past,'Past weddings',false);
}
function pageIndex() {
  view='pages';
  const dj=auth.role==='dj';
  const list=`<section>
    <div class="flex wrap">${dj?brand:''}<button class="link" data-act="refresh">Refresh list</button></div>
    <h1>${dj?'Wedding <i>calendar.</i>':'Your <i>pages.</i>'}</h1>
    <p class="lead">${dj?'Choose a wedding to open the song queue.':'Choose a page to edit, share or download its keepsake.'}</p>
    <input class="find" id="find" type="search" placeholder="Search weddings or dates" aria-label="Search weddings or dates" value="${escape(query)}">
    <div id="results">${weddingRows()}</div>
  </section>`;
  present(dj?'<div class="dj">'+list+'</div>':'<div class="two">'+aside()+list+'</div>',dj?'Wedding calendar':'My pages');
}
function visibleSongs() {
  const result=page.songs.filter(song=>(!onlyUnplayed||!song.played)&&normalize(
    [song.title,song.artist,...song.entries.flatMap(r=>[r.who,r.why])].join(' ')
  ).includes(normalize(query)));
  if(sort==='new') result.sort((a,b)=>latest(b)-latest(a));
  if(sort==='pop') result.sort((a,b)=>b.entries.length-a.entries.length||latest(b)-latest(a));
  return result;
}
function djRows() {
  const items=visibleSongs();
  const editable=sort==='queue'&&!query&&!onlyUnplayed;
  const positions=new Map(page.songs.map((song,i)=>[song.id,i+1]));
  if(!items.length)return '<p class="empty">'+(page.songs.length?'No matching songs. Try changing your filters.':'No requests yet. New songs will appear here automatically.')+'</p>';
  return '<ul>'+items.map(song=>{
    const index=positions.get(song.id);
    const key=escape(song.id);
    const latestTime=latest(song);
    const priority=song.entries.some(r=>newEntries.has(r.id));
    return '<li data-row="'+key+'" class="songrow'+(song.played?' done':'')+(priority?' fresh':'')+'">'+
      '<div class="number">'+String(index).padStart(2,'0')+'</div>'+
      '<div class="track"><div class="songline"><div>'+heading(song)+'</div>'+timeTag(latestTime)+'</div>'+
      (song.entries.length>1?'<div class="hint">'+plural(song.entries.length)+'</div>':'')+
      song.entries.map(entry=>story(entry,true)).join('')+'</div>'+
      '<div class="controls"><button class="alt" data-act="played" data-id="'+key+'" aria-pressed="'+!!song.played+'">'+(song.played?'✓ Played':'Mark played')+'</button>'+
      (editable&&items.length>1?'<div class="moves">'+
        '<button data-act="up" data-id="'+key+'" aria-label="Move '+escape(song.title)+' up" '+(index===1?'disabled':'')+'>Up</button>'+
        '<button data-act="down" data-id="'+key+'" aria-label="Move '+escape(song.title)+' down" '+(index===page.songs.length?'disabled':'')+'>Down</button>'+
      '</div><button class="link" data-act="position" data-id="'+key+'">Move to…</button>':'')+
      '</div></li>';
  }).join('')+'</ul>';
}
function queueStats() {
  const requests=page.songs.reduce((n,s)=>n+s.entries.length,0);
  const played=page.songs.filter(s=>s.played).length;
  return [plural(page.songs.length,'song'),plural(requests),played+' played',page.enabled?'Requests open':'Requests closed'].join(' · ');
}
function djPage() {
  view='dj';
  observedEntries=new Set(page.songs.flatMap(s=>s.entries.map(r=>r.id)));
  newEntries=new Set();
  present(`<div class="dj"><section>
    <div class="flex wrap">${brand}${shareButton(page)}</div>
    <h1 id="title">${displayNames(page.names)}</h1>
    <div class="when" id="djdate">${longDate(page.date)}</div>
    <p class="muted" id="stats">${queueStats()}</p>
    <div class="tools">
      <input id="find" type="search" aria-label="Search requests" placeholder="Search songs, guests or notes">
      <div class="sort">
        <button class="alt" data-act="sort" data-sort="queue" aria-pressed="true">Queue</button>
        <button class="alt" data-act="sort" data-sort="new" aria-pressed="false">Newest</button>
        <button class="alt" data-act="sort" data-sort="pop" aria-pressed="false">Most requested</button>
        <button class="alt" data-act="filter" aria-pressed="false">Unplayed</button>
      </div>
    </div>
    <div class="flex wrap live">
      <div class="hint" id="sync">Checking for requests every 10 seconds.</div>
      <button class="link" data-act="refresh">Refresh now</button>
    </div>
    <div id="newinfo" role="status"></div>
    <p class="hint" id="orderhelp">Change the queue with Up, Down or Move to. Changes save automatically.</p>
    <div id="results">${djRows()}</div>
  </section></div>`,page.names+' DJ queue');
}
function refreshDJ() {
  $('title').innerHTML=displayNames(page.names);
  $('djdate').textContent=longDate(page.date);
  $('stats').textContent=queueStats();
  $('newinfo').innerHTML=newEntries.size?'<div class="flex wrap note"><strong>'+plural(newEntries.size,'new request')+'</strong><button class="link" data-act="newest">See newest</button><button class="link" data-act="seen">Mark seen</button></div>':'';
  $('orderhelp').textContent=(sort==='queue'&&!query&&!onlyUnplayed)?'Change the queue with Up, Down or Move to. Changes save automatically.':'Return to the unfiltered queue to edit the order.';
  document.querySelectorAll('button[data-sort]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.sort===sort)));
  document.querySelector('button[data-act="filter"]').setAttribute('aria-pressed',String(onlyUnplayed));
  $('results').innerHTML=djRows();
}
const getPage=(slug,privatePage)=>api('page?slug='+encodeURIComponent(slug),null,privatePage);
function selectedSong(id) {
  return page.songs.find(s=>String(s.id)===String(id));
}
async function route() {
  const seq=++epoch;
  clearTimeout(debounce);
  $('modal').close();
  $('toast').hidden=true;
  pendingMove=null;
  page=null; pages=[]; query=''; sort='queue'; onlyUnplayed=false; polling=false; writing=false;
  view='loading';
  nav.hidden=true;
  app.innerHTML='<div class="pending" role="status"><div class="brand">Wedding Beats</div><p>Loading…</p></div>';
  window.scrollTo(0,0);
  let path=location.hash.slice(1);
  const redeem=path.startsWith('token=');
  if(redeem) replace('');
  try {
    const guestSlug=slugOnSite();
    if(guestSlug) {
      if(!slugPattern.test(guestSlug))return fallback('Please check the address on your invitation.',true);
      const data=await getPage(guestSlug,false);
      if(seq!==epoch)return;
      page=data;
      guest();
      return;
    }
    if(redeem && isCentral()) {
      saveAuth(null);
      const result=await api('redeem',{token:path.slice(6)});
      if(seq!==epoch)return;
      saveAuth(result);
      path=listRoute().slice(1)+(result.slug && result.role==='host'?'/'+result.slug:'');
      replace('#'+path);
    }
    const [target,slug]=path.split('/');
    if(target!=='dj'&&target!=='manage')return create();
    const role=target==='dj'?'dj':'host';
    if(auth?.role!==role) return access(role);
    if(slug && slugPattern.test(slug)) {
      const data=await getPage(slug,true);
      if(seq!==epoch)return;
      page=data;
      if(role==='dj') djPage(); else host();
      return;
    }
    const result=await api('pages',null,true);
    if(seq!==epoch)return;
    pages=result.pages;
    serverDate=result.today||today();
    pageIndex();
  } catch(error) {
    if(seq!==epoch)return;
    if(redeem&&!auth) {
      replace('#manage');
      if (error.status===409 || error.status===400) { replace('#create');create();toast(error.message);return; }
      access('host','This sign-in link could not be opened. Ask for a fresh link below, or choose DJ access if you’re the DJ.');
      return;
    }
    if(error.status===401&&isCentral())return sessionEnded();
    if(error.status===404 || error.status===410 || error.status===403) {
      if(auth&&isCentral()&&path.includes('/')) {
        replace(listRoute());
        await route();toast(error.message);
      } else fallback('This page may have expired. Check your link with the couple.',true);
      return;
    }
    fallback(error.message);
  }
}
function applyPage(next) {
  if(view==='guest') {
    const previous=page;
    page=next;
    if(previous.enabled!==next.enabled)$('guestform').innerHTML=guestForm();
    if(previous.names!==next.names || previous.date!==next.date) {
      document.querySelector('aside .names').innerHTML=displayNames(next.names);
      document.querySelector('aside .eyebrow').textContent=longDate(next.date);
      $('expiry').textContent='This page will be deleted on '+longDate(next.expires)+' (Vancouver time).';
      document.title=next.names+' song requests | Wedding Beats';
    }
    $('songcount').textContent=plural(page.songs.length,'song');
    $('results').innerHTML=requestList();
  } else if(view==='dj') {
    page=next;
    const incoming=new Set(page.songs.flatMap(s=>s.entries.map(r=>r.id)));
    incoming.forEach(id=>{if(!observedEntries.has(id))newEntries.add(id)});
    observedEntries=incoming;
    newEntries.forEach(id=>{if(!incoming.has(id))newEntries.delete(id)});
    refreshDJ();
  } else if(view==='host') {
    page=next;
    $('results').innerHTML=requestList(true);
  }
}
let writeSerial=0;
async function poll(manual=false) {
  if(polling||writing||!page||$('modal').open || !['guest','dj','host'].includes(view))return;
  if(!manual && document.visibilityState==='hidden')return;
  const local=epoch, serial=writeSerial;
  polling=true;
  try {
    const update=await getPage(page.slug,view!=='guest');
    if(local!==epoch||serial!==writeSerial||$('modal').open)return;
    if(update.revision==null || update.revision!==page.revision || update.queueRevision!==page.queueRevision || manual)applyPage(update);
    if($('sync'))$('sync').textContent='Checking for requests every 10 seconds.';
    if(manual)toast('Requests refreshed.');
  } catch(error) {
    if(local!==epoch||serial!==writeSerial)return;
    if(error.status===401)return sessionEnded();
    if(error.status===404||error.status===410||error.status===403){page=null;fallback('The request page is no longer available.',true);return}
    if($('sync'))$('sync').textContent='Connection interrupted. Retrying automatically.';
    if(manual)toast(error.message);
  } finally { if(local===epoch)polling=false; }
}
async function commit(button,fn,form=null) {
  if(writing)return;
  const local=epoch;
  writing=true;
  writeSerial++;
  if(button)button.disabled=true;
  const alert=form?.querySelector('.error');
  if(alert)alert.hidden=true;
  if(form)form.setAttribute('aria-busy','true');
  try {
    await fn(()=>epoch===local);
  } catch(error) {
    if(local!==epoch)return;
    if(error.status===401&&auth&&isCentral())return sessionEnded();
    if(error.status===409&&view==='dj') {
      $('modal').close();
      const updated=await getPage(page.slug,true).catch(()=>null);
      if(local!==epoch)return;
      if(updated)applyPage(updated);
      toast('The queue changed. Review the latest order and try again.');
    } else if(alert) {
      alert.textContent=error.message;
      alert.hidden=false;
    } else toast(error.message);
  } finally {
    if(local===epoch)writing=false;
    if(button?.isConnected)button.disabled=false;
    if(form)form.removeAttribute('aria-busy');
  }
}
function submit(event) {
  event.preventDefault();
  const form=event.target;
  if(!['request','access','create','edit','move'].includes(form.id))return;
  const values=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,v.trim()]));
  for(const input of form.querySelectorAll('[required]')) {
    if(!input.value.trim()) { input.value='';input.reportValidity();return; }
  }
  if(form.id==='move')return move(pendingMove,Number(values.position)-1,event.submitter);
  commit(event.submitter,async current=>{
    if(form.id==='request') {
      const active=page.slug;
      await api('request',{...values,slug:active});
      if(!current())return;
      form.reset();
      const updated=await getPage(active,false).catch(()=>null);
      if(!current())return;
      if(updated)applyPage(updated);
      $('requests').scrollIntoView({block:'start'});
      toast('Your song request has been added.');
    } else if(form.id==='access') {
      await api('access',{email:values.email,role:form.dataset.role});
      if(current())checkInbox(false,form.dataset.role);
    } else if(form.id==='create') {
      await api('create',values);
      if(current())checkInbox(true);
    } else if(form.id==='edit') {
      const update=await api('edit',{slug:page.slug,names:values.names,date:values.date,
        enabled:form.elements.enabled.checked,mail:form.elements.mail.checked},true);
      if(!current())return;
      page=update;
      host();
      toast('Changes saved.');
    }
  },form);
}
function queueChange(data,button) {
  return commit(button,async current=>{
    const update=await api('queue',{slug:page.slug,queueRevision:page.queueRevision,...data},true);
    if(!current())return;
    $('modal').close();
    applyPage(update);
    if(data.order)toast('Queue order saved.');
  },button.closest('form'));
}
function move(id,target,button) {
  const order=page.songs.map(s=>s.id);
  const source=order.findIndex(item=>String(item)===String(id));
  if(!Number.isInteger(target)||target<0||target>=order.length||source<0)return;
  if(source===target) { $('modal').close(); return; }
  order.splice(target,0,order.splice(source,1)[0]);
  return queueChange({order},button);
}
function moveDialog(song) {
  pendingMove=song.id;
  popup('Change queue position',`<h2>${escape(song.title)}</h2>
    <form id="move">
      <label>Position in queue<input name="position" required type="number" min="1" max="${page.songs.length}" value="${page.songs.indexOf(song)+1}" inputmode="numeric"></label>
      <button class="action">Save position</button>
      <div role="alert" class="error" hidden></div>
    </form>`);
  $('move').elements.position.focus();
  $('move').elements.position.select();
}
function download(button) {
  commit(button,async current=>{
    const file=await api('keepsake?slug='+encodeURIComponent(page.slug),null,true,true);
    if(!current())return;
    const url=URL.createObjectURL(file);
    const a=document.createElement('a');
    a.href=url;a.download=page.slug+'-wedding-soundtrack.pdf';
    document.body.appendChild(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),60000);
  });
}
async function action(event) {
  const button=event.target.closest('button');
  if(!button || button.disabled)return;
  const {route:hash,act,id}=button.dataset;
  if(hash)return navigate(hash);
  if(!act)return;
  switch(act) {
  case 'close':$('modal').close();break;
  case 'retry':route();break;
  case 'visit':navigate('',page.slug);break;
  case 'logout':
    api('logout',{},true).catch(()=>{});
    saveAuth(null);
    navigate('#create');
    break;
  case 'share':showQR(page);break;
  case 'print':window.print();break;
  case 'copy':
    try {
      await navigator.clipboard.writeText(publicURL(page.slug));
      if($('copyresult'))$('copyresult').textContent='Address copied.';
    } catch { if($('copyresult'))$('copyresult').textContent='Select and copy the address above.'; }
    break;
  case 'same': {
    const song=selectedSong(id), f=$('request');
    if(!song||!f)return;
    f.elements.title.value=song.title;
    f.elements.artist.value=song.artist;
    f.scrollIntoView({block:'center'});
    f.elements.why.focus({preventScroll:true});
    break;
  }
  case 'refresh':if(view==='pages')route();else poll(true);break;
  case 'hide': {
    const entry=page.songs.flatMap(song=>song.entries).find(item=>String(item.id)===id);
    if(!entry)return;
    commit(button,async current=>{
      const next=await api('edit',{slug:page.slug,entryId:entry.id,hidden:!entry.hidden},true);
      if(!current())return;
      applyPage(next);
      toast(entry.hidden?'Request restored.':'Request hidden.');
    });
    break;
  }
  case 'download':download(button);break;
  case 'sort':sort=button.dataset.sort;refreshDJ();break;
  case 'filter':onlyUnplayed=!onlyUnplayed;refreshDJ();break;
  case 'seen':newEntries.clear();refreshDJ();break;
  case 'newest':
    query='';onlyUnplayed=false;sort='new';$('find').value='';
    refreshDJ();$('results').scrollIntoView({block:'start'});break;
  case 'played': {
    const song=selectedSong(id);
    if(song)queueChange({songId:song.id,played:!song.played},button);
    break;
  }
  case 'up':case 'down':move(id,page.songs.indexOf(selectedSong(id))+(act==='up'?-1:1),button);break;
  case 'position':moveDialog(selectedSong(id));break;
  }
}
document.addEventListener('submit',submit);
document.addEventListener('click',action);
document.addEventListener('input',event=>{
  if(event.target.id!=='find')return;
  query=event.target.value;
  if(view==='pages') $('results').innerHTML=weddingRows();
  if(view==='dj')refreshDJ();
});
window.addEventListener('hashchange',route);
window.addEventListener('pageshow',event=>{ if(event.persisted)route(); });
document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()});
setInterval(()=>{
  if(!document.hidden)refreshTimes();
},5000);
setInterval(()=>{if(view==='dj')poll()},10000);
setInterval(()=>{if(view!=='dj')poll()},30000);
route();
})();
