// Fail closed if a page is opened with a missing index or an older, unscoped index.
(() => {
  'use strict';
  const index = window.evidenceIndex;
  if (!index || !Array.isArray(index.testMetrics) || !Array.isArray(index.testClasses)
      || !Array.isArray(index.identity) || index.identity.length !== 3
      || index.identity[2] !== index.profile?.revision) {
    const root = document.querySelector('main');
    root.textContent = 'This reader needs its matching index. Open a complete, verified local build.';
    root.dataset.ready = 'error';
    throw new Error('Incompatible reader index');
  }
})();
