(() => {
  'use strict';
  const $ = (s) => document.querySelector(s);
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const panels = tabs.map(tab => document.getElementById(tab.getAttribute('aria-controls')));
  const now = $('#now');
  let active = 0;
  function keepChapterInView() {
    const controls = $('.tracks').getBoundingClientRect();
    const heading = $('.moments').getBoundingClientRect();
    const chapter = $('#chapters').getBoundingClientRect();
    const height = window.innerHeight;
    // On phones the text follows the tabs. Keep the record visible whenever it fits.
    if (heading.top > controls.top) {
      if (heading.bottom > height || controls.top < 0) {
        if (chapter.height <= height) $('#chapters').scrollIntoView({block:'nearest'});
        else window.scrollBy({top: Math.min(controls.top - 10, heading.bottom - height + 12)});
      }
    } else if (chapter.top < 0 || controls.bottom > height) {
      // Prioritise the full platter and pivot, keeping the tabs reachable on short screens.
      const start = Math.max(chapter.top - 12, controls.bottom - height + 8);
      if (start < -1 || controls.bottom > height) window.scrollBy({top: start});
    }
  }
  function showChapter(index, focus) {
    const next = (index + tabs.length) % tabs.length;
    tabs.forEach((tab, i) => {
      tab.setAttribute('aria-selected', String(i === next));
      tab.tabIndex = i === next ? 0 : -1;
      panels[i].hidden = i !== next;
    });
    if (focus) tabs[next].focus({preventScroll: true});
    if (next === active) return;
    active = next;
    window.setTurntableTrack(next);
    now.textContent = panels[next].querySelector('h2').textContent + ' ' + panels[next].querySelector('figcaption').textContent;
  }
  tabs.forEach((button, i) => {
    button.addEventListener('click', () => {
      showChapter(i);
      keepChapterInView();
    });
    button.addEventListener('keydown', e => {
      const move = {ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:tabs.length-1};
      if (!Object.hasOwn(move, e.key)) return;
      e.preventDefault();
      showChapter(move[e.key], true);
      keepChapterInView();
    });
  });
  const current = panels.findIndex(p => '#' + p.id === location.hash);
  if (current > 0) {
    showChapter(current);
    $('#chapters').scrollIntoView({behavior:'instant'});
  }
  const reviews = [...document.querySelectorAll('.reviews figure')];
  let quote = 0;
  document.querySelectorAll('.controls button').forEach((button, i) => {
    button.addEventListener('click', () => {
      quote = (quote + (i ? 1 : -1) + reviews.length) % reviews.length;
      reviews.forEach((item, j) => item.hidden = j !== quote);
    });
  });
  const intro = $('.request');
  const wish = $('#wish');
  const song = $('#song');
  const contact = $('#contact');
  const menu = $('.guide-menu');
  if(menu){
    document.addEventListener('click', e => {
      if (menu.open && !menu.contains(e.target)) menu.open = false;
    });
    menu.addEventListener('keydown', e => {
      if (e.key === 'Escape' && menu.open) {
        menu.open = false;
        menu.querySelector('summary').focus();
      }
    });
  }
  // Only consume an explicit, recent hand-off from the same tab. Sending still requires the form.
  if(location.hash === '#enquire') {
    try {
      const key = 'wb.enquiry.v1';
      const plan = JSON.parse(sessionStorage.getItem(key));
      sessionStorage.removeItem(key);
      if(plan && Number.isFinite(plan.created) && Math.abs(Date.now()-plan.created) < 120000) {
        for(const key of ['names','venue','date','song','message']) {
          const control=contact.elements.namedItem(key);
          if (typeof plan[key]==='string' && !control.value)
            control.value=plan[key].slice(0,control.maxLength>0?control.maxLength:10);
        }
        wish.value = song.value;
      }
    } catch { /* A private browser can disable tab storage. */ }
  }
  const result = $('.result');
  const submit = $('.send');
  const endpoint = 'https://ing3bvscz9.execute-api.ca-central-1.amazonaws.com/enquire';
  function transfer() {
    song.value = wish.value;
  }
  wish.addEventListener('input', transfer);
  song.addEventListener('input', () => { wish.value = song.value; });
  intro.addEventListener('submit', event => {
    event.preventDefault();
    transfer();
    $('#enquire').scrollIntoView();
    $('#names').focus({preventScroll:true});
  });
  const parts = new Intl.DateTimeFormat('en-CA', {
    year:'numeric', month:'2-digit', day:'2-digit', timeZone:'America/Vancouver'
  }).formatToParts(new Date());
  contact.elements.date.min = ['year','month','day'].map(type => parts.find(item=>item.type === type).value).join('-');
  const nameInput = $('#names');
  nameInput.addEventListener('input', () => nameInput.setCustomValidity(''));
  const email = contact.elements.email;
  email.addEventListener('input', () => email.setCustomValidity(''));
  let sending = false;
  function report(message, failed) {
    result.classList.toggle('is-error', Boolean(failed));
    result.textContent = message;
  }
  contact.addEventListener('submit', async event => {
    event.preventDefault();
    if (sending) return;
    const fields = Object.fromEntries(new FormData(contact));
    for (const key of Object.keys(fields)) fields[key] = fields[key].trim();
    if (!fields.names) nameInput.setCustomValidity('Please enter your names.');
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(fields.email)) email.setCustomValidity('Please enter a complete email address.');
    if (!contact.reportValidity()) return;
    sending = true;
    submit.disabled = true;
    contact.setAttribute('aria-busy','true');
    report('Sending your enquiry…');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 16000);
    try {
      const response = await fetch(endpoint, {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(fields),
        signal:controller.signal, referrerPolicy:'strict-origin', credentials:'omit'
      });
      if (response.status === 429) return report('Please wait a moment before trying again.', true);
      if (response.status === 400) return report('Please check your details and try again.', true);
      if (!response.ok || (await response.json()).ok !== true) throw new Error('Unconfirmed request');
      report('Thank you! Your enquiry is on its way. We’ll be in touch by email to confirm availability.');
      contact.reset();
      wish.value = '';
    } catch {
      report('We couldn’t confirm delivery. Your details are still here. Please try again in a moment.', true);
    } finally {
      clearTimeout(timer);
      sending = false;
      submit.disabled = false;
      contact.removeAttribute('aria-busy');
      result.focus({preventScroll:true});
      result.scrollIntoView({block:'nearest'});
    }
  });
})();
