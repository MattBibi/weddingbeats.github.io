(() => {
  const deck = document.querySelector('.wb-deck');
  if (!deck) return;
  const plate = deck.querySelector('.wb-plate');
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  let paused = motion.matches;
  let visible = !('IntersectionObserver' in window);
  let swivel, lower;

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
      visible = entries[entries.length - 1].isIntersecting;
      sync();
    });
    observer.observe(deck);
  }
  document.addEventListener('visibilitychange', sync);
  if (motion.addEventListener) motion.addEventListener('change', () => setPaused(motion.matches));
  plate.addEventListener('click', () => setPaused(!paused));
  plate.disabled = false;
  sync();
  window.setTurntableTrack = select;
  window.setTurntablePaused = setPaused;
  window.isTurntablePaused = () => paused;
})();
