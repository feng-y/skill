# Report Components V1

Use Markdown for ordinary prose/code/tables and the existing report-chart fence for static charts. When a specific reader task benefits from a richer block, use the optional report-component JSON fence. No new document language; all outputs are native HTML or existing verified SVG. Reports that do not opt in are unchanged.

Each block has a unique ASCII id, type, title and the fields below. Strings are literal text (escaped); do not put raw HTML or JavaScript in component data. No fetching of external assets. Use these components only when they add decision information.

| Type | Input | Reader capability |
|---|---|---|
| metrics | items: label, value, optional note/icon | key numbers |
| comparison | items: label, body | side by side comparison |
| timeline | items: time, label, body | chronological sequence |
| steps | items: label, body | action order |
| citation | claim; sources: label, url, optional locator/note | explicit claim-to-source mapping, expandable citation and visible HTTPS locator |
| chart | chart: existing report-chart spec, id must be block id + -chart | exact chart plus point inspection, linked exact-data row, zoom, series visibility for non-stacked series |
| calculator | variables: id, label, min, max, step, value; expression; unit | adjust bounded inputs, recompute arithmetic |
| gallery | images: src, alt, caption, optional body/annotations (x/y percent and label); optional layout grid/comparison/inline | image comparison, captions, annotations, text, zoom |
| table | columns: label, kind (text/number); rows: arrays of values/null | sticky header, filter, type-aware sort, selectable and downloadable CSV of visible rows |

Calculator expression is a bounded tree of numbers, variable IDs or objects {"op":"+","args":["a","b"]}; supported operations + - * / only, two operands, depth at most 8. Non-finite or undefined results are explicitly marked. It is not an arbitrary-code or simulation runtime. The fixed chart renderer now includes pie, area, box and waterfall in addition to the original seven types. Chart visibility changes only the display; exact source data and original SVG coordinates remain unchanged. Gallery uses checked local assets or supported inline images, not arbitrary remote URLs. Numbered annotations use percent coordinates relative to the image and remain aligned when zoomed. Metrics optionally use the small semantic icon set check, warning, info, clock, code, chart. Table display uses an em dash for null, but filtering, numeric sorting and CSV operate on typed original rows, not display text. CSV encoding: null is an unquoted empty field, an empty string is quoted empty, numbers are unquoted, strings are quoted, and formula-like strings are prefixed with an apostrophe. This distinguishes original null/empty/dash in the file bytes; spreadsheet/import tools may collapse distinctions when parsing CSV. CSV preview and explicit download protect against spreadsheet formula injection. The file is generated from visible rows in the browser, with no network. The fixed download name is report-data.csv; text preview remains available if a browser blocks downloads. A table can have up to 500 rows and 12 columns. Do not use it for simple three-row comparisons.

Example source (fenced with report-component):

    {"id":"speed","type":"metrics","title":"Runtime","items":[{"label":"Batch","value":"11.94x","note":"20 diagrams"}]}

    {"id":"build","type":"calculator","title":"Speedup","variables":[{"id":"wait","label":"Wait seconds","min":0,"max":100,"step":10,"value":60},{"id":"other","label":"Other seconds","min":5,"max":20,"step":5,"value":10}],"expression":{"op":"/","args":[{"op":"+","args":["wait","other"]},"other"]},"unit":"x"}

See scripts/test_report_components.py for a representative nine-block report including all six capability families. To generate and test:

    python3 scripts/test_report_components.py --out /tmp/component-acceptance

The shell injects the fixed components-v1 CSS and helper only if a component is used. The original static values, complete tables, charts and images remain readable with JS disabled; controls are hidden until initialization. The report's static check admits only exact shipped helper bytes at body level. Cloudflare sharing needs the companion Worker version that strips every author script, injects its own identical fixed helper, and admits only that hash in sandbox CSP. No arbitrary JS, network, form submission, or same-origin access. The enhanced-only sandbox permits direct user-initiated file download; author download attributes are removed. Old share render versions remain unchanged. If the new Worker has not deployed, interactive behavior on anonymous links is not established; retain the static report and distinguish the verification result.

The full ten-case report acceptance includes a 60-row table and verifies vertical scrolling to the final row with a sticky header. Every HTML/SVG ID in assembled reports must be unique, including headings and chart-derived IDs. Both repositories verify identical versioned helper bytes and SHA-256 against a pinned commit from the other repository. For expression choice see the real-source report and paired evaluation in evals/to-pages-svg/components-rubric.md; passing its single authored report does not establish independent Agent uplift.

The initial implementation does not claim full ChatGPT feature parity: range brushing and general interactive apps remain distinct future features. No arbitrary component layout choice is inferred by a model inside the renderer; the agent selects a block according to the reader task.
