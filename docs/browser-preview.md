# Aether in the browser

Open the preview and select a project folder, or choose individual Python files.
Enter a bug description, then choose **Analyze source**. The example button
fills in a source sample and issue but does not run them until you choose Analyze.
Review the cited lines and export the result as JSON if you want to save it.

This view uses the same Python ranking engine as the CLI. Pyodide 0.27.7
loads on demand in a web worker, so the first analysis requires an internet
connection. Source files and issue contents are passed only to that worker
and are not uploaded. Temporary files live in the worker's virtual filesystem.
Project code is never imported or executed. Use a recent browser that supports
WebAssembly and Web Workers. Choose individual files if your browser does not
support selecting a folder.

This preview caps selections at 200 Python files, 128,000 bytes per file, and
4,000,000 bytes in total. It skips hidden folders and common dependency/build
directories. There is no ZIP or remote GitHub import. Evidence is a starting
point, not a diagnosis or a generated patch. Aether does not run tests.

To run the browser view locally, serve the repo root with
`python -m http.server 8000 --bind 127.0.0.1` and open
`http://127.0.0.1:8000/`. Run the engine tests with
`python -m unittest discover -s tests`. For a browser smoke test, load the built-in
example and verify `shipping.py:1–3`, then choose a different folder and check
that results change. An unrelated issue should return insufficient evidence.

## Cross-file exercise

Use **Load Orders Lab** in the browser, or select [`examples/orders-lab`](../examples/orders-lab) and use the issue text in
its [README](../examples/orders-lab/README.txt). The dashboard and the daily
report are relevant leads; the third Hybrid result, `core/clock.py:5–7`,
contains the faulty timezone conversion.
