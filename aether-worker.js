/* global loadPyodide */
'use strict';
const indexURL = 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/';
let ready;
function initialize() {
  return ready ??= (async () => {
    importScripts(indexURL + 'pyodide.js');
    const [python, response] = await Promise.all([
      loadPyodide({indexURL}), fetch('./aether/__main__.py')
    ]);
    if (!response.ok) throw new Error('Cannot load the Aether engine.');
    const engine = await response.text();
    try {
      python.globals.set('_aether_source', engine);
      python.runPython(`
import json, tempfile, types
from pathlib import Path

_aether = types.ModuleType("aether_browser_engine")
exec(_aether_source, _aether.__dict__)

def _analyze(paths, data, issue, mode):
    with tempfile.TemporaryDirectory(prefix="aether-") as directory:
        root = Path(directory)
        for name, raw in zip(paths, data):
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bytes(raw.to_py()))
        return json.dumps(_aether.plan(root, issue, mode))
`);
    } finally {
      python.globals.delete('_aether_source');
    }
    return python;
  })();
}
self.onmessage = async ({data: {files, issue, mode}}) => {
  let python;
  try { python = await initialize(); }
  catch { self.postMessage({error:'Could not start the Python runtime. Check your internet connection and try again.'}); return; }
  const analyze = python.globals.get('_analyze');
  try {
    const paths = files.map(file => file.path);
    const contents = files.map(file => new Uint8Array(file.bytes));
    self.postMessage({result: JSON.parse(analyze(paths, contents, issue, mode))});
  } catch {
    self.postMessage({error:'Aether could not read this snapshot. Check that the files are valid Python source with a supported text encoding.'});
  } finally { analyze.destroy(); }
};
