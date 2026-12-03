# Knowledge Atlas — English Neo4j snapshot explorer

Open [index.html](index.html). This dedicated KG viewer is separate from the human-review/control console. The current interface is English. It presents exported Neo4j records, not a Neo4j Browser screenshot or a live database connection.

## Views

1. **Three-layer graph**: 10 categories, two scenes, one tracked instance and two recorded events. Only actual business edges are drawn. Select any node to inspect its properties and follow relationships.
2. **Category knowledge**: risk, fragility, graspability and handling priors for all 10 categories, visible without opening a property drawer.
3. **Recorded transition**: the target's before/after graph with original RGB evidence. Historical observation edges remain after manual removal.
4. **Event–action network**: eight event-type circles linked to all 14 supported action values, using the stored SCHEMA_ACTION relationships.
5. **Schema details**: eight detailed event contracts, 14 action values and five entity definitions. Definitions and recorded event counts are distinguished.
6. **Neo4j views**: focused queries and the Browser stylesheet. Run `:style` in Browser and import `wastekg.grass`. Generating this page does not apply that client setting.

Search filters category/schema cards and dims unmatched graph nodes. Graph views export editable SVG. Images and scripts are embedded; no CDN is needed.

## Evidence boundaries

- 42 nodes and 60 relationships in the export: 15 business nodes / 10 business edges; 27 definition nodes / 50 schema display edges.
- The E4 case represents one tracked target, not every visible object in the photos.
- Confidence 0.929507 led to direct YOLO acceptance. No VLMReviewEvent is recorded. Removal was manual, with zero physical robot attempts.
- Depth placeholders are not 3D measurements. Stored timestamps and correspondence metadata are not upgraded to camera acquisition or autonomous tracking evidence.
- Legacy visual prototype fields remain inspectable but are not used in current Top-1 confirmation.

## Rebuild

From `subprojects/dynamic-waste-kg`:

```powershell
.\.venv\Scripts\python.exe scripts\graph\review_live_neo4j.py --phase after
.\.venv\Scripts\python.exe scripts\graph\prepare_neo4j_display_files.py
.\.venv\Scripts\python.exe scripts\graph\build_neo4j_atlas.py
```

The builder never edits Neo4j. `snapshot.json` and `build_check.json` record the source digest and counts. `interaction_check.json` records offline DOM checks. `01_three_layer_graph.svg`, `02_recorded_transition.svg` and `03_event_action_network.svg` are exports of the actual page graphics. PNG previews are also included.

To repeat checks, install `jsdom` and `@resvg/resvg-js` in `artifacts/kg_atlas_qa`, then run `node scripts/graph/verify_neo4j_atlas.cjs`. This does not automate the user's browser.

The previous 3D page is preserved in `source/pre_neo4j_atlas_20261103.html`; it is an archived interface rather than the current English view.
