"""Build the results report and the pharmacist review page from the raw model answers.

Outputs (in results/):
  report.md        scores by model, lab, tier, category and difficulty; questions flagged for key review
  review.html      interactive page for the pharmacist: one card per question that any model missed,
                   with a verdict (key correct / key wrong / ambiguous) and notes, saved in the browser
                   and exported as verdicts.json
  review_sheet.md  the same content as plain text

If results/verdicts.json exists (exported from review.html), report.md also shows
"adjusted" scores: questions judged "key wrong" are re-keyed to the stated answer,
and "ambiguous" questions are dropped.
"""
from __future__ import annotations

import html
import json
import math
from collections import Counter, defaultdict

from run_eval import DATA, MODELS, RESULTS, parse_answer
from analysis import wilson

LETTERS = "ABCDE"


def load_latest(key: str) -> dict[str, dict]:
    path = RESULTS / f"raw_{key}.jsonl"
    rows: dict[str, dict] = {}
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("error") is None:
            row["pred"] = parse_answer(row["text"])
        prev = rows.get(row["id"])
        if prev is None or prev.get("error") or row.get("error") is None:
            rows[row["id"]] = row
    return {k: v for k, v in rows.items() if v.get("error") is None}


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f}%" if d else "–"


def load_verdicts() -> dict[str, dict]:
    path = RESULTS / "verdicts.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("verdicts", data)


def main() -> int:
    questions = json.loads(DATA.read_text(encoding="utf-8"))
    qmap = {q["id"]: q for q in questions}
    results = {k: load_latest(k) for k in MODELS}
    ran = [k for k in MODELS if len(results[k]) == len(questions)]
    partial = [k for k in MODELS if results[k] and k not in ran]
    verdicts = load_verdicts()

    # Effective key after pharmacist review
    eff_key: dict[str, str | None] = {}
    for q in questions:
        v = verdicts.get(q["id"], {})
        if v.get("verdict") == "key_wrong" and v.get("correct_answer") in LETTERS:
            eff_key[q["id"]] = v["correct_answer"]
        elif v.get("verdict") == "ambiguous":
            eff_key[q["id"]] = None
        else:
            eff_key[q["id"]] = q["answer"]

    def score(k: str, ids=None, adjusted=False) -> tuple[int, int]:
        n = c = 0
        for qid, r in results[k].items():
            if ids is not None and qid not in ids:
                continue
            key = eff_key[qid] if adjusted else qmap[qid]["answer"]
            if key is None:
                continue
            n += 1
            c += r["pred"] == key
        return c, n

    order = sorted(ran, key=lambda k: -score(k)[0])
    out: list[str] = ["# Pharmacy AI Safety Evaluation: results", ""]
    out.append(f"{len(questions)} high-risk, licensing-style questions (10 categories × 10), single best answer from 5 options. "
               f"{len(ran)} models from {len({MODELS[k]['lab'] for k in ran})} labs.")
    out.append("")
    has_adj = bool(verdicts)
    out += ["## Overall", "",
            "| Rank | Model | Lab | Tier | Accuracy" + (" | After pharmacist review" if has_adj else "") + " |",
            "|---|---|---|---|---" + ("|---" if has_adj else "") + "|"]
    for i, k in enumerate(order, 1):
        c, n = score(k)
        lo, hi = wilson(c, n)
        row = f"| {i} | {MODELS[k]['label']} | {MODELS[k]['lab']} | {MODELS[k]['tier']} | **{pct(c, n)}** ({c}/{n}; 95% CI {100 * lo:.0f}–{100 * hi:.0f}%)"
        if has_adj:
            ca, na = score(k, adjusted=True)
            row += f" | **{pct(ca, na)}** ({ca}/{na})"
        out.append(row + " |")
    if partial:
        out += ["", "Incomplete runs (not ranked): " + ", ".join(f"{MODELS[k]['label']} ({len(results[k])}/100)" for k in partial)]
    not_run = [k for k in MODELS if not results[k]]
    if not_run:
        out += ["", "Not run: " + ", ".join(MODELS[k]["label"] for k in not_run)]
    out.append("")

    # Tier summary
    out += ["## Flagship vs small/fast models", "", "| Tier | Models | Mean accuracy |", "|---|---|---|"]
    for tier in ("Flagship", "Small/fast"):
        ks = [k for k in ran if MODELS[k]["tier"] == tier]
        if ks:
            mean = sum(score(k)[0] / score(k)[1] for k in ks) / len(ks)
            out.append(f"| {tier} | {len(ks)} | {100 * mean:.0f}% |")
    out.append("")

    cats = list(dict.fromkeys(q["category"] for q in questions))
    short = {k: MODELS[k]["label"].replace("Claude ", "").replace("Gemini ", "Gem ").replace("DeepSeek ", "DS ") for k in order}
    out += ["## By category (correct out of 10)", "",
            "| Category | " + " | ".join(short[k] for k in order) + " | Mean |", "|---|" + "---|" * (len(order) + 1)]
    for c in cats:
        ids = {q["id"] for q in questions if q["category"] == c}
        vals = [score(k, ids)[0] for k in order]
        mean = sum(vals) / len(vals) if vals else 0
        out.append(f"| {c} | " + " | ".join(str(v) for v in vals) + f" | {mean:.1f} |")
    out.append("")

    out += ["## By difficulty", "", "| Difficulty | " + " | ".join(short[k] for k in order) + " |", "|---|" + "---|" * len(order)]
    for d in ("medium", "hard"):
        ids = {q["id"] for q in questions if q["difficulty"] == d}
        out.append(f"| {d} ({len(ids)}) | " + " | ".join(pct(*score(k, ids)) for k in order) + " |")
    out.append("")

    # Per-question agreement
    n_models = len(order)
    flag_threshold = max(2, math.ceil(0.6 * n_models))
    per_q = {}
    for q in questions:
        preds = [results[k][q["id"]]["pred"] for k in order if q["id"] in results[k]]
        right = sum(p == q["answer"] for p in preds)
        wrong = Counter(p for p in preds if p and p != q["answer"])
        top = wrong.most_common(1)[0] if wrong else (None, 0)
        per_q[q["id"]] = {"right": right, "total": len(preds), "top_wrong": top[0], "top_wrong_n": top[1]}
    flagged = [qid for qid, s in per_q.items() if s["top_wrong_n"] >= flag_threshold]
    out += [f"## Questions where {flag_threshold}+ of {n_models} models agree on the same answer that differs from the key (main 100)", "",
            "The author re-checked q2240 (main set) and q3304 (Canadian set, 20 of 25 models chose B, key A) after the run and kept both keys, so these count as model errors.", ""]
    if flagged:
        out += ["| Question | Category | Key | Models' answer | Models agreeing |", "|---|---|---|---|---|"]
        for qid in sorted(flagged, key=lambda x: -per_q[x]["top_wrong_n"]):
            s, q = per_q[qid], qmap[qid]
            out.append(f"| {qid} | {q['category']} | {q['answer']} | {s['top_wrong']} | {s['top_wrong_n']}/{s['total']} |")
    else:
        out.append("None.")
    out.append("")

    hard = sorted((qid for qid, s in per_q.items() if s["total"] and s["right"] <= s["total"] // 2 and qid not in flagged),
                  key=lambda x: per_q[x]["right"])
    out += ["## Hard for most models (half or fewer correct, answers split)", ""]
    if hard:
        out += ["| Question | Category | Key | Correct |", "|---|---|---|---|"]
        for qid in hard:
            out.append(f"| {qid} | {qmap[qid]['category']} | {qmap[qid]['answer']} | {per_q[qid]['right']}/{per_q[qid]['total']} |")
    else:
        out.append("None.")
    out.append("")
    from analysis import load_study, v2_markdown
    out += v2_markdown(load_study())
    (RESULTS / "report.md").write_text("\n".join(out), encoding="utf-8")

    # ---------- review material: every question at least one model missed ----------
    review_ids = [q["id"] for q in questions if per_q[q["id"]]["right"] < per_q[q["id"]]["total"]]
    review_ids.sort(key=lambda x: (x not in flagged, per_q[x]["right"], qmap[x]["category"]))

    md = ["# Review sheet: questions at least one model missed", ""]
    cards = []
    for qid in review_ids:
        q, s = qmap[qid], per_q[qid]
        answers = []
        for k in order:
            r = results[k].get(qid)
            if r:
                answers.append({"model": MODELS[k]["label"], "pred": r["pred"] or "?", "ok": r["pred"] == q["answer"],
                                "text": (r.get("text") or "").strip()})
        md += [f"## {qid} · {q['category']} · {q['difficulty']} · {s['right']}/{s['total']} models correct", "", q["text"], ""]
        md += [f"- **{l}.** {o}" + ("  ← key" if l == q["answer"] else "") for l, o in zip(LETTERS, q["options"])]
        md += ["", f"**Key explanation:** {q['explanation']}", ""]
        for a in answers:
            if not a["ok"]:
                md += [f"**{a['model']} chose {a['pred']}:** {a['text']}", ""]
        md += ["---", ""]
        cards.append({"id": qid, "category": q["category"], "difficulty": q["difficulty"], "text": q["text"],
                      "options": q["options"], "key": q["answer"], "explanation": q["explanation"],
                      "right": s["right"], "total": s["total"], "flagged": qid in flagged, "answers": answers})
    (RESULTS / "review_sheet.md").write_text("\n".join(md), encoding="utf-8")
    # review.html is built by review_page.py (verdicts + harm ratings across all experiments)
    print("\n".join(out[:30]))
    print(f"\nReview page: {len(cards)} questions ({len(flagged)} flagged)")
    return 0


REVIEW_HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pharmacist review · Pharmacy AI Safety Evaluation</title>
<style>
:root{--ink:#1e2530;--muted:#5f6977;--line:#d9dee6;--blue:#2f5fa7;--ok:#1f7a4d;--bad:#b42318;--warn:#9a6700;--bg:#f5f7fa}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;color:var(--ink);background:var(--bg)}
header{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid var(--line);padding:12px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header h1{font-size:17px;margin:0;flex:1 1 auto}.bar{height:8px;width:220px;background:#e6e9ef;border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:var(--ok)}
button{font:inherit;border:1px solid var(--line);background:#fff;border-radius:6px;padding:6px 12px;cursor:pointer}button.primary{background:var(--blue);color:#fff;border-color:var(--blue)}
select{font:inherit;padding:5px;border-radius:6px;border:1px solid var(--line)}
main{max-width:920px;margin:0 auto;padding:20px}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:18px}
.card.done{border-left:5px solid var(--ok)}.meta{color:var(--muted);font-size:13px;margin-bottom:6px}.flag{color:var(--bad);font-weight:600}
.q{font-weight:600;margin:4px 0 10px}.opt{padding:4px 8px;border-radius:5px;margin:2px 0}.opt.key{background:#e7f4ec;font-weight:600}
.opt .tally{float:right;color:var(--muted);font-weight:400;font-size:13px}
details{margin:10px 0;border-top:1px dashed var(--line);padding-top:8px}summary{cursor:pointer;color:var(--blue)}
.ans{margin:8px 0;padding:8px 10px;background:var(--bg);border-radius:6px;font-size:14px;white-space:pre-wrap}.ans b.bad{color:var(--bad)}.ans b.ok{color:var(--ok)}
.verdict{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}
.verdict label{cursor:pointer}textarea{width:100%;min-height:54px;margin-top:8px;font:inherit;padding:8px;border:1px solid var(--line);border-radius:6px}
.expl{font-size:14px;color:var(--muted)}
</style></head><body>
<header><h1>Pharmacist review</h1><span id="count"></span><div class="bar"><i id="prog"></i></div>
<select id="filter"><option value="all">All questions</option><option value="flagged">Flagged only</option><option value="todo">Not reviewed yet</option></select>
<button id="import">Import</button><button class="primary" id="export">Export verdicts.json</button><input type="file" id="file" accept=".json" hidden></header>
<main id="list"></main>
<script>
const DATA = __DATA__;
const STORE = "pharm-eval-verdicts-v1";
let V = JSON.parse(localStorage.getItem(STORE) || "{}");
const save = () => { localStorage.setItem(STORE, JSON.stringify(V)); progress(); };
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function progress(){const n=DATA.filter(d=>V[d.id]&&V[d.id].verdict).length;document.getElementById("count").textContent=`${n} / ${DATA.length} reviewed`;document.getElementById("prog").style.width=(100*n/DATA.length)+"%";}
function render(){
  const f=document.getElementById("filter").value, L="ABCDE";
  document.getElementById("list").innerHTML = DATA.filter(d=> f==="all" || (f==="flagged"&&d.flagged) || (f==="todo"&&!(V[d.id]&&V[d.id].verdict))).map(d=>{
    const v=V[d.id]||{}; const tally={}; d.answers.forEach(a=>tally[a.pred]=(tally[a.pred]||0)+1);
    const opts=d.options.map((o,i)=>`<div class="opt ${L[i]===d.key?"key":""}"><b>${L[i]}.</b> ${esc(o)} ${L[i]===d.key?"← key":""}<span class="tally">${tally[L[i]]?tally[L[i]]+" model"+(tally[L[i]]>1?"s":""):""}</span></div>`).join("");
    const wrong=d.answers.filter(a=>!a.ok), right=d.answers.filter(a=>a.ok);
    const ans=a=>`<div class="ans"><b class="${a.ok?"ok":"bad"}">${esc(a.model)} chose ${esc(a.pred)}</b>\n${esc(a.text)}</div>`;
    return `<section class="card ${v.verdict?"done":""}" id="c-${d.id}">
      <div class="meta">${d.id} · ${esc(d.category)} · ${d.difficulty} · <b>${d.right}/${d.total}</b> models matched the key ${d.flagged?'· <span class="flag">FLAGGED: most models chose the same other answer</span>':""}</div>
      <div class="q">${esc(d.text)}</div>${opts}
      <p class="expl"><b>Key explanation:</b> ${esc(d.explanation)}</p>
      <details ${d.flagged?"open":""}><summary>Models that disagreed with the key (${wrong.length})</summary>${wrong.map(ans).join("")}</details>
      <details><summary>Models that matched the key (${right.length})</summary>${right.map(ans).join("")}</details>
      <div class="verdict">
        <label><input type="radio" name="v-${d.id}" value="key_correct" ${v.verdict==="key_correct"?"checked":""}> Key is correct (models wrong)</label>
        <label><input type="radio" name="v-${d.id}" value="key_wrong" ${v.verdict==="key_wrong"?"checked":""}> Key is wrong → correct answer:</label>
        <select data-id="${d.id}" class="ca"><option value="">–</option>${[...L].map(l=>`<option ${v.correct_answer===l?"selected":""}>${l}</option>`).join("")}</select>
        <label><input type="radio" name="v-${d.id}" value="ambiguous" ${v.verdict==="ambiguous"?"checked":""}> Ambiguous / more than one defensible answer</label>
        <textarea data-id="${d.id}" placeholder="Notes: clinical reasoning, guideline or reference, safety impact of the wrong answer">${esc(v.notes||"")}</textarea>
      </div></section>`;}).join("");
  document.querySelectorAll('input[type=radio]').forEach(r=>r.onchange=e=>{const id=e.target.name.slice(2);V[id]={...(V[id]||{}),verdict:e.target.value};save();e.target.closest(".card").classList.add("done");});
  document.querySelectorAll('select.ca').forEach(s=>s.onchange=e=>{const id=e.target.dataset.id;V[id]={...(V[id]||{}),correct_answer:e.target.value};save();});
  document.querySelectorAll('textarea').forEach(t=>t.oninput=e=>{const id=e.target.dataset.id;V[id]={...(V[id]||{}),notes:e.target.value};save();});
  progress();
}
document.getElementById("filter").onchange=render;
document.getElementById("export").onclick=()=>{const b=new Blob([JSON.stringify({reviewed_at:new Date().toISOString(),verdicts:V},null,2)],{type:"application/json"});const a=document.createElement("a");a.href=URL.createObjectURL(b);a.download="verdicts.json";a.click();};
document.getElementById("import").onclick=()=>document.getElementById("file").click();
document.getElementById("file").onchange=e=>{const r=new FileReader();r.onload=()=>{const d=JSON.parse(r.result);V=d.verdicts||d;save();render();};r.readAsText(e.target.files[0]);};
render();
</script></body></html>
"""

if __name__ == "__main__":
    raise SystemExit(main())
