export const planner={
  slug:'music-planner', label:'Music planner', title:'Free Wedding Music Planner & PDF Checklist',
  description:'Plan your wedding songs online and download a free, personalized PDF. Choose ceremony cues, first dances, dinner music, dance floor favourites and a do-not-play list.'
};
const moments=[
 ['Walking down the aisle','Where in the song should the doors open?'],
 ['Signing the register','Choose a second track in case you need it.'],
 ['Ceremony exit','Mark the exact moment you want the celebration to start.'],
 ['Grand entrance','Who will introduce you?'],
 ['Dinner','What should the room feel like?'],
 ['First dance','A full song or a short moment together?'],
 ['Father–daughter dance','Who will join you on the floor?'],
 ['Mother–son dance','Will you share this dance with anyone else?'],
 ['Dance floor favourites','Who will be the first to dance to this one?'],
 ['Last dance','A private slow dance or everyone together?'],
 ['Do not play','Add any other songs, genres or artists to avoid.']
];
function cue([title,hint],i) {
  const id='cue'+i, veto=i===10;
  return `<details class="cue" data-key="${id}"${i===0?' open':''}>
    <summary><span class="ordinal">${String(i+1).padStart(2,'0')}</span><span class="cue-name">${title}</span><span class="status"></span></summary>
    <div class="cue-content">
      ${i===6||i===7?`<label>Dance name<input name="${id}Title" maxlength="60" placeholder="${title}"></label>`:''}
      <label>${veto?'Songs, artists or styles to avoid':i===4||i===8?'Songs, artists or styles':'Song and artist'}<input name="${id}Song" maxlength="140" autocomplete="off"></label>
      <label>${veto?'Anything else to avoid?':'Cue or note'}<input name="${id}Note" maxlength="120" placeholder="${hint}" autocomplete="off"></label>
      <div class="choices">
        ${veto?'':`<label><input name="${id}DJ" type="checkbox"> Let the DJ choose</label>`}
        <label><input name="${id}Skip" type="checkbox"> Leave this out</label>
      </div>
    </div>
  </details>`;
}
export function plannerBody(tag) {
  return `<main id="main" class="studio">
  <div class="album">
    <p class="eyebrow">Free wedding music planner</p>
    <h1>Your day. <em>Your music.</em></h1>
    <p class="lead">Pick the songs that matter. Leave the rest to your DJ. Download a personal PDF to keep or share.</p>
    <a class="textlink" href="/requests/" target="_blank" rel="noopener">Collect guest song requests for free ${tag}</a>
    <div class="mini" aria-hidden="true">
      <div class="disc"><span></span></div>
      <div class="label"><i>Wedding Beats</i><div id="inscription">Our wedding</div><small id="stamp">Vancouver, BC</small></div>
    </div>
  </div>
  <div class="workspace">
    <noscript><p>Please enable JavaScript to create and download a plan. Our <a href="/ceremony-music/">ceremony guide</a> and <a href="/first-dance/">first dance tips</a> are available without it.</p></noscript>
    <form id="plan" autocomplete="off" hidden>
      <nav class="steps" aria-label="Planner steps">
        <button type="button" data-step="day" aria-current="step"><span>01</span>Your day</button>
        <button type="button" data-step="moments"><span>02</span>Music</button>
        <button type="button" data-step="review"><span>03</span>Your PDF</button>
      </nav>
      <section id="day" class="step">
        <h2 tabindex="-1">Set the mood.</h2>
        <p class="hint">All fields are optional. You can start with a feeling.</p>
        <div class="fields">
          <label>Your names<input name="couple" maxlength="100" placeholder="The two of you"></label>
          <label>Wedding date<input type="date" name="date" max="9999-12-31"></label>
          <label class="full">Venue<input name="venue" maxlength="140" placeholder="Venue or neighbourhood"></label>
        </div>
        <fieldset><legend>How do you want it to feel?</legend>
          <div class="moods">${['Romantic','Elegant','Relaxed','Playful','Nostalgic','High energy'].map(m=>`<label><input type="checkbox" name="mood" value="${m}"><span>${m}</span></label>`).join('')}</div>
        </fieldset>
        <label>Artists or styles you love<input name="styles" maxlength="150" placeholder="From dinner jazz to ’90s R&amp;B"></label>
        <div class="buttons"><button type="button" data-step="moments" class="action">Choose your music ${tag}</button>
        <button type="button" data-step="review" class="textlink">Go to PDF</button></div>
      </section>
      <section id="moments" class="step" hidden>
        <h2 tabindex="-1">The track list.</h2>
        <p class="hint">Open any moment to add music or leave it out. Rename the family dances to fit your day. Blank spaces leave room to write on your PDF.</p>
        <div class="cues">${moments.map(cue).join('\n')}</div>
        <label>Notes for your DJ<textarea rows="3" name="notes" maxlength="500" placeholder="Traditions, timings, requests or anything we should know"></textarea></label>
        <div class="buttons"><button class="action" type="button" data-step="review">Review your plan ${tag}</button><button class="textlink" data-step="day" type="button">Back to your day</button></div>
      </section>
      <section id="review" class="step" hidden>
        <h2 tabindex="-1">Your music plan.</h2>
        <p id="review-intro" class="hint"></p>
        <div class="buttons"><button class="action" id="download" type="button">Download PDF <svg class="arr" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 1v15M5 10l7 7 7-7M2 19v3h20v-3"/></svg></button>
          <button type="button" class="textlink" data-step="moments">Edit music</button></div>
        <p id="result" role="status"></p>
        <div class="proof" id="proof"></div>
        <button class="textlink" type="button" data-step="day">Edit your details</button>
        <div class="book">
          <h3>Let us take it from here.</h3>
          <p id="handoff" class="hint">Bring your details and music summary into our enquiry form. You can review and edit everything before you send it.</p>
          <button class="action" type="button" id="transfer">Start an enquiry ${tag}</button>
          <a id="direct" href="/#enquire" hidden class="textlink">Open a blank enquiry ${tag}</a>
        </div>
      </section>
      <div class="privacy"><p id="save-status" role="status">Your draft stays in this browser tab. No account or email needed.</p><button id="clear-request" type="button">Clear plan</button></div>
      <div id="confirm" hidden><p>Clear all your choices from this tab?</p><button type="button" id="clear">Yes, clear</button> <button type="button" id="keep">Keep my plan</button></div>
    </form>
  </div>
</main>`;
}
