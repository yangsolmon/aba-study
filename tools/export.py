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

# ---------- textbook (Cooper 『응용행동분석』 3판 한국어판): page images, highlights, study notes ----------
TB = os.path.join(PRIV, "tb")                     # compressed page images pNNN.jpg (printed page numbers)
TB_IMG = os.path.join(PRIV, "textbook", "pages")  # full-quality images, used to snap highlights to text lines
if os.path.isdir(TB):
    sys.path.insert(0, os.path.join(S, "work"))
    from tb_regions import regions as tb_regions
    regs, ref_pages = tb_regions(S, TB_IMG)
    pages = {}
    for f in sorted(os.listdir(TB)):
        m = re.match(r"p(\d{3})\.jpg$", f)
        if not m:
            continue
        data = open(os.path.join(TB, f), "rb").read()
        fid = "t" + hashlib.sha1(data).hexdigest()[:14]
        if fid not in FIGS:
            open(os.path.join(FIGDIR, fid + ".jpg"), "wb").write(data)
            w, h = Image.open(io.BytesIO(data)).size
            FIGS[fid] = {"w": w, "h": h, "t": "jpg"}
        pages[int(m.group(1))] = {"img": fid, "marks": regs.get(int(m.group(1)), [])}
    CH = [(1, "응용행동분석의 정의와 특성", 22, 1), (2, "기본적 개념과 원리", 46, 1), (3, "목표 행동을 선택하고 정의하기", 68, 2),
          (4, "행동 측정하기", 93, 2), (5, "행동측정의 질 높이고 평가하기", 120, 2), (6, "행동 데이터의 그래프 제시와 해석", 142, 3),
          (7, "행동 변화 분석: 기본 가정과 전략", 170, 3), (8, "반전설계와 중다요소설계", 184, 3), (9, "중다기초선 설계와 준거변동 설계", 205, 3),
          (10, "응용행동분석연구의 계획과 평가", 225, 3), (11, "정적강화", 258, 4), (12, "부적강화", 292, 4), (13, "강화스케줄", 305, 4),
          (14, "정적벌", 328, 5), (15, "부적벌", 353, 5), (16, "동기조작", 372, 6), (17, "자극통제", 394, 6), (18, "언어행동", 410, 7),
          (19, "등가-기반 교육", 450, 8), (20, "비등가관계로 생성적 학습 계획하기", 495, 8), (21, "모방, 모델링 및 관찰 학습", 526, 8),
          (22, "행동형성", 539, 8), (23, "행동연쇄", 555, 8), (24, "소거", 578, 9), (25, "차별강화", 590, 9), (26, "선행중재", 606, 9),
          (27, "기능행동평가", 620, 10), (28, "토큰경제, 집단유관, 그리고 유관계약", 646, 11), (29, "자기관리", 671, 11),
          (30, "행동변화의 일반화와 유지", 704, 12), (31, "응용행동분석가들의 윤리적 및 직업적 책임", 746, 13)]
    PARTS = {1: "서론과 기초적 개념", 2: "행동을 선택하고 정의하고 측정하기", 3: "행동 변화 평가와 분석", 4: "강화", 5: "벌",
             6: "선행 변인", 7: "언어행동", 8: "새로운 행동을 발전시키기", 9: "비벌적 절차를 통한 행동 감소", 10: "기능 평가",
             11: "특별 적용 방법", 12: "일반화된 행동변화 촉진", 13: "윤리"}
    chapters = []
    for k, (n, t, start, part) in enumerate(CH):
        end = (CH[k + 1][2] - 1) if k + 1 < len(CH) else 771
        chapters.append({"n": n, "title": t, "start": start, "end": end, "part": part, "part_title": PARTS[part]})
    # study notes written while checking the content against the textbook (own words, with page numbers)
    NOTE_CH = {"T01": [1], "T02": [2], "T03": [11, 12], "T04": [13], "T05": [24], "T06": [14, 15], "T07": [16],
               "T08a": [17, 20], "T08b": [19], "T09": [18], "T10": [4, 5], "T11": [6], "T12a": [7, 8], "T12b": [9, 10],
               "T13": [3, 27], "T14": [21, 22, 23], "T15": [25, 26], "T16": [28, 29], "T17": [30], "T18": [31]}
    notes = []
    for key, chs in NOTE_CH.items():
        fn = os.path.join(S, "textbook", f"notes_{key}.md")
        if os.path.exists(fn):
            notes.append({"id": key, "topic": key[:3], "chapters": chs, "md": open(fn, encoding="utf-8-sig").read()})
    # plain-language chapter guides (PRIV/easy/chNN.html, written for this app): body of <main>, classes and anchors
    # prefixed so they cannot clash with the app's own CSS or its #hash routing
    def ez_load(sub):
        res = {}
        d = os.path.join(PRIV, sub)
        for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            m = re.fullmatch(r"ch(\d+)\.html", fn)
            if not m or (EZ_ALLOW is not None and str(int(m.group(1))) not in EZ_ALLOW.get(sub, ())): continue
            h = open(os.path.join(d, fn), encoding="utf-8").read()
            h = re.search(r"<main>(.*)</main>", h, re.S).group(1)
            h = re.sub(r'class="([^"]+)"', lambda k: 'class="' + " ".join("ez-" + c for c in k.group(1).split()) + '"', h)
            h = re.sub(r'id="(s\d+)"', r'id="ez-\1"', h)
            h = re.sub(r'href="#(s\d+)"', r'href="javascript:void 0" data-ezj="ez-\1"', h)
            h = re.sub(r'(<span class="ez-pg">)(.*?)(</span>)', lambda k: k.group(1) + re.sub(r"p\.(\d{3})", r'<a href="#tb/\1" class="tbl">p.\1</a>', k.group(2)) + k.group(3), h)
            res[str(int(m.group(1)))] = h.strip()
        return res
    EZ_ALLOW = globals().get("EZ_ALLOW")   # optional {"easy": [...], "veasy": [...], "gloss": [...]} of chapters to include
    easy = ez_load("easy")          # 쉬운 해설
    veasy = ez_load("veasy")        # 아주 쉬운 해설 (middle-school level, inline <small class="gl"> glosses)
    gloss = {}                      # per-page term glosses: PRIV/gloss/chNN.json = {"123": [["용어", "쉬운 뜻"], ...]}
    gdir = os.path.join(PRIV, "gloss")
    for fn in sorted(os.listdir(gdir)) if os.path.isdir(gdir) else []:
        m = re.fullmatch(r"ch(\d+)\.json", fn)
        if not m or (EZ_ALLOW is not None and str(int(m.group(1))) not in EZ_ALLOW.get("gloss", ())): continue
        for pg, items in json.load(open(os.path.join(gdir, fn), encoding="utf-8")).items():
            items = [[str(t).strip(), str(x).strip()] for t, x in items if str(t).strip() and str(x).strip()]
            if items: gloss[str(int(pg))] = items
    out["textbook"] = {"title": "응용행동분석 (Cooper·Heron·Heward 3판 한국어판)", "chapters": chapters,
                       "pages": pages, "notes": notes, "ref_pages": ref_pages, "easy": easy, "veasy": veasy, "gloss": gloss}
    print("easy guides", sorted(easy, key=int), "very easy", sorted(veasy, key=int), "gloss pages", len(gloss))
    print("textbook pages", len(pages), "with marks", sum(1 for v in pages.values() if v["marks"]), "notes", len(notes))
out["figs"] = FIGS

json.dump(out, open(os.path.join(PRIV, "content.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
size = os.path.getsize(os.path.join(PRIV, "content.json"))
fsz = sum(os.path.getsize(os.path.join(FIGDIR, f + "." + FIGS[f].get("t", "png"))) for f in FIGS)
print(f"content.json {size/1e6:.2f} MB, {len(FIGS)} figures {fsz/1e6:.1f} MB")
