# SEO audit checklist (started 2026-12-08)

Each item is audited across every generated page, fixed, rebuilt and re-checked before the next one starts.
Status: `todo` → `in progress` → `done`.

| # | Item | Status |
|---|------|--------|
| 1 | Links, URL forms, menu/footer, viewport, title/description, attribute order, canonicals, sitemap, characters | done |
| 2 | Unclosed or truncated tags | done |
| 3 | Styling, class and heading consistency; page width across templates | done |
| 4 | Every element styled by site CSS, no browser defaults | done |
| 5 | Navigation on mobile and desktop; same items; not sticky | done |
| 6 | Responsiveness at all screen sizes | done |
| 7 | Semantic HTML5, tool + H1 + intro as the centerpiece | done |
| 8 | Code bloat and duplication | done |
| 9 | Slashed vs non-slashed URLs, including schema; home non-slashed | done |

## Findings and fixes

**1. done** (54 pages + 16 redirect stubs). Clean: links, anchors, assets, one URL form, identical header/drawer/footer, viewport, unique titles (<=60) and descriptions (120-160), canonicals, sitemap (53 URLs), characters, JSON-LD, 0 W3C errors.
Fixed: reversed attribute order on the logo `<img>` and 3 inputs on the composition grid page; redirect-stub viewport now matches other pages.

**2. done.** 70 files, 213 source HTML fragments, 67 distinct inline scripts + nav.js, all CSS: no unclosed or truncated tags, no script syntax errors. Nothing to fix.

**3. done** (54 pages measured in headless Chrome at 1280px and 375px). Clean: same content width and edges on every page, heading order, one style per role, no classes/inline styles in article content.
Fixed: on 47 tool pages the first article card had its H2 header strip halfway down (under intro + ad). The intro now has its own card.

**4. done** (every element on all 54 pages, before and after running the tools with a fake camera/mic; checker verified against bare elements). Fixed: placeholder text on 7 inputs used the browser's own colour.

**5. done** (all 54 pages). Clean: desktop and mobile menus hold the same 48 links, keyboard/Escape/focus work, 44px tap targets, header not sticky.
Fixed: on short screens (phones in landscape, short laptop windows) up to 11 of 21 dropdown links were unreachable; dropdowns now scroll inside themselves.

**6. done** (54 pages at 14 widths, 320-2560px, plus after running the tools). No page scrolls sideways. Fixed: long words overflowing stat tiles, codec table cut off on the video recorder, resolution ladder overflow at 320px, and camera/mic selector squashed to 19px tall on phones (about 34 pages).

**7. done** (all 54 pages). Fixed: H1 + intro + tool are now one labelled `<section class="centerpiece">`; checkbox rows are `<fieldset>`s; every visible video/audio has an accessible name.
Left as is: some controls use `aria-label` instead of a visible `<label>` (valid; adding visible labels would change the look).

**8. done.** Pages are 9-24 KB gzipped; no comments or inline style attributes. Fixed: removed dead `.logo-icon` CSS, an unused icon constant and a duplicated rule; JSON-LD is written compactly.
Left as is (deliberate): inlined critical CSS (first-paint speed), drawer repeating the desktop links (compresses well), self-contained per-tool scripts (project rule).

**9. done.** HTML, canonicals, sitemap, robots, redirect stubs and schema were already consistent. Fixed: slashed home URL in infographic SVG metadata (90 places in 87 files); `merge_seo_output.py` now normalizes it on future merges.

**Follow-up.** 6 of 89 HowTo step names in the schema were cut mid-word by a 110-character limit in `src/schema.py` (missed by the audit). Limit removed.
