#!/usr/bin/env python3
"""Count, check and export for the pick-contacts skill. The agent judges the roles; this script never does.

  prepare RESULTS --work DIR [--area A,B] [--only REGEX]   contact file -> DIR/people.json + DIR/roles_NNN.txt
  look --work DIR [--area A,B] [--words REGEX]             real titles that match, with counts
  guide LANG [LANG ...]                                    title levels and traps of a language
  build --work DIR [--max-per-company N] [--need none|email|phone|any]

Areas (--area) search with the words of 32 languages in references/titles.json: it, security, sales, marketing, hr,
finance, operations, legal, top. They only find candidates. --words and --only are regular expressions.

RESULTS: Contact Fox NDJSON, a JSON array, or a CSV with a title column. Standard library only, no network.
"""
import argparse
import csv
import json
import random
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

CHUNK = 250
TITLES = Path(__file__).resolve().parents[1] / "references" / "titles.json"
COLS = ["company", "website", "first_name", "last_name", "titles", "group", "reason", "email", "email_guessed",
        "phone", "description", "source"]
CSV_NAMES = {
    "company": ["company", "company name", "organization", "yritys"],
    "website": ["website", "url", "domain", "company website"],
    "first_name": ["first name", "firstname", "first", "etunimi"],
    "last_name": ["last name", "lastname", "last", "surname", "sukunimi"],
    "name": ["name", "full name", "contact name", "contact", "nimi"],
    "titles": ["titles", "title", "job title", "contact title", "titteli", "position", "role"],
    "team": ["groups", "group", "team", "department"],
    "description": ["descriptions", "description", "role description", "kuvaus"],
    "email": ["emails", "email", "e-mail", "sähköposti"],
    "email_guessed": ["email guessed", "guessed", "guessed email"],
    "phone": ["phone", "phones", "phone number", "phone numbers", "phonenumbers", "puhelin"],
    "source": ["sources", "source", "source url", "source link"],
}


def clean(x):
    return re.sub(r"\s+", " ", str(x or "").replace("|", "/")).strip()


# letters that Unicode does not split into a plain letter and an accent
PLAIN = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ð": "d", "ı": "i", "æ": "ae", "œ": "oe", "þ": "th"})
# a letter or digit, but not Japanese, Chinese or Korean: there "CFO" can stand next to other text without a space
LETTER = r"[^\W\u1100-\u11ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]"


def fold(s):
    """Lower case without accents, so "Direção" and "DIRECAO" are the same."""
    s = unicodedata.normalize("NFD", str(s).casefold()).translate(PLAIN)
    return "".join(c for c in s if not unicodedata.combining(c))


def matcher(area, words):
    """A test for one text: does it hold a word of these areas (any language) or match the regular expression?"""
    rx = re.compile(words, re.I) if words else None
    if not area:
        return (lambda t: bool(rx.search(t))) if rx else None
    langs, parts = json.loads(TITLES.read_text(encoding="utf-8")), set()
    for a in area.lower().replace(" ", "").split(","):
        found = [w for g in langs.values() for w in g["words"].get(a, [])]
        if not found:
            sys.exit(f"Unknown area {a}. Use: {', '.join(langs['en']['words'])}")
        # "=word" is a whole word, "stem" can stand anywhere in the title
        parts |= {rf"(?<!{LETTER}){re.escape(fold(w[1:]))}(?!{LETTER})" if w[0] == "=" else re.escape(fold(w)) for w in found}
    ax = re.compile("|".join(sorted(parts)))
    return lambda t: bool(ax.search(fold(t)) or (rx and rx.search(t)))


def guide(a):
    langs = json.loads(TITLES.read_text(encoding="utf-8"))
    for code in a.lang:
        g = langs.get(code.lower())
        if not g:
            print(f"No guide for {code}. Judge with your own knowledge. Guides: {', '.join(langs)}")
            continue
        print(f"## {g['name']}")
        for level, names in g["levels"].items():
            print(f"{level}: {', '.join(names)}")
        print("Traps:\n- " + "\n- ".join(g["traps"]))
    print("\nIn every language: project, product and account managers lead no department, even when the word stands "
          "under \"manager\". Board chairs and board members do not run the daily work.")


def from_json(row):
    comp, site = row.get("company") or {}, (row.get("websites") or [{}])[0]
    base = {"company": clean(comp.get("name")), "website": clean((site.get("link") or {}).get("url"))}
    people = []
    for c in row.get("contacts") or []:
        titles = [clean(t.get("name")) + (f" ({clean(', '.join(map(str, t['details'])))})" if t.get("details") else "")
                  for t in c.get("titles") or [] if t.get("name")]
        # an address found on the website goes before a guessed one
        mails = sorted((e for e in c.get("emails") or [] if e.get("text") and not e.get("isTemplate")),
                       key=lambda e: {False: 0, None: 1}.get(e.get("guessed"), 2))
        mail = mails[0] if mails else {}
        phones = [clean(p.get("text") or p.get("number")) for p in c.get("phoneNumbers") or []]
        name = c.get("name") or {}
        people.append({**base, "first_name": clean(name.get("first")), "last_name": clean(name.get("last")),
                       "titles": "; ".join(titles), "team": "; ".join(clean(g.get("name")) for g in c.get("groups") or []),
                       "description": " ".join(clean(d.get("text")) for d in c.get("descriptions") or []),
                       "email": clean(mail.get("text")),
                       "email_guessed": {True: "yes", False: "no"}.get(mail.get("guessed"), "unknown") if mail else "",
                       "phone": next((p for p in phones if p), ""),
                       "source": clean(((c.get("sources") or [{}])[0] or {}).get("url"))})
    return base, people


def from_csv(text):
    try:
        dialect = csv.Sniffer().sniff(text.split("\n", 1)[0], ",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = csv.DictReader(text.splitlines(keepends=True), delimiter=dialect.delimiter)
    heads = {re.sub(r"[_\s]+", " ", h or "").strip().lower(): h for h in rows.fieldnames or []}
    col = {k: next((heads[n] for n in names if n in heads), None) for k, names in CSV_NAMES.items()}
    if not col["titles"] or not col["company"]:
        sys.exit(f"The CSV needs a company column and a title column. Found: {', '.join(rows.fieldnames or [])}")
    for r in rows:
        p = {k: clean(r.get(h)) if h else "" for k, h in col.items()}
        name = p.pop("name")
        if not p["first_name"] and not p["last_name"]:
            p["first_name"], _, p["last_name"] = name.partition(" ")
        g = p["email_guessed"].lower()
        p["email_guessed"] = "" if not p["email"] else "yes" if g in ("yes", "true", "1") else "no" if g in ("no", "false", "0") else "unknown"
        yield p


def load(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    companies, people = {}, []
    if text.lstrip()[:1] in ("{", "["):
        try:
            data = json.loads(text)
            data = data if isinstance(data, list) else [data]
        except json.JSONDecodeError:
            data = [json.loads(x) for x in text.split("\n") if x.strip()]  # not splitlines: U+2028 can be inside a text
        for row in data:
            base, ps = from_json(row)
            companies[(base["company"], base["website"])] = None
            people += ps
    else:
        people = list(from_csv(text))
        companies = {(p["company"], p["website"]): None for p in people}
    return list(companies), people


def prepare(a):
    work = Path(a.work)
    if list(work.glob("roles_*.txt")):
        sys.exit(f"{work} already has a prepared list. Use a new --work folder.")
    companies, people = load(a.results)
    only = matcher(a.area, a.only)
    roles, seen, left_out, n = [], {}, [], Counter()
    for p in people:
        p["role"] = None
        if not (p["titles"] or p["description"]):
            n["no_role_text"] += 1
            continue
        if only and not only(" ".join((p["titles"], p["team"], p["description"]))):
            n["left_out"] += 1
            left_out.append(p)
            continue
        # the same title can be another job in another company, so a role is never shared between companies
        key = (p["company"], p["website"], p["titles"].lower(), p["team"].lower(), p["description"])
        if key not in seen:
            seen[key] = len(roles) + 1
            roles.append({**p, "count": 0})
        p["role"] = seen[key]
        roles[seen[key] - 1]["count"] += 1
        n["to_read"] += 1
    assert sum(n.values()) == len(people), "people lost in prepare"
    work.mkdir(parents=True, exist_ok=True)
    files = 0
    for i in range(0, len(roles), CHUNK):
        files += 1
        lines = [" | ".join((str(i + j + 1), str(r["count"]), r["company"], r["titles"], r["team"], r["description"][:600]))
                 for j, r in enumerate(roles[i:i + CHUNK])]
        (work / f"roles_{files:03d}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (work / "people.json").write_text(json.dumps({"companies": companies, "people": people, "roles": len(roles)}, ensure_ascii=False), encoding="utf-8")
    print(f"companies {len(companies)}, people {len(people)}: to read {n['to_read']}, no title or description "
          f"{n['no_role_text']}, left out by --area or --only {n['left_out']}")
    print(f"different roles {len(roles)} in {files} role files")
    if left_out:
        print("Random roles that were left out. Read them; widen the words if one belongs in:")
        for p in random.Random(1).sample(left_out, min(40, len(left_out))):
            print(" -", p["titles"] or "(no title)", "/", p["description"][:150])


def look(a):
    data = json.loads((Path(a.work) / "people.json").read_text(encoding="utf-8"))
    hit = matcher(a.area, a.words)
    if not hit:
        sys.exit("Give --area, --words or both.")
    hits, people, desc = Counter(), 0, 0
    for p in data["people"]:
        names = {t for t in re.sub(r" \([^()]*\)", "", p["titles"]).split("; ") if hit(t)}  # without the details
        hits.update(names)
        people += bool(names)
        desc += not names and hit(p["titles"] + " " + p["description"])
    print(f"{people} people, {len(hits)} different titles match. {desc} more match only in the details or description.")
    for t, k in hits.most_common(a.top):
        print(f"{k:5d}  {t}")


def read_picks(work, total):
    picks, problems = {}, []
    for k, first in enumerate(range(1, total + 1, CHUNK), 1):
        last, f = min(first + CHUNK - 1, total), work / f"picks_{k:03d}.txt"
        if not f.exists():
            problems.append(f"{f.name} is missing")
            continue
        lines = [x.strip() for x in f.read_text(encoding="utf-8").split("\n") if x.strip()]
        if not lines or lines[-1] != f"DONE {last - first + 1}":
            problems.append(f"{f.name}: the last line must be DONE {last - first + 1}")
        for line in lines:
            if line.startswith("DONE"):
                continue
            m = re.fullmatch(r"(\d+)\s*\|\s*([1-9F?])\s*\|\s*(\S.*)", line)
            if not m or not first <= int(m[1]) <= last or int(m[1]) in picks:
                problems.append(f"{f.name}: wrong line (form, id not in this file, or id twice): {line[:80]}")
            else:
                picks[int(m[1])] = (m[2], m[3])
    if problems:
        sys.exit("Not built:\n" + "\n".join(problems[:30]))
    return picks


def safe(v):
    """A cell that a spreadsheet would run as a formula gets a leading apostrophe. Phone numbers stay as they are."""
    v = str(v)
    return "'" + v if v[:1] in ("=", "@", "+", "-") and not re.fullmatch(r"[+-]?[\d\s()./-]+", v) else v


def write(path, cols, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as h:
        w = csv.writer(h)
        w.writerow(cols)
        w.writerows([safe(r.get(c, "")) for c in cols] for r in rows)


def build(a):
    work = Path(a.work)
    data = json.loads((work / "people.json").read_text(encoding="utf-8"))
    picks = read_picks(work, data["roles"])
    by, maybe, more, n = defaultdict(list), [], [], Counter()
    for p in data["people"]:
        if p["role"] not in picks:
            n["not chosen"] += 1
            continue
        p["group"], p["reason"] = picks[p["role"]]
        found = p["email"] and p["email_guessed"] != "yes"
        if p["group"] == "?":
            n["maybe"] += 1
            maybe.append(p)
        elif not {"none": True, "email": found, "phone": p["phone"], "any": found or p["phone"]}[a.need]:
            n["chosen role, but no " + {"any": "email or phone"}.get(a.need, a.need)] += 1
            more.append(p)
        else:
            by[(p["company"], p["website"])].append(p)
    out = []
    for ps in by.values():
        real = [p for p in ps if p["group"] != "F"]
        n["fallback not needed"] += len(ps) - len(real) if real else 0
        ps = sorted(real or ps, key=lambda p: (p["group"], not p["email"] or p["email_guessed"] == "yes", not p["phone"]))
        keep = ps[:a.max_per_company] if a.max_per_company else ps
        n["over the limit per company"] += len(ps) - len(keep)
        out += keep
        more += ps[len(keep):]
    assert len(out) + sum(n.values()) == len(data["people"]), "people lost in build"
    have = {(p["company"], p["website"]) for p in out}
    unsure = {(p["company"], p["website"]) for p in maybe}
    none = [{"company": c, "website": w, "has_maybe": "yes" if (c, w) in unsure else "no"}
            for c, w in map(tuple, data["companies"]) if (c, w) not in have]
    write(work / "shortlist.csv", COLS, out)
    write(work / "maybe.csv", COLS, maybe)
    write(work / "more.csv", COLS, more)
    write(work / "companies_without_pick.csv", ["company", "website", "has_maybe"], none)
    print(f"people {len(data['people'])} = shortlist {len(out)}" + "".join(f" + {k} {v}" for k, v in n.items() if v))
    print(f"companies {len(data['companies'])} = with a pick {len(have)} + without {len(none)}")
    print("groups:", dict(sorted(Counter(p["group"] for p in out).items())))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a Windows console can refuse non-Latin titles
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("prepare")
    s.add_argument("results")
    s.add_argument("--only")
    s.add_argument("--area")
    s.set_defaults(fn=prepare)
    s2 = sub.add_parser("look")
    s2.add_argument("--words")
    s2.add_argument("--area")
    s2.add_argument("--top", type=int, default=60)
    s2.set_defaults(fn=look)
    s3 = sub.add_parser("build")
    s3.add_argument("--max-per-company", type=int, default=0)
    s3.add_argument("--need", choices=["none", "email", "phone", "any"], default="none")
    s3.set_defaults(fn=build)
    s4 = sub.add_parser("guide")
    s4.add_argument("lang", nargs="+")
    s4.set_defaults(fn=guide)
    for x in (s, s2, s3):
        x.add_argument("--work", required=True)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
