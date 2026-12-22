/* Web requests load original files on demand. Local browsers restrict fetch between files.
   There the archive supplies one compressed script per distinct download, shared by all pages. */
const fileHashes = /* DOWNLOADS */ {};
const offlineFiles = location.protocol === 'file:' && !!globalThis.DecompressionStream;
const pendingFiles = new Map();
function tokogumaFile(sha, data) {
  pendingFiles.get(sha)?.resolve(data);
}
async function localBytes(sha) {
  if (!pendingFiles.has(sha)) {
    const script = document.createElement('script');
    const job = {};
    job.promise = new Promise((resolve, reject) => {
      job.resolve = resolve;
      script.onload = script.onerror = () => reject(Error('missing or invalid offline file'));
    }).finally(() => {
      pendingFiles.delete(sha);
      script.remove();
    });
    pendingFiles.set(sha, job);
    script.src = 'offline/' + sha + '.js';
    document.head.appendChild(script);
  }
  const text = await pendingFiles.get(sha).promise;
  let bytes;
  if (typeof Uint8Array.fromBase64 === 'function') bytes = Uint8Array.fromBase64(text);
  else {
    const raw = atob(text);
    bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; ++i) bytes[i] = raw.charCodeAt(i);
  }
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
}
async function readResource({ path, size }) {
  if (!Object.hasOwn(fileHashes, path)) throw Error('file not in this release');
  const sha = fileHashes[path];
  let bytes;
  if (offlineFiles) bytes = await localBytes(sha);
  else {
    const response = await fetch(path, { mode: 'same-origin', redirect: 'error' });
    if (!response.ok) throw Error('missing file');
    bytes = await response.arrayBuffer();
  }
  if (size !== undefined && bytes.byteLength !== size) throw Error('size');
  if (globalThis.crypto?.subtle) {
    const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)),
      (x) => x.toString(16).padStart(2, '0')).join('');
    if (hash !== sha) throw Error('checksum');
  }
  return bytes;
}
function saveFile(bytes, name) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([bytes], { type: 'application/octet-stream' }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
if (offlineFiles) document.addEventListener('click', async (event) => {
  const link = event.target.closest('a[download]');
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const path = link.getAttribute('href');
  if (!Object.hasOwn(fileHashes, path)) return;
  event.preventDefault();
  if (link.hasAttribute('aria-busy')) return;
  link.setAttribute('aria-busy', 'true');
  try {
    saveFile(await readResource({ path }), link.download || path.split('/').at(-1));
  } catch {
    const message = document.createElement('p');
    message.className = 'notice';
    message.setAttribute('role', 'alert');
    message.textContent = '保存できません。Web版はHTTPで、オフライン版はZIPをすべて展開して開いてください。元ファイルは ' + path + ' です。';
    link.after(message);
  } finally {
    link.removeAttribute('aria-busy');
  }
});
