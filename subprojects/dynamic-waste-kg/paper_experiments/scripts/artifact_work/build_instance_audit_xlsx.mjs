import fs from "node:fs/promises";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const root = String.raw`C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg`;
const inputPath = `${root}\\paper_experiments\\figures\\yolo_vlm_complete_20260917\\instance_audit\\instance_audit.json`;
const outputPath = `${root}\\paper_experiments\\docs\\图5逐实例复核表_20260917.xlsx`;
const previewPath = `${root}\\paper_experiments\\figures\\yolo_vlm_complete_20260917\\instance_audit\\workbook_summary_preview.png`;

const payload = JSON.parse(await fs.readFile(inputPath, "utf8"));
const workbook = Workbook.create();
const font = "Microsoft YaHei";
const dark = "#28536B";
const paleBlue = "#EAF2F8";
const paleGreen = "#EAF6EC";
const paleRed = "#FCE8E6";
const paleYellow = "#FFF4CC";
const border = "#D9D9D9";

function applyGrid(range) {
  range.format.borders = { preset: "all", style: "thin", color: border };
  range.format.verticalAlignment = "center";
  range.format.wrapText = true;
  range.format.font = { name: font, size: 10 };
}

const summary = workbook.worksheets.add("Summary");
summary.showGridLines = false;
summary.tabColor = dark;
summary.getRange("A1").values = [["图5候选图逐实例复核"]];
summary.mergeCells("A1:N1");
summary.getRange("A1").format.font = { name: font, size: 18, bold: true, color: "#000000" };
summary.getRange("A2").values = [["目的：先核对YOLO的定位与类别正确性，再决定哪些图可以用于论文视觉对比。"]];
summary.mergeCells("A2:N2");
summary.getRange("A2").format.font = { name: font, size: 11 };
summary.getRange("A3").values = [["方法：在640×640栅格上按类别无关的一对一Mask IoU≥0.50配对；数据集标签仅作为待复核参照，不自动视为人工修正真值。"]];
summary.mergeCells("A3:N3");
summary.getRange("A3").format.font = { name: font, size: 9, italic: true, color: "#555555" };

const summaryHeaders = [
  "案例", "GT数", "YOLO候选", "Mask匹配", "漏检GT", "多余候选", "匹配后类别正确",
  "匹配后类别错误", "定位召回", "候选定位精度", "匹配后类别准确率", "正确实例召回",
  "图5采用", "采用或排除原因",
];
summary.getRange("A5:N5").values = [summaryHeaders];
summary.getRange("A5:N5").format = {
  fill: dark, font: { name: font, size: 10, bold: true, color: "#FFFFFF" },
  horizontalAlignment: "center", verticalAlignment: "center", wrapText: true,
  borders: { preset: "all", style: "thin", color: border },
};

const reasonZh = {
  S01: "匹配实例的类别准确率仅57.1%，不能代表YOLO整体识别较准。",
  S03: "匹配实例的类别准确率仅62.5%，且多余候选较多。",
  S07: "定位召回较高，匹配实例类别准确率97.9%；Qwen发现唯一审核错类。",
  S08: "51个匹配实例均与数据集类别一致，适合作为一致确认对照。",
  S10: "总体准确率较高，但原审核目标掩膜不规则，不适合作为主图。",
};
const summaryRows = payload.summaries.map((s) => [
  s.case_id, s.gt_count, s.prediction_count, s.matched_count, s.missed_gt, s.extra_predictions,
  s.class_correct_matched, s.class_wrong_matched, null, null, null, null,
  s.figure_use === "included" ? "采用" : "排除", reasonZh[s.case_id],
]);
summary.getRange(`A6:N${5 + summaryRows.length}`).values = summaryRows;
for (let i = 0; i < summaryRows.length; i += 1) {
  const row = 6 + i;
  summary.getRange(`I${row}:L${row}`).formulas = [[
    `=D${row}/B${row}`, `=D${row}/C${row}`, `=G${row}/D${row}`, `=G${row}/B${row}`,
  ]];
  const included = payload.summaries[i].figure_use === "included";
  summary.getRange(`A${row}:N${row}`).format.fill = included ? paleGreen : paleRed;
}
applyGrid(summary.getRange(`A6:N${5 + summaryRows.length}`));
summary.getRange(`I6:L${5 + summaryRows.length}`).format.numberFormat = "0.0%";
summary.getRange(`A5:N${5 + summaryRows.length}`).format.rowHeight = 34;
summary.getRange("A1:N3").format.wrapText = true;
summary.getRange("A1:N1").format.rowHeight = 28;
summary.getRange("A2:N3").format.rowHeight = 32;
summary.getRange("A1:A10").format.columnWidth = 12;
for (const col of ["B", "C", "D", "E", "F", "G", "H"]) summary.getRange(`${col}1:${col}10`).format.columnWidth = 12;
for (const col of ["I", "J", "K", "L"]) summary.getRange(`${col}1:${col}10`).format.columnWidth = 14;
summary.getRange("M1:M10").format.columnWidth = 12;
summary.getRange("N1:N10").format.columnWidth = 52;
summary.freezePanes.freezeRows(5);
const summaryTable = summary.tables.add(`A5:N${5 + summaryRows.length}`, true, "FigureAuditSummary");
summaryTable.style = "TableStyleMedium2";
summaryTable.showFilterButton = true;

const headers = [
  "记录类型", "GT编号", "预测编号", "数据集类别", "YOLO类别", "置信度", "Mask IoU",
  "定位状态", "类别状态", "标签冲突提示", "中心X", "中心Y", "人工判定", "人工修正类别", "人工备注",
];
const verdicts = ["确认YOLO", "数据集标签错误", "定位或Mask问题", "类别错误", "不确定", "忽略小边缘目标"];
const classOptions = [...new Set(payload.rows.flatMap((r) => [r.dataset_class, r.yolo_class]).filter(Boolean)), "unknown"];

for (const caseSummary of payload.summaries) {
  const caseId = caseSummary.case_id;
  const rows = payload.rows.filter((r) => r.case_id === caseId);
  const sheet = workbook.worksheets.add(caseId);
  sheet.showGridLines = false;
  sheet.tabColor = caseSummary.figure_use === "included" ? "#2E8B57" : "#B7473A";
  sheet.getRange("A1").values = [[`${caseId} 逐实例复核`]];
  sheet.mergeCells("A1:O1");
  sheet.getRange("A1").format.font = { name: font, size: 16, bold: true };
  sheet.getRange("A2").values = [[
    `GT ${caseSummary.gt_count}；YOLO候选 ${caseSummary.prediction_count}；Mask匹配 ${caseSummary.matched_count}；` +
    `类别正确 ${caseSummary.class_correct_matched}/${caseSummary.matched_count}；图5结论：${caseSummary.figure_use === "included" ? "采用" : "排除"}`,
  ]];
  sheet.mergeCells("A2:O2");
  sheet.getRange("A3").values = [[reasonZh[caseId]]];
  sheet.mergeCells("A3:O3");
  sheet.getRange("A2:O3").format = { font: { name: font, size: 10 }, wrapText: true };
  sheet.getRange("A4:O4").values = [headers];
  sheet.getRange("A4:O4").format = {
    fill: dark, font: { name: font, size: 10, bold: true, color: "#FFFFFF" },
    horizontalAlignment: "center", verticalAlignment: "center", wrapText: true,
    borders: { preset: "all", style: "thin", color: border },
  };
  const values = rows.map((r) => [
    r.record_type === "ground_truth" ? "GT记录" : "多余预测", r.gt_id, r.pred_id, r.dataset_class,
    r.yolo_class, r.confidence, r.mask_iou, r.localization_status, r.class_status,
    r.dataset_label_conflict ? "是" : "否", r.center_x, r.center_y,
    r.human_verdict, r.human_correct_class, r.human_notes,
  ]);
  const endRow = 4 + values.length;
  sheet.getRange(`A5:O${endRow}`).values = values;
  applyGrid(sheet.getRange(`A5:O${endRow}`));
  sheet.getRange(`F5:G${endRow}`).format.numberFormat = "0.000";
  sheet.getRange(`K5:L${endRow}`).format.numberFormat = "0.0000";
  sheet.getRange(`M5:O${endRow}`).format.fill = paleBlue;
  sheet.getRange(`M5:M${endRow}`).dataValidation = { rule: { type: "list", values: verdicts } };
  sheet.getRange(`N5:N${endRow}`).dataValidation = { rule: { type: "list", values: classOptions } };
  rows.forEach((r, idx) => {
    const excelRow = 5 + idx;
    if (r.class_status === "wrong") sheet.getRange(`I${excelRow}`).format.fill = paleRed;
    if (r.localization_status !== "matched") sheet.getRange(`H${excelRow}`).format.fill = paleYellow;
  });
  sheet.getRange(`A4:O${endRow}`).format.rowHeight = 24;
  const widths = [14, 10, 10, 17, 17, 11, 11, 18, 15, 14, 10, 10, 18, 18, 38];
  "ABCDEFGHIJKLMNO".split("").forEach((col, idx) => {
    sheet.getRange(`${col}1:${col}${endRow}`).format.columnWidth = widths[idx];
  });
  sheet.freezePanes.freezeRows(4);
  const table = sheet.tables.add(`A4:O${endRow}`, true, `Audit${caseId}`);
  table.style = "TableStyleMedium2";
  table.showFilterButton = true;
}

workbook.recalculate();
const preview = await workbook.render({ sheetName: "Summary", autoCrop: "all", scale: 1.2, format: "png" });
await fs.writeFile(previewPath, new Uint8Array(await preview.arrayBuffer()));
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);
const inspection = await workbook.inspect({ kind: "sheet,table,region", sheetId: "Summary", range: "A1:N10", maxChars: 6000, tableMaxRows: 10, tableMaxCols: 14 });
console.log(inspection.ndjson);
console.log(outputPath);
