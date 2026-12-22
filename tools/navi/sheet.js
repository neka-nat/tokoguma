/* Read only CSVs from this model release. Text is never executed as a formula. */
function readTable(buf, record) {
  const s = new TextDecoder('utf-8', { fatal: true }).decode(buf);
  let row = [],
    value = '',
    quoted = false;
  const rows = [];
  for (let i = 0; i < s.length; i++) {
    const chr = s[i];
    if (chr === '"') {
      if (quoted && s[i + 1] === '"') {
        value += '"';
        i++;
      } else quoted = !quoted;
    } else if (!quoted && chr === ',') {
      row.push(value);
      value = '';
    } else if (!quoted && (chr === '\r' || chr === '\n')) {
      row.push(value);
      rows.push(row);
      row = [];
      value = '';
      if (chr === '\r' && s[i + 1] === '\n') i++;
    } else value += chr;
  }
  if (row.length || value) {
    row.push(value);
    rows.push(row);
  }
  const cols = rows.shift();
  if (
    quoted ||
    JSON.stringify(cols) !== JSON.stringify(record.columns) ||
    rows.length !== record.rows ||
    rows.some((r) => r.length !== cols.length)
  )
    throw Error('CSV format');
  return rows;
}
let tableVersion = 0;
$('closeSheet').onclick = () => $('sheet').close();
$('sheet').onclose = () => {
  tableVersion++;
  $('sheetRows').replaceChildren();
  $('pageBack').onclick = $('pageNext').onclick = $('tableExport').onclick = $('findCell').oninput = null;
};
async function openTable(record) {
  const token = ++tableVersion;
  $('findCell').value = '';
  $('sheetTitle').textContent = record.title;
  $('sheetPath').textContent = record.path;
  $('sheetNote').hidden = record.group !== '計算';
  $('sheetMessage').textContent = '読み込み中…';
  $('sheetRows').replaceChildren();
  $('sheetCount').textContent = '';
  $('tableExport').disabled = $('pageNext').disabled = $('pageBack').disabled = true;
  $('sheet').showModal();
  try {
    const bytes = await readResource(record);
    if (!$('sheet').open || token !== tableVersion) return;
    const source = readTable(bytes, record).map((cells, i) => ({
      cells,
      num: i + 1,
      lookup: normalize(cells.join(' ')),
    }));
    const top =
      '<thead><tr><th scope="col">行</th>' +
      record.columns.map((f) => `<th scope="col">${esc(f)}</th>`).join('') +
      '</tr></thead>';
    let filtered = source,
      offset = 0;
    const limit = 60;
    function update(reset = false) {
      if (reset) {
        const words = $('findCell').value.trim().split(/\s+/).map(normalize);
        filtered = source.filter((row) => words.every((word) => row.lookup.includes(word)));
        offset = 0;
      }
      const last = Math.min(offset + limit, filtered.length);
      const cell = (value) =>
        `<td class="${value.trim() !== '' && Number.isFinite(Number(value)) ? 'numeric' : ''}">${esc(value)}</td>`;
      $('sheetRows').innerHTML =
        top +
        '<tbody>' +
        filtered
          .slice(offset, last)
          .map((row) => `<tr><th scope="row">${row.num}</th>${row.cells.map(cell).join('')}</tr>`)
          .join('') +
        '</tbody>';
      $('sheetMessage').textContent = filtered.length ? '' : '条件に合う行はありません。';
      $('sheetViewport').scrollTop = 0;
      if (reset) $('sheetViewport').scrollLeft = 0;
      $('sheetCount').textContent = `${filtered.length ? offset + 1 : 0}–${last} / ${filtered.length} 行`;
      $('pageBack').disabled = offset < limit;
      $('pageNext').disabled = last === filtered.length;
    }
    $('pageBack').onclick = () => {
      offset = Math.max(0, offset - limit);
      update();
    };
    $('pageNext').onclick = () => {
      offset += limit;
      update();
    };
    $('findCell').oninput = () => update(true);
    $('tableExport').disabled = false;
    $('tableExport').onclick = () => saveFile(bytes, basename(record.path));
    update(true);
  } catch {
    if (token === tableVersion)
      $('sheetMessage').textContent =
        '表を読み込めません。' + record.path + ' を確認してください。' +
        (location.protocol === 'file:' ? ' Web版はHTTPで開き、オフラインではCAD同梱ZIPをすべて展開してください。' : '');
  }
}
