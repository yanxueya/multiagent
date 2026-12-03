# Figure contract and QA record

## Figure contract

- Core conclusion: target-domain supervision produces the dominant gain, while Qwen is most defensible as a selective verifier that trades coverage for accepted-result precision.
- Archetypes: quantitative grid (Figures 1, 3, 4) and image plate + quantification (Figure 2).
- Backend: Python/matplotlib only.
- Final size: double-column, approximately 183 mm wide.
- Source data: frozen JSON artifacts and CSV files exported beside the figures.
- Statistics: single-run descriptive results; no confidence intervals or significance tests are claimed.
- Image integrity: no local retouching, object removal, or generative editing. Source images are resized only by matplotlib for display. Direct-VLM boxes are reconstructed from its normalized cached coordinates. YOLO target contours are existing cached overlays.

## Review-risk checks

- Figures distinguish development validation, diagnostic subsets, and independent public/laboratory tests.
- Missing cross-domain evaluations are shown as not tested, not imputed as zero.
- Figure 2 uses the same source image within each row; direct VLM boxes are not presented as masks.
- Figure 4 calls Tr an engineering boundary because the evidence does not contain a sharp independent elbow.
- SVG and PDF retain editable text; PNG is a preview; TIFF is exported at 600 dpi.
