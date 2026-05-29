// body-map.js — Body highlight map: full-viewport 3D model container.

(function () {
  const BODY_IMAGE_FALLBACK = '/static/static/human_body.png'; // when Three.js fails to load

  const VALID_ORGANS = new Set(['thyroid', 'heart', 'lungs', 'liver', 'kidney', 'metabolic', 'electrolytes', 'immune', 'blood', 'body']);

  function ensureStyles() {
    if (document.getElementById('body-map-style')) return;
    const style = document.createElement('style');
    style.id = 'body-map-style';
    style.textContent = `
      .body-map-shell { width:100%; height:100%; min-height:280px; padding:8px; box-sizing:border-box; position:relative; }
      .body-map-center { width:100%; height:100%; position:relative; border-radius:12px; overflow:hidden; background:#f0fdf4; }
      .body-side { position:absolute; top:12px; bottom:12px; width:19%; display:flex; flex-direction:column; gap:20px; z-index:7; pointer-events:none; justify-content:center; }
      .body-side.left { left:4px; }
      .body-side.right { right:4px; }
      .body-card { border:1px solid #dde8df; border-radius:10px; padding:8px 9px; background:rgba(255,255,255,0.92); color:#1a2e1f; font-size:11px; line-height:1.3; box-shadow:0 1px 4px rgba(0,0,0,0.05); }
      .body-card strong { display:block; font-size:11px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; color:#1a2e1f; }
      .body-card .sev { font-size:10px; font-weight:700; margin-top:2px; }
      .body-connectors { position:absolute; inset:0; width:100%; height:100%; z-index:6; pointer-events:none; }
      .body-map-footer { position:absolute; bottom:8px; left:50%; transform:translateX(-50%); font-size:12px; color:#7a9580; text-align:center; pointer-events:none; z-index:5; max-width:90%; }
    `;
    document.head.appendChild(style);
  }

  function renderFallback2D(container, organFlags) {
    const flags = Array.isArray(organFlags) ? organFlags : [];
    const safeFlags = flags.filter((f) => VALID_ORGANS.has(f.organ));
    const msg = safeFlags.length
      ? ''
      : '<div class="body-map-footer">No major organ-level issues detected for this report.</div>';

    container.innerHTML = `
      <div class="body-map-shell">
        <div class="body-map-center" style="display:flex;align-items:center;justify-content:center;">
          <img src="${BODY_IMAGE_FALLBACK}" alt="" style="max-width:100%;max-height:100%;object-fit:contain;filter:drop-shadow(0 10px 24px rgba(0,0,0,.35));" onerror="this.style.display='none'"/>
          <div style="position:absolute;bottom:12px;font-size:11px;color:#7a9580;">3D viewer unavailable — showing static body image.</div>
        </div>
      </div>
      ${msg}
    `;
  }

  function renderBodyMap(container, organFlags) {
    if (!container) return;
    ensureStyles();

    const flags = Array.isArray(organFlags) ? organFlags : [];
    const safeFlags = flags.filter((f) => VALID_ORGANS.has(f.organ));

    const use3d = typeof window.initBodyViewer === 'function' && typeof window.updateBodyViewer === 'function' && window.THREE;

    if (!use3d) {
      renderFallback2D(container, organFlags);
      return;
    }

    let shell = container.querySelector('[data-body-map-shell]');
    if (!shell) {
      container.innerHTML = `
        <div class="body-map-shell" data-body-map-shell style="position:relative;">
          <div class="body-map-center" id="bodyMap3dMount"></div>
          <svg class="body-connectors" id="bodyMapConnectors" viewBox="0 0 100 100" preserveAspectRatio="none">
            <defs>
              <marker id="bodyArrowHead" markerWidth="3.1" markerHeight="3.1" refX="2.4" refY="1.55" orient="auto" markerUnits="userSpaceOnUse">
                <path d="M0,0 L0,3.1 L2.5,1.55 z" fill="#9fb1dc"></path>
              </marker>
            </defs>
          </svg>
          <div class="body-side left" id="bodyMapLeft"></div>
          <div class="body-side right" id="bodyMapRight"></div>
          <div id="bodyMapFooter" class="body-map-footer"></div>
        </div>
      `;
      shell = container.querySelector('[data-body-map-shell]');
      const mount = container.querySelector('#bodyMap3dMount');
      window.initBodyViewer(mount, []);
    }

    function severityColor(severity) {
      if ((severity || '').toLowerCase() === 'high') return '#ff4f4f';
      if ((severity || '').toLowerCase() === 'moderate') return '#ffd24d';
      return '#6bd4ff';
    }

    function connectorPath(startX, startY, endX, endY) {
      const dx = Math.abs(endX - startX) * 0.4;
      const c1x = startX + (endX > startX ? dx : -dx);
      const c2x = endX - (endX > startX ? dx : -dx);
      return `M ${startX} ${startY} C ${c1x} ${startY}, ${c2x} ${endY}, ${endX} ${endY}`;
    }

    const leftEl = container.querySelector('#bodyMapLeft');
    const rightEl = container.querySelector('#bodyMapRight');
    const svgEl = container.querySelector('#bodyMapConnectors');
    const foot = container.querySelector('#bodyMapFooter');
    if (foot) {
      foot.innerHTML = safeFlags.length
        ? ''
        : 'No major organ-level issues detected for this report.';
    }

    const sideByOrgan = {};
    safeFlags.forEach((f, i) => {
      sideByOrgan[f.organ] = i % 2 === 0 ? 'left' : 'right';
    });

    const renderOverlay = (points) => {
      if (!leftEl || !rightEl || !svgEl) return;
      const usable = (points || []).filter((p) => p && VALID_ORGANS.has(p.organ));
      const leftItems = [];
      const rightItems = [];
      usable.forEach((p) => {
        if ((sideByOrgan[p.organ] || 'left') === 'left') leftItems.push(p);
        else rightItems.push(p);
      });

      leftEl.innerHTML = leftItems.map((p) => {
        const color = severityColor(p.severity);
        return `<div class="body-card" data-org="${p.organ}"><strong>${(p.risk_name || p.organ)}</strong><div class="sev" style="color:${color};">${(p.severity || 'low').toUpperCase()}</div></div>`;
      }).join('');
      rightEl.innerHTML = rightItems.map((p) => {
        const color = severityColor(p.severity);
        return `<div class="body-card" data-org="${p.organ}"><strong>${(p.risk_name || p.organ)}</strong><div class="sev" style="color:${color};">${(p.severity || 'low').toUpperCase()}</div></div>`;
      }).join('');

      const shellRect = shell.getBoundingClientRect();
      const lines = [];
      const pushLinesFor = (hostEl, isLeft) => {
        const cards = hostEl.querySelectorAll('.body-card');
        cards.forEach((card) => {
          const organ = card.getAttribute('data-org');
          const p = usable.find((u) => u.organ === organ);
          if (!p || !p.onScreen) return;
          const cardRect = card.getBoundingClientRect();
          const sx = (((isLeft ? cardRect.right : cardRect.left) - shellRect.left) / shellRect.width) * 100;
          const sy = (((cardRect.top + cardRect.height / 2) - shellRect.top) / shellRect.height) * 100;
          const ex = p.xPct;
          const ey = p.yPct;
          const color = severityColor(p.severity);
          lines.push(`<path d="${connectorPath(sx, sy, ex, ey)}" stroke="${color}" stroke-width="0.46" fill="none" marker-end="url(#bodyArrowHead)" stroke-opacity="0.92"></path>`);
        });
      };

      pushLinesFor(leftEl, true);
      pushLinesFor(rightEl, false);
      svgEl.innerHTML = `
        <defs>
          <marker id="bodyArrowHead" markerWidth="3.1" markerHeight="3.1" refX="2.4" refY="1.55" orient="auto" markerUnits="userSpaceOnUse">
            <path d="M0,0 L0,3.1 L2.5,1.55 z" fill="#718096"></path>
          </marker>
        </defs>
        ${lines.join('')}
      `;
    };

    if (typeof window.setBodyViewerOverlayListener === 'function') {
      window.setBodyViewerOverlayListener(renderOverlay);
    }
    window.updateBodyViewer(safeFlags);

    requestAnimationFrame(() => {
      window.dispatchEvent(new Event('resize'));
    });
  }

  window.renderBodyMap = renderBodyMap;
})();
