'use strict';
const el = id => document.getElementById(id);
const skip = new Set(['__pycache__', 'node_modules', 'build', 'dist']);
const preferredMessage = 'Choose up to 200 Python files, 128 KB per file and 4 MB total.';
const examples = {
  sample: {
    root: 'sample', label: 'Shipping',
    issue: 'shipping total rounds weight price', paths: ['shipping.py']
  },
  'orders-lab': {
    root: 'orders-lab', label: 'Orders Lab',
    issue: 'Daily sales dashboard misses a Karachi order just after midnight. Check the business day timezone conversion.',
    paths: [
      'api/__init__.py', 'api/dashboard.py', 'core/__init__.py', 'core/clock.py',
      'orders/__init__.py', 'orders/repository.py', 'reports/__init__.py',
      'reports/daily_sales.py', 'reports/monthly_sales.py'
    ]
  }
};
let files = [], result, activeWorker, example;
function reset(message) {
  result = undefined;
  el('status').textContent = message;
  el('evidence').replaceChildren();
  el('steps').replaceChildren();
  el('snapshot').textContent = '';
  el('save').hidden = true;
}
function pick(event, folder) {
  example = undefined;
  files = [];
  el(folder ? 'files' : 'folder').value = '';
  const seen = new Set();
  let total = 0;
  try {
    for (const file of event.target.files) {
      const path = folder ? file.webkitRelativePath.split('/').slice(1).join('/') : file.name;
      const segments = path.split('/');
      const dirs = segments.slice(0,-1);
      if (!path.endsWith('.py') || dirs.some(name => name.startsWith('.') || skip.has(name))) continue;
      if (!path || path.includes('\\') || segments.some(s => !s || s === '.' || s === '..')) throw Error('A source file has an unsupported path.');
      if (seen.has(path)) throw Error('Two files share the same path. Select the project folder instead.');
      total += file.size;
      if (files.length >= 200 || file.size > 128000 || total > 4000000) throw Error(preferredMessage);
      seen.add(path);
      files.push({path, file});
    }
    el('selected').textContent = files.length ? `${files.length} Python file(s) selected.` : 'No Python source files found.';
    reset(files.length ? 'Source ready. Describe the issue and select Analyze source.' : 'Pick a folder with .py files or load the example.');
  } catch (err) {
    files = [];
    el('selected').textContent = 'No source selected.';
    reset(err.message);
  }
}
el('folder').addEventListener('change',e => pick(e,true));
el('files').addEventListener('change',e => pick(e,false));
for (const [id, preset] of Object.entries(examples)) {
  el(id).addEventListener('click', () => {
    example = preset;
    files = [];
    el('folder').value = el('files').value = '';
    el('issue').value = preset.issue;
    el('selected').textContent = `Built-in example: ${preset.label}`;
    reset('Example ready. Select Analyze source to run it.');
  });
}
async function readExample({root, paths}) {
  return Promise.all(paths.map(async path => {
    const response = await fetch(`./examples/${root}/${path}`);
    if (!response.ok) throw Error('The example is unavailable.');
    return {path, bytes: await response.arrayBuffer()};
  }));
}
function render(data) {
  reset(data.status === 'review' ? 'Evidence found. These are places to review, not a confirmed diagnosis.' : 'Insufficient evidence. Try a more specific issue or include related source files.');
  result = data;
  for (const item of data.evidence) {
    const row = document.createElement('li');
    const code = document.createElement('code');
    code.textContent = `${item.path}:${item.start_line}–${item.end_line}`;
    row.append(code, document.createTextNode(`${item.symbol ? ' · ' + item.symbol : ''} (matches: ${item.matched_terms.join(', ')})`));
    el('evidence').append(row);
  }
  if (data.review_steps.length) {
    const caption = document.createElement('h3'); caption.textContent = 'Suggested next steps';
    const list = document.createElement('ul');
    for (const step of data.review_steps) { const item = document.createElement('li'); item.textContent = step; list.append(item); }
    el('steps').append(caption,list);
  }
  el('snapshot').textContent = 'Tests not run. Snapshot: ' + data.snapshot_sha256;
  el('save').hidden = false;
}
el('issue').addEventListener('input', () => { if (result) reset('Issue changed. Run analysis again for updated evidence.'); });
el('mode').addEventListener('change', () => { if (result) reset('Mode changed. Run analysis again for updated evidence.'); });
el('save').addEventListener('click',() => {
  if (!result) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(result,null,2)+'\n'],{type:'application/json'}));
  const link=document.createElement('a'); link.href=url; link.download='aether-review.json'; link.click();
  setTimeout(() => URL.revokeObjectURL(url),10000);
});
el('triage').addEventListener('submit',async event => {
  event.preventDefault();
  if (el('run').disabled) return;
  const issue = el('issue').value.trim(), mode = el('mode').value;
  if (!issue) { reset('Enter an issue description.'); return; }
  if (!files.length && !example) { reset('Pick a folder or Python files first.'); return; }
  const inputs = Array.from(el('triage').elements);
  inputs.forEach(input=>input.disabled=true);
  reset('Starting Python and analyzing source. First run may take a moment…');
  try {
    const snapshot = example
      ? await readExample(example)
      : await Promise.all(files.map(async ({path,file})=>({path,bytes:await file.arrayBuffer()})));
    const data = await new Promise((resolve,reject)=>{
      const worker=activeWorker ??= new Worker('./aether-worker.js');
      const stop = message => {worker.terminate();activeWorker=undefined;reject(Error(message));};
      const timeout=setTimeout(()=>stop('Analysis timed out. Try a smaller selection or reload the page.'),60000);
      worker.onmessage = ({data: reply}) => { clearTimeout(timeout); if(reply.error) stop(reply.error); else resolve(reply.result); };
      worker.onerror = () => { clearTimeout(timeout); stop('The Python runtime could not load. Reload and try again.'); };
      worker.postMessage({files:snapshot,issue,mode},snapshot.map(file=>file.bytes));
    });
    render(data);
  } catch(err) { reset(err.message); }
  finally { inputs.forEach(input=>input.disabled=false); }
});
