/* Handles drag-drop and click-to-browse ULog uploads via multipart POST.
   Bypasses dcc.Upload / base64 entirely — files stream directly to disk. */
(function () {

  function init() {
    const zone = document.getElementById('upload-zone');
    if (!zone || zone._faInit) return;
    zone._faInit = true;

    // Create the file input outside of Dash's component tree
    let input = document.getElementById('file-input');
    if (!input) {
      input = document.createElement('input');
      input.id       = 'file-input';
      input.type     = 'file';
      input.multiple = true;
      input.accept   = '.ulg';
      input.style.display = 'none';
      document.body.appendChild(input);
    }

    // Restore any status message saved before the last reload
    const notice = localStorage.getItem('_fa_upload_notice');
    if (notice) {
      try {
        const el = document.getElementById('upload-status');
        if (el) el.innerHTML = JSON.parse(notice).html;
      } catch (_) {}
      localStorage.removeItem('_fa_upload_notice');
    }

    // ── Event wiring ─────────────────────────────────────────────────────────

    zone.addEventListener('click', () => input.click());

    zone.addEventListener('dragenter', (e) => e.preventDefault());
    zone.addEventListener('dragover',  (e) => {
      e.preventDefault();
      zone.classList.add('upload-drag-over');
    });
    zone.addEventListener('dragleave', () => zone.classList.remove('upload-drag-over'));
    zone.addEventListener('drop', (e) => {
      e.preventDefault();
      zone.classList.remove('upload-drag-over');
      upload(e.dataTransfer.files);
    });

    input.addEventListener('change', () => {
      upload(input.files);
      input.value = '';   // reset so re-selecting the same file fires change again
    });

    // ── Upload logic ──────────────────────────────────────────────────────────

    async function upload(files) {
      if (!files || !files.length) return;

      const n = files.length;
      setStatus(`<div class="status-messages"><span class="status-info">Uploading ${n} file${n !== 1 ? 's' : ''}…</span></div>`);
      zone.classList.add('upload-busy');

      const fd = new FormData();
      for (const f of files) fd.append('files', f);

      try {
        const resp = await fetch('/api/upload', { method: 'POST', body: fd });
        if (!resp.ok) throw new Error(`Server error ${resp.status}`);
        const { results } = await resp.json();

        const added   = results.filter(r => r.status === 'added').length;
        const skipped = results.filter(r => r.status === 'skipped').length;
        const errors  = results.filter(r => r.status === 'error');

        const parts = [];
        if (added)
          parts.push(`<span class="status-ok">✓ Added ${added} flight${added !== 1 ? 's' : ''}</span>`);
        if (skipped)
          parts.push(`<span class="status-info">↩ ${skipped} already imported</span>`);
        if (errors.length)
          parts.push(`<span class="status-err" title="${errors.map(e => e.filename + ': ' + (e.msg || '')).join('\n')}">✗ ${errors.length} error${errors.length !== 1 ? 's' : ''}</span>`);

        const html = `<div class="status-messages">${parts.join('')}</div>`;

        if (added > 0) {
          // Save notice for after reload; memory stores re-seed from DB automatically
          localStorage.setItem('_fa_upload_notice', JSON.stringify({ html }));
          window.location.reload();
        } else {
          setStatus(html);
          zone.classList.remove('upload-busy');
        }
      } catch (err) {
        setStatus(`<div class="status-messages"><span class="status-err">✗ Upload failed: ${err.message}</span></div>`);
        zone.classList.remove('upload-busy');
      }
    }

    function setStatus(html) {
      const el = document.getElementById('upload-status');
      if (el) el.innerHTML = html;
    }
  }

  // Run on initial load
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  function fitChart() {
    var loading = document.getElementById('chart-loading');
    if (!loading) return;
    var plot = loading.querySelector('.js-plotly-plot');
    if (!plot || !window.Plotly) return;

    var container = document.querySelector('.chart-container');
    if (!container) return;

    var h = container.clientHeight;
    if (h <= 80) return;

    // Multi-row charts have autosize:false + an explicit height set by Python.
    // Leave those alone — they scroll. Resize everything else to fill the container.
    var hasExplicitHeight = plot.layout &&
                            plot.layout.autosize === false &&
                            plot.layout.height > 0;
    if (hasExplicitHeight) return;

    window.Plotly.relayout(plot, { height: h, autosize: false });
  }

  requestAnimationFrame(function () { requestAnimationFrame(fitChart); });
  window.addEventListener('resize', fitChart);

  // Re-run whenever Dash swaps in a new chart (tab change, data update)
  new MutationObserver(function (mutations) {
    for (var m of mutations) {
      for (var node of m.addedNodes) {
        if (!node.querySelector) continue;
        if (node.classList && node.classList.contains('js-plotly-plot') ||
            node.querySelector && node.querySelector('.js-plotly-plot')) {
          requestAnimationFrame(fitChart);
          return;
        }
      }
    }
  }).observe(document.getElementById('chart-loading') || document.body,
             { childList: true, subtree: true });

  // Re-attach if Dash re-renders the upload zone into the DOM
  new MutationObserver(function (mutations) {
    for (const m of mutations) {
      for (const node of m.addedNodes) {
        if (!node.querySelector) continue;
        if (node.id === 'upload-zone' || node.querySelector('#upload-zone')) {
          init();
          return;
        }
      }
    }
  }).observe(document.documentElement, { childList: true, subtree: true });

}());
