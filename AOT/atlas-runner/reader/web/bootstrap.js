// Fail closed if a page is opened with a missing index or an older, unscoped index.
(() => {
  'use strict';
  const index = window.evidenceIndex;
  const d = index?.decision, page = document.body.dataset;
  if (!d || d.version !== 1 || !['held','review_only','unresolved','approved'].includes(d.state)
      || page.state !== d.state || page.decision !== JSON.stringify(d) || !/^[0-9a-f]{64}$/.test(d.decision_sha256)
      || d.review_only !== (d.state !== 'approved') || d.disclosure_hold !== (d.state === 'held')
      || d.review_only !== Boolean(document.getElementById('review-hold'))
      || JSON.stringify([d.run,d.build,d.revision]) !== JSON.stringify(index.identity)
      || !Array.isArray(index.testMetrics) || !Array.isArray(index.testClasses)
      || !Array.isArray(index.identity) || index.identity.length !== 3
      || index.identity[2] !== index.profile?.revision) {
    const root = document.querySelector('main');
    root.textContent = 'This reader needs its matching index. Open a complete, verified local build.';
    root.dataset.ready = 'error';
    throw new Error('Incompatible reader index');
  }
  if (d.review_only) {
    for (const type of ['copy','cut','dragstart']) {
      document.addEventListener(type, ev=>{ev.preventDefault();ev.stopImmediatePropagation()},true);
    }
    document.addEventListener('keydown',ev=>{
      if((ev.ctrlKey||ev.metaKey)&&['p','s'].includes(ev.key.toLowerCase()))ev.preventDefault();
    },true);
  }
  Object.freeze(d);
})();
