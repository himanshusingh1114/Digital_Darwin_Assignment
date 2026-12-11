"""Builds Himanshu_section_c.docx with the standard library only (raw WordprocessingML).  python3 build_docx.py"""
import zipfile
from xml.sax.saxutils import escape

NAME = "Himanshu (23AI025)"
OUT = "Himanshu_section_c.docx"
FONT, BODY, SMALL = "Calibri", 21, 18          # half-points: 9.5 pt body, 8.5 pt tables
NAVY, GREY = "1F3864", "EAF0F8"


def runs(text, size=BODY, color=None, bold=False, italic=False):
    out = []
    for i, part in enumerate(text.split("**")):
        if not part:
            continue
        b = bold or i % 2 == 1
        rpr = f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>' + ("<w:b/>" if b else "") + ("<w:i/>" if italic else "") \
            + (f'<w:color w:val="{color}"/>' if color else "") + f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
        out.append(f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(out)


def p(text, size=BODY, bold=False, italic=False, color=None, after=40, before=0, align=None, indent=None, hanging=None, keep=False):
    ppr = f'<w:spacing w:before="{before}" w:after="{after}" w:line="240" w:lineRule="auto"/>'
    if indent is not None:
        ppr += f'<w:ind w:left="{indent}" w:hanging="{hanging or 0}"/>'
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    if keep:
        ppr = "<w:keepNext/>" + ppr
    return f"<w:p><w:pPr>{ppr}</w:pPr>{runs(text, size, color, bold, italic)}</w:p>"


def h(text):
    return (f'<w:p><w:pPr><w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" w:color="{NAVY}"/></w:pBdr>'
            f'<w:spacing w:before="110" w:after="50"/></w:pPr>{runs(text, 25, NAVY, True)}</w:p>')


def bullet(text, size=BODY):
    return p("•\t" + text, size, after=15, indent=230, hanging=230)


def cell(text, w, fill=None, size=SMALL, bold=False, span=1, align=None, color=None, valign="center"):
    tcpr = f'<w:tcW w:w="{w}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{span}"/>' if span > 1 else "") \
        + (f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else "") + f'<w:vAlign w:val="{valign}"/>'
    paras = "".join(p(t, size, bold=bold, after=0, align=align, color=color) for t in text.split("\n"))
    return f"<w:tc><w:tcPr>{tcpr}</w:tcPr>{paras}</w:tc>"


def table(rows, widths, header=True, size=SMALL, borders=True):
    b = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="9AA7B8"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV")) \
        if borders else ""
    xml = (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:tblBorders>{b}</w:tblBorders><w:tblLayout w:type="fixed"/>'
           '<w:tblCellMar><w:top w:w="25" w:type="dxa"/><w:left w:w="70" w:type="dxa"/><w:bottom w:w="25" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar></w:tblPr>'
           "<w:tblGrid>" + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + "</w:tblGrid>")
    for i, r in enumerate(rows):
        hdr = header and i == 0
        xml += "<w:tr>" + ("<w:trPr><w:cantSplit/></w:trPr>") + "".join(
            cell(t, w, NAVY if hdr else None, size, bold=hdr, color="FFFFFF" if hdr else None, valign="top" if not hdr else "center")
            for t, w in zip(r, widths)) + "</w:tr>"
    return xml + "</w:tbl>"


def diagram():
    W = [1750, 330, 1750, 330, 1750, 330, 1750, 330, 1750]          # 5 boxes + 4 arrows = 10,070 dxa
    box = lambda t, f: cell(t, 1750, f, 17, align="center")
    arrow = lambda: cell("→", 330, None, 24, bold=True, align="center", color=NAVY)
    lane = lambda t: f"<w:tr>{cell(t, sum(W), NAVY, 17, bold=True, span=9, color='FFFFFF')}</w:tr>"
    row = lambda items: "<w:tr><w:trPr><w:cantSplit/></w:trPr>" + "".join(box(t, f) if i % 2 == 0 else arrow() for i, (t, f) in enumerate(items)) + "</w:tr>"
    A, B, C = "DCE9F7", "E2F0D9", "FFF2CC"
    online = [("**1 User**\nTeams / web chat; picks the “policy as on” date", A), ("", 0),
              ("**2 Gateway**\nSSO (OIDC) → grade, dept, site; rate limit; Redis cache", A), ("", 0),
              ("**3 Retriever**\nembed (bge-m3) → hybrid search (pgvector + full text) WHERE ACL and date → rerank → top 6", B), ("", 0),
              ("**4 Answer service**\nPII mask → prompt + 6 chunks → LLM (India-region API)", B), ("", 0),
              ("**5 Reply**\nstreamed answer + citations: doc, version, page", A)]
    offline = [("**S3 (Mumbai)**\n50,000 PDFs, ≈ 12 pages each", C), ("", 0),
               ("**Change detect**\nSHA-256 per file, nightly; ≈ 4,000 files / month", C), ("", 0),
               ("**Extract + OCR**\ntext layer; Hindi OCR for the 15 % scanned", C), ("", 0),
               ("**Chunk + tag**\n400 tokens; doc_id, version, effective_from/to, min_grade, depts", C), ("", 0),
               ("**Embed + load**\nbge-m3 on 1 × L4 GPU → Postgres", C)]
    xml = (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(W)}" w:type="dxa"/><w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="30" w:type="dxa"/>'
           '<w:left w:w="40" w:type="dxa"/><w:bottom w:w="30" w:type="dxa"/><w:right w:w="40" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'
           + "".join(f'<w:gridCol w:w="{w}"/>' for w in W) + "</w:tblGrid>")
    xml += lane("ONLINE PATH – every question (p95: first words ≤ 2.5 s, full answer ≤ 8 s)") + row(online)
    xml += f"<w:tr>{cell('↑↓  steps 3 and 4 read chunks, vectors, ACL and version rows;  the ingestion path (below) writes them  ↑↓', sum(W), GREY, 16, span=9, align='center', color=NAVY)}</w:tr>"
    xml += f"<w:tr>{cell('**STORES (all in India: Mumbai primary, Hyderabad standby)** – Postgres 16 + pgvector: ≈ 2.4 M chunks, vectors, ACL, versions · Redis · S3: ≈ 250 GB PDFs · audit log (hashed user id, doc ids, version, latency)', sum(W), GREY, 16, span=9, align='center')}</w:tr>"
    xml += lane("OFFLINE PATH – ingestion (nightly; a changed policy is searchable within 24 h)") + row(offline)
    return xml + "</w:tbl>"


body = []
A = body.append
A(p(f"**Brahmaputra Logistics – Policy Assistant (HR, travel, safety)**", 30, color=NAVY, after=0))
A(p(f"Section C: system design · {NAME} · Digital Darwin home assignment", 17, italic=True, color="595959", after=40))

A(h("1. Requirements (measurable targets)"))
A(table([
    ["#", "Target", "How we measure it"],
    ["R1", "First words of the answer ≤ **2.5 s** at p95", "load test, 5 req/s for 30 min"],
    ["R2", "Full answer ≤ **8 s** at p95 (answers ≤ 400 tokens)", "same load test"],
    ["R3", "Sustain **5 req/s** peak with < 0.5 % errors; tested to 10 req/s (2× headroom)", "k6 load test"],
    ["R4", "Total running cost ≤ **₹3,00,000 / month** (design target ₹2.2 L)", "cloud + API billing"],
    ["R5", "**100 %** of storage, OCR, embedding and LLM calls inside India regions", "config audit + egress deny rule"],
    ["R6", "Faithfulness ≥ **95 %** (every claim supported by the cited text)", "500-question golden set"],
    ["R7", "Right policy version ≥ **98 %** on 100 date-dependent questions", "golden set, versioned docs"],
    ["R8", "**0** unauthorised chunks returned in 1,000 red-team queries (hard gate)", "automated ACL test"],
    ["R9", "Retrieval recall@10 ≥ **90 %** (Hindi subset ≥ 85 %); changed files searchable ≤ 24 h; availability ≥ 99.5 %", "golden set; monitors"],
], [450, 6300, 3300]))

A(h("2. Architecture"))
A(diagram())
A(p("", 8, after=20))
A(p("**How data moves.** Offline: a nightly job hashes every PDF; the ≈ 4,000 files that changed (8 %) are parsed. Scanned Hindi files (15 %) go through a managed OCR service in an India region "
    "(Azure Document Intelligence, Central India; Tesseract-hin as fallback). Text is cut into 400-token chunks (10 % overlap, section titles kept) and tagged with **doc_id, version, effective_from, "
    "effective_to, min_grade, departments**. bge-m3 (multilingual, handles Hindi and Hinglish) creates 1,024-dimension vectors, stored with the text in Postgres + pgvector. "
    "A new version never overwrites the old one; it closes the old version’s effective_to, so questions about past dates still work.", after=30))
A(p("**Online:** (1) the user asks and picks a date (default today). (2) The gateway validates the SSO token and reads grade and department from the HR system (cached 5 min). "
    "(3) The retriever runs one SQL query: vector top-40 + full-text top-40, merged by reciprocal-rank fusion, with the filter "
    "`min_grade <= user_grade AND dept && user_depts AND effective_from <= date < effective_to` **inside the query** (the LLM never sees a forbidden chunk). bge-reranker-v2-m3 keeps the best 6. "
    "(4) Personal-data patterns (Aadhaar, PAN, phone) are masked; the LLM must answer only from the 6 chunks, cite [doc, version, page] and say "
    "“not found in the policies you can access” if the chunks do not answer. (5) The reply streams to the user with citations and the version dates.", after=30))

A(h("3. Estimates (working shown; ₹90 = US$1 assumed)"))
A(bullet("**Traffic.** 9,000 q/day × 30 = **270,000 q/month**. If 70 % arrive in 3 busy hours: 6,300 / 10,800 s = 0.58 req/s average, ×8 shift-start burst ≈ **5 req/s peak** (the given limit). "
         "Concurrent answers at peak = 5 × 7 s ≈ **35 streams**; the LLM quota must be ≥ 5 × 3,100 × 60 = 0.93 M input tokens/min (we request 2 M TPM)."))
A(bullet("**Tokens.** Input per question = system prompt 500 + 6 chunks × 400 + question and history 200 = **3,100**; output = **300** on average (cap 400). "
         "Month: 270,000 × 3,100 = **837 M input**; 270,000 × 300 = **81 M output**. One-time embedding of 2.4 M chunks × 400 = ≈ 1 B tokens on the L4 (≈ 15 h)."))
A(bullet("**Storage.** PDFs: 85 % × 0.5 MB + 15 % × 8 MB ≈ 1.6 MB → 50,000 × 1.6 = 80 GB; keep 24 months of versions: 4,000 × 24 = 96,000 × 1.6 = 154 GB; total **≈ 250 GB**. "
         "Chunks: current 50,000 × 12 pages × 500 tokens / 400 × 1.1 ≈ 0.83 M; old versions 96,000 × 16.5 ≈ 1.58 M; **≈ 2.4 M chunks**. "
         "Index: 2.4 M × 2 KB (fp16 vector) = 4.9 GB, HNSW ×1.5 = 7.4 GB, text 4.8 GB, full-text index 2 GB → **≈ 20 GB**, fits in the 32 GB RAM of one database node."))
A(bullet("**Response time (p95).** gateway + ACL cache 40 ms + embed query 25 ms + hybrid search 80 ms + rerank 120 ms + LLM first token 1,000 ms + network 50 ms = **≈ 1.3 s** to first words (target 2.5 s). "
         "Generation: 400 tokens at ≥ 70 tokens/s = 5.7 s → **≈ 7.0 s** in total (target 8 s, margin 1 s)."))
A(table([
    ["Monthly cost item", "Working", "₹ / month"],
    ["LLM, mid-size model, India region", "837 M × $0.40/M + 81 M × $1.60/M = $334.8 + $129.6 = $464", "41,800"],
    ["Embedding + reranking GPU", "1 × L4 24 GB, $0.81/h × 730 h", "53,200"],
    ["Postgres + pgvector (primary + replica)", "2 × 4 vCPU/32 GB, $0.30/h × 730 h; 2 × 300 GB disk", "45,600"],
    ["Gateway / answer service", "2 × 4 vCPU/8 GB, $0.15/h × 730 h", "19,700"],
    ["S3 250 GB + OCR for changes (7,200 pages × $1.5/1,000)", "≈ $6 + $11", "1,500"],
    ["Logs/metrics, load balancer + WAF + data transfer, evaluation runs", "10,000 + 12,000 + 5,000", "27,000"],
    ["**Subtotal  /  +15 % contingency**", "188,800  ×  1.15", "**1,88,800  /  2,17,100**"],
], [3550, 4600, 1900]))
A(p("Headroom to the limit: ₹82,900 (28 %). A second GPU for high availability adds ₹53,200 → ₹2.70 L, still inside. One-time: OCR of 90,000 scanned pages ≈ $135 ≈ ₹12,000.", 17, after=20, before=20))

A(h("4. Testing and release gate"))
A(bullet("**Golden set:** 500 questions written by 3 policy owners (HR 200, travel 150, safety 150): 25 % Hindi/Hinglish, 100 across version changes with a stated date, 60 where the answer differs by grade/department, 40 unanswerable. "
         "Each has the expected answer, the source page and the correct version. Scored automatically (retrieval recall@10, citation match, version match) and by an LLM judge for faithfulness; the judge is checked on 100 human-labelled answers (Cohen’s κ ≥ 0.7)."))
A(bullet("**Security tests:** 1,000 generated queries from users of every grade/department pair, plus 100 prompt-injection PDFs; **0** forbidden chunks and **0** followed injections allowed."))
A(bullet("**Go-live rule for a new version (prompt, model, index or retriever change):** (a) every target R6–R9 met and no metric lower than the live version by more than 1 point; (b) load test at 10 req/s meets R1–R2; "
         "(c) shadow run on 5 % of real questions for 3 days, then canary 10 % → 50 % → 100 % over 4 days. **Automatic rollback** if p95 > 8 s for 5 min, error rate > 1 %, or thumbs-down > 8 % (baseline ≈ 4 %). "
         "Weekly, policy owners review 50 random answers; a failure rate above 5 % stops further releases."))

A(h("5. Risks and how we handle them"))
A(table([
    ["Risk", "Handling"],
    ["Wrong answer", "Answer only from retrieved text; citation with version required, otherwise refuse; reranker score < 0.3 → “not found, ask HR”; safety questions end with the owner’s contact; thumbs-down feed to weekly review; stale-index alarm if a file changed > 24 h ago is not indexed."],
    ["Prompt injection", "Policy text is treated as data in a delimited block; assistant has no tools and cannot take actions, so the worst case is a wrong sentence; ingestion flags text such as “ignore previous instructions”; output scanned for links/e-mails not in the sources; 100 injection PDFs in the release test."],
    ["Personal data", "Policies hold little personal data. Queries are logged with a hashed employee id, Aadhaar/PAN/phone masked before logging and before the LLM, kept 90 days; LLM contract with zero retention and no training; DPDP Act 2023 notice; user can request deletion."],
    ["Outages", "SLO 99.5 % (≤ 3.6 h/month). LLM down or slow (> 3 s to first token): switch to a second deployment in another India region, else show the top 3 passages with citations (no generation). Postgres replica promoted in < 5 min (RTO), nightly backups to Hyderabad, RPO 24 h; GPU down: BM25-only search."],
], [1500, 8550], size=SMALL))

A(h("6. Plan – first 6 weeks (3 people: A backend/infra, B ML/retrieval, C data/QA)"))
A(table([
    ["Week", "Work and exit check"],
    ["1", "Sign requirements R1–R9; ACL matrix (grade × department) from HR; India cloud accounts, infrastructure as code, SSO test; collect 2,000 sample PDFs; start golden set (100 Q). **Check:** hello-world answer behind SSO."],
    ["2", "Ingestion: text extract, Hindi OCR bake-off on 200 pages (need character accuracy ≥ 95 %), chunking, version model. **Check:** 5,000 files indexed with metadata."],
    ["3", "Hybrid search + reranker + ACL/date filter in SQL; first LLM prompt with citations. **Check:** recall@10 ≥ 85 % on 200 Q; ACL test 0 leaks on 200 queries."],
    ["4", "Streaming UI with date picker and Teams bot; backfill all 50,000 files; golden set complete (500 Q). **Check:** full corpus searchable."],
    ["5", "Evaluation gates, red-team and injection tests, 10 req/s load test, dashboards and alerts, cost report. **Check:** R1–R9 all green or fixed."],
    ["6", "Pilot with 150 users at 3 sites (shadow, then canary), fix top-10 issues, runbook and hand-over. **Check:** go/no-go meeting with the gate in section 4."],
], [700, 9350]))

A(h("7. One key decision: where does the answer-writing model run?"))
A(p("**Situation.** The model reads ≈ 3,100 tokens and writes ≈ 300 for each of 270,000 questions a month. Data must stay in India, the full answer must arrive in 8 s, the whole system must cost ≤ ₹3 L, and the team has 3 people and no GPU-operations specialist. "
    "**Option A – managed mid-size model, India region:** ₹41,800 / month, ≈ 70 tokens/s, no operations work; the vendor sees the text of the 6 chunks. "
    "**Option B – self-host an open model (e.g. Qwen3-30B-A3B) on 2 × L40S GPUs in an Indian cloud:** ≈ ₹1.3–1.5 L / month plus about 0.3 of an engineer, full control, nothing leaves our network. "
    "**Option C – large managed model:** 837 M × $2/M + 81 M × $8/M = $2,322 ≈ ₹2.09 L / month, best reasoning but 5× the cost of A and almost the whole budget. "
    "**Choice: A**, because retrieval already gives the model the facts, the task is reading and citing, and A leaves ₹83,000 for the GPU, database and growth. "
    "**What it costs us:** we depend on one vendor’s quota, price and uptime (mitigation: second region + passage-only fallback, and the prompt is portable so we can move to B in about 2 weeks if the price rises by more than 50 % or the contract cannot guarantee zero retention); "
    "the policy text leaves our network (still in India, under contract); and the model is a little weaker than C on hard multi-document questions, which we accept by refusing when unsure.", after=0))

sect = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="720" w:right="850" w:bottom="680" w:left="850" w:header="400" w:footer="400" w:gutter="0"/></w:sectPr>')
document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body>" + "".join(body) + sect + "</w:body></w:document>")
styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
          f'<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/><w:sz w:val="{BODY}"/><w:szCs w:val="{BODY}"/><w:lang w:val="en-IN"/></w:rPr></w:rPrDefault>'
          '<w:pPrDefault><w:pPr><w:spacing w:after="40" w:line="240" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
          '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style></w:styles>')
ctypes = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>')
rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
docrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
           '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>Section C - Brahmaputra Logistics policy assistant</dc:title><dc:creator>{NAME}</dc:creator></cp:coreProperties>')
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml", ctypes); z.writestr("_rels/.rels", rels); z.writestr("word/document.xml", document)
    z.writestr("word/styles.xml", styles); z.writestr("word/_rels/document.xml.rels", docrels); z.writestr("docProps/core.xml", core)
import re
words = len(re.findall(r"\w+", re.sub(r"<[^>]+>", " ", document)))
print("written", OUT, "words ~", words)
