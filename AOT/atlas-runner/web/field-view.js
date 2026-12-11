(function (window) {
  'use strict';

  function bindTools(document, currentScope) {
    const narrow = window.matchMedia?.('(max-width: 600px)');
    const search = document.getElementById('field-search-tools');
    const topics = document.getElementById('topic-tools');
    function refresh() {
      const {exactField, activeSearch} = currentScope();
      const compact = exactField && narrow?.matches;
      document.documentElement.dataset.fieldPage = String(exactField);
      search.open = !compact || !!activeSearch;
      topics.open = !compact;
    }
    narrow?.addEventListener('change', refresh);
    return refresh;
  }

  function coverageHeadline(available, total, description) {
    if (!Number.isSafeInteger(available) || !Number.isSafeInteger(total) ||
        available < 0 || available > total) return '';
    return available.toLocaleString('en-US') + ' of ' + total.toLocaleString('en-US') + ' ' + description;
  }

  window.AtlasFieldView = {bindTools, coverageHeadline};
})(window);
