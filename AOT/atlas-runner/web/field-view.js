(function (window) {
  'use strict';

  function bindTools(document, currentScope) {
    const narrow = window.matchMedia?.('(max-width: 600px)');
    const search = document.getElementById('field-search-tools');
    const topics = document.getElementById('topic-tools');
    function refresh() {
      const {exactField, activeSearch, guide} = currentScope();
      const compact = exactField || (guide && narrow?.matches);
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
        '</code> · '+fieldCount(name)+' fields · Source load: '+esc(row.load_status || 'Unknown')+'</p>'+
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

  function dateContext(display, dates, source, field) {
    const notes=(display?.date_notes||[]).filter(n=>n.table===source);
    const anchor=(dates||[]).find(d=>d.source===source)?.field;
    const named=key=>notes.find(n=>n.field===key);
    return {anchor, selected:named(field), notes, label:named(anchor)?.label};
  }

  function scopeNotice(info, start, esc, label) {
    const origin=start?'<strong>Starting field</strong> '+(label?esc(label)+' · ':'')+esc(start)+'<br>':'';
    const name=info.label?esc(info.label)+' · ':'';
    const basis=info.anchor?name+'<code>'+esc(info.anchor)+'</code>':'No date identified';
    const change=start && info.anchor && start!==info.anchor ?
      '<p>The field changed. Year counts describe records by this date. They do not measure availability of the starting field or individual follow-up.</p>':'';
    return '<aside class="interpretation">'+origin+'<strong>Date used for registry or source years</strong> '+basis+change+
      '<p>A completed check or valid date format does not confirm the event meaning or the length of follow-up.</p></aside>';
  }

  function evidenceNote({source,heading,phase,identity,finding,breakdown,interpretation,timing,release,link}) {
    return [source+' · '+heading,phase,finding,breakdown,interpretation,timing,
      'Field · '+identity,'Release '+release,
      'In the same release, open Clinical explorer and search for '+identity+'.',
      'Open in this release · '+link].filter(Boolean).join('\n');
  }

  function referenceLabel(row) {
    const specimen=[...new Set([row.system_spec,row.system || row.specimen].filter(Boolean))].join(' / ');
    return [specimen, row.property, row.unit || row.unit_code, row.label_da, row.definition]
      .filter(Boolean).join(' · ');
  }

  function numberCards(rows, totals, format, esc, link, label) {
    const number=n=>Number.isSafeInteger(n)&&n>=0?n.toLocaleString('en-US'):'';
    return rows.map(row=>{
      const source=row.table_name, field=row.source_column;
      const total=totals?.find(d=>d.source===source)?.records;
      const n=row.n_available, pct=row.pct_available;
      const aligned=number(n)&&number(total)&&total>0&&n<=total&&Number.isFinite(pct)&&
        Math.abs(100*n/total-pct)<0.005;
      const share=aligned && n<total && pct>=99.95?'>99.9':aligned && n>0 && pct<0.05?'<0.1':aligned?pct.toFixed(1):'';
      const counts=aligned?number(n)+' of '+number(total)+' records ('+share+'%)':
        (number(n)||'Count unavailable')+' · denominator unconfirmed';
      const reason=row.numeric_privacy_status;
      const stats=['mean','p25','median','p75'].filter(k=>row[k]!=null);
      const note=reason&&reason!=='eligible_stored_summary'?format(reason,'numeric_privacy_status',row):
        'No verified grouped statistics released here. Check the field outcome.';
      const more=stats.length&&reason==='eligible_stored_summary'?
        '<details><summary>Additional statistics</summary><p>'+[...new Set(stats.map(k=>format(row[k],k,row)))].map(esc).join(' · ')+'</p></details>':'';
      return '<article class="number-card"><h3><a href="'+esc(link(source,field))+'">'+esc(label(source,field)||row.field||field)+'</a></h3>'+
        '<code>'+esc(source+'.'+field)+'</code><p><strong>Recorded</strong> · '+esc(counts)+'</p>'+
        '<p>Configured unit · <bdi>'+esc(row.unit||'Unknown')+'</bdi>. Verify the stored unit in the field outcome.</p>'+
        '<p><strong>Clinical usability is unconfirmed.</strong> '+esc(note)+'</p>'+more+'</article>';
    }).join('');
  }

  function evidenceTable(columns, rows, esc, format) {
    const name=c=>esc(c.label||c.key);
    return '<div class="table-scroll" tabindex="0" role="region" aria-label="Screened rows"><table><thead><tr>'+
      columns.map(c=>'<th scope="col">'+name(c)+'</th>').join('')+'</tr></thead><tbody>'+
      rows.map(row=>'<tr>'+columns.map(c=>'<td data-label="'+name(c)+'">'+esc(format(row[c.key],c.key,row))+'</td>').join('')+'</tr>').join('')+
      '</tbody></table></div>';
  }

  function fieldPages(shards, source, fields, limit) {
    const allowed=Array.isArray(fields)?new Set(fields):null;
    const starts=[];
    let total=0;
    for(const shard of shards) {
      if(!Array.isArray(shard.fields))return [];
      const count=shard.fields.filter(([s,f])=>(!source||source===s)&&(!allowed||allowed.has(f))).length;
      for(let i=0;i<count;i+=limit)starts.push(total+i);
      total+=count;
    }
    return starts;
  }

  window.AtlasFieldView = {dateContext,scopeNotice,evidenceNote,referenceLabel,numberCards,evidenceTable,fieldPages,bindTools, coverageHeadline, recording, copyPanel, enableCopy, sourceCards, catalogue};
})(window);
