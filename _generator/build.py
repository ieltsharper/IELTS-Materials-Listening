# Builds index.html, test-<n>.html and data/notes.json from data/markup/<n>.txt and data/keys.json.
# Run: python -X utf8 -B _generator/build.py
# Also writes test-<n>-s<k>.html, one section on its own; data/sections.json says where each section starts
# and ends (seconds) in the test's one recording.
#
# Markup:  @@ a-b  starts a group of questions;  "> " instruction;  "# " title;  "## " sub-heading;
#          "- " / "-- " bullets;  "12. text" a question;  "A text" an option;  "{12}" a gap;
#          "| cell | cell |" a table row ("^^" = joined to the cell before, " <br> " = new line);  "!img file".
import html
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import inline  # noqa: E402  (puts the answer controls into the questions)

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW_KEYS = json.loads((ROOT / "data" / "keys.json").read_text(encoding="utf-8"))
NUMBERS = sorted(int(p.stem) for p in (ROOT / "data" / "markup").glob("*.txt"))
CLIPS = json.loads((ROOT / "data" / "sections.json").read_text(encoding="utf-8"))

# other spellings that are also right: test -> question -> the whole answer as it is marked
KEY_FIXES = {
    22: {14: "hamburgers (and) hot dogs", 31: "7 am (to) 12 pm / 7 am (to) noon", 34: "2nd floor / second floor", 35: "24 (hours)",
         37: "fishing, hiking, (and) cycling", 39: "noise (levels)", 40: "alcohol (and) drugs"},
    23: {1: "ZQW5009 / ZQW 5009", 2: "2500 (cc)", 4: "Jack 1897 / Jack1897", 8: "(photo) copy / photocopy",
         17: "appropriate (and) achievable / appropriate / achievable", 31: "5500 years (ago)",
         33: "mid-March 1991 / March 1991", 39: "water (and) oxygen"},
    24: {17: "organizer / organiser", 21: "ED 995 / ED995", 23: "socio-economic structures / socioeconomic structures",
         32: "illness / disease", 34: "defence / defense", 36: "(infected) cows"},
    25: {3: "FT4551 / FT 4551", 17: "minister for health / minister of health", 29: "color / colour", 37: "framework / frame work"},
    26: {8: "TG586 / TG 586"},
    27: {4: "McDonald / Mc Donald", 5: "PO Box 2492 / P.O. Box 2492", 7: "Visa (card)", 10: "after (the) exams",
         12: "(over) 40,000 years", 26: "write everything (down)", 27: "skim (and) underline", 33: "Bachelor of Arts / BA",
         34: "degree in psychology / psychology degree", 35: "clinical psychology diploma / diploma in clinical psychology"},
    28: {1: "Lower Green (Street)", 5: "Flyer 2000 / Flyer2000", 7: "flat tyre / flat tire", 8: "8 (weeks) / 8 (days)"},
    29: {2: "social organizer / social organiser", 6: "P / pharmacy / post office", 7: "S / supermarket", 8: "R / restaurant",
         9: "B / bank", 10: "C / café / cafe", 14: "12 am / midnight", 15: "(served) all day",
         21: "film (studios) / film (studies)", 22: "year / 1 year / 12", 26: "coordinator / co-ordinator"},
    30: {1: "jannthompson / jann thompson", 31: "(concrete) domed roof", 37: "automatically shut down / automatically shutdown"},
    81:{12: "4.5 (pounds) / 4.50 (pounds)", 14: "one (pound) / 1 (pound) / 1.00 (pound)", 30: "format (and) structure"},
    83: {10: "david.hamill@worthing / david.hamill@worthing.com", 17: "17 (year) / 17 (years) (and) 7"},
    85: {1: "75 (cm) / 75cm"},
    86: {6: "cooperate / co-operate", 7: "attend meetings", 39: "one quarter / a quarter / 1/4"},
    87: {3: "photo (card) / photocard"},
    88: {3: "b, d, e / bde", 11: "museums (and) art galleries", 18: "hold (and) feed", 20: "hiking (and) camping", 38: "4,950 / 4950"},
    90: {1: "2.45 / 2:45"},
    93: {10: "get outside / getoutside"},
    94: {18: "pets (and) gardens"},
    96: {2: "11.30 (pm)"},
    98: {6: "BA188 / BA 188", 8: "super save / supersave", 17: "9 (am) – 5 (pm) / 9 (am) to 5 (pm)"},
    99: {3: "5 trade winds / trade winds"},
    101: {2: "cold (and) cloudy"},
    102: {11: "2.30 (pm) (and) 7.30 (pm)"},
    103: {40: "maths / math"},
    109: {23: "20th June (and) 25th June"},
    111: {24: "100 (meters) / 100 (metres) / 100m"},
    112: {6: "110 (dollars)", 25: "21,000 (square)", 26: "10.5 (square)"},
    113: {20: "5 (to) 12 / 5-12"},
    115: {6: "after 11 (o'clock) / after 11'o clock", 33: "plants (and) animals / plants or animals / plants (and) fish / plants or fish / fish"},
    114: {12: "Friday (and) Sunday"},
    116: {9: "12.00 (pm) / 12 (pm) / noon / midday", 38: "sea level(s) / water level(s)"},
    117: {19: "4.50 / 4.5"},
    119: {7: "pianist / piano player"},
    120: {10: "this afternoon / that afternoon / (in the) afternoon", 37: "5th taste / new taste / fifth taste"},
}
# typed answers that may be given in either order
ANY_ORDER = {
    83: [(4, 5), (6, 7)],
    84: [(11, 12, 13), (16, 17)],
    88: [(9, 10)],
    109: [(37, 38, 39, 40)],
    112: [(13, 14)],
}

e = lambda s: html.escape(s, quote=False)
OPTION = re.compile(r"^([A-I])\s+(.*)$")
GAPS = re.compile(r"\{(\d{1,2})\}")


def text(s):
    return GAPS.sub(r'<span class="gap">\1</span>', e(s).replace("&lt;br&gt;", "<br>"))


def read_groups(n):
    src = (ROOT / "data" / "markup" / f"{n}.txt").read_text(encoding="utf-8")
    groups = []
    for line in src.split("\n"):
        line = line.strip()
        if not line:
            continue
        m = re.fullmatch(r"@@ (\d+)-(\d+)", line)
        if m:
            groups.append((int(m[1]), int(m[2]), []))
        else:
            groups[-1][2].append(line)
    return groups


def table(rows):
    out = []
    for i, row in enumerate(rows):
        cells = []
        for c in [c.strip() for c in row.strip().strip("|").split("|")]:
            if c == "^^" and cells:
                cells[-1][1] += 1
            else:
                cells.append([c, 1])
        words = [c for c, _ in cells if c]
        head = i == 0 and len(rows) > 1 and len(words) > 1 and not any("{" in c or c.endswith(":") for c in words)
        tag = "th" if head else "td"
        out.append("<tr>" + "".join(
            f'<{tag} colspan="{w}">{text(c)}</{tag}>' if w > 1 else f"<{tag}>{text(c)}</{tag}>" for c, w in cells
        ) + "</tr>")
    return '<div class="tablewrap"><table class="qtable">' + "".join(out) + "</table></div>"


def parse_group(n, lo, hi, lines):
    """A list of pieces: (kind, ...) in reading order."""
    pieces, i = [], 0
    while i < len(lines):
        line = lines[i]
        opt = OPTION.match(line)
        num = re.match(r"^(\d{1,2})(\.?)\s+(\D.*)$", line)
        if line.startswith("> "):
            pieces.append(("inst", line[2:]))
        elif line.startswith("## "):
            pieces.append(("sub", line[3:]))
        elif line.startswith("# "):
            pieces.append(("title", line[2:]))
        elif line.startswith("-- "):
            pieces.append(("bullet2", line[3:]))
        elif line.startswith("- "):
            pieces.append(("bullet", line[2:]))
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            pieces.append(("table", rows))
            continue
        elif line.startswith("!img "):
            pieces.append(("img", line[5:]))
        elif opt and "{" not in line:
            run = []
            while i < len(lines) and OPTION.match(lines[i]) and "{" not in lines[i]:
                run.append(OPTION.match(lines[i]).groups())
                i += 1
            letters = [l for l, _ in run]
            if len(run) > 1 and letters[0] == "A" and letters == sorted(set(letters)):
                pieces.append(("options", run))
            else:
                if len(run) > 1:
                    print(f"  {n}: odd option run {letters} in {lo}-{hi}")
                pieces += [("p", f"{l} {t}") for l, t in run]
            continue
        elif num and lo <= int(num[1]) <= hi and "{" not in line and (
            num[2] or (i + 1 < len(lines) and lines[i + 1].startswith("A "))
        ):
            pieces.append(("q", int(num[1]), num[3]))
        else:
            pieces.append(("p", line))
        i += 1
    return pieces


def group_html(n, lo, hi, pieces):
    """(html for inline.render, the last option letter, set of kinds present)"""
    out, have, last = [], set(), None
    has_gap = any(GAPS.search(x) for p in pieces for x in (p[1] if p[0] == "table" else [str(p[-1])]))
    has_q = any(p[0] == "q" for p in pieces)

    def img(name):
        have.add("img")
        return f'<span class="qfig"><img src="img/{name}" alt="Picture for questions {lo}–{hi}" loading="lazy"></span>'

    def ul(run, cls):
        return f"<ul class={cls}>" + "".join(f"<li><b>{l}</b> {text(t)}</li>" for l, t in run) + "</ul>"

    i = 0
    while i < len(pieces):
        kind, *v = pieces[i]
        if kind == "q":
            body, j = f"{text(v[1])}", i + 1
            while j < len(pieces) and pieces[j][0] == "img":
                body += img(pieces[j][1])
                j += 1
            q = f"<p class='q'><span class='qn'>{v[0]}</span>{body}</p>"
            if j < len(pieces) and pieces[j][0] == "options":
                have.add("radio")
                q += ul(pieces[j][1], "'opts'")
                j += 1
            else:
                have.add("boxq")
            out.append(q)
            i = j
            continue
        if kind == "options":
            last = max(last or "A", v[0][-1][0])
            if not has_gap and not has_q:
                have.add("multi")
                out.append(ul(v[0], "'opts'"))
            else:
                have.add("list")
                out.append(ul(v[0], '"reflist"'))
        elif kind == "inst":
            out.append(f'<p class="qinst">{text(v[0])}</p>')
        elif kind == "title":
            out.append(f'<p class="qtitle">{text(v[0])}</p>')
        elif kind == "sub":
            out.append(f'<p class="qsub">{text(v[0])}</p>')
        elif kind == "bullet":
            out.append(f'<p class="bullet">{text(v[0])}</p>')
        elif kind == "bullet2":
            out.append(f'<p class="bullet bullet2">{text(v[0])}</p>')
        elif kind == "table":
            have.add("table")
            out.append(table(v[0]))
        elif kind == "img":
            out.append(img(v[0]))
        else:
            out.append(f"<p>{text(v[0])}</p>")
        i += 1
    return "".join(out), last, have


def exercise_type(pieces, have, lo, hi, key):
    words = " ".join(
        " ".join(p[1]) if p[0] == "table" else str(p[-1]) for p in pieces if p[0] in ("inst", "title", "p", "sub", "table")
    ).lower()
    inst = " ".join(p[1] for p in pieces if p[0] == "inst").lower()
    has = lambda w: re.search(rf"\b{w}", inst) is not None
    letters = all(re.fullmatch(r"[A-I]", key[k]["ans"]) for k in range(lo, hi + 1))
    if "img" in have:
        for word, name in (("map", "Map labelling"), ("plan\\b", "Plan labelling"), ("diagram", "Diagram labelling"), ("flow", "Flow chart")):
            if re.search(rf"\b{word}", words):
                return name
        if "radio" in have:
            return "Multiple choice with pictures"
        return "Matching pictures" if letters else "Picture labelling"
    if re.search(r"\bflow", words):
        return "Flow chart"
    if lo == hi and re.search(r"\bchoose three\b", inst):
        return "Choose THREE"
    if "multi" in have:
        return {2: "Choose TWO", 3: "Choose THREE", 4: "Choose FOUR", 5: "Choose FIVE"}.get(hi - lo + 1, "Multiple answers")
    if "radio" in have:
        return "Multiple choice"
    if "list" in have or letters or has("match"):
        return "Matching"
    if re.search(r"\btime ?table", words):
        return "Timetable completion"
    if "table" in have or has("table"):
        return "Table completion"
    if has("forms?\\b"):
        return "Form completion"
    if has("summary"):
        return "Summary completion"
    if has("sentence"):
        return "Sentence completion"
    if has("note"):
        return "Note completion"
    if has("answer the question") or "boxq" in have:
        return "Short answers"
    return "Gap filling"


def test_key(n):
    key = {}
    for k in range(1, 41):
        ans = KEY_FIXES.get(n, {}).get(k, RAW_KEYS[str(n)][str(k)])
        if re.fullmatch(r"[a-iA-I]", ans):
            ans = ans.upper()
        ans = re.sub(r"(\d)\s*(am|pm)\b(?!\))", r"\1 (\2)", ans)
        key[k] = {"n": k, "ans": ans}
    for nums in ANY_ORDER.get(n, []):
        for k in nums:
            key[k]["grp"] = nums[0]
    return key


def test_data(n):
    """(blocks for inline.render, key, exercise types of each of the four sections)"""
    groups = read_groups(n)
    assert [x for lo, hi, _ in groups for x in range(lo, hi + 1)] == list(range(1, 41)), (n, [g[:2] for g in groups])
    key = test_key(n)
    blocks, types = [], [[], [], [], []]
    for lo, hi, lines in groups:
        s = (lo - 1) // 10
        assert (hi - 1) // 10 == s, (n, lo, hi)
        if not blocks or s + 1 != blocks[-1]["s"]:
            blocks.append({"type": "section", "n": s + 1, "s": s + 1})
        pieces = parse_group(n, lo, hi, lines)
        h, last, have = group_html(n, lo, hi, pieces)
        if "multi" in have:
            assert all(re.fullmatch(r"[A-I]", key[k]["ans"]) for k in range(lo, hi + 1)), (n, lo, "choose group without letter keys")
            for k in range(lo, hi + 1):
                key[k]["grp"] = lo
        inst = " ".join(p[1] for p in pieces if p[0] == "inst")
        if not last and re.search(r"\bA, B or C\b", inst):
            last = "C"
        name = exercise_type(pieces, have, lo, hi, key)
        if name not in types[s]:
            types[s].append(name)
        blocks.append({"type": "block", "from": lo, "to": hi, "mode": "text", "s": s + 1,
                       "inst": [f"A-{last}"] if last else [], "html": h, "have": have})
    return blocks, key, types


def note(types):
    return " · ".join(
        f"S{i + 1}: " + ", ".join([t[0]] + [x if x.startswith("Choose") else x[0].lower() + x[1:] for x in t[1:]])
        for i, t in enumerate(types)
    )


_TOPBAR = """<nav class="topbar" aria-label="IELTS Harper">
  <div class="topbar-inner">
    <a class="topbar-link" href="https://ieltsharper.github.io/portal/" aria-label="Back to the portal" title="Back to the portal">&larr;</a>
    <a class="brand" href="https://ieltsharper.github.io/portal/"><span class="brand-mark" aria-hidden="true">IH</span>IELTS Harper Portal</a>
{extra}  </div>
</nav>"""

HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
  <link rel="stylesheet" href="theme.css">
  <link rel="stylesheet" href="test.css">
{more}</head>
<body>
"""


def question_book(n, blocks, key):
    """The questions of each of the four sections."""
    controls = inline.render(blocks, [key[k] for k in sorted(key)])
    books, out = [], []
    for i, b in enumerate(blocks):
        if b["type"] == "section":
            s = b["n"]
            if s > 1:
                out.append("</section>")
                books.append("\n".join(out))
                out = []
            out.append(
                f'<section class="qsec" aria-labelledby="sec-h-{s}">'
                f'<div class="qsec-head"><h3 class="qsection" id="sec-h-{s}">Section {s}'
                f'<span class="qrange">Questions {s * 10 - 9}–{s * 10}</span></h3>'
                f'<span class="sec-score" id="sec-{s - 1}"></span></div>'
            )
            continue
        rng = f'Questions {b["from"]}–{b["to"]}' if b["to"] != b["from"] else f'Question {b["from"]}'
        body, strip = controls[i]
        out.append(f'<div class="qblock"><h4>{rng}</h4><div class="qbody">{body}</div>{strip}</div>')
    out.append("</section>")
    books.append("\n".join(out))
    assert len(books) == 4, n
    return books


def page(n, i, blocks, key, types):
    data = {"n": n, "id": f"m{n}", "set": "materials", "key": [key[k] for k in sorted(key)]}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = '    <a class="topbar-link" href="./">All tests</a>\n'
    if i > 0:
        extra += f'    <a class="topbar-link" href="test-{NUMBERS[i - 1]}.html">&larr; Test {NUMBERS[i - 1]}</a>\n'
    if i < len(NUMBERS) - 1:
        extra += f'    <a class="topbar-link" href="test-{NUMBERS[i + 1]}.html">Test {NUMBERS[i + 1]} &rarr;</a>\n'
    return (
        HEAD.format(title=f"IELTS Materials · Listening Test {n} – IELTS Harper",
                    more='  <link rel="stylesheet" href="ih-annotate.css">\n')
        + _TOPBAR.format(extra=extra)
        + f"""
<main class="container">
  <header>
    <h1>IELTS Materials &middot; Listening Test {n}</h1>
    <p class="meta">{e(note(types))}</p>
    <div class="instructions">
      One recording covers the whole test. In the exam you hear it <strong>once</strong>, so try a first listen
      without pausing. Answer in the questions themselves: type in the gaps, choose a letter, or tick the boxes.
      Then press <strong>Check answers</strong> to see your score and your estimated band.
    </div>
  </header>

  <section class="card card-test" aria-labelledby="q-title">
    <h2 class="section-title" id="q-title">Listening and questions</h2>
    <div class="track track-sticky"><audio controls preload="none" src="audio/{n}.mp3" aria-label="Recording of Test {n}"></audio></div>
    <div class="qbook" id="qbook">
{chr(10).join(question_book(n, blocks, key))}
    </div>
  </section>

  <section class="card" aria-labelledby="sheet-title">
    <h2 class="section-title" id="sheet-title">Check your answers</h2>
    <div class="controls">
      <button type="button" class="btn-check" id="btn-check">Check answers</button>
      <button type="button" id="btn-answers">Show answers</button>
      <button type="button" class="btn-reset" id="btn-reset">Clear all</button>
    </div>
    <div class="result" id="result" aria-live="polite" hidden></div>
    <p class="plain portal-note" id="portal-note" aria-live="polite" hidden></p>
    <p class="plain hint">Marking ignores capital letters and accepts plurals and the usual alternative answers. If your answer is right but not accepted, press <em>My answer is also right</em> under it.</p>
  </section>
</main>

<script id="test" type="application/json">{blob}</script>
<script src="test.js"></script>
<script src="ih-annotate.js" data-roots=".qblock" data-skip=".fb, .fbs, .gn, .sec-score"></script>
</body>
</html>
"""
    )


def clock(t):
    return f"{int(t) // 60}:{int(t) % 60:02d}"


def section_page(n, s, book, key, types):
    start, end = CLIPS[str(n)][s - 1]
    nums = range(s * 10 - 9, s * 10 + 1)
    data = {"n": n, "id": f"m{n}", "set": "materials", "section": s, "clip": [start, end], "key": [key[k] for k in nums]}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = '    <a class="topbar-link" href="./">All tests</a>\n'
    extra += f'    <a class="topbar-link" href="test-{n}.html">Full test {n}</a>\n'
    if s > 1:
        extra += f'    <a class="topbar-link" href="test-{n}-s{s - 1}.html">&larr; Section {s - 1}</a>\n'
    if s < 4:
        extra += f'    <a class="topbar-link" href="test-{n}-s{s + 1}.html">Section {s + 1} &rarr;</a>\n'
    return (
        HEAD.format(title=f"IELTS Materials · Listening Test {n}, Section {s} – IELTS Harper",
                    more='  <link rel="stylesheet" href="ih-annotate.css">\n')
        + _TOPBAR.format(extra=extra)
        + f"""
<main class="container">
  <header>
    <h1>IELTS Materials &middot; Listening Test {n}, Section {s}</h1>
    <p class="meta">Questions {nums[0]}–{nums[-1]} · {e(note(types).split(" · ")[s - 1].split(": ", 1)[1])}</p>
    <div class="instructions">
      One section on its own. The player starts where this section starts and stops where it ends
      ({clock(start)} to {clock(end)} of the test recording). Answer in the questions themselves, then press
      <strong>Check answers</strong> to see your score out of 10.
    </div>
  </header>

  <section class="card card-test" aria-labelledby="q-title">
    <h2 class="section-title" id="q-title">Listening and questions</h2>
    <div class="track track-sticky"><audio controls preload="none" src="audio/{n}.mp3#t={start}" aria-label="Recording of Section {s}"></audio></div>
    <div class="qbook" id="qbook">
{book}
    </div>
  </section>

  <section class="card" aria-labelledby="sheet-title">
    <h2 class="section-title" id="sheet-title">Check your answers</h2>
    <div class="controls">
      <button type="button" class="btn-check" id="btn-check">Check answers</button>
      <button type="button" id="btn-answers">Show answers</button>
      <button type="button" class="btn-reset" id="btn-reset">Clear all</button>
    </div>
    <div class="result" id="result" aria-live="polite" hidden></div>
    <p class="plain portal-note" id="portal-note" aria-live="polite" hidden></p>
    <p class="plain hint">Marking ignores capital letters and accepts plurals and the usual alternative answers. If your answer is right but not accepted, press <em>My answer is also right</em> under it.</p>
  </section>
</main>

<script id="test" type="application/json">{blob}</script>
<script src="test.js"></script>
<script src="ih-annotate.js" data-roots=".qblock" data-skip=".fb, .fbs, .gn, .sec-score"></script>
</body>
</html>
"""
    )


INDEX_SCRIPT = """
<script>
// Shows the result each student saved in this browser next to the test.
for (const a of document.querySelectorAll('a[data-test]')) {
  try {
    const saved = JSON.parse(localStorage.getItem('ih-listening-test:' + a.dataset.test) || 'null');
    if (saved && saved.r) a.querySelector('[data-result]').textContent = ' · ' + saved.r.score + ' / 40, band ' + saved.r.band;
  } catch (e) {
    /* no saved result */
  }
}
</script>
"""


def index(notes):
    rows = "\n".join(
        f'    <li><a href="test-{n}.html" data-test="m{n}">Test {n}'
        f'<span class="meta-inline">{e(notes[n])}<span class="done" data-result></span></span></a></li>'
        for n in NUMBERS
    )
    return (
        HEAD.format(title="IELTS Materials · Listening Tests – IELTS Harper", more="")
        + _TOPBAR.format(extra="")
        + f"""
<main class="container">
  <header>
    <h1>IELTS Materials: Listening Tests</h1>
    <div class="summary">{len(NUMBERS)} full tests with audio and self-marking questions</div>
    <div class="instructions">
      Each test lists the types of exercise in its four sections (S1 to S4). Choose a test, listen, answer in the
      questions, then check your answers. Your answers are kept in this browser.
    </div>
  </header>

  <ul class="menu-list">
{rows}
  </ul>
</main>
{INDEX_SCRIPT}</body>
</html>
"""
    )


def main():
    notes = {}
    for i, n in enumerate(NUMBERS):
        blocks, key, types = test_data(n)
        notes[n] = note(types)
        (ROOT / f"test-{n}.html").write_text(page(n, i, blocks, key, types), encoding="utf-8", newline="\n")
        for s, book in enumerate(question_book(n, blocks, key), 1):
            (ROOT / f"test-{n}-s{s}.html").write_text(section_page(n, s, book, key, types), encoding="utf-8", newline="\n")
    (ROOT / "index.html").write_text(index(notes), encoding="utf-8", newline="\n")
    (ROOT / "data" / "notes.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Built index.html, {len(NUMBERS)} test pages, {4 * len(NUMBERS)} section pages; longest note {max(map(len, notes.values()))} characters.")


if __name__ == "__main__":
    main()
