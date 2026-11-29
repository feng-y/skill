# Provenance

- Upstream: https://github.com/cathrynlavery/diagram-design
- Revision: 795eec47fd376e5dda0b9e056a49520060cd2f13 (skill version 2.6)
- License: [MIT](LICENSE), Copyright (c) 2025 Cathryn Lavery.
- Selected upstream files: assets/template.html, 12 assets/example-*.html; scripts/self_check.py, verify_geometry.py, mermaid_extract.py, export_svg.py, export_png.py; references/primitives-core.md, layout-budget.md, semantic-patterns.md, and 12 type-*.md.
- Local modifications: remove Google Fonts links from HTML, ensure viewBox-width SVG, bounded frames and keyboard-accessible local scroll containers; restrict self_check to static/offline (including SVG/CSS animation, motion markup and external stylesheets), remove motion-template dependency; default export_svg to system fonts, retain the other scripts and export_png only as an optional local preview. Type references retain layout grammar but drop unshipped example variants and mark specialized upstream checks as not shipped. Core references adapted to the local subset; local style-guide/output-spec are condensed engineering guidance, with local font/palette choices. No profile manager, animation, host adapters or automatic download.
- The examples are illustrative upstream samples, not facts about any user project. Type-specific structural checks beyond self_check/verify_geometry are not included. Upstream changes are selectively reviewed; there is no runtime fetch.
