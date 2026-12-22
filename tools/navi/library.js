/* Output picker. CAD and calculation files are restored lazily in file: mode. */
const outIndex = DATA.library,
  libraryGroups = ['ガイド', '組立CAD', '単品CAD', '部品表', '治具・造形', '基板', '計算'];
const kindHint = {
  組立CAD: 'STEP はCADでの照合、GLB は形状閲覧用です。選んだモデルを個別に保存できます。',
  単品CAD: '形状・寸法の原本はSTEPです。STLの姿勢は造形用です。公差は製作先と確認してください。',
  計算: '設計値と仮定による試算です。実測値は含みません。',
  '治具・造形': '先に試験片で寸法と造形条件を確認します。3MFをプロジェクトとして開いてください。',
  基板: '実装図から3D上の同じ部品へ移動できます。基板・回路図・実装図の版を照合しています。',
  部品表: '機体1台分の一覧です。基板の部品は各基板の内訳として参照します。',
};
const groupsSort = [
  '姿勢・駆動',
  '電池・給電',
  '電源基板',
  '分配基板',
  '回生・放電',
  '熱',
  'STEP',
  'STL',
  'DXF',
  'GLB',
];
let selectedLib = 'ガイド';
const basename = (p) => p.split('/').at(-1);
function sizeText(n) {
  return n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1000)) + ' KB';
}
function showLibrary(tab = 'ガイド') {
  selectedLib = tab;
  $('resources').innerHTML =
    `<div class="libTabs">${libraryGroups.map((g) => `<button aria-pressed="${g === selectedLib}" data-lib="${g}">${g}</button>`).join('')}</div><div id="resBody"></div>`;
  if (tab === 'ガイド') $('resBody').innerHTML = resources();
  else {
    $('resBody').innerHTML =
      `<div class="libQuery"><input id="libSearch" type="search" placeholder="名前やファイル名で絞り込む" aria-label="資料を絞り込む"><span id="libCount" class="fine"></span></div>
   <p class="${tab === '計算' ? 'notice' : 'fine'}">${esc(kindHint[tab])}</p><div id="libResults"></div><div role="status" id="fileMsg"></div>`;
    $('libSearch').oninput = results;
    results();
  }
  if (!$('shelf').open) $('shelf').showModal();
  $('shelf').scrollTop = 0;
}
function results() {
  const q = normalize($('libSearch').value);
  const found = outIndex.filter(
    (r) => r.group === selectedLib && normalize(r.title + r.path + r.section).includes(q),
  );
  const sections = [...new Set(found.map((x) => x.section))].sort(
    (a, b) => groupsSort.indexOf(a) - groupsSort.indexOf(b),
  );
  $('libCount').textContent = found.length + ' 件';
  $('libResults').innerHTML = found.length
    ? sections
        .map((s) => {
          const entries = found.filter((x) => x.section === s);
          return (
            heading(s) +
            entries
              .map((r) => {
                const info = r.rows ? ' · ' + r.rows.toLocaleString('ja') + ' 行' : '';
                const direct = ['PDF', 'HTML'].includes(r.ext);
                const preview =
                  r.ext === 'CSV'
                    ? `<button data-preview="${outIndex.indexOf(r)}" aria-label="${esc(basename(r.path))} の表を見る">表を見る</button>`
                    : '';
                const open =
                  r.ext === 'HTML'
                    ? `<div class="revLinks">${local(boardPage(r.section), 'ナビ版', 'external', 'control')}${local(r.path, '原本', 'external', 'control')}</div>`
                    : direct
                      ? local(r.path, '開く', 'external', 'control')
                      : `<div class="revLinks">${preview}<button data-export="${outIndex.indexOf(r)}" aria-label="${esc(basename(r.path))} を保存">${icon('download')} 保存</button></div>`;
                return `<div class="libRow"><div><strong>${esc(r.title)}</strong><span>${esc(basename(r.path))} · ${sizeText(r.size)}${info}</span></div>${open}</div>`;
              })
              .join('')
          );
        })
        .join('')
    : small('一致する資料はありません。');
}
async function exportResource(r, b) {
  const msg = $('fileMsg');
  if (!offlineFiles) {
    const a = document.createElement('a');
    a.href = r.path;
    a.download = basename(r.path);
    a.click();
    return;
  }
  b.disabled = true;
  const prev = b.innerHTML;
  b.textContent = '展開中…';
  msg.textContent = '';
  try {
    const bytes = await readResource(r);
    saveFile(bytes, basename(r.path));
    msg.textContent = basename(r.path) + ' の保存を開始しました。';
  } catch {
    msg.textContent = 'ファイルを展開できませんでした。展開先の ' + r.path + ' を参照してください。';
    b.closest('.libRow')?.after(msg);
  } finally {
    b.disabled = false;
    b.innerHTML = prev;
  }
}
$('resources').addEventListener('click', (e) => {
  const el = e.target.closest('button');
  if (!el) return;
  if (el.dataset.lib) showLibrary(el.dataset.lib);
  if (el.dataset.export) exportResource(outIndex[+el.dataset.export], el);
  if (el.dataset.preview) openTable(outIndex[+el.dataset.preview]);
});
