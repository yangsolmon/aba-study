"""Export every study item (original bank, topic summaries, mock exam, random sets, strategy guide)
to one plaintext content.json plus one PNG per figure, in a PRIVATE folder that is never published.

usage: python -I export.py <scratchpad> <source_pdf> <private_dir>
The drawing code (fonts, figures, diagrams) is the same one the PDF books use: work/core.py and work/vis.py.
Figures are named by a hash of what they show, so a figure used in several places is stored once."""
import sys, os, io, json, glob, re, copy, hashlib

S, SRC, PRIV = sys.argv[1], sys.argv[2], sys.argv[3]
sys.argv = [sys.argv[0], S, SRC, os.path.join(PRIV, "_unused.pdf")]
exec(compile(open(os.path.join(S, "work", "core.py"), encoding="utf-8-sig").read(), "core.py", "exec"))
exec(compile(open(os.path.join(S, "work", "vis.py"), encoding="utf-8").read(), "vis.py", "exec"))
from PIL import Image

FIGDIR = os.path.join(PRIV, "figs")
os.makedirs(FIGDIR, exist_ok=True)
FIGS = {}            # id -> {"w": px, "h": px}
PAD = 6
ZOOM = 2.2           # PDF points -> pixels

def _save_png(png_bytes, fid):
    im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    q = im.quantize(colors=48, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q.save(os.path.join(FIGDIR, fid + ".png"), optimize=True)
    FIGS[fid] = {"w": im.width, "h": im.height}

def _render(kind, spec, width, drawer):
    """drawer(c, x, top, spec, width) -> height (c=None measures). Returns figure id or None."""
    key = json.dumps([kind, spec, width], ensure_ascii=False, sort_keys=True)
    fid = kind[0] + hashlib.sha1(key.encode("utf-8")).hexdigest()[:14]
    if fid in FIGS:
        return fid
    try:
        h = drawer(None, 0, 0, spec, width)
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(width + 2 * PAD, h + 2 * PAD))
        drawer(c, PAD, h + PAD, spec, width)
        c.showPage(); c.save()
        doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
        _save_png(doc[0].get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), alpha=False).tobytes("png"), fid)
        return fid
    except Exception as e:
        print(f"WARN figure {kind}: {e}")
        return None

def fig_spec(spec, width=440):
    return _render("spec", spec, width, fig_spec_draw)

def fig_dia(spec, width=300):
    return _render("dia", spec, width, dia_draw)

def fig_vis(spec, width=W - M_IN - M_OUT):
    return _render("vis", spec, width, vis_draw)

def fig_crop(fig):
    key = json.dumps(fig, sort_keys=True)
    fid = "i" + hashlib.sha1(key.encode()).hexdigest()[:14]
    if fid not in FIGS:
        pno = int(re.search(r"(\d+)", fig["page"]).group(1)) - 1
        x0, y0, x1, y1 = [v / 1.6 for v in fig["bbox_px"]]
        pix = SRC_DOC[pno].get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=pymupdf.Rect(x0, y0, x1, y1))
        _save_png(pix.tobytes("png"), fid)
    return fid

def question_fig(fig):
    if not fig:
        return None
    if fig.get("spec"):
        return fig_spec(fig["spec"])
    if fig.get("bbox_px"):
        return fig_crop(fig)
    return None

TOPICS = [
    ("T01", "행동분석의 철학과 과학"), ("T02", "행동·환경의 기본 개념과 반응적 조건형성"), ("T03", "강화"),
    ("T04", "강화스케줄"), ("T05", "소거"), ("T06", "벌"), ("T07", "동기조작"), ("T08", "자극통제·변별·자극등가"),
    ("T09", "언어행동"), ("T10", "측정"), ("T11", "그래프와 시각적 분석"), ("T12", "단일대상 실험설계"),
    ("T13", "행동평가·기능평가·선호도평가"), ("T14", "행동 습득 절차와 교수법"), ("T15", "행동 감소 절차"),
    ("T16", "유관 체계와 자기관리"), ("T17", "일반화와 유지"), ("T18", "실무·윤리·법·제도")]

def jl(path, default=None):
    if not os.path.exists(path):
        return default
    return json.load(open(path, encoding="utf-8-sig"))

out = {"version": 1, "topics": [], "bank": {}, "mock": {}, "mix": [], "guide": {}, "qtypes": {}}

# ---------- original bank ----------
rejected = set(jl(os.path.join(S, "mix", "rejected.json"), []))
topic_of = {}
for p in range(1, 11):
    for k, v in (jl(os.path.join(S, "topics", f"p{p}.json"), {}) or {}).items():
        topic_of[f"{p}-{int(k)}"] = v
for p in range(1, 11):
    qs = []
    for f in sorted(glob.glob(os.path.join(S, "data", f"p{p}", "*.json"))):
        qs += json.load(open(f, encoding="utf-8-sig"))
    byno = {q["no"]: q for q in qs}
    for q in sorted(qs, key=lambda q: q["no"]):
        key = f"{p}-{q['no']}"
        fid = question_fig(q.get("figure"))
        if not fid and q.get("see"):                     # "문제 32번 표 참조": the figure lives on another question
            m = re.search(r"(\d+)\s*번", q["see"])
            if m and int(m.group(1)) in byno:
                fid = question_fig(byno[int(m.group(1))].get("figure"))
        out["bank"][key] = {
            "stem": q.get("stem") or "", "stem2": q.get("stem2") or "", "options": q.get("options") or [],
            "answer": q.get("answer") or "", "expl": q.get("orig_expl") or "", "supp": q.get("supp") or "",
            "ex": q.get("ex") or "", "terms": q.get("terms") or [], "fig": fid, "topic": topic_of.get(key, ""),
            "see": q.get("see") or "", "flag": key in rejected}
print("bank", len(out["bank"]))

# ---------- topic summaries ----------
for t, name in TOPICS:
    ov = jl(os.path.join(S, "overview", f"{t}.json"), {}) or {}
    out["topics"].append({
        "id": t, "name": name, "lead": ov.get("lead", ""), "sections": ov.get("sections") or [],
        "keys": ov.get("keys") or [],
        "map": fig_spec(ov["map"]) if ov.get("map") else None, "map_caption": (ov.get("map") or {}).get("caption", ""),
        "dia": fig_dia(ov["dia"]) if ov.get("dia") else None, "dia_caption": ov.get("dia_caption", "")})
print("topics", len(out["topics"]))

# ---------- mock exam (응용모의고사) ----------
for p in range(1, 11):
    for f in sorted(glob.glob(os.path.join(S, "newq", f"p{p}", "*.json"))):
        for q in json.load(open(f, encoding="utf-8-sig")):
            key = f"M{p}-{q['id']}"
            out["mock"][key] = {
                "part": p, "id": q["id"], "stem": q.get("stem") or "", "set": q.get("set") or "",
                "options": q.get("options") or [], "answer": q.get("answer") or "", "expl": q.get("expl") or "",
                "novel": q.get("novel") or "", "level": q.get("level") or "", "level_why": q.get("level_why") or "",
                "predict": q.get("predict") or "", "predict_why": q.get("predict_why") or "",
                "terms": q.get("terms") or [], "topic": q.get("topic") or "", "fig": question_fig(q.get("figure"))}
print("mock", len(out["mock"]))

# ---------- random sets with figure explanations ----------
def all_vis():
    o = {}
    for n in range(1, 11):
        for f in sorted(glob.glob(os.path.join(S, "mix", f"s{n}", "vis_*.json"))):
            for v in json.load(open(f, encoding="utf-8-sig")):
                o[(n, v["no"])] = v
    return o

def remap_obj(o, lm):
    if not lm:
        return o
    def grp(m):
        return re.sub(r"[a-e]", lambda k: lm.get(k.group(0), k.group(0)), m.group(0))
    def tx(s):
        return re.sub(r"\((?:[a-e])(?:\s*(?:,|·|/|와|과|및|~|-)\s*[a-e])*\)", grp, s)
    if isinstance(o, str):
        return tx(o)
    if isinstance(o, list):
        return [remap_obj(x, lm) for x in o]
    if isinstance(o, dict):
        return {k: remap_obj(v, lm) for k, v in o.items()}
    return o

VIS = all_vis()
for n in range(1, 11):
    qs = json.load(open(os.path.join(S, "mix", f"s{n}", "questions.json"), encoding="utf-8-sig"))
    items = []
    for q in qs:
        if "reuse" in q:
            st, no = q["reuse"][1:].split("-")
            v, lm = VIS.get((int(st), int(no))), q.get("letter_map") or {}
        else:
            v, lm = VIS.get((n, q["no"])), {}
        vis = remap_obj(copy.deepcopy(v.get("vis")), lm) if v else None
        items.append({
            "no": q["no"], "src": q.get("src") or "", "topic": q.get("topic") or "",
            "stem": q.get("stem") or "", "stem2": q.get("stem2") or "", "options": q.get("options") or [],
            "answer": q.get("answer") or "", "expl": q.get("orig_expl") or "", "ex": q.get("ex") or "",
            "terms": q.get("terms") or [], "fig": question_fig(q.get("figure")),
            "vis": fig_vis(vis, (W - M_IN - M_OUT) * 2 / 3) if vis else None,
            "vis_note": remap_obj(v.get("vis_note", ""), lm) if v else ""})
    out["mix"].append({"set": n, "items": items})
    print("mix set", n, len(items), "figures so far", len(FIGS))

# ---------- strategy guide ----------
G_DIR = os.path.join(S, "guide")
flows, pairs = {}, {}
for t, _ in TOPICS:
    fl = jl(os.path.join(G_DIR, "flows", f"{t}.json"), []) or []
    for f in fl:
        f = dict(f)
        f["fig"] = fig_vis(f.pop("vis")) if f.get("vis") else None
    flows[t] = [dict(f, fig=fig_vis(f["vis"]) if f.get("vis") else None) for f in fl]
    for f in flows[t]:
        f.pop("vis", None)
    pairs[t] = jl(os.path.join(G_DIR, "pairs", f"{t}.json"), []) or []
types = []
for code in ("define", "case", "neg", "blank", "combo", "calc", "graph", "order"):
    d = jl(os.path.join(G_DIR, "types", f"{code}.json"))
    if d:
        d = dict(d)
        d["fig"] = fig_vis(d.pop("vis")) if d.get("vis") else None
        types.append(d)
out["guide"] = {"flows": flows, "pairs": pairs, "types": types}
out["qtypes"] = {k: v["types"] for k, v in (jl(os.path.join(G_DIR, "qtypes.json"), {}) or {}).items()}
out["figs"] = FIGS

json.dump(out, open(os.path.join(PRIV, "content.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
size = os.path.getsize(os.path.join(PRIV, "content.json"))
fsz = sum(os.path.getsize(os.path.join(FIGDIR, f + ".png")) for f in FIGS)
print(f"content.json {size/1e6:.2f} MB, {len(FIGS)} figures {fsz/1e6:.1f} MB")
