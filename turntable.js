(() => {
  const deck = document.querySelector('.wb-deck');
  if (!deck) return;
  const plate = deck.querySelector('.wb-plate');
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  let paused = motion.matches;
  let visible = !('IntersectionObserver' in window);
  let swivel, lower;

  // The record, stylus and aisle photograph share a lossless image. Give the
  // hero first use of the connection unless the visitor goes straight to the deck.
  const print = deck.querySelector('#wb-print');
  const chapters = deck.closest('.chapters');
  function loadArtwork() {
    if (print.hasAttribute('href')) return;
    print.setAttribute('href', print.dataset.src);
    chapters.classList.add('art-ready');
  }
  if (location.hash || window.scrollY || document.readyState === 'complete') loadArtwork();
  else window.addEventListener('load', () => requestAnimationFrame(loadArtwork), { once:true });
  let warmed = false;
  function prepareChapters() {
    loadArtwork();
    if (warmed || navigator.connection?.saveData) return;
    warmed = true;
    for (const name of ['first-dance', 'shoes-off']) {
      const preview = new Image();
      preview.decoding = 'async';
      preview.fetchPriority = 'low';
      preview.src = 'assets/' + name + '.webp';
    }
  }

  function sync() {
    deck.classList.toggle('wb-playing', visible && !paused && !document.hidden);
    deck.dataset.paused = String(paused);
    plate.setAttribute('aria-label', paused ? 'Start record rotation' : 'Pause record rotation');
  }
  function setPaused(value) {
    paused = Boolean(value);
    sync();
  }
  function select(index) {
    if (![0, 1, 2].includes(index)) return;
    loadArtwork();
    clearTimeout(swivel);
    clearTimeout(lower);
    const place = () => { deck.dataset.track = String(index); };
    // Keep the fixed pivot in place even when a new selection interrupts a cue.
    if (!motion.matches && visible && !document.hidden && Number(deck.dataset.track) !== index) {
      deck.classList.add('wb-ready', 'wb-cue');
      swivel = setTimeout(place, 140);
      lower = setTimeout(() => deck.classList.remove('wb-cue'), 600);
    } else {
      deck.classList.remove('wb-cue');
      place();
    }
  }
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(entries => {
      const entry = entries[entries.length - 1];
      visible = entry.isIntersecting && entry.intersectionRatio > 0;
      if (visible) prepareChapters();
      sync();
    }, { threshold: [0, .001] });
    observer.observe(deck);
  }
  window.addEventListener('scroll', loadArtwork, { once:true, passive:true });
  document.addEventListener('visibilitychange', sync);
  if (motion.addEventListener) motion.addEventListener('change', () => setPaused(motion.matches));
  plate.addEventListener('click', () => setPaused(!paused));
  plate.disabled = false;
  sync();
  window.setTurntableTrack = select;
  window.setTurntablePaused = setPaused;
  window.isTurntablePaused = () => paused;
})();
