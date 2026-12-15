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
# column names of contact exports (CRM, sales tools, spreadsheets) in many languages, compared without case and accents
CSV_NAMES = {
    "company": ["company", "company name", "company name for emails", "account", "account name", "organization",
                "organisation", "organization name", "employer", "business", "business name",
                "firma", "firmenname", "unternehmen", "entreprise", "societe", "raison sociale", "nom de l entreprise",
                "empresa", "compania", "razon social", "nome da empresa", "azienda", "societa", "ragione sociale",
                "bedrijf", "bedrijfsnaam", "organisatie", "foretag", "foretagsnamn", "bedrift", "virksomhed",
                "selskab", "yritys", "yrityksen nimi", "organisaatio", "fyrirtaeki", "ettevote", "uznemums", "imone",
                "spolka", "nazwa firmy", "firma nazwa", "spolecnost", "nazev firmy", "spolocnost", "podjetje",
                "tvrtka", "poduzece", "ceg", "cegnev", "vallalat", "companie", "firma name", "компания",
                "организация", "компанія", "організація", "фирма", "εταιρεια", "sirket", "firma adi", "kurum",
                "חברה", "שם החברה", "الشركة", "اسم الشركة", "会社名", "会社", "企業名", "所属", "公司", "公司名称",
                "公司名稱", "企业名称", "单位", "회사", "회사명", "기업명"],
    "website": ["website", "url", "domain", "company website", "company domain", "web", "site", "site web",
                "webseite", "sitio web", "pagina web", "kotisivu", "verkkosivu", "hemsida", "nettside", "hjemmeside",
                "strona www", "сайт", "網站", "网站", "ウェブサイト", "ホームページ", "웹사이트", "الموقع"],
    "first_name": ["first name", "firstname", "first", "given name", "forename", "vorname", "prenom", "nombre",
                   "nome", "primeiro nome", "voornaam", "fornamn", "fornavn", "etunimi", "imie", "jmeno", "meno", "ime",
                   "keresztnev", "prenume", "имя", "ім я", "ονομα", "ad", "isim", "שם פרטי", "الاسم الأول", "名",
                   "名字", "이름"],
    "last_name": ["last name", "lastname", "last", "surname", "family name", "nachname", "familienname", "nom",
                  "nom de famille", "apellido", "apellidos", "sobrenome", "cognome", "achternaam", "efternamn",
                  "etternavn", "efternavn", "sukunimi", "nazwisko", "prijmeni", "priezvisko", "priimek", "prezime",
                  "vezeteknev", "nume", "nume de familie", "фамилия", "прізвище", "επωνυμο", "soyad", "soyadi",
                  "שם משפחה", "اسم العائلة", "姓", "姓氏", "성"],
    "name": ["name", "full name", "contact name", "contact", "person", "nimi", "koko nimi", "vollstandiger name",
             "nom complet", "nombre completo", "nome completo", "naam", "namn", "navn", "imie i nazwisko",
             "jmeno a prijmeni", "nev", "nume complet", "фио", "имя и фамилия", "ім я та прізвище", "ονοματεπωνυμο",
             "ad soyad", "שם", "الاسم", "氏名", "名前", "姓名", "성명"],
    # most specific first: "Titel" in a German export and "Title" in some others hold "Dr." or "Mr", not the job
    "titles": ["job title", "contact title", "contact job title", "job titles", "titles", "position", "role", "job",
               "job role", "designation", "occupation", "titteli", "tehtava", "asema", "tehtavanimike", "nimike",
               "position titel", "berufsbezeichnung", "funktion", "stellung", "jobtitel", "fonction",
               "poste", "intitule de poste", "cargo", "puesto", "funcao", "ruolo", "qualifica",
               "posizione", "mansione", "functie", "functietitel", "rol", "befattning", "roll", "yrkestitel",
               "stilling", "stillingstittel", "starfsheiti", "ametikoht", "amats", "pareigos",
               "stanowisko", "pozice", "funkce", "pozicia", "funkcia", "delovno mesto", "funkcija", "radno mjesto",
               "beosztas", "pozicio", "titulus", "functia", "pozitie", "titlu", "должность", "позиция",
               "посада", "длъжност", "θεση", "ιδιοτητα", "unvan", "pozisyon", "gorev", "תפקיד", "תואר",
               "المسمى الوظيفي", "الوظيفة", "المنصب", "役職", "肩書", "肩書き", "職位", "职位", "职务", "職稱",
               "职称", "头衔", "직책", "직위", "직함", "title", "titel", "titre", "titulo", "tittel"],
    "team": ["groups", "group", "team", "department", "division", "unit", "abteilung", "bereich", "service",
             "departement", "departamento", "area", "reparto", "afdeling", "avdelning", "avdeling", "osasto",
             "tiimi", "yksikko", "dzial", "oddeleni", "osztaly", "отдел", "відділ", "departman", "מחלקה", "القسم",
             "部署", "部门", "部門", "부서"],
    "description": ["descriptions", "description", "role description", "bio", "about", "summary", "kuvaus",
                    "beschreibung", "descriptif", "descripcion", "descricao", "descrizione", "beschrijving",
                    "beskrivning", "beskrivelse", "opis", "popis", "leiras", "descriere", "описание", "опис",
                    "aciklama", "תיאור", "الوصف", "説明", "描述", "說明", "설명"],
    "email": ["emails", "email", "e mail", "mail", "email address", "e mail address", "work email",
              "sahkoposti", "e mail adresse", "courriel", "adresse e mail", "correo", "correo electronico",
              "e posta", "eposta", "e postadress", "e post", "epost", "e postadresse", "adres e mail", "почта",
              "электронная почта", "ел пошта", "ηλεκτρονικο ταχυδρομειο", "דוא ל", "البريد الإلكتروني",
              "メール", "メールアドレス", "邮箱", "電子郵件", "电子邮件", "이메일"],
    "email_guessed": ["email guessed", "guessed", "guessed email", "email status"],
    "phone": ["phone", "phones", "phone number", "phone numbers", "phonenumbers", "mobile", "mobile phone",
              "work phone", "direct phone", "telephone", "tel", "puhelin", "puhelinnumero", "matkapuhelin",
              "telefon", "telefonnummer", "mobil", "handy", "telephone portable", "portable", "telefono", "movil",
              "celular", "telemovel", "cellulare", "telefoon", "mobiel", "telefonnummer", "sima", "telefoni",
              "телефон", "τηλεφωνο", "טלפון", "الهاتف", "電話", "電話番号", "电话", "手机", "전화", "전화번호"],
    "source": ["sources", "source", "source url", "source link", "linkedin", "person linkedin url", "profile url",
               "quelle", "lahde", "fuente", "fonte", "bron", "kalla", "kilde", "zrodlo", "zdroj", "источник"],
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


def head_key(h):
    """Column name folded: lower case, no accents, no punctuation ("E-Mail-Adresse" -> "e mail adresse")."""
    h = "".join(c for c in unicodedata.normalize("NFD", str(h or "").casefold()) if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", " ", h.translate(PLAIN)).strip()


CSV_KEYS = {}  # folded column name -> field, filled on first use with head_key()


def from_table(header, body):
    """Rows of a CSV or XLSX: header names in many languages map to the fields of a person."""
    if not CSV_KEYS:
        for k, names in CSV_NAMES.items():
            for n in names:
                CSV_KEYS.setdefault(head_key(n), (k, len(CSV_KEYS)))
    col, rank = {}, {}
    for i, h in enumerate(header):
        k, r = CSV_KEYS.get(head_key(h), (None, 0))
        if k and r < rank.get(k, 10**9):  # the most specific name of a field wins, not the first column
            col[k], rank[k] = i, r
    for k, words in (("titles", ("title", "position", "role")), ("company", ("company", "organi"))):
        if k not in col:  # "Contact Job Title", "Current Company" ...
            col[k] = next((i for i, h in enumerate(header) if any(w in head_key(h) for w in words)), None)
            if col[k] is None:
                del col[k]
    if "titles" not in col or "company" not in col:
        sys.exit("The file needs a company column and a title column. Found: " + ", ".join(map(str, header)) +
                 "\nRename the two columns to company and title, then run prepare again.")
    for row in body:
        if not any(str(x).strip() for x in row):
            continue
        p = {k: clean(row[col[k]]) if k in col and col[k] < len(row) else "" for k in CSV_NAMES}
        name = p.pop("name")
        if not p["first_name"] and not p["last_name"]:
            if "," in name:  # "García López, Ana"
                p["last_name"], _, p["first_name"] = (x.strip() for x in name.partition(","))
            else:
                p["first_name"], _, p["last_name"] = name.partition(" ")
        g = p["email_guessed"].lower()
        p["email_guessed"] = ("" if not p["email"] else "yes" if g in ("yes", "true", "1", "guessed")
                              else "no" if g in ("no", "false", "0", "verified", "valid") else "unknown")
        yield p


def from_csv(text):
    first = text.split("\n", 1)[0]
    delim = max(",;\t|", key=first.count) if any(d in first for d in ",;\t|") else ","
    rows = list(csv.reader(text.splitlines(keepends=True), delimiter=delim))
    if not rows:
        sys.exit("The file is empty.")
    return from_table(rows[0], rows[1:])


def from_xlsx(path):
    """First sheet of an Excel file, with the standard library only."""
    import zipfile
    from xml.etree import ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        book = ET.fromstring(z.read("xl/workbook.xml"))
        rid = book.find("m:sheets/m:sheet", ns).get(rel)
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = next(r.get("Target") for r in rels if r.get("Id") == rid)
        target = target.lstrip("/") if target.startswith("/") else "xl/" + target
        sheet = ET.fromstring(z.read(target))
    table = []
    for r in sheet.iter("{%s}row" % ns["m"]):
        row = {}
        for c in r.findall("m:c", ns):
            col = 0
            for ch in re.match(r"[A-Z]+", c.get("r", "A")).group(0):
                col = col * 26 + ord(ch) - 64
            v, t = c.find("m:v", ns), c.get("t")
            if t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % ns["m"]))
            else:
                val = v.text if v is not None else ""
            row[col - 1] = val or ""
        table.append([row.get(i, "") for i in range(max(row) + 1)] if row else [])
    table = [r for r in table if any(str(x).strip() for x in r)]
    if not table:
        sys.exit("The first sheet of the Excel file is empty.")
    return from_table(table[0], table[1:])


# legacy code pages of spreadsheet exports, most common first; utf-8 and utf-16 are found before these
LEGACY = ["cp1252", "cp1250", "cp1251", "cp1257", "cp1253", "cp1254", "cp1255", "cp1256", "cp932", "gb18030",
          "big5", "cp949"]


def pairs(text):
    """Letter pairs that hold a non-ASCII letter: the part of a text that shows its code page."""
    out = []
    for w in re.findall(r"[^\W\d_]+", text.casefold()):
        out += [w[i:i + 2] for i in range(len(w) - 1) if not w[i:i + 2].isascii()]
    return out


_KNOWN = []


def known_pairs():
    """Letter pairs of the title words and trap notes of all 32 languages: real titles hold these, wrong letters do not."""
    if not _KNOWN:
        langs = json.loads(TITLES.read_text(encoding="utf-8"))
        text = " ".join(w.lstrip("=") for g in langs.values() for ws in list(g["words"].values()) + list(g["levels"].values()) for w in ws)
        text += " " + " ".join(t for g in langs.values() for t in g.get("traps", []))  # traps keep the accents
        found = set(pairs(text))
        extra = TITLES.parent / "letter_pairs.txt"  # real accented pairs of titles in 44 countries
        if extra.exists():
            for line in extra.read_text(encoding="utf-8").splitlines():
                if not line.startswith("#"):
                    found |= set(line.split())
        _KNOWN.append(found)
    return _KNOWN[0]


def decode(raw, encoding=None):
    """Text of a contact file and the code page used. Tries utf-8 and utf-16 first, then the code page that looks best."""
    if encoding:
        return raw.decode(encoding), encoding
    for bom, enc in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if raw.startswith(bom):
            return raw.decode(enc), enc
    if raw[:400].count(b"\x00") > 40:  # utf-16 without a mark
        enc = "utf-16-le" if raw[1:2] == b"\x00" else "utf-16-be"
        return raw.decode(enc, errors="replace"), enc
    failed = []  # code pages that cannot read the bytes at all
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError as err:
        failed.append(f"utf-8 at byte {err.start}")
    known, scores = known_pairs(), []
    for enc in LEGACY:
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError as err:
            failed.append(f"{enc} at byte {err.start}")
            continue
        ps = pairs(text)
        hit = sum(x in known for x in ps)
        sym = sum(not c.isascii() and not c.isalpha() and not c.isspace() for c in text)  # "±", "©", "№" in wrong letters
        scores.append((hit - sym - (len(ps) - hit) / 4, len(ps), enc, text))  # most known letter pairs wins
    if not scores:
        print(f"No code page reads this file cleanly ({'; '.join(failed[:4])}). Read as cp1252; wrong bytes show as ?. "
              "Use --encoding if you know the code page.", file=sys.stderr)
        return raw.decode("cp1252", errors="replace"), "cp1252"
    best = max(scores, key=lambda x: x[0])  # max keeps the first of equal scores: the more common code page
    west = next((x for x in scores if x[2] == "cp1252"), None)
    if west and best is not west and best[0] - west[0] <= max(3, best[1] / 10):
        # Western files are the most common: another code page must win clearly ("è" is also Baltic "č"),
        # unless a pair that is wrong in Western is right in the other ("vezetõ" is Hungarian "vezető" read wrong)
        # (place names like "Genève" are in no list, so the other must fix twice as many pairs as it breaks)
        wp, bp = pairs(west[3]), pairs(best[3])
        fixed = sum(w not in known and b in known for w, b in zip(wp, bp))
        broken = sum(w in known and b not in known for w, b in zip(wp, bp))
        if len(wp) != len(bp) or fixed <= 2 * broken:
            best = west
    return best[3], best[2]


def load(path, encoding=None):
    companies, people = {}, []
    raw = Path(path).read_bytes()
    if raw[:2] == b"PK":
        people = list(from_xlsx(path))
        enc = "xlsx"
    else:
        text, enc = decode(raw, encoding)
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
            return list(companies), people, enc
        people = list(from_csv(text))
    companies = {(p["company"], p["website"]): None for p in people}
    return list(companies), people, enc


def prepare(a):
    work = Path(a.work)
    if list(work.glob("roles_*.txt")):
        sys.exit(f"{work} already has a prepared list. Use a new --work folder.")
    companies, people, enc = load(a.results, a.encoding)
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
    print(f"read as {enc}. Check that these titles look right; if letters are wrong, run again with --encoding "
          "(cp1250 Central Europe, cp1251 Cyrillic, cp1253 Greek, cp1254 Turkish, cp1257 Baltic, cp932 Japanese, "
          "gb18030 Chinese, big5 Traditional Chinese, cp949 Korean):")
    for t in [p["titles"] for p in people if p["titles"]][:6]:
        print("   ", t)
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
    s.add_argument("--encoding", help="code page of a CSV that is not utf-8, e.g. cp1252, cp1251, cp932")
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
