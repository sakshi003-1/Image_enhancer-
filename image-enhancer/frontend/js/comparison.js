/**
 * comparison.js — Interactive before/after image comparison slider.
 *
 * Works with mouse, touch, and keyboard (arrow keys for accessibility).
 * The slider position is stored as a percentage (0–100).
 */

const Comparison = (() => {
  // ── State ─────────────────────────────────────────────────────────────────
  let isDragging = false;
  let currentPercent = 50;

  // ── DOM refs ──────────────────────────────────────────────────────────────
  let wrapper, slider, afterEl;

  /**
   * Initialise the comparison UI.
   * Must be called after the result images have been set.
   */
  function init() {
    wrapper = document.getElementById('comparisonWrapper');
    slider  = document.getElementById('compSlider');
    afterEl = document.getElementById('compAfter');

    if (!wrapper || !slider || !afterEl) return;

    // Reset to 50%
    setPosition(50);

    // ── Mouse events ──────────────────────────────────────────────────────
    slider.addEventListener('mousedown', onDragStart);
    window.addEventListener('mousemove', onDragMove);
    window.addEventListener('mouseup',   onDragEnd);

    // ── Touch events ──────────────────────────────────────────────────────
    slider.addEventListener('touchstart', onDragStart, { passive: true });
    window.addEventListener('touchmove',  onDragMove,  { passive: true });
    window.addEventListener('touchend',   onDragEnd);

    // ── Keyboard accessibility ─────────────────────────────────────────────
    slider.addEventListener('keydown', onKeyDown);

    // ── Click anywhere on the wrapper ────────────────────────────────────
    wrapper.addEventListener('click', onWrapperClick);
  }

  function destroy() {
    if (!wrapper) return;
    slider.removeEventListener('mousedown', onDragStart);
    window.removeEventListener('mousemove', onDragMove);
    window.removeEventListener('mouseup', onDragEnd);
    slider.removeEventListener('touchstart', onDragStart);
    window.removeEventListener('touchmove', onDragMove);
    window.removeEventListener('touchend', onDragEnd);
    slider.removeEventListener('keydown', onKeyDown);
    wrapper.removeEventListener('click', onWrapperClick);
  }

  // ── Event handlers ────────────────────────────────────────────────────────

  function onDragStart(e) {
    isDragging = true;
    slider.style.transition = 'none';
  }

  function onDragMove(e) {
    if (!isDragging) return;
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    updateFromClientX(clientX);
  }

  function onDragEnd() {
    isDragging = false;
  }

  function onWrapperClick(e) {
    if (isDragging) return;
    updateFromClientX(e.clientX);
  }

  function onKeyDown(e) {
    const STEP = 2;
    if (e.key === 'ArrowLeft')  setPosition(currentPercent - STEP);
    if (e.key === 'ArrowRight') setPosition(currentPercent + STEP);
    if (e.key === 'Home')       setPosition(0);
    if (e.key === 'End')        setPosition(100);
  }

  // ── Core logic ────────────────────────────────────────────────────────────

  function updateFromClientX(clientX) {
    const rect = wrapper.getBoundingClientRect();
    const x = clientX - rect.left;
    const percent = (x / rect.width) * 100;
    setPosition(percent);
  }

  function setPosition(percent) {
    currentPercent = Math.min(100, Math.max(0, percent));

    // Move the slider handle
    slider.style.left = `${currentPercent}%`;

    // Clip the after image
    const right = 100 - currentPercent;
    afterEl.style.clipPath = `inset(0 ${right}% 0 0)`;

    // ARIA update
    slider.setAttribute('aria-valuenow', Math.round(currentPercent));
  }

  return { init, destroy, setPosition };
})();
