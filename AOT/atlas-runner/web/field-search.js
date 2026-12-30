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

  window.atlasSearchTerms = function (source, field, label, display, reviewed) {
    const title=display?.sources?.find(s=>s.table===source)?.label;
    const date=display?.date_notes?.find(r=>r.table===source && r.field===field);
    return [source, field, label, title, date?.label, source+'.'+field, ...(reviewed?.terms||[])];
  };

  window.atlasBroaderSearches = function (query, find) {
    const tokens=words(query);
    if(tokens.length<2 || tokens.length>8)return [];
    const phrases=[tokens.slice(1).join(' '),tokens.slice(0,-1).join(' ')];
    return [...new Set(phrases)].filter(phrase=>find(phrase).length);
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
