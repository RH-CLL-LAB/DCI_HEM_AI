(function (window) {
  'use strict';

  function words(value) {
    return value.match(/[\p{L}\p{M}\p{N}]+/gu) || [];
  }

  window.createAtlasFieldMatcher = function (query) {
    const phrase = String(query ?? '').trim().toLowerCase();
    if (!phrase) return () => true;
    const terms = words(phrase);

    return function matches(values) {
      const parts = values.map(value => String(value ?? '').toLowerCase());
      if (parts.some(value => value.includes(phrase))) return true;
      if (terms.length < 2) return false;
      const available = new Set(parts.flatMap(words));
      return terms.every(term => available.has(term));
    };
  };
})(window);
