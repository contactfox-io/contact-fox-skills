#!/usr/bin/env python3
"""Helper of the find-responsibilities skill: read the page around each person, check the model's quotes, export
what each person is responsible for and what they decide on.

  prepare RESULTS --work DIR            read Contact Fox results (NDJSON, JSON) or a CSV of people
  fetch --work DIR [--pages-jsonl F]    get the source pages once each (or read them from F: lines {"url","text"})
  windows --work DIR [--per 30]         write windows_NNN.txt: for each person the page title and the text around the name
  check --work DIR                      read duties_NNN.jsonl (written by the model), keep lines whose evidence is on the page,
                                        and the decision line of each person
  export --work DIR --out FILE.csv      one row per person and area (+ people with none), with the decision columns

Python 3.9+, standard library only, no API key. The model reads the windows and writes the duties; this script never
decides what a person is responsible for.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import ipaddress
import socket
import urllib.parse
import urllib.robotparser
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

BLOCK = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "header", "footer",
         "td", "th", "dt", "dd", "figcaption", "address", "blockquote", "title"}
FOLD = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                      "\u00a0": " ", "\u2026": "..."})


def safe_url(u: str) -> bool:
    """Only http(s) to a public address (no file:, no localhost, no private or link-local networks)."""
    try:
        pu = urllib.parse.urlparse(u)
        if pu.scheme not in ("http", "https") or not pu.hostname:
            return False
        for info in socket.getaddrinfo(pu.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except (ValueError, OSError):
        return False


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not safe_url(newurl):
            raise urllib.error.URLError(f"redirect to a non-public address refused: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(_SafeRedirect)
UA = "find-responsibilities/1.0 (reads one public page per listed person)"


def cell(v: str) -> str:
    """CSV cell safe to open in Excel: text that starts with = + - @ is not run as a formula."""
    v = str(v or "")
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def fold(s: str) -> str:
    """Compare text: NFC, curly quotes and dashes made plain, case-free, spaces folded."""
    s = unicodedata.normalize("NFC", s or "").translate(FOLD).casefold()
    return re.sub(r"\s+", " ", s).strip()


def bare(s: str) -> str:
    """Name match: also without accents (Sirén = Siren)."""
    return "".join(c for c in unicodedata.normalize("NFD", fold(s)) if not unicodedata.combining(c))


# ---------- read the results ----------

def _first(d: dict, *names: str) -> str:
    low = {str(k).lower().strip().replace(" ", "_"): v for k, v in d.items()}
    for n in names:
        v = low.get(n)
        if v not in (None, ""):
            return str(v)
    return ""


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    errors = []
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError as e:
            errors.append(f"{enc}: {e.reason}")
    print(f"{path.name}: read as latin-1 ({'; '.join(errors)})", file=sys.stderr)
    return raw.decode("latin-1")


def _urls(v) -> list[str]:
    out = []
    for s in v or []:
        u = s.get("url") if isinstance(s, dict) else s
        if isinstance(u, str) and u.startswith(("http://", "https://")) and "\n" not in u and u not in out:
            out.append(u)
    return out


def _one_line(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()


def load(path: Path) -> list[dict]:
    text = read_text(path)
    people: list[dict] = []
    if path.suffix.lower() == ".csv":
        try:
            dialect = csv.Sniffer().sniff(text[:5000], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        for r in csv.DictReader(io.StringIO(text, newline=""), dialect=dialect):
            name = _first(r, "name", "full_name", "contact_name")
            first, last = _first(r, "first_name", "firstname", "first"), _first(r, "last_name", "lastname", "last")
            if not (first or last) and name:
                if "," in name:
                    last, _, first = name.partition(",")
                else:
                    first, _, last = name.rpartition(" ")
                first, last = first.strip(), last.strip()
            urls = re.split(r"[\s,;|]+", _first(r, "source_urls", "source_url", "sources", "source", "url"))
            people.append({"company": _first(r, "company", "company_name", "organization"), "first": first,
                           "last": last, "title": _first(r, "title", "job_title", "contact_title"),
                           "description": _first(r, "description", "role_description", "details"),
                           "urls": _urls(urls)})
        return [{k: (_one_line(v) if isinstance(v, str) else v) for k, v in p.items()} for p in people]
    try:
        recs = json.loads(text)
    except json.JSONDecodeError:  # NDJSON (also when the file is named .json)
        recs, bad = [], 0
        for x in text.splitlines():
            if x.strip():
                try:
                    recs.append(json.loads(x))
                except json.JSONDecodeError:
                    bad += 1
        if bad:
            print(f"lines that are not JSON, skipped: {bad}", file=sys.stderr)
    if isinstance(recs, dict):
        recs = recs.get("results") or recs.get("companies") or [recs]
    for rec in recs:
        if not isinstance(rec, dict):
            continue
        comp = rec.get("company")
        comp = comp.get("name", "") if isinstance(comp, dict) else (comp or "")
        for c in rec.get("contacts") or []:
            if not isinstance(c, dict):
                continue
            nm = c.get("name") or {}
            if isinstance(nm, str):
                f_, _, l_ = nm.rpartition(" ")
                nm = {"first": f_, "last": l_}
            titles = [t for t in (c.get("titles") or []) if isinstance(t, dict)]
            det = [str(d) for t in titles for d in (t.get("details") or [])]
            people.append({"company": _one_line(comp), "first": _one_line(nm.get("first")), "last": _one_line(nm.get("last")),
                           "title": _one_line(" / ".join(str(t.get("name", "")) for t in titles if t.get("name"))),
                           "description": _one_line(" ".join(x for x in [str(c.get("description") or ""), *det] if x)),
                           "urls": _urls(c.get("sources"))})
    return people


def cmd_prepare(a) -> None:
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    if list(work.glob("duties_*.jsonl")) or (work / "checked.json").exists():
        sys.exit(f"{work} already has duties from an earlier list: use a new --work folder")
    allp = load(Path(a.results))
    people = [p for p in allp if p["first"] or p["last"]]
    if len(people) < len(allp):
        print(f"people with no name, left out: {len(allp) - len(people)}")
    for i, p in enumerate(people, 1):
        p["id"] = f"p{i:04d}"
    (work / "people.json").write_text(json.dumps(people, ensure_ascii=False, indent=0), encoding="utf-8")
    urls = {u for p in people for u in p["urls"][: a.max_pages]}
    print(f"people {len(people)}, companies {len({p['company'] for p in people})}, people with a source page "
          f"{sum(bool(p['urls']) for p in people)}, pages to read {len(urls)}")


# ---------- pages ----------

class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip += 1
        elif tag in BLOCK:
            self.out.append("\n")
        else:
            self.out.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK:
            self.out.append("\n")
        else:
            self.out.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_text(raw: str) -> str:
    p = _Text()
    p.feed(raw)
    p.close()
    lines = (re.sub(r"[ \t\r\f\v]+", " ", x).strip() for x in "".join(p.out).split("\n"))
    return "\n".join(x for x in lines if x)


def page_file(work: Path, url: str) -> Path:
    return work / "pages" / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".txt")


def cmd_fetch(a) -> None:
    work = Path(a.work)
    (work / "pages").mkdir(exist_ok=True)
    people = json.loads((work / "people.json").read_text(encoding="utf-8"))
    urls = sorted({u for p in people for u in p["urls"][: a.max_pages]})
    local = {}
    if a.pages_jsonl:
        for line in Path(a.pages_jsonl).read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                local[r["url"].rstrip("/")] = r["text"]
    got = miss = 0
    robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
    dead: set[str] = set()
    for u in urls:
        fp = page_file(work, u)
        if fp.exists():
            got += 1
            continue
        if a.pages_jsonl:
            t = local.get(u.rstrip("/"))
        else:
            t = fetch_one(u, robots, dead, a.delay)
        if t:
            fp.write_text(u + "\n" + t, encoding="utf-8")
            got += 1
        else:
            miss += 1
    print(f"pages {len(urls)}: read {got}, not read {miss}")


def fetch_one(u: str, robots: dict, dead: set, delay: float) -> str | None:
    host = urllib.parse.urlparse(u).netloc
    if host in dead or "linkedin.com" in host or not safe_url(u):
        return None
    if host not in robots:
        rp = urllib.robotparser.RobotFileParser(f"{urllib.parse.urlparse(u).scheme}://{host}/robots.txt")
        try:
            rp.read()
        except Exception:  # noqa: BLE001 - unreadable robots.txt: treated as no rules
            rp = None
        robots[host] = rp
    if robots[host] is not None and not robots[host].can_fetch(UA, u):
        print(f"  robots.txt says no: {u}", file=sys.stderr)
        return None
    try:
        with OPENER.open(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=20) as r:
            ctype = r.headers.get_content_type()
            if ctype not in ("text/html", "text/plain", "application/xhtml+xml"):
                print(f"  not a web page ({ctype}): {u}", file=sys.stderr)
                return None
            raw = r.read(3_000_000)
            cs = r.headers.get_content_charset()
        if not cs:
            m = re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', raw[:4000], re.I)
            cs = m.group(1).decode() if m else "utf-8"
        try:
            text = raw.decode(cs, "replace")
        except LookupError:
            text = raw.decode("utf-8", "replace")
        return html_text(text) if ctype != "text/plain" else text
    except urllib.error.HTTPError as e:
        print(f"  not read: {u} (HTTP {e.code})", file=sys.stderr)
        if e.code == 429:
            time.sleep(10)
        return None
    except Exception as e:  # noqa: BLE001 - one bad page must not stop the list; it is counted and named
        print(f"  not read: {u} ({type(e).__name__})", file=sys.stderr)
        if isinstance(e, (socket.timeout, TimeoutError, urllib.error.URLError)):
            dead.add(host)
        return None
    finally:
        time.sleep(delay)


def page_text(work: Path, url: str) -> str | None:
    fp = page_file(work, url)
    return fp.read_text(encoding="utf-8").split("\n", 1)[1] if fp.exists() else None


def name_lines(lines: list[str], first: str, last: str) -> list[int]:
    """Lines that hold the name: "First Last", "Last First" or "Last, First" (accents ignored)."""
    f, l_ = bare(first).replace("-", " "), bare(last).replace("-", " ")
    f1 = f.split(" ")[0] if f else ""
    pats = [f"{f} {l_}", f"{f1} {l_}", f"{l_} {f1}", f"{l_}, {f1}"] if f and l_ else [l_ or f]
    rx = re.compile("|".join(r"(?<!\w)" + re.escape(p) + r"(?!\w)" for p in dict.fromkeys(pats) if p))
    return [i for i, x in enumerate(lines) if rx.search(bare(x).replace("-", " "))]


def cmd_windows(a) -> None:
    work = Path(a.work)
    people = json.loads((work / "people.json").read_text(encoding="utf-8"))
    for old in work.glob("windows_*.txt"):
        old.unlink()
    parts, cur, no_text = [], [], 0
    for p in people:
        block = [f"### {p['id']} | {p['first']} {p['last']} | company: {p['company']} | title: {p['title'] or '-'}"]
        if p["description"]:
            block.append(f"description: {p['description']}")
        shown = 0
        for u in p["urls"][: a.max_pages]:
            t = page_text(work, u)
            if t is None:
                continue
            lines = [x.replace("###", "#") for x in t.split("\n")]
            hits = name_lines(lines, p["first"], p["last"])
            if not hits:
                continue
            keep = set(range(min(3, len(lines))))  # page title and first heading: the page subject
            for h in hits[:4]:
                keep |= set(range(max(0, h - a.before), min(len(lines), h + a.after + 1)))
            block.append(f"--- page {u}")
            prev = -1
            for i in sorted(keep):
                if prev >= 0 and i != prev + 1:
                    block.append("[...]")
                block.append(lines[i][:1200])
                prev = i
            shown += 1
        if not shown:
            block.append("(no source page with the name: judge from title and description only)")
            no_text += 1
        cur.append("\n".join(block))
        if len(cur) >= a.per:
            parts.append(cur)
            cur = []
    if cur:
        parts.append(cur)
    for n, part in enumerate(parts, 1):
        (work / f"windows_{n:03d}.txt").write_text("\n\n".join(part) + "\n", encoding="utf-8")
    print(f"windows files {len(parts)} ({a.per} people each), people with no page text {no_text} of {len(people)}")


# ---------- check and export ----------

AREAS = ("it", "finance", "hr", "marketing", "sales", "facilities", "purchasing", "production", "other")


def decision_of(r: dict) -> dict | None:
    """A decision line {"id", "company_leader", "decides": [{"area", "what"}], "influences": [...]} -> clean dict, or None."""
    if not isinstance(r.get("decides") or [], list) or not isinstance(r.get("influences") or [], list):
        return None
    def items(xs):
        out = []
        for x in xs or []:
            a = str(x.get("area", "") if isinstance(x, dict) else x).strip().lower()
            if a in AREAS:
                out.append({"area": a, "what": _one_line(x.get("what", "")) if isinstance(x, dict) else ""})
        return out
    return {"company_leader": r.get("company_leader") is True, "decides": items(r.get("decides")),
            "influences": items(r.get("influences"))}


def decision_cells(d: dict | None) -> tuple[str, str]:
    """('company leader; decides: finance (payroll); influences: it', 'leader;decides:finance;influences:it')"""
    if not d:
        return "", ""
    def part(xs):
        return ", ".join(f"{x['area']} ({x['what']})" if x["what"] else x["area"] for x in xs)
    text = (["company leader"] if d["company_leader"] else []) + [f"{k}: {part(d[k])}" for k in ("decides", "influences") if d[k]]
    keys = (["leader"] if d["company_leader"] else []) + [f"{k}:{x['area']}" for k in ("decides", "influences") for x in d[k]]
    return "; ".join(text), ";".join(dict.fromkeys(keys))

def cmd_check(a) -> None:
    work = Path(a.work)
    people = {p["id"]: p for p in json.loads((work / "people.json").read_text(encoding="utf-8"))}
    kept, dropped, bad, decisions = [], [], 0, {}
    wins = {f.stem.split("_")[1] for f in work.glob("windows_*.txt")}
    done = {f.stem.split("_")[1] for f in work.glob("duties_*.jsonl")}
    if wins - done:
        print(f"WARNING: windows files with no duties file (not read yet?): {sorted(wins - done)}")
    pages: dict[str, str] = {}
    for fp in sorted(work.glob("duties_*.jsonl")):
        for line in fp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            if not isinstance(r, dict):
                bad += 1
                continue
            if r.get("none"):
                continue
            if "decides" in r or "influences" in r or "company_leader" in r:  # the person's decision line
                d = decision_of(r) if r.get("id") in people else None
                if d is None:
                    bad += 1
                else:
                    decisions[r["id"]] = d
                continue
            p = people.get(r.get("id"))
            if p is None or not r.get("area") or r.get("kind") not in ("owns", "contact_for", "works_on"):
                bad += 1
                continue
            if r.get("url") and r["url"] not in p["urls"]:
                r["url"] = ""  # a url the person was not found on is not shown
            ev = fold(r.get("evidence", ""))
            for u in p["urls"][: a.max_pages]:
                if u not in pages:
                    pages[u] = fold(page_text(work, u) or "")
            hay = [fold(p["title"]), fold(p["description"])] + [pages[u] for u in p["urls"][: a.max_pages]]
            ok = len(ev) >= 6 and ev != fold(p["title"]) and any(ev in h for h in hay)
            (kept if ok else dropped).append(r)
    (work / "checked.json").write_text(json.dumps(kept, ensure_ascii=False, indent=0), encoding="utf-8")
    (work / "dropped.json").write_text(json.dumps(dropped, ensure_ascii=False, indent=0), encoding="utf-8")
    (work / "decisions.json").write_text(json.dumps(decisions, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"duties kept {len(kept)}, dropped (evidence not on the page) {len(dropped)}, unreadable lines {bad}; "
          f"people with a duty {len({r['id'] for r in kept})} of {len(people)}; decision lines {len(decisions)} "
          f"(people with none: {len(people) - len(decisions)})")


def cmd_export(a) -> None:
    work = Path(a.work)
    people = json.loads((work / "people.json").read_text(encoding="utf-8"))
    if not (work / "checked.json").exists():
        sys.exit("run `check` first")
    duties = json.loads((work / "checked.json").read_text(encoding="utf-8"))
    by: dict[str, list[dict]] = {}
    for d in duties:
        by.setdefault(d["id"], []).append(d)
    dec_file = work / "decisions.json"
    decisions = json.loads(dec_file.read_text(encoding="utf-8")) if dec_file.exists() else {}
    cols = ["company", "first_name", "last_name", "title", "decision_maker_for", "decision_areas", "responsible_for", "kind",
            "title_shows_it", "evidence", "page"]
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, quoting=csv.QUOTE_ALL)
        w.writerow(cols)
        for p in people:
            dm, da = decision_cells(decisions.get(p["id"]))
            for d in by.get(p["id"], [{}]):
                w.writerow([cell(x) for x in (p["company"], p["first"], p["last"], p["title"], dm, da, d.get("area", ""),
                                              d.get("kind", ""), d.get("title_shows", ""), d.get("evidence", ""),
                                              d.get("url", ""))])
    print(f"wrote {a.out}: {len(people)} people, {len(duties)} duties")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "fetch", "windows", "check", "export"):
        s = sp.add_parser(name)
        s.add_argument("--work", required=True)
        s.add_argument("--max-pages", type=int, default=3, help="source pages read per person")
        if name == "prepare":
            s.add_argument("results")
        if name == "fetch":
            s.add_argument("--pages-jsonl", help="pages already at hand, lines {\"url\", \"text\"}: no network")
            s.add_argument("--delay", type=float, default=0.5)
        if name == "windows":
            s.add_argument("--per", type=int, default=30)
            s.add_argument("--before", type=int, default=20, help="lines before the name (headings above a contact block)")
            s.add_argument("--after", type=int, default=8)
        if name == "export":
            s.add_argument("--out", required=True)
    a = ap.parse_args()
    {"prepare": cmd_prepare, "fetch": cmd_fetch, "windows": cmd_windows, "check": cmd_check, "export": cmd_export}[a.cmd](a)


if __name__ == "__main__":
    main()
