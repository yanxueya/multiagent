"""Run GLM review on an independence-oriented subset of the audited 100 cases."""
from __future__ import annotations

import argparse, base64, hashlib, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.llm.attribute_reviewer import normalize_transport_content, pilot_config

AUDIT = ROOT / "artifacts/medium_confidence_human_audit100_20260915"
OUT = AUDIT / "dedup_glm_tightened_v2"
PROMPT = ROOT / "artifacts/actionable_val_medium_vlm_pilot_20260915/tightened_prompt_v2_manifest.json"


def load(path): return json.loads(Path(path).read_text(encoding="utf-8"))
def save(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def response_dir(provider):
    legacy = OUT/"responses"
    return legacy if provider == "glm" and legacy.exists() else OUT/("responses_"+provider)


def group_key(row):
    if row["source"] != "instseg":
        return (row["source"], row["review_id"])
    x1, y1, x2, y2 = row["normalized_bbox"]
    # A transparent, conservative proxy only: same sequence, audited class and
    # coarse image position. It is not claimed to be a physical-object track.
    return (row["source"], row["sequence"], row["human_class"], round(((x1+x2)/2)/.15), round(((y1+y2)/2)/.15))


def prepare():
    rows = [r for r in load(AUDIT/"unblinded_with_repeat_groups.json")["items"] if r["classification_eligible"]]
    groups = {}
    for row in rows: groups.setdefault(group_key(row), []).append(row)
    items = []
    for members in groups.values():
        rep = max(members, key=lambda r: (r["short_side_at_640"], r["confidence"]))
        rid = rep["review_id"]
        paths = [str(AUDIT/"pairs"/f"{rid}_full.jpg"), str(AUDIT/"pairs"/f"{rid}_crop.jpg")]
        items.append({
            "id": rid, "member_ids": [r["review_id"] for r in members], "source": rep["source"],
            "sequence": rep["sequence"], "human_class": rep["human_class"],
            "yolo_class": rep["yolo_class"], "confidence": rep["confidence"],
            "short_side_at_640": rep["short_side_at_640"], "paths": paths,
            "hashes": [sha(p) for p in paths],
        })
    items.sort(key=lambda x: x["id"])
    prompt = load(PROMPT)
    manifest = {
        "status": "frozen", "purpose": "estimate selective GLM review value on audited medium-confidence cases",
        "deduplication": "eligible audit rows; instseg grouped by sequence + human class + 0.15-normalized center bin; largest visible representative; non-instseg kept individually; proxy is not a track ID",
        "source_rows": len(rows), "representatives": len(items), "prompt_sha256": sha(PROMPT),
        "system": prompt["system"], "user": prompt["user"], "items": items,
    }
    save(OUT/"manifest.json", manifest)
    print(json.dumps({"source_rows": len(rows), "representatives": len(items), "by_source": {s: sum(i["source"]==s for i in items) for s in sorted({i["source"] for i in items})}}, ensure_ascii=False))


def parse(raw):
    if raw["choices"][0].get("finish_reason") != "stop": raise ValueError("incomplete response")
    text, _ = normalize_transport_content(raw["choices"][0]["message"]["content"]); text = text.strip()
    if text.startswith("```json") and text.endswith("```"): text = text.split("\n", 1)[1][:-3].strip()
    value = json.loads(text)
    required = {"top_1_class","top_2_class","decision","evidence_for_top_1","evidence_against_top_1"}
    if set(value) != required or value["decision"] not in {"supported","ambiguous","unknown"}: raise ValueError("invalid schema")
    if value["top_1_class"] not in {*KNOWN_VISUAL_CLASSES,"unknown"}: raise ValueError("invalid class")
    return value


def call(item, manifest, config, provider):
    target = response_dir(provider)/(item["id"]+".json")
    if target.exists(): return item["id"], "cached"
    if [sha(p) for p in item["paths"]] != item["hashes"]: raise ValueError("input drift "+item["id"])
    content = [{"type":"text","text":manifest["user"]}] + [{"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+base64.b64encode(Path(p).read_bytes()).decode()}} for p in item["paths"]]
    payload = {"model":config.model,"temperature":0,"enable_thinking":False,"max_tokens":1536,"messages":[{"role":"system","content":manifest["system"]},{"role":"user","content":content}]}
    record = {"id":item["id"],"provider":provider,"model":config.model,"state":"pending","request_sha256":hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}
    start = time.perf_counter()
    try:
        req = urllib.request.Request(config.base_url+"/chat/completions", data=json.dumps(payload).encode(), headers={"Authorization":"Bearer "+config.api_key,"Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=config.timeout) as response: raw=json.loads(response.read())
        record.update(state="completed", result=parse(raw), raw=raw)
    except Exception as exc: record.update(state="failed", error=f"{type(exc).__name__}: {exc}")
    record["seconds"] = time.perf_counter()-start; save(target,record)
    return item["id"], record["state"]


def run(workers, provider):
    manifest=load(OUT/"manifest.json"); config=pilot_config(provider); response_dir(provider).mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(call,item,manifest,config,provider) for item in manifest["items"]]
        for done in as_completed(futures): print(*done.result(),flush=True)


def report(provider):
    manifest=load(OUT/"manifest.json"); rows=[]; failed=0
    for item in manifest["items"]:
        record=load(response_dir(provider)/(item["id"]+".json"))
        if record["state"]!="completed": failed+=1; continue
        v=record["result"]; supported=v["decision"]=="supported" and v["top_1_class"]!="unknown"
        final=v["top_1_class"] if supported else item["yolo_class"]
        yc=item["yolo_class"]==item["human_class"]; vc=v["top_1_class"]==item["human_class"]; fc=final==item["human_class"]
        conflict=supported and v["top_1_class"]!=item["yolo_class"]
        rows.append({**{k:item[k] for k in ["id","source","sequence","human_class","yolo_class","confidence","member_ids"]},"vlm_class":v["top_1_class"],"decision":v["decision"],"final_class":final,"yolo_correct":yc,"vlm_correct":vc,"final_correct":fc,"corrected":not yc and fc,"damaged":yc and not fc,"semantic_conflict":conflict,"seconds":record["seconds"]})
    n=len(rows); wrong=sum(not r["yolo_correct"] for r in rows); conflicts=[r for r in rows if r["semantic_conflict"]]
    summary={"n":n,"failed":failed,"yolo_correct":sum(r["yolo_correct"] for r in rows),"yolo_accuracy":sum(r["yolo_correct"] for r in rows)/n,"vlm_top1_correct":sum(r["vlm_correct"] for r in rows),"vlm_top1_accuracy":sum(r["vlm_correct"] for r in rows)/n,"policy_correct":sum(r["final_correct"] for r in rows),"policy_accuracy":sum(r["final_correct"] for r in rows)/n,"corrected":sum(r["corrected"] for r in rows),"damaged":sum(r["damaged"] for r in rows),"net_gain":sum(r["corrected"] for r in rows)-sum(r["damaged"] for r in rows),"supported":sum(r["decision"]=="supported" for r in rows),"ambiguous":sum(r["decision"]=="ambiguous" for r in rows),"unknown":sum(r["decision"]=="unknown" for r in rows),"semantic_conflicts":len(conflicts),"conflict_precision_for_yolo_error":sum(not r["yolo_correct"] for r in conflicts)/len(conflicts) if conflicts else None,"conflict_recall_of_yolo_errors":sum((not r["yolo_correct"]) and r["semantic_conflict"] for r in rows)/wrong if wrong else None,"mean_seconds":sum(r["seconds"] for r in rows)/n}
    summary["by_source"]={}
    for source in sorted({r["source"] for r in rows}):
        part=[r for r in rows if r["source"]==source]; pn=len(part)
        summary["by_source"][source]={"n":pn,"yolo_correct":sum(r["yolo_correct"] for r in part),"policy_correct":sum(r["final_correct"] for r in part),"corrected":sum(r["corrected"] for r in part),"damaged":sum(r["damaged"] for r in part)}
    save(OUT/("summary_"+provider+".json"),{"summary":summary,"items":rows})
    md=[f"# 去重复代表项的{provider}选择性复核结果","","> 该去重复为序列、人工类别与粗空间位置代理，不是物理目标跟踪；因此本轮是方向判断，不是最终论文置信区间。","",f"- 有效代表项：{n}；调用失败：{failed}",f"- YOLO基线：{summary['yolo_correct']}/{n}（{summary['yolo_accuracy']:.1%}）",f"- VLM Top-1：{summary['vlm_top1_correct']}/{n}（{summary['vlm_top1_accuracy']:.1%}）",f"- 保守替换策略：{summary['policy_correct']}/{n}（{summary['policy_accuracy']:.1%}）",f"- 纠正/误伤/净增益：{summary['corrected']} / {summary['damaged']} / {summary['net_gain']:+d}",f"- 语义冲突提示：{summary['semantic_conflicts']}；冲突精确率：{summary['conflict_precision_for_yolo_error'] if summary['conflict_precision_for_yolo_error'] is not None else 'NA'}；YOLO错误召回率：{summary['conflict_recall_of_yolo_errors'] if summary['conflict_recall_of_yolo_errors'] is not None else 'NA'}",f"- 平均单实例API时间：{summary['mean_seconds']:.2f} s","","|来源|n|YOLO正确|策略正确|纠正|误伤|","|---|---:|---:|---:|---:|---:|"]
    for source,v in summary["by_source"].items(): md.append(f"|{source}|{v['n']}|{v['yolo_correct']}|{v['policy_correct']}|{v['corrected']}|{v['damaged']}|")
    md += ["","结论以净增益为主：只有纠正数持续高于误伤数，VLM才适合自动改类；否则应只输出冲突提示或交由人工复核。"]
    (ROOT/f"paper_experiments/docs/medium_audit_dedup_{provider}_20260915_zh.md").write_text("\n".join(md)+"\n",encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("mode",choices=["prepare","run","report"]); p.add_argument("--provider",choices=["glm","qwen"],default="glm"); p.add_argument("--workers",type=int,default=3); p.add_argument("--allow-api",action="store_true"); a=p.parse_args()
    if a.mode=="prepare": prepare()
    elif a.mode=="run":
        if not a.allow_api: p.error("run requires --allow-api")
        run(a.workers,a.provider)
    else: report(a.provider)
