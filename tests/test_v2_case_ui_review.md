# Alibi V2 exploration review

## Integration

The existing shell can keep calling `renderCaseView(panel, view, action, tab)` for `explore`, `casebook`, and `accusation`. The module loads its scoped stylesheet and uses the shared action adapter for all requests. Keep the existing V2 static mount. The interview renderer can continue consuming the same view and recording claims through its existing route. This change needs no shell, API, or interrogation edits.

The casebook uses the saved order of `pinned_ids` for the player’s timeline. Notes can include a time or an ordering rationale. Connections are player-authored pairs of collected records. Saved pins, notes, and links follow the foundation's in-memory session. The current shell starts a fresh investigation after a page reload and has no resume control.

Generated cases can use the same renderer as soon as the shell passes their public view. Public room and prop names match artwork and scenic positions when available. Unfamiliar rooms reuse the library scene, and additional props have controls beneath the scene so they stay reachable. The existing shell starts the reference case. A player-facing generated-case launcher and restoration of a session after reload belong to shared integration.

## Offline verification

Run `uv run pytest -q`. The browser test requires Node.js 22 or newer and a local Chromium or Chrome instance.

1. Start the app with `uv run uvicorn app:app --host 127.0.0.1 --port 8874`.
2. Launch Chrome with `--headless --remote-debugging-port=9339` and `--user-data-dir` set to a fresh temporary directory.
3. Run `node tests/test_v2_case_ui.mjs`. Set `ALIBI_SCREENSHOTS` to a directory when you want JPEG captures.

The script plays the reference case at desktop and mobile widths using the scripted offline router and the private replay fixture. It checks room navigation without collection, all 15 props, both locks and hints, wrong combinations, server-backed casebook edits, incomplete proof, review cancellation, retry after an injected filing error, and both completed endings. A modified public fixture exercises opaque IDs, props beyond the scenic anchors, retracted testimony absent from history, and a generated filing.

The generated case check uses a fixture. A cold human playtest and a run with the separate generator and interview lanes integrated are still open.

## Screenshots

- [Exhibition Gallery](test_v2_case_ui_artifacts/01-exhibition-gallery.jpg) and [mobile exploration](test_v2_case_ui_artifacts/02-mobile-exploration.jpg)
- [Evidence inspection](test_v2_case_ui_artifacts/08-evidence-inspection.jpg)
- [Recorder wheels](test_v2_case_ui_artifacts/03-recorder-lock.jpg) and [study safe](test_v2_case_ui_artifacts/04-study-safe.jpg)
- [Casebook timeline](test_v2_case_ui_artifacts/05-casebook-timeline.jpg)
- [Final confirmation](test_v2_case_ui_artifacts/06-confirm-accusation-spoilers.jpg) and [reconstruction](test_v2_case_ui_artifacts/07-reconstruction-spoilers.jpg) contain spoilers.

## Artwork

The five original illustrations were made with the built-in ImageGen tool and saved as WebP under `frontend/assets/case/v2/`. The shared brief called for 3:2 cinematic key art for a 1930s English manor, with aged brass light, rain-blue windows, muted olive, dark walnut, readable prop silhouettes, and blank papers. Each prompt excluded people, lettering, dial numbers, and graphic overlays.

| Scene prompt | Staged props |
| --- | --- |
| Exhibition Gallery with black checker marble, a warm overhead lantern, and a burgundy screen | Glass display cabinet, framed photograph, cue sheet, and lantern drum |
| Library with bottle-green light, tall bookcases, a ladder, and a broad mahogany shipping table | Invoice, empty velvet mould, inventory card, and ribboned deed |
| Security Office with smoke-grey plaster and a low lamp over a workbench | Wall plan, enamel legend, and a mechanical drum recorder with a front compartment |
| Private Study with oxblood leather, a green banker’s lamp, and a low fire | Open merchant ledger, wall index, and an iron safe with three brass wheels |
| Music Room with a piano, two upholstered chairs, a patterned rug, and a serving mirror | Wax-cylinder phonograph on the center table |
