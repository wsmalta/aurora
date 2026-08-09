
let configureViewer = null;
let dragState = null;

function initConfigureViewer() {
  console.log('[Corte] initConfigureViewer');
  configureViewer = { scale: 1, panX: 0, panY: 0, dragging: false, startX: 0, startY: 0 };
  document.addEventListener('mouseup', function() { if (configureViewer) configureViewer.dragging = false; });
}

function _findPanel(el) {
  let depth = 0;
  while (el && el !== document && el !== null && depth < 20) {
    if (el.getAttribute && el.getAttribute('data-sheet') !== null) {
      console.log('[Corte] _findPanel found panel at depth', depth, el.tagName, 'data-sheet=', el.getAttribute('data-sheet'));
      return el;
    }
    el = el.parentNode;
    depth++;
  }
  console.log('[Corte] _findPanel: no panel found (depth=' + depth + ')');
  return null;
}

function confViewerUpdate() {
  const el = document.getElementById('svg-conf-preview');
  if (el) {
    el.style.transform = 'translate(' + configureViewer.panX + 'px,' + configureViewer.panY + 'px) scale(' + configureViewer.scale + ')';
    el.style.transformOrigin = '0 0';
  }
}

function confViewerReset() {
  if (!configureViewer) initConfigureViewer();
  configureViewer.scale = 1; configureViewer.panX = 0; configureViewer.panY = 0;
  confViewerUpdate();
  const slider = document.querySelector('.conf-zoom-slider input');
  if (slider) { slider.value = 1; slider.dispatchEvent(new Event('input', { bubbles: true })); }
}

function confViewerZoom(val) {
  if (!configureViewer) initConfigureViewer();
  configureViewer.scale = parseFloat(val);
  confViewerUpdate();
}

// ── Style injection for drag feedback ──────────────────────────────
(function injectDragStyles() {
  var style = document.createElement('style');
  style.textContent =
    '#svg-conf-preview[data-manual-mode="true"] rect.drg-panel { cursor: move; }' +
    '#svg-conf-preview[data-manual-mode="true"] rect.drg-panel:hover { stroke-width: 2 !important; stroke: #000 !important; }' +
    '#svg-conf-preview rect.drg-panel.drg-active { stroke-width: 2.5 !important; stroke: #ff4444 !important; }' +
    '#svg-conf-preview rect.drg-panel.drg-drag { stroke-width: 3 !important; stroke: #00aaff !important; }';
  document.head.appendChild(style);
  console.log('[Corte] drag styles injected');
})();

// ── Event listeners (delegated) ────────────────────────────────────
document.addEventListener('mousedown', function(ev) {
  var preview = document.getElementById('svg-conf-preview');
  if (!preview) { console.log('[Corte] mousedown: no preview div'); return; }
  if (!preview.contains(ev.target)) { console.log('[Corte] mousedown: click outside preview'); return; }
  console.log('[Corte] mousedown target:', ev.target.tagName, ev.target.getAttribute ? 'class=' + ev.target.getAttribute('class') : '');
  var manualMode = isManualMode();
  console.log('[Corte] manualMode:', manualMode);
  var panel = manualMode && _findPanel(ev.target);
  if (panel) {
    console.log('[Corte] Panel drag START, sheet=' + panel.getAttribute('data-sheet') + ' idx=' + panel.getAttribute('data-idx'));
    ev.preventDefault();
    ev.stopPropagation();
    panelDragStart(ev, panel);
    return;
  }
  if (!configureViewer) initConfigureViewer();
  configureViewer.dragging = true;
  configureViewer.startX = ev.clientX - configureViewer.panX;
  configureViewer.startY = ev.clientY - configureViewer.panY;
  preview.style.cursor = 'grabbing';
  console.log('[Corte] Pan start');
});
document.addEventListener('mousemove', function(ev) {
  if (dragState) { panelDragMove(ev); return; }
  if (!configureViewer || !configureViewer.dragging) return;
  var preview = document.getElementById('svg-conf-preview');
  if (!preview) return;
  configureViewer.panX = ev.clientX - configureViewer.startX;
  configureViewer.panY = ev.clientY - configureViewer.startY;
  confViewerUpdate();
});
document.addEventListener('mouseup', function(ev) {
  if (dragState) { console.log('[Corte] Panel drag END'); panelDragEnd(ev); return; }
  if (configureViewer) {
    configureViewer.dragging = false;
    var preview = document.getElementById('svg-conf-preview');
    if (preview) preview.style.cursor = 'grab';
  }
});
document.addEventListener('mouseleave', function(ev) {
  if (!dragState) return;
  var preview = document.getElementById('svg-conf-preview');
  if (preview && preview.contains(ev.target)) return;
  console.log('[Corte] mouseleave — cancelling drag');
  panelDragEnd(ev);
});
document.addEventListener('wheel', function(ev) {
  var preview = document.getElementById('svg-conf-preview');
  if (!preview || !preview.contains(ev.target)) return;
  if (!configureViewer) initConfigureViewer();
  ev.preventDefault();
  const factor = ev.deltaY > 0 ? 0.9 : 1.1;
  const newScale = Math.max(0.1, Math.min(10, configureViewer.scale * factor));
  configureViewer.scale = newScale;
  confViewerUpdate();
  const slider = document.querySelector('.conf-zoom-slider input');
  if (slider) { slider.value = newScale; slider.dispatchEvent(new Event('input', { bubbles: true })); }
}, { passive: false });

initConfigureViewer();

// ── Check manual mode from checkbox state ─────────────────────────
function isManualMode() {
  // First check the data attribute (set by Python wrapper)
  var preview = document.getElementById('svg-conf-preview');
  if (preview) {
    var attr = preview.getAttribute('data-manual-mode');
    if (attr === 'true') return true;
    if (attr !== null) return false; // explicitly set to something other than 'true'
  }
  // Fallback: read checkbox state directly
  var cb = document.getElementById('manual-mode-cb');
  var checked = cb ? cb.checked : false;
  console.log('[Corte] isManualMode (checkbox fallback):', checked);
  return checked;
}

// ── Panel Drag & Drop ──────────────────────────────────────────────
function panelDragStart(ev, panel) {
  if (!configureViewer) initConfigureViewer();
  const ox = parseFloat(panel.getAttribute('data-ox') || 0);
  const oy = parseFloat(panel.getAttribute('data-oy') || 0);
  const scale = parseFloat(panel.getAttribute('data-scale') || 1);
  const px = parseFloat(panel.getAttribute('data-x') || 0);
  const py = parseFloat(panel.getAttribute('data-y') || 0);
  console.log('[Corte] panelDragStart ox=', ox, 'oy=', oy, 'scale=', scale, 'px=', px, 'py=', py);

  // Save original stroke for restore
  var origStroke = panel.getAttribute('stroke');
  var origStrokeWidth = panel.getAttribute('stroke-width');

  dragState = {
    sheet: parseInt(panel.getAttribute('data-sheet')),
    idx: parseInt(panel.getAttribute('data-idx')),
    element: panel,
    startX: ev.clientX,
    startY: ev.clientY,
    initialX: px,
    initialY: py,
    ox: ox,
    oy: oy,
    scale: scale,
    origStroke: origStroke,
    origStrokeWidth: origStrokeWidth
  };
  panel.classList.add('drg-drag');
  console.log('[Corte] Drag started for sheet=' + dragState.sheet + ' idx=' + dragState.idx);
}

function panelDragMove(ev) {
  if (!dragState) return;
  ev.preventDefault();
  const zoomScale = configureViewer ? configureViewer.scale : 1;
  const dx = (ev.clientX - dragState.startX) / zoomScale / dragState.scale;
  const dy = (ev.clientY - dragState.startY) / zoomScale / dragState.scale;

  const newX = dragState.initialX + dx;
  const newY = dragState.initialY + dy;

  const newPx = dragState.ox + newX * dragState.scale;
  const newPy = dragState.oy + newY * dragState.scale;
  dragState.element.setAttribute('x', newPx);
  dragState.element.setAttribute('y', newPy);

  dragState.currentX = newX;
  dragState.currentY = newY;
}

function panelDragEnd(ev) {
  if (!dragState) return;
  console.log('[Corte] panelDragEnd final x=', dragState.currentX, 'y=', dragState.currentY);
  dragState.element.classList.remove('drg-drag');
  dragState.element.classList.add('drg-active');
  setTimeout(function() { if (dragState && dragState.element) dragState.element.classList.remove('drg-active'); }, 1500);
  const input = document.getElementById('panel-drop-input');
  if (input) {
    const data = {
      action: 'drop',
      sheet: dragState.sheet,
      idx: dragState.idx,
      x: dragState.currentX !== undefined ? dragState.currentX : dragState.initialX,
      y: dragState.currentY !== undefined ? dragState.currentY : dragState.initialY
    };
    console.log('[Corte] Sending drop data:', JSON.stringify(data));
    input.value = JSON.stringify(data);
    input.dispatchEvent(new Event('change', { bubbles: true }));
  } else {
    console.log('[Corte] panel-drop-input not found!');
  }
  dragState = null;
}
