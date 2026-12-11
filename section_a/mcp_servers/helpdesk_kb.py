"""MCP server: helpdesk_kb  (kb_search, kb_get_article). Reads KB-*.md from DOCS_DIR on every call."""
import math, os, re
from pathlib import Path
from mcp.server.mcpserver import MCPServer
from mcp_servers.common import maybe_fault

mcp = MCPServer("helpdesk_kb")
STOP = set("a an the is are was were be to of in on for and or my me i we you it this that with at by from as not no do does did can "
           "please hai hain ka ki ke ko se me mein mera meri aur ya to nahi tha thi the kya kar karein".split())


def _tok(s):
    return [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 1]


def _docs():
    folder = Path(os.environ.get("DOCS_DIR", ""))
    if not folder.is_dir():
        raise RuntimeError(f"DOCS_DIR not set or not a folder: {folder}")
    out = {}
    for f in sorted(folder.glob("KB-*.md")):
        text = f.read_text(encoding="utf-8", errors="replace")
        title = next((l.lstrip("# ").strip() for l in text.splitlines() if l.strip()), f.stem)
        out[f.stem] = dict(article_id=f.stem, title=title, text=text)
    return out


@mcp.tool()
def kb_search(query: str, top_k: int = 3) -> dict:
    """Search help articles (English and Hinglish) with BM25. Returns the best matches (article_id, title, score, snippet).
    An empty 'results' list means nothing relevant exists. Use words from the customer's problem, e.g. 'damaged milk refund'."""
    maybe_fault("kb_search")
    docs = _docs()
    toks = {k: _tok(d["text"] + " " + d["title"]) for k, d in docs.items()}
    n = len(docs)
    avg = sum(len(t) for t in toks.values()) / max(n, 1)
    df = {}
    for t in toks.values():
        for w in set(t):
            df[w] = df.get(w, 0) + 1
    q = _tok(query)
    scored = []
    for k, t in toks.items():
        score = 0.0
        for w in set(q):
            f = t.count(w)
            if f:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                score += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(t) / avg))
        if score > 0:
            scored.append((score, k))
    scored.sort(reverse=True)
    res = []
    for s, k in scored[:max(1, min(top_k, 8))]:
        body = docs[k]["text"].split("\n", 2)[-1].strip().replace("\n", " ")
        res.append(dict(article_id=k, title=docs[k]["title"], score=round(s, 2), snippet=body[:220]))
    return dict(query=query, results=res)


@mcp.tool()
def kb_get_article(article_id: str) -> dict:
    """Return the full text of one help article, e.g. article_id='KB-004'."""
    maybe_fault("kb_get_article")
    d = _docs().get(article_id.strip().upper())
    return dict(found=True, **{k: d[k] for k in ("article_id", "title", "text")}) if d else dict(found=False, article_id=article_id)


if __name__ == "__main__":
    mcp.run(transport="stdio")
