(function (window) {
  'use strict';

  function words(value) {
    return value.match(/[\p{L}\p{M}\p{N}]+/gu) || [];
  }

  // Keep the source and field together, including when two forms use the same name.
  window.atlasReviewedFields = function (review, labels = []) {
    const key = row => JSON.stringify([row.table_name, row.source_column]);
    const aliases = new Map((review?.synonyms || []).map(row => [key(row), row.terms]));
    const titles = new Map(labels.map(row => [row.table, row.label]));
    const index = new Map();
    for (const row of review?.index || []) {
      const source = titles.get(row.table_name) || row.table_name;
      const terms = [row.table_name, row.source_column, row.label, row.phase, row.topic,
        source, row.definition, ...(aliases.get(key(row)) || [])];
      index.set(key(row), {terms, source, phase: row.phase, label: row.label});
    }
    return (source, field) => index.get(JSON.stringify([source, field]));
  };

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
