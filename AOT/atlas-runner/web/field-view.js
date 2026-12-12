(function (window) {
  'use strict';

  function bindTools(document, currentScope) {
    const narrow = window.matchMedia?.('(max-width: 600px)');
    const search = document.getElementById('field-search-tools');
    const topics = document.getElementById('topic-tools');
    function refresh() {
      const {exactField, activeSearch, guide} = currentScope();
      const compact = (exactField || guide) && narrow?.matches;
      document.documentElement.dataset.fieldPage = String(exactField);
      document.documentElement.dataset.guidePage = String(!!guide);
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

  function interpretation(row) {
    if (row.kind === 'numeric') {
      return row.unit_status === 'verified' ? 'Stored unit verified. Check the measurement context.' :
        'Stored unit unverified. Confirm the unit before comparing measurements.';
    }
    if (row.mapping_status === 'local_reviewed_recognition') {
      return 'Local rules recognise these codes. Confirm their clinical meaning against the source form.';
    }
    return 'Stored code meanings are unverified. Check the encoding before using the categories clinically.';
  }

  function recording(row, checked) {
    const coverage = coverageHeadline(checked.n_valid, checked.denominator_n,
      'people whose records were checked had one usable value');
    let denominator = '';
    if (row.topic === 'response') {
      const share = coverage && checked.denominator_n > 0
        ? (100 * checked.n_valid / checked.denominator_n).toFixed(1)+'% recording availability. ' : '';
      denominator = share+'The counts of eligible, treated and clinically assessed people are unknown here. '+
        'A response rate requires those denominators. Check the assessment date and the interval from treatment.';
    }
    return {coverage, denominator, interpretation: interpretation(row)};
  }

  function copyPanel(text, esc) {
    return '<details class="evidence-copy"><summary>Copy evidence summary</summary>'+
      '<textarea readonly aria-label="Screened evidence summary" rows="8">'+esc(text)+'</textarea>'+
      '<button type="button">Copy summary</button> <span role="status"></span></details>';
  }

  function enableCopy(target) {
    target.querySelectorAll('.evidence-copy').forEach(panel=>{
      panel.querySelector('button').onclick=async()=>{
        const area=panel.querySelector('textarea');
        const status=panel.querySelector('[role=status]');
        try {
          await window.navigator.clipboard.writeText(area.value);
          status.textContent='Copied.';
        } catch {
          area.focus();
          area.select();
          status.textContent='Text selected. Use your device’s Copy command.';
        }
      };
    });
  }

  function sourceCards(rows, data, esc, fieldCount, fieldsUrl) {
    const resources=new Map();
    for (const resource of data?.resources || []) {
      for (const name of resource.sources) resources.set(name,resource);
    }
    return rows.map(row=>{
      const name=row.table_name;
      const resource=resources.get(name);
      const label=resource?.label || name;
      const info=resource ? '<p>'+esc(resource.row_grain)+'</p><p><strong>Date to check</strong><br>'+
        esc(resource.time_anchor)+'</p><details><summary>Source and limitations</summary><p>'+esc(resource.role)+' · '+esc(resource.derivation)+'</p></details>' :
        '<p>Confirm what one row represents, whether people repeat and which date to use.</p>';
      return '<article><h3>'+esc(label)+'</h3>'+info+'<p class="evidence-caption"><code>'+esc(name)+
        '</code> · '+fieldCount(name)+' fields · '+esc(row.load_status || 'Unknown')+'</p>'+
        '<a href="'+esc(fieldsUrl(name))+'">Explore fields in '+esc(label)+'</a></article>';
    }).join('');
  }

  function catalogue(target, tables, esc, links, initial) {
    target.innerHTML='<form role="search" id="catalogue-filter"><label for="find-table">Find a table by name or topic</label>'+
      '<input type="search" id="find-table" value="'+esc(initial)+'"><button>Find tables</button></form>'+
      '<p role="status" id="catalogue-count"></p><div class="resource-cards"></div>';
    const input=target.querySelector('#find-table');
    const filter=()=>{
      const matches=window.createAtlasFieldMatcher(input.value);
      const ids=tables.filter(t=>matches([t.title,t.id])).map(t=>t.id);
      target.querySelector('#catalogue-count').textContent=ids.length+' of '+tables.length+' tables';
      target.querySelector('.resource-cards').innerHTML=links(ids,true);
    };
    input.oninput=()=>{
      const params=new URLSearchParams(window.location.search);
      if(input.value)params.set('filter',input.value);
      else params.delete('filter');
      window.history.replaceState(null,'','?'+params);
      filter();
    };
    target.querySelector('form').onsubmit=event=>{event.preventDefault();filter();};
    filter();
  }

  window.AtlasFieldView = {bindTools, coverageHeadline, recording, copyPanel, enableCopy, sourceCards, catalogue};
})(window);
