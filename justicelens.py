"""
JusticeLens - sorts the passages in published court decisions. It does not decide.

How it works, in four steps (each is a section of this file):
  1. READ    split each saved decision into its numbered paragraphs
  2. LABEL   label each paragraph from clue words (see CLUE WORDS):
               W = the judge's summary of what a witness or expert said
               A = one side's argument (and whose side)
               R = the court's own reasoning
               N = not sorted - read it yourself
  3. STORE   save everything in a SQLite database (justicelens.db)
             and answer questions with SQL: GROUP BY, JOIN, a subquery
  4. SHOW    follow the paragraph numbers a higher court cites,
             print the results and build report.html

What it never does: it never says who is right and never writes a recommended conclusion.

Built for CAPS 499 (Capilano University), with help from Claude (Anthropic).
Uses only the Python standard library: nothing to install.

HOW TO RUN
  python justicelens.py                      sort the decisions + make report.html
  python justicelens.py --topic "PCL-R"      choose a different topic
  python justicelens.py --make-test          make a 15-passage test sheet
  python justicelens.py --test               score JusticeLens against your labels
"""
import argparse
import html
import os
import random
import re
import sqlite3
import sys
import textwrap
import webbrowser
from datetime import datetime
from pathlib import Path


# =============================================================================
# CLUE WORDS AND TEXT PATTERNS (data, not logic)
# =============================================================================
# The clue words and text patterns JusticeLens looks for.
#
# This file holds DATA, not logic. Every pattern is a regular expression (a search
# pattern). Change a pattern here and the labels change everywhere.

# The four labels (saved in the database table "kind")
KINDS = {
    "W": "Witness / expert summary",
    "A": "One side's argument",
    "R": "Court's own reasoning",
    "N": "Not sorted - read it yourself",
}

# Clue words. Strong clues are worth 2 points, weak clues 1 point.
# (pattern, points). The words actually found are shown to the reader.
# "E" clues spot a summary of an EARLIER court's decision. That is not one of
# the three kinds, so such paragraphs stay "Not sorted", with a note saying so.
CS = "(?-i:[A-Z])"  # a capital letter, even though matching ignores case
RULES = {
    "W": [
        (r"\btestif(?:y|ied|ies|ying)\b", 2),
        (r"\btestimony\b", 2),
        (r"\bgave (?:the following |his |her |their |expert |fact )?evidence\b", 2),
        (r"\b(?:his|her|their) (?:evidence|testimony|report|expert report)\b", 2),
        (r"\b(?:Dr|Mr|Ms|Mrs|Prof)\.?\s+" + CS + r"[\w'’-]+['’]s (?:evidence|testimony|report|opinion|expert report|view)\b", 2),
        (r"\b(?:Dr|Mr|Ms|Mrs|Prof)\.?\s+" + CS + r"[\w'’-]+\s+(?:also\s+)?(?:testified|opined|stated|explained|acknowledged|"
         r"admitted|conceded|agreed|suggested|recognized|discounted|relied|concluded|described|said|spoke|addressed|"
         r"indicated|confirmed|saw|tried|attempted|gave|was of the view|was aware)\b", 2),
        (r"\bexpert (?:evidence|reports?|witness(?:es)?|opinion|testimony)\b", 2),
        (r"\bthe (?:expert )?evidence (?:is|was) that\b|\bqualified to give (?:opinion |expert )?evidence\b|\bopinion evidence\b", 2),
        (r"\b(?:direct|cross)[- ]examin\w*", 2),
        (r"\bdeposed\b", 2),
        (r"\baffidavit\b", 1),
        (r"\bwitness(?:es)?\b", 1),
        (r"\bexperts?\b", 1),
        (r"\bDr\.?\s+" + CS, 1),
        (r"\b(?:his|her|their) (?:opinion|view)\b|\bopined\b", 1),
        (r"\bpsycholog\w+", 1),
        (r"\b(?:the )?(?:study|studies)\b", 1),
        (r"\b(?:she|he) (?:said|testified|explained|agreed|stated)\b", 1),
    ],
    "A": [
        (r"\b(?:argues|argued|contends|contended)\b", 2),
        (r"\b(?:submits|submitted|alleges|alleged|asserts|asserted)\b", 2),
        (r"\b(?:takes?|took) the position\b|\bposition (?:is|was) that\b|['’]s position\b", 2),
        (r"\bframed (?:his|her|its|their|the) (?:case|claim)\b|\burges on us\b", 2),
        (r"\b(?:advances|advanced|raises|raised) (?:two |several |the |an? )?(?:arguments?|submissions?)\b", 2),
        (r"\bsubmissions?\b|\barguments?\b", 1),
        (r"\bclaim(?:s|ed)? that\b|\bmaintains?\b|\basks? (?:the Court|for|that)\b", 1),
        (r"\b(?:plaintiff|defendant|appellant|respondent|applicant|intervener)s?\b", 1),
        (r"\bthe Crown\b|\bthe defen[cs]e\b|\bthe Attorney General\b|\bcounsel\b", 1),
    ],
    "R": [
        (r"(?-i:\bI (?!will refer)(?:[a-z]+))", 2),
        (r"\b(?:in )?(?:my|our) (?:respectful )?(?:view|opinion)\b|\bI respectfully\b", 2),
        (r"\bmy (?:concern|conclusion|colleague|analysis)\b|\bwith (?:great )?respect,", 2),
        (r"(?-i:\b[Ww]e (?:[a-z]+))", 2),
        (r"\bthe Court (?:generally )?(?:accepts?|accepted|prefers?|preferred|concludes?|concluded|finds?|found|"
         r"holds?|held|is satisfied|was amazed|admitted|intends|will|notes?|rejects?|declines?|is cognizant|is not)\b", 2),
        (r"\bit is (?:the Court['’]s|my) (?:conclusion|view)\b", 2),
        (r"\bit follows\b|\bin the result\b|\bfor (?:these|the) reasons\b", 2),
        (r"\berred\b|\bdid not err\b|\bmade no error\b|\bcorrect(?:ly)? (?:to )?(?:find|found|held|concluded)\b|"
         r"\bamply supported\b|\bpalpable and overriding\b", 2),
        (r"\b(?:bears?|bore) the (?:burden|onus)\b|\bthe (?:burden|onus) (?:was|is|lies|rests) (?:on|upon|with)\b", 2),
        # the court judging the evidence
        (r"\b(?:little|no|great|some|less|any) weight\b|\bpreferred and accepted\b|\bcredib(?:le|ility)\b|"
         r"\bof (?:little|no) (?:assistance|help)\b|\bproblematic\b|\bdifficult to accept\b|\bcannot be accepted\b|"
         r"\bfalls? short\b|\bread fairly\b|\bundercuts?\b|\bthe (?:expert )?evidence (?:establishes|shows|demonstrates)\b|"
         r"\b(?:is|was) (?:not )?persuasive\b|\bnot plausible\b", 2),
        # weaker reasoning words: a judgment is written in the court's voice
        (r"\bbalance of probabilities\b|\bstandard of (?:review|proof)\b|\bthe (?:question|issue) (?:is|was)\b", 1),
        (r"\baccordingly\b|\btherefore\b|\bthus\b|\bin these circumstances\b", 1),
        (r"\binterpret\w*|\bParliament\b|\bthe words of\b", 1),
        (r"\bhowever\b|\bnonetheless\b|\bnevertheless\b|\bindeed\b|\bin other words\b|\bbe that as it may\b", 1),
        (r"\bmust\b|\bcannot\b|\bshould\b|\bought (?:not )?to\b", 1),
        (r"\b(?:in)?sufficient\b|\b(?:un)?necessary\b|\brequires?\b|\brequired\b", 1),
        (r"\bestablish(?:ed|es)?\b|\bdemonstrat\w+", 1),
        (r"\b(?:is|was) (?:clear|evident|obvious|apparent|important|critical|crucial)\b|\bclearly\b", 1),
        (r"\b(?:consistent|inconsistent) with\b|\bsupport(?:s|ed)? (?:the|this|a|an)\b|\bas held in\b|\bin light of\b", 1),
        (r"\b(?:un)?reasonable\b|\barbitrar\w+|\boverbr\w+|\b(?:in)?appropriate\b", 1),
        (r"\bthis Court\b", 1),
    ],
    "E": [
        (r"\b(?:the|a) (?:trial judge|Federal Court|Court of Appeal|Federal Court of Appeal|judge|courts? below)\b"
         r"(?:\s+[\w’']+){0,2}\s+(?:found|held|concluded|accepted|stated|noted|rejected|ordered|issued|described|"
         r"preferred|indicated|cited|went on|moved|allowed|overturned|was satisfied|considered|characterized|observed|"
         r"agreed|relied|summarized|explained|saw|reasoned|upheld|dismissed|answered|stated|also|then|did not|could not)\b|"
         r"\bled the (?:trial )?judge to\b", 2),
        (r"\bfor reasons cited as\b|\breasons, (?:at )?(?:paragraph|para)", 2),
        (r"\bthe (?:trial judge|Federal Court|Court of Appeal)['’]s\b", 1),
    ],
}
COMPILED = {k: [(re.compile(p, re.I), pts) for p, pts in v] for k, v in RULES.items()}

# Words about whether information can be trusted. Used only to suggest which
# paragraphs to read together - never to say that they conflict.
RELIABILITY = re.compile(
    r"\b(?:unreliab\w*|reliab\w*|invalid\w*|not valid|validat\w*|validity|bias\w*|"
    r"concerns?|uncertain\w*|no evidence|unknown|doubts?|inaccura\w*|"
    r"over-?estimat\w*|cultural\w*|limitations?|caution\w*)",
    re.I,
)

# Patterns for reading a decision: numbered paragraphs, headings, where to stop
PARA_START = re.compile(r"^\s*\[(\d{1,4})\]\s*(.*)$")
STOP_LINE = re.compile(
    r"^\s*(?:solicitors for|solicitors of record|names of counsel|counsel of record|"
    r"appeal allowed|appeal dismissed|appeals? allowed|application allowed|"
    r"application dismissed|footnotes?\s*$|appendix|annex\b|"
    r"this court'?s judgment|judgment in [a-z]-?\d|docket\s*:)",
    re.I,
)
SEPARATE_REASONS = re.compile(
    r"^\s*([A-ZÀ-Ý][^\n]{0,80}?\bJJ?\.(?:A\.)?)\s*\(((?:dissenting|concurring)[^)]*)\)", re.I
)
HEADING = re.compile(r"^\s*(?:(?:[IVX]{1,5}|[A-H])\.|\(\d{1,2}\))\s+[A-Z][^\n]{0,140}$")
SIGNATURE = re.compile(r"^\s*[\"“][^\"”]{3,60}[\"”]\s*$")  # e.g. "Michael L. Phelan"

# Who is who: the parties listed at the top of a decision
ROLE_LINE = re.compile(r"(?:^|\s{2,})(Plaintiff|Defendant|Appellant|Respondent|Applicant)s?\s*$", re.I)
GOV_NAME = re.compile(r"Her Majesty|His Majesty|Attorney General|Correctional Service|Canada \(|Minister|The Queen|The King", re.I)

QUOTES_LAW = re.compile(
    r"\b(?:reads as follows|provides as follows|read as follows|in these terms|provides:|states:)|"
    r"(?:^|\s)\d{1,3}\s*\.?\s*\(\d\)\s+(?:The|Where|When|No|An?|Every)\b", re.I)
SECTION_E = re.compile(r"background|judgments? below|decisions? below|decision of the|history", re.I)
SECTION_W = re.compile(r"\bevidence\b|\bexpert|\btestimony|\bwitness|\bDr\.", re.I)

# Patterns for finding whose argument it is
ARG_VERB = re.compile(r"\b(?:argues|argued|contends|contended|submits|submitted|alleges|alleged|asserts|asserted|"
                      r"claims|claimed|maintains|maintained|urges|urged|advances|advanced|acknowledges|asks|"
                      r"objected|framed|takes the position|took the position|position|argument)\b", re.I)
GOV_WORDS = re.compile(r"\b(?:Crown|Correctional Service|CSC|the Service|Attorney General|Her Majesty|Commissioner)\b", re.I)
DEFENCE = re.compile(r"\bthe defen[cs]e\b|\bthe accused\b", re.I)
ROLE_WORDS = re.compile(r"\b(plaintiff|defendant|appellant|respondent|applicant)s?\b", re.I)

# Higher courts cite the paragraphs they are reviewing, e.g. "(reasons, at
# paragraph 82)" or "...: para. 82". JusticeLens follows those numbers and shows
# the words each court uses. It never decides which court was right.
PARA_REF = re.compile(
    r"\b(?:paragraphs?|paras?\.)\s*(\d{1,4}(?:\s*(?:-|–|to)\s*\d{1,4})?"
    r"(?:\s*(?:,\s*and|,|and)\s*\d{1,4}(?:\s*(?:-|–|to)\s*\d{1,4})?)*)", re.I)
OTHER_CASE = re.compile(
    r"\b\d{4}\s+(?:SCC|FCA|FC|CanLII|BCCA|ONCA|QCCA|ABCA|YKCA|FCTD)\s+\d+|S\.C\.R\.|F\.T\.R\.|N\.R\.|C\.R\.R\.|"
    r"\bv\.\s|\(\d{4}\)|\bR\.F\.|\bA\.R\.|Statement of Claim|\byour paragraph|\bsee\s", re.I)
ERROR_WORDS = re.compile(
    r"\berred\b|\berror\b|\bincorrect\w*|\bmisapprehend\w*|\bmisconstru\w*|\bwrong(?:ly)?\b|"
    r"\bfail(?:ed|ing) to (?:require|consider|address|apply|explain|give|conclude)\b|"
    r"\bdid not (?:expressly )?(?:consider|address)\b|\bought to have\b|\bcited no authority\b|"
    r"\bshould not be seen to endorse\b|\bmy concern\b", re.I)
COURT_IN_SENTENCE = re.compile(r"\btrial judge|\bthe judge\b|\bFederal Court|\bCourt of Appeal|\bthe Court\b|"
                               r"\b[Hh]e\b|\b[Ss]he\b|\breasons\b|\bmy colleague", re.I)
NEGATED = re.compile(r"\b(?:no indication that|not|never|no)\b[^.]{0,30}$", re.I)
QUOTED = re.compile(r"[“\"][^”\"]{0,600}[”\"]")
AGREE_WORDS = re.compile(
    r"\bcorrect(?:ly)?\b|\bwas right\b|\bmade no error\b|\bno error\b|\bdid not err\b|\bamply supported\b|"
    r"\breasonably concluded\b|\bI agree with the trial judge\b|\bnot (?:be )?disturb\w*", re.I)
SENT_END = re.compile(r"(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bss)(?<!\bs)(?<!\bv)(?<!\bpara)(?<!\bparas)(?<!\bNo)"
                      r"(?<!\bJ)(?<!\bJJ)[.?!]\s+(?=[A-Z“\"(])")
TRIAL_WORDS = re.compile(r"\btrial judge\b|\bthe judge\b|\bFederal Court(?! of Appeal)\b|\btrial\b", re.I)
APPEAL_WORDS = re.compile(r"\bCourt of Appeal\b", re.I)
SELF_WORDS = re.compile(r"\bmy colleague\b|\bthe majority\b|\bJustice \w+ relies\b", re.I)


# =============================================================================
# STEPS 1 AND 2: READ AND LABEL
# =============================================================================
# Step 1 (READ) and Step 2 (LABEL).
#
# READ:  split a saved decision into its numbered paragraphs [1], [2], [3] ...
# LABEL: give each paragraph points for its clue words and pick the clear winner.

def read_text(path):
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    for ch in ("\xa0", "\u2009", "\u202f", "\t"):
        text = text.replace(ch, " ")
    return text


def nice_name(path):
    return path.stem.replace("_", " ").strip()


def parse_decision(path):
    """Split a saved decision into its numbered paragraphs.
    Returns the paragraphs (no, reasons, section, text) and the parties."""
    paras, current = [], None
    reasons, section, restart_ok = "Main reasons", "", False
    lines = read_text(path).splitlines()
    parties = read_parties(lines)
    for line in lines:
        if not line.strip():
            continue
        m = PARA_START.match(line)
        if m:
            n = int(m.group(1))
            last = paras[-1]["no"] if paras else None
            if last is None:
                ok = n <= 3                        # the first paragraph is [1], [2] or [3]
            elif restart_ok and n <= 3:
                ok = True                          # separate reasons may start again at [1]
            else:
                ok = last < n <= last + 5          # otherwise numbers go up a little at a time
            if ok:
                current = {"no": n, "reasons": reasons, "section": section, "lines": []}
                if m.group(2).strip():
                    current["lines"].append(m.group(2))
                paras.append(current)
                restart_ok = False
                continue
        if not paras:
            continue                               # still in the page header / headnote
        s = SEPARATE_REASONS.match(line)
        if s:                                      # e.g. "Rowe J. (dissenting in part)"
            reasons = f"{' '.join(s.group(1).split())} ({s.group(2).strip().lower()})"
            current, restart_ok = None, True
            continue
        if STOP_LINE.match(line) or SIGNATURE.match(line):
            current = None
            continue
        if HEADING.match(line) and not line.rstrip().endswith((".", ";", ",")):
            section, current = " ".join(line.split()), None
            continue
        if current is not None:
            current["lines"].append(line)
    for p in paras:
        p["text"] = " ".join(" ".join(p["lines"]).split())
    return [p for p in paras if p["text"]], parties


def read_parties(lines):
    """Find the parties named at the top of the decision, e.g.
    JEFFREY G. EWERT / Plaintiff  and  HER MAJESTY THE QUEEN ... / Defendant."""
    roles, person = {}, ""
    for i, line in enumerate(lines):
        start = PARA_START.match(line)
        if start and int(start.group(1)) <= 3:
            break
        m = ROLE_LINE.search(line)
        if not m:
            continue
        role = m.group(1).lower()
        name = line[:m.start()].strip()
        j = i - 1
        while not name and j >= 0:          # name is on an earlier line
            cand = lines[j].strip()
            if cand and cand.lower() not in ("and", "- and -", "-and-", "between:", "v.", "v"):
                name = cand
            j -= 1
        if role in roles or not name:
            continue
        side = "gov" if GOV_NAME.search(name) else "person"
        roles[role] = side
        if side == "person" and not person:
            words = re.findall(r"[A-Za-zÀ-ÿ'’-]+", name)
            if words:
                person = words[-1].capitalize()
    return {"roles": roles, "person": person or "The individual"}


def label_paragraph(text, section, parties):
    """Give each kind points for its clue words, then pick the clear winner.
    Strong clue = 2 points (up to 2 counted), weak clue = 1 point (up to 3 counted),
    so one kind cannot win just by repeating similar words.
    Returns (kind, note, side, clues)."""
    scores, first_strong, strong_n, clues = {}, {}, {}, {}
    for kind, rules in COMPILED.items():
        found, n_strong, n_weak, spans = [], 0, 0, []
        for rx, pts in rules:
            # the same words must not count twice (e.g. "expert witness" and "witness")
            hits = [h for h in rx.finditer(text) if not any(h.start() < b and a < h.end() for a, b in spans)]
            if not hits:
                continue
            hit = hits[0]
            spans.append((hit.start(), hit.end()))
            word = " ".join(hit.group(0).split())
            if word not in found:
                found.append(word)
            if pts == 2:
                # several different "I ..." / "we ..." statements each count
                extra = 0
                if kind == "R" and rx.pattern.startswith("(?-i:"):
                    more = {" ".join(h.group(0).split()) for h in rx.finditer(text)}
                    extra = min(len(more), 2) - 1
                    for w in sorted(more):
                        if w not in found:
                            found.append(w)
                n_strong += 1 + extra
                first_strong[kind] = min(first_strong.get(kind, hit.start()), hit.start())
            else:
                n_weak += 1
        if kind == "W" and section and SECTION_W.search(section):
            n_weak += 1
            found.append(f"section: {section}")
        if kind == "E" and found and section and SECTION_E.search(section):
            n_strong += 1
            found.append(f"section: {section}")
        scores[kind] = 2 * min(n_strong, 2) + min(n_weak, 3)
        strong_n[kind] = n_strong
        if found:
            clues[kind] = found
    # The kind whose strong clue comes first gets 2 bonus points:
    # the opening words of a paragraph usually show what it is.
    if first_strong:
        scores[min(first_strong, key=first_strong.get)] += 2
    # An earlier court's decision counts only if the paragraph opens with it,
    # or mentions it more than once.
    e_main = list(COMPILED["E"][0][0].finditer(text))
    e_cite = COMPILED["E"][1][0].search(text)
    if not (e_cite or (e_main and (e_main[0].start() < 120 or len(e_main) >= 2))):
        strong_n["E"] = 0

    # A witness summary, an argument or an earlier court needs at least one
    # strong clue (a witness summary may also rest on 3 weak ones).
    def counts(k):
        if k == "R" or strong_n[k]:
            return True
        return k == "W" and scores["W"] >= 3
    ranked = sorted(((k, v if counts(k) else 0) for k, v in scores.items()), key=lambda kv: kv[1], reverse=True)
    (k1, s1), (k2, s2) = ranked[0], ranked[1]
    names = {**KINDS, "E": "earlier court's decision"}
    note, side = "", ""
    if QUOTES_LAW.search(text[:400]) and not strong_n["R"]:
        kind, note = "N", "mostly quotes a law or another case"
    elif s1 == s2 and s1 > 0:
        kind, note = "N", f"mixed clues ({names[k1]} / {names[k2]})"
    elif k1 == "E":
        kind, note = "N", "describes an earlier court's decision"
    elif s1 >= 2:
        kind = k1
    elif scores["W"] == 2:
        kind, note = "N", "weak signs of a witness summary"
    else:
        # Nobody else (no witness, side or earlier court) is speaking,
        # so the words are the court's own.
        kind, note = "R", "no witness, side or earlier court is speaking, so these are the court's own words"
    if kind == "A":
        side = find_side(text, parties)
        if side == "side not clear" and strong_n["A"] == 1:
            kind, note, side = "N", "argument words, but no speaker found", ""
    return kind, note, side, clues


def find_side(text, parties):
    """Whose argument is it? Looks at the words just before the argument verb."""
    roles, person = parties["roles"], parties["person"]
    person_rx = re.compile(r"\b" + re.escape(person) + r"\b", re.I)
    for verb in list(ARG_VERB.finditer(text))[:3]:
        window = text[max(0, verb.start() - 90):verb.start()]
        best, where = None, -1
        for m in ROLE_WORDS.finditer(window):
            side = roles.get(m.group(1).lower(), "unknown")
            if m.start() > where:
                best, where = side, m.start()
        for m in DEFENCE.finditer(window):
            if m.start() > where:
                best, where = "person", m.start()
        for m in person_rx.finditer(window):
            if m.start() > where:
                best, where = "person", m.start()
        for m in GOV_WORDS.finditer(window):
            if m.start() > where:
                best, where = "gov", m.start()
        if best == "person":
            return f"{person}'s side"
        if best == "gov":
            return "Government's side"
        if best == "unknown":
            return "side not clear (speaker found)"
    return "side not clear"


def topic_regex(topic):
    words = [w.strip() for w in topic.split("|") if w.strip()]
    return re.compile(r"\b(?:" + "|".join(re.escape(w) for w in words) + r")", re.I)


# =============================================================================
# STEP 3: STORE (SQLite) AND THE SQL QUESTIONS
# =============================================================================
# Step 3 (STORE) and the SQL questions JusticeLens asks.
#
# Every decision is saved in a small SQLite database (justicelens.db), so the
# results can be counted, grouped and joined with plain SQL. You can open the
# file in "DB Browser for SQLite" to look at the tables yourself.
#
# The design (an ERD in words):
#
#     kind (lookup)        1 ──< paragraph       one label has many paragraphs
#     decision (strong)    1 ──< party           a decision names its parties
#     decision (strong)    1 ──< paragraph       a decision has many paragraphs
#     paragraph (weak)     1 ──< clue            a paragraph has many clue words
#     paragraph >──< paragraph through para_link (a paragraph can cite many, and be cited by many)
#
# paragraph is a WEAK entity: "paragraph 82" exists in every decision, so a
# paragraph is only identified by its decision AND its number, a composite key.

SCHEMA = """
CREATE TABLE kind (                    -- lookup table: W, A, R, N and their names
    code  TEXT PRIMARY KEY,
    name  TEXT NOT NULL
);
CREATE TABLE decision (                -- strong entity: one court decision
    decision_id  INTEGER PRIMARY KEY,  -- also the court order: 1 = trial, 2 = appeal, ...
    name         TEXT NOT NULL UNIQUE  -- e.g. "2015 FC 1093"
);
CREATE TABLE party (                   -- weak entity: the parties named at the top
    decision_id  INTEGER NOT NULL REFERENCES decision,
    role         TEXT NOT NULL,        -- plaintiff, defendant, appellant ...
    side         TEXT NOT NULL,        -- "person" or "gov"
    PRIMARY KEY (decision_id, role)
);
CREATE TABLE paragraph (               -- weak entity: identified by decision + number
    decision_id  INTEGER NOT NULL REFERENCES decision,
    para_no      INTEGER NOT NULL,     -- the [82] printed in the decision
    seq          INTEGER NOT NULL,     -- reading order inside the decision
    reasons      TEXT NOT NULL,        -- "Main reasons" or e.g. "Rowe J. (dissenting in part)"
    section      TEXT NOT NULL,        -- last heading seen, e.g. "II. Analysis"
    body         TEXT NOT NULL,
    kind         TEXT NOT NULL REFERENCES kind,
    note         TEXT NOT NULL DEFAULT '',
    side         TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (decision_id, para_no)
);
CREATE TABLE clue (                    -- weak entity: the clue words found in a paragraph
    decision_id  INTEGER NOT NULL,
    para_no      INTEGER NOT NULL,
    kind         TEXT NOT NULL,        -- W, A, R, or E (an earlier court's decision)
    word         TEXT NOT NULL,
    ord          INTEGER NOT NULL,     -- order the words were found in
    FOREIGN KEY (decision_id, para_no) REFERENCES paragraph
);
CREATE TABLE para_link (               -- associative entity: paragraph -> paragraph it cites
    src_id  INTEGER NOT NULL,  src_no  INTEGER NOT NULL,   -- the citing paragraph
    tgt_id  INTEGER NOT NULL,  tgt_no  INTEGER NOT NULL,   -- the paragraph it points to
    stance  TEXT NOT NULL,             -- error / agree / both / describes
    words   TEXT NOT NULL,             -- the court's words, separated by |
    ref     TEXT NOT NULL,             -- e.g. "paragraph 82"
    pos     INTEGER NOT NULL,          -- where the reference starts in the text
    ord     INTEGER NOT NULL,          -- order found
    PRIMARY KEY (src_id, src_no, tgt_id, tgt_no),    -- the same link is stored once
    FOREIGN KEY (src_id, src_no) REFERENCES paragraph,
    FOREIGN KEY (tgt_id, tgt_no) REFERENCES paragraph
);
"""

_patterns = {}


def regexp(pattern, text):
    """Lets SQL search with patterns:  WHERE body REGEXP 'burden|onus'  (case ignored)."""
    if pattern not in _patterns:
        _patterns[pattern] = re.compile(pattern, re.I)
    return _patterns[pattern].search(text) is not None


def open_db(path):
    """Make a fresh, empty database every run."""
    if path.exists():
        path.unlink()
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row           # rows can be read by column name
    db.create_function("REGEXP", 2, regexp)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO kind VALUES (?, ?)", KINDS.items())
    return db


def load_folder(db, folder):
    """READ every .txt decision, LABEL its paragraphs and STORE them."""
    files = sorted(f for f in folder.glob("*.txt") if not f.name.startswith("_"))
    for f in files:
        paras, parties = parse_decision(f)
        if not paras:
            continue
        cur = db.execute("INSERT INTO decision (name) VALUES (?)", (nice_name(f),))
        d = cur.lastrowid
        db.executemany("INSERT INTO party VALUES (?, ?, ?)", [(d, r, s) for r, s in parties["roles"].items()])
        for seq, p in enumerate(paras):
            kind, note, side, clues = label_paragraph(p["text"], p["section"], parties)
            db.execute("INSERT OR REPLACE INTO paragraph VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (d, p["no"], seq, p["reasons"], p["section"], p["text"], kind, note, side))
            db.executemany("INSERT INTO clue VALUES (?, ?, ?, ?, ?)",
                           [(d, p["no"], k, w, i) for k, words in clues.items() for i, w in enumerate(words)])
    db.commit()


class Para:
    """One paragraph, read back from the database (a row of paragraph JOIN decision)."""

    def __init__(self, db, row):
        self.decision, self.decision_id = row["name"], row["decision_id"]
        self.number, self.seq = row["para_no"], row["seq"]
        self.reasons, self.section, self.text = row["reasons"], row["section"], row["body"]
        self.kind, self.note, self.side = row["kind"], row["note"], row["side"]
        self.clues = {}                   # kind -> clue words, in the order found
        for c in db.execute("SELECT kind, word FROM clue WHERE decision_id = ? AND para_no = ? "
                            "ORDER BY instr('WARE', kind), ord", (self.decision_id, self.number)):
            self.clues.setdefault(c["kind"], []).append(c["word"])


def fetch(db, where="1", params=()):
    """Paragraphs that match a WHERE clause, in court order and reading order."""
    rows = db.execute("SELECT d.name, p.* FROM paragraph p JOIN decision d ON d.decision_id = p.decision_id "
                      f"WHERE {where} ORDER BY d.decision_id, p.seq", params).fetchall()
    return [Para(db, r) for r in rows]


def all_paragraphs(db):
    """Every decision with its paragraphs: {"2015 FC 1093": [Para, Para, ...], ...}"""
    out = {}
    for p in fetch(db):
        out.setdefault(p.decision, []).append(p)
    return out


def kind_counts(db):
    """How many paragraphs of each kind are in each decision (GROUP BY)."""
    return db.execute("""
        SELECT d.name, COUNT(*) AS total,
               SUM(p.kind = 'W') AS W, SUM(p.kind = 'A') AS A,
               SUM(p.kind = 'R') AS R, SUM(p.kind = 'N') AS N
        FROM decision d JOIN paragraph p ON p.decision_id = d.decision_id
        GROUP BY d.decision_id
        ORDER BY d.decision_id""").fetchall()


def side_counts(db):
    """For each decision, how many arguments come from each side (GROUP BY side)."""
    out = []
    for d in db.execute("SELECT decision_id, name FROM decision ORDER BY decision_id").fetchall():
        rows = db.execute("""SELECT side, COUNT(*) AS n FROM paragraph
                             WHERE decision_id = ? AND kind = 'A'
                             GROUP BY side ORDER BY MIN(seq)""", (d["decision_id"],)).fetchall()
        out.append((d["name"], [(r["side"], r["n"]) for r in rows]))
    return out


def topic_matches(db, trx):
    """Every paragraph that mentions the topic, decision by decision."""
    decisions = db.execute("SELECT decision_id, name FROM decision ORDER BY decision_id").fetchall()
    return {d["name"]: fetch(db, "p.decision_id = ? AND p.body REGEXP ?", (d["decision_id"], trx.pattern))
            for d in decisions}


READ_TOGETHER = """
SELECT w.para_no AS w_no, r.para_no AS r_no
FROM paragraph w
JOIN paragraph r ON r.decision_id = w.decision_id        -- self-join: a paragraph with a paragraph
WHERE w.decision_id = :d
  AND w.kind = 'W' AND w.body REGEXP :topic AND w.body REGEXP :rel  -- a witness summary with reliability words
  AND r.kind = 'R' AND r.note = '' AND r.body REGEXP :topic         -- the court's own reasoning, same topic
  AND r.para_no > w.para_no                                         -- that comes later
  AND (SELECT COUNT(*) FROM paragraph r2                            -- subquery: keep only the first two
       WHERE r2.decision_id = w.decision_id AND r2.kind = 'R' AND r2.note = ''
         AND r2.body REGEXP :topic AND r2.para_no > w.para_no AND r2.seq < r.seq) < 2
ORDER BY w.seq, r.seq
LIMIT 6
"""


def read_together(db, decisions, trx):
    """Witness/expert summaries with reliability words, next to later court reasoning
    on the same topic. Suggests reading - never judges."""
    pairs = {}
    for d in db.execute("SELECT decision_id, name FROM decision ORDER BY decision_id").fetchall():
        by_no = {p.number: p for p in decisions[d["name"]]}
        found = []
        for row in db.execute(READ_TOGETHER, {"d": d["decision_id"], "topic": trx.pattern,
                                              "rel": RELIABILITY.pattern}).fetchall():
            w, r = by_no[row["w_no"]], by_no[row["r_no"]]
            words = sorted({m.group(0).lower() for m in RELIABILITY.finditer(w.text)})
            found.append((w, r, words))
        pairs[d["name"]] = found
    return pairs


def save_links(db, links):
    """Store the paragraph links. The primary key keeps each link only once."""
    for i, l in enumerate(links):
        db.execute("INSERT OR IGNORE INTO para_link VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (l["sp"].decision_id, l["sp"].number, l["tp"].decision_id, l["tp"].number,
                    l["stance"], "|".join(l["words"]), l["ref"], l["pos"], i))
    db.commit()


def link_groups(db, decisions):
    """The cited paragraphs, most-cited first (GROUP BY), each with its links."""
    para = {(p.decision_id, p.number): p for ps in decisions.values() for p in ps}
    groups = []
    for g in db.execute("""
            SELECT d.name, l.tgt_id, l.tgt_no
            FROM para_link l JOIN decision d ON d.decision_id = l.tgt_id
            GROUP BY l.tgt_id, l.tgt_no
            ORDER BY COUNT(DISTINCT l.src_id) DESC, COUNT(*) DESC, l.tgt_no, MIN(l.ord)""").fetchall():
        links = []
        for l in db.execute("SELECT * FROM para_link WHERE tgt_id = ? AND tgt_no = ? ORDER BY ord",
                            (g["tgt_id"], g["tgt_no"])).fetchall():
            sp = para[(l["src_id"], l["src_no"])]
            links.append({"src": sp.decision, "sp": sp, "tp": para[(l["tgt_id"], l["tgt_no"])],
                          "stance": l["stance"], "words": l["words"].split("|") if l["words"] else [],
                          "pos": l["pos"], "ref": l["ref"]})
        groups.append(((g["name"], g["tgt_no"]), links))
    return groups


# =============================================================================
# PARAGRAPH LINKS BETWEEN COURTS
# =============================================================================
# Paragraph links: where a higher court points to a paragraph of the court below.
#
# Higher courts cite the paragraphs they review, e.g. "(reasons, at paragraph 82)".
# JusticeLens follows those numbers and shows the words each court uses
# ("erred", "correctly"). It never decides which court was right.

def stance_words(text):
    """Words a court uses about a court decision (shown, never judged).
    Only the court's own words count: quotations are removed, and only
    sentences that mention a court or judge are read."""
    text = QUOTED.sub(" ", text)
    sents = [x for x in SENT_END.split(text) if COURT_IN_SENTENCE.search(x)]
    text = " | ".join(sents)
    agree = list(AGREE_WORDS.finditer(text))
    spans = [(m.start(), m.end()) for m in agree]
    error = [m for m in ERROR_WORDS.finditer(text)
             if not any(m.start() < b and a < m.end() for a, b in spans)
             and not NEGATED.search(text[max(0, m.start() - 40):m.start()])]
    ag = sorted({" ".join(m.group(0).split()) for m in agree})
    er = sorted({" ".join(m.group(0).split()) for m in error})
    if er and ag:
        return "both", er + ag
    if er:
        return "error", er
    if ag:
        return "agree", ag
    return "describes", []


def expand_numbers(spec):
    nums = []
    for part in re.split(r"\s*(?:,\s*and|,|and)\s*", spec):
        m = re.match(r"(\d+)\s*(?:-|–|to)\s*(\d+)", part)
        if m:
            a, b = m.group(1), m.group(2)
            if int(b) < int(a) and len(b) < len(a):          # "111-13" means 111 to 113
                b = a[:len(a) - len(b)] + b
            a, b = int(a), int(b)
            if 0 <= b - a <= 12:
                nums.extend(range(a, b + 1))
        elif part.strip().isdigit():
            nums.append(int(part))
    return nums


def find_links(decisions):
    """Return every paragraph reference from one decision to another one in the set."""
    names = list(decisions)
    if len(names) < 2:
        return []
    cite_rx = {}
    for n in names:
        m = re.match(r"^(\d{4})\s+([A-Za-z]+)\s+(\d+)$", n)
        if m:
            cite_rx[n] = re.compile(rf"\b{m.group(1)}\s*{m.group(2)}\s*{m.group(3)}\b", re.I)
    appeal = next((n for n in names[1:] if re.search(r"\bFCA\b|\bCA\b|APPEAL", n, re.I)), None)
    lookup = {(d, p.number): p for d, ps in decisions.items() for p in ps}
    links = []
    for i, src in enumerate(names):
        for p in decisions[src]:
            for m in PARA_REF.finditer(p.text):
                before = p.text[max(0, m.start() - 160):m.start()]
                after = p.text[m.end():m.end() + 60]
                seg = re.split(r"[;:]\s(?!$)|\(", before)[-1] if before else ""
                short_case = re.search(r"\b[A-Z][\w’'.]*(?:\s*\([^)]*\))?,\s*at\s*$", before[-40:])
                sent = SENT_END.split(p.text[max(0, m.start() - 400):m.start()])[-1]
                target = None
                for n, rx in cite_rx.items():                    # an explicit citation of one of our decisions
                    if n != src and rx.search(before[-120:]):
                        target = n
                if target is None and re.match(r"\s*of the (?:reasons|decision|judgment)", after, re.I):
                    if APPEAL_WORDS.search(after) and appeal and appeal != src:
                        target = appeal
                    elif TRIAL_WORDS.search(after):
                        target = names[0]
                    elif i > 0:
                        target = names[i - 1]
                if target is None:
                    if OTHER_CASE.search(seg) or OTHER_CASE.search(before[-60:]) or short_case:
                        continue                                  # another case: not ours
                    if i > 0 and re.search(r"\breasons\b", seg, re.I) and not re.search(r"my colleague", sent, re.I):
                        target = names[i - 1]                    # "(reasons, at paragraph 82)"
                    elif SELF_WORDS.search(sent):
                        target = src                              # a dissent answering the majority
                    elif i > 0 and TRIAL_WORDS.search(sent):
                        target = names[0]
                    elif i > 0 and appeal and appeal != src and APPEAL_WORDS.search(sent):
                        target = appeal
                    elif i > 0 and re.search(r"\breasons of the\b", sent, re.I):
                        target = names[0]
                if target is None or names.index(target) > i:
                    continue
                for num in expand_numbers(m.group(1)):
                    tp = lookup.get((target, num))
                    if tp is None or (target == src and num == p.number):
                        continue
                    kind, words = stance_words(p.text)
                    links.append({"src": src, "sp": p, "tgt": target, "tp": tp, "stance": kind, "words": words,
                                  "pos": m.start(), "ref": m.group(0)})
    # remove exact duplicates
    seen, out = set(), []
    for l in links:
        key = (l["src"], l["sp"].number, l["tgt"], l["tp"].number)
        if key not in seen:
            seen.add(key)
            out.append(l)
    return out


def read_on(decisions, p, limit=3):
    """Later paragraphs in the same section that use error or agreement words about a court."""
    ps = decisions[p.decision]
    idx = next(k for k, q in enumerate(ps) if q.number == p.number)
    found = []
    for q in ps[idx + 1:idx + 7]:
        if q.section != p.section or q.reasons != p.reasons:
            break
        kind, words = stance_words(q.text)
        if kind != "describes" and re.search(r"trial judge|Federal Court|the judge|Court of Appeal", q.text):
            found.append((q, words[:2]))
    return found[:limit]


# =============================================================================
# STEP 4: SHOW (terminal and report.html)
# =============================================================================
# Step 4 (SHOW): print the results in the terminal and build report.html.
# The numbers come from the SQL queries in step 3.

def excerpt_at(text, pos, ref):
    """A short piece of text around a paragraph reference, with the reference highlighted."""
    start, end = max(0, pos - 190), min(len(text), pos + len(ref) + 80)
    if start > 0:
        start = text.find(" ", start) + 1
    if end < len(text):
        end = text.rfind(" ", pos + len(ref), end) if text.rfind(" ", pos + len(ref), end) > 0 else end
    piece = html.escape(text[start:end])
    piece = piece.replace(html.escape(ref), f"<mark>{html.escape(ref)}</mark>", 1)
    return ("… " if start > 0 else "") + piece + (" …" if end < len(text) else "")


STANCE_TEXT = {"error": "error words", "agree": "agreement words", "both": "error and agreement words",
               "describes": "describes it"}


def label_of(p):
    """Short label, e.g. 'A · One side's argument · Ewert's side'."""
    text = f"{p.kind} · {KINDS[p.kind]}"
    if p.kind == "A" and p.side:
        text += f" · {p.side}"
    if p.kind == "R" and p.note:
        text = "R · Court's own words"
    return text


def why_of(p):
    """The clue words behind the label, plus any clues for other kinds."""
    names = {"W": "witness", "A": "argument", "R": "reasoning", "E": "earlier court"}
    main = ", ".join(p.clues.get(p.kind, [])) if p.kind != "N" else ""
    parts = []
    if p.note:
        parts.append(p.note)
    if main:
        parts.append("clue words: " + main)
    others = [f"{names[k]}: {', '.join(v[:3])}" for k, v in p.clues.items() if k != p.kind and v]
    if others:
        parts.append("also found (" + "; ".join(others) + ")")
    return " | ".join(parts) or "no clue words"


USE_COLOR = sys.stdout.isatty() or os.environ.get("TERM_PROGRAM") == "vscode"
COL = {"W": "33", "A": "34", "R": "32", "N": "90", "b": "1", "dim": "2", "warn": "33;1"}


def c(text, code):
    return f"\033[{COL[code]}m{text}\033[0m" if USE_COLOR else text


def excerpt(text, trx=None, width=380):
    m = trx.search(text) if trx else None
    if len(text) <= width:
        return text
    start = max(0, (m.start() - width // 3) if m else 0)
    end = min(len(text), start + width)
    if start > 0:
        start = text.find(" ", start) + 1
    if end < len(text):
        end = text.rfind(" ", start, end)
    return ("… " if start > 0 else "") + text[start:end] + (" …" if end < len(text) else "")


def print_report(db, decisions, topic, trx, matches, pairs, folder, groups):
    line = "─" * 78
    print()
    print(c("JusticeLens", "b") + "  ·  sorts the record, does not decide")
    print(c(line, "dim"))
    print(f"Read {len(decisions)} decision(s) from: {folder.name}/")
    print()
    print(f"{'Decision':<22}{'Paragraphs':>11}{'W':>6}{'A':>6}{'R':>6}{'Not sorted':>12}")
    for n in kind_counts(db):                        # SQL: GROUP BY decision
        cells = "".join(c(str(n[k]).rjust(w), k) for k, w in (("W", 6), ("A", 6), ("R", 6), ("N", 12)))
        print(f"{n['name']:<22}{n['total']:>11}" + cells)
    print(c("W = witness/expert summary   A = one side's argument   R = court's own reasoning", "dim"))
    for d, sides in side_counts(db):                 # SQL: GROUP BY side
        if sides:
            print(c(f"   {d}: arguments by side - " + ", ".join(f"{k} {v}" for k, v in sides), "dim"))
    print()
    total = sum(len(v) for v in matches.values())
    print(c(f"Topic: {topic}", "b") + f"  ->  {total} paragraph(s) across {len(decisions)} court(s)")
    print(c(line, "dim"))
    for d, ps in matches.items():
        print(c(d, "b") + c(f"   ({len(ps)} paragraph(s))", "dim"))
        if not ps:
            print(c("   none mention this topic", "dim"))
        for p in ps[:8]:
            who = "" if p.reasons == "Main reasons" else c(f"  [{p.reasons}]", "warn")
            clues = ", ".join(p.clues.get(p.kind, [])[:3]) if p.kind != "N" else p.note
            print(f"   ¶{p.number:<4} {c(label_of(p), p.kind)}{who}")
            print(c(f"          why: {clues}", "dim"))
            snippet = textwrap.shorten(excerpt(p.text, trx, 200), 92, placeholder=" …")
            print(c(f"          \"{snippet}\"", "dim"))
        if len(ps) > 8:
            print(c(f"   … {len(ps) - 8} more in report.html", "dim"))
        print()
    if groups is not None:
        print(c("Paragraph links: where each court points to another court's paragraph", "b"))
        print(c("   JusticeLens follows the paragraph numbers the courts cite and shows the words they use.", "dim"))
        print(c("   It does not decide which court was right.", "dim"))
        print(c(line, "dim"))
        if not groups:
            print(c("   no paragraph links found", "dim"))
        for (tgt, num), ls in groups[:6]:
            tp = ls[0]["tp"]
            print(f"   {c(tgt, 'b')} ¶{num}  " +
                  c(textwrap.shorten(tp.text, 80, placeholder=' …'), "dim"))
            for l in ls:
                sp = l["sp"]
                who = "" if sp.reasons == "Main reasons" else c(f" [{sp.reasons}]", "warn")
                w = f": {', '.join(l['words'][:3])}" if l["words"] else ""
                print(f"      <- {l['src']} ¶{sp.number}{who}  ({STANCE_TEXT[l['stance']]}{w})")
                for q, words in read_on(decisions, sp):
                    print(c(f"           read on: ¶{q.number} ({', '.join(words)})", "dim"))
            print()
        if len(groups) > 6:
            print(c(f"   … {len(groups) - 6} more linked paragraphs in report.html", "dim"))
        print()
    print(c("Read together (same decision)", "b") +
          c("  - JusticeLens does not say whether these conflict", "dim"))
    print(c(line, "dim"))
    any_pair = False
    for d, plist in pairs.items():
        for w, r, words in plist:
            any_pair = True
            print(f"   {d:<20} ¶{w.number} {c('[W]', 'W')} ({', '.join(words[:3])})  <->  ¶{r.number} {c('[R]', 'R')}")
    if not any_pair:
        print(c("   none for this topic - try another topic", "dim"))
    print()
    print(c("⚠  Every witness/expert summary is NOT checked against the actual testimony.", "warn"))
    print(c("   Labels come from simple clue words and can be wrong. Read each paragraph yourself.", "dim"))


CSS = """
:root{--ink:#1c2333;--muted:#5b6475;--paper:#f6f4ef;--line:#e3dfd6;--navy:#1d2b4f;
--W:#b45309;--Wb:#fdf0d5;--A:#1d4ed8;--Ab:#e0e9fd;--R:#047857;--Rb:#dcf3ea;--N:#4b5563;--Nb:#eceef1}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);
font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
header{background:var(--navy);color:#fff;padding:28px 40px 22px}
header h1{margin:0;font:700 30px/1.1 Georgia,"Times New Roman",serif;letter-spacing:.3px}
header .tag{margin-top:6px;color:#c9d3ea;font-size:15px}
header .meta{margin-top:14px;font-size:13px;color:#aab6d3}
.rules{display:grid;grid-template-columns:repeat(4,1fr);gap:0;background:#fff;border-bottom:1px solid var(--line)}
.rules div{padding:12px 18px;font-size:13px;color:var(--muted);border-right:1px solid var(--line)}
.rules b{display:block;color:var(--ink);font-size:14px}
main{padding:24px 40px 40px;max-width:1500px}
h2{font:700 20px/1.2 Georgia,serif;margin:28px 0 4px}
.sub{color:var(--muted);font-size:13.5px;margin:0 0 14px}
.over{background:#fff;border:1px solid var(--line);border-radius:10px;padding:8px 18px}
.orow{display:grid;grid-template-columns:170px 90px 1fr;align-items:center;gap:14px;padding:9px 0;border-bottom:1px solid var(--line)}
.orow:last-child{border-bottom:0}.orow .n{color:var(--muted);font-size:13px}
.bar{display:flex;height:22px;border-radius:6px;overflow:hidden;gap:2px;background:#fff}
.bar span{display:flex;align-items:center;justify-content:center;color:#fff;font-size:12px;font-weight:600;min-width:22px}
.bar .W{background:var(--W)}.bar .A{background:var(--A)}.bar .R{background:var(--R)}.bar .N{background:#9aa1ad}
.sides{font-size:12px;color:var(--muted);margin-top:4px}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:var(--muted);margin:10px 2px 0}
.legend i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.cols{display:grid;gap:16px;align-items:start}
.col h3{margin:0 0 10px;font-size:15px;background:var(--navy);color:#fff;padding:9px 12px;border-radius:8px}
.col h3 small{font-weight:400;color:#c9d3ea}
.card{background:#fff;border:1px solid var(--line);border-left:5px solid var(--N);border-radius:8px;padding:10px 12px;margin-bottom:10px}
.card.W{border-left-color:var(--W)}.card.A{border-left-color:var(--A)}.card.R{border-left-color:var(--R)}
.top{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pn{font:700 16px Georgia,serif}
.chip{font-size:12px;font-weight:600;padding:2px 8px;border-radius:999px}
.chip.W{background:var(--Wb);color:var(--W)}.chip.A{background:var(--Ab);color:var(--A)}
.chip.R{background:var(--Rb);color:var(--R)}.chip.N{background:var(--Nb);color:var(--N)}
.who{font-size:12px;font-weight:600;color:#9a3412;background:#ffedd5;padding:2px 8px;border-radius:999px}
.sec{font-size:12px;color:var(--muted);margin-top:4px}
.ex{margin:6px 0;font-size:14px}
mark{background:#fff3a3;padding:0 2px;border-radius:2px}
.why{font-size:12px;color:var(--muted)}
.warn{font-size:12px;color:#92400e;margin-top:5px}
details{margin-top:6px;font-size:13px}summary{cursor:pointer;color:var(--A)}
details p{margin:6px 0 0;color:#333}
.pair{display:grid;grid-template-columns:1fr 34px 1fr;align-items:center;margin-bottom:12px}
.pair .arrow{text-align:center;font-size:20px;color:var(--muted)}
.pair .card{margin:0}
.dname{font-size:13px;font-weight:600;color:var(--navy);margin:14px 0 6px}
.empty{color:var(--muted);font-style:italic;font-size:14px}
.chain{display:grid;grid-template-columns:1fr 34px 1fr;gap:6px;align-items:start;margin-bottom:22px}
.chain .arrow{text-align:center;font-size:22px;color:var(--muted);padding-top:40px}
.link{background:#fff;border:1px solid var(--line);border-left:5px solid #9aa1ad;border-radius:8px;padding:8px 12px;margin-bottom:8px;font-size:13.5px}
.link.error{border-left-color:#b91c1c}.link.agree{border-left-color:#047857}.link.both{border-left-color:#7c3aed}
.link .st{margin-left:8px;font-size:12px;color:var(--muted)}
.link p{margin:4px 0 0}
.readon{font-size:12px;color:var(--muted);margin-top:4px}
footer{border-top:1px solid var(--line);padding:18px 40px 30px;color:var(--muted);font-size:13px;max-width:1500px}
"""


def card_html(p, trx, full=True):
    e = html.escape
    def hl(s):
        s = e(s)
        return trx.sub(lambda m: f"<mark>{m.group(0)}</mark>", s) if trx else s
    who = "" if p.reasons == "Main reasons" else f'<span class="who">{e(p.reasons)}</span>'
    sec = f'<div class="sec">Section: {e(p.section)}</div>' if p.section else ""
    warn = ('<div class="warn">⚠ Not checked against the actual testimony - '
            'JusticeLens cannot see transcripts.</div>') if p.kind == "W" else ""
    short = excerpt(p.text, trx)
    more = (f"<details><summary>Full paragraph</summary><p>{hl(p.text)}</p></details>"
            if full and len(short) < len(p.text) else "")
    return (f'<div class="card {p.kind}"><div class="top"><span class="pn">¶ {p.number}</span>'
            f'<span class="chip {p.kind}">{e(label_of(p))}</span>{who}</div>{sec}'
            f'<p class="ex">{hl(short)}</p><div class="why">Why this label: {e(why_of(p))}</div>'
            f'{warn}{more}</div>')


def build_html(db, decisions, topic, trx, matches, pairs, folder, groups):
    e = html.escape
    now = datetime.now().strftime("%d %b %Y, %H:%M")
    out = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
           f"<title>JusticeLens report - {e(topic)}</title><style>{CSS}</style></head><body>"]
    out.append(f"<header><h1>JusticeLens</h1><div class='tag'>Sorts the record. Does not decide.</div>"
               f"<div class='meta'>{len(decisions)} decision(s) from <b>{e(folder.name)}/</b> · "
               f"topic: <b>{e(topic.replace('|', ' | '))}</b> · {now}</div></header>")
    out.append("<div class='rules'>"
               "<div><b>1 · Sources, not verdicts</b>Shows paragraphs and numbers. Gives no answer.</div>"
               "<div><b>2 · Labels what is unchecked</b>Witness summaries are not the testimony itself.</div>"
               "<div><b>3 · Shows disagreement</b>Each court in its own column, in its own words.</div>"
               "<div><b>4 · Question every label</b>Labels come from clue words and can be wrong.</div>"
               "</div><main>")

    # Overview
    out.append("<h2>What is in each decision</h2><p class='sub'>Every numbered paragraph, "
               "sorted by kind. Labels are suggestions to check, not findings.</p><div class='over'>")
    for n, (d, sides) in zip(kind_counts(db), side_counts(db)):
        segs = "".join(f"<span class='{k}' style='flex:{n[k]}' title='{e(KINDS[k])}: {n[k]}'>{n[k]}</span>"
                       for k in "WARN" if n[k])
        side_txt = (" · ".join(f"{e(k)}: {v}" for k, v in sides)) if sides else "none"
        out.append(f"<div class='orow'><b>{e(d)}</b><span class='n'>{n['total']} paragraphs</span>"
                   f"<div><div class='bar'>{segs}</div><div class='sides'>Arguments by side - {side_txt}</div></div></div>")
    out.append("</div><div class='legend'>" + "".join(
        f"<span><i style='background:var(--{k})'></i>{k} · {e(KINDS[k])}</span>" if k != "N" else
        f"<span><i style='background:#9aa1ad'></i>Not sorted</span>" for k in "WARN") + "</div>")

    # Paragraph links
    if groups is not None:
        out.append("<h2>Paragraph links: how each court reads the court below</h2><p class='sub'>Higher courts cite "
                   "the exact paragraphs they review. JusticeLens follows those numbers and shows the words each court "
                   "uses about them (for example “erred” or “correctly”). It does not decide which court was right.</p>")
        if not groups:
            out.append("<p class='empty'>No paragraph links found.</p>")
        for (tgt, num), ls in groups[:8]:
            out.append(f"<div class='chain'><div><div class='dname'>{e(tgt)} - the paragraph being reviewed</div>"
                       f"{card_html(ls[0]['tp'], trx)}</div><div class='arrow'>←</div><div>")
            out.append("<div class='dname'>Where other courts point to it</div>")
            for l in ls:
                sp = l["sp"]
                w = f": {e(', '.join(l['words'][:3]))}" if l["words"] else ""
                who = "" if sp.reasons == "Main reasons" else f" <span class='who'>{e(sp.reasons)}</span>"
                more = "".join(f"<div class='readon'>read on: ¶{q.number} ({e(', '.join(words))})</div>"
                               for q, words in read_on(decisions, sp))
                out.append(f"<div class='link {l['stance']}'><b>{e(l['src'])} ¶{sp.number}</b>{who}"
                           f"<span class='st'>{STANCE_TEXT[l['stance']]}{w}</span>"
                           f"<p>{excerpt_at(sp.text, l['pos'], l['ref'])}</p>{more}</div>")
            out.append("</div></div>")
        if len(groups) > 8:
            rest = ", ".join(f"{e(t)} ¶{n} ({len(ls)})" for (t, n), ls in groups[8:])
            out.append(f"<p class='sub'>Other linked paragraphs (number of links): {rest}</p>")

    # Side by side
    out.append(f"<h2>Topic side by side: “{e(topic.replace('|', ' / '))}”</h2>"
               "<p class='sub'>Each court's paragraphs on this topic, in reading order. "
               "JusticeLens does not say which court is right.</p>")
    out.append(f"<div class='cols' style='grid-template-columns:repeat({max(1, len(matches))},minmax(0,1fr))'>")
    for d, ps in matches.items():
        out.append(f"<div class='col'><h3>{e(d)} <small>· {len(ps)} paragraph(s)</small></h3>")
        out.extend(card_html(p, trx) for p in ps)
        if not ps:
            out.append("<p class='empty'>No paragraphs mention this topic.</p>")
        out.append("</div>")
    out.append("</div>")

    # Read together
    out.append("<h2>Read together</h2><p class='sub'>Inside one decision: a witness or expert summary that "
               "uses words about reliability, placed next to the court's own reasoning on the same topic. "
               "JusticeLens does not say whether they conflict - only that they are worth reading together.</p>")
    any_pair = False
    for d, plist in pairs.items():
        if not plist:
            continue
        any_pair = True
        out.append(f"<div class='dname'>{e(d)}</div>")
        for w, r, words in plist:
            out.append(f"<div class='pair'>{card_html(w, trx, False)}<div class='arrow'>↔</div>"
                       f"{card_html(r, trx, False)}</div>")
    if not any_pair:
        out.append("<p class='empty'>No pairs for this topic. Try another topic.</p>")

    out.append("</main><footer><b>How labels are made.</b> Each kind of passage has clue words "
               "(for example “testified” for a witness summary, “submits” for an argument, “I find” or “erred” for the "
               "court's reasoning). Strong clues count 2 points and weak clues 1; the kind whose strong clue comes first "
               "gets 2 extra points, and the highest total wins. A witness summary or an argument needs at least one strong "
               "clue. If no witness, side or earlier court is speaking, the paragraph is labelled as the court's own words. "
               "A paragraph stays “Not sorted” if two kinds tie, if it describes an earlier court's decision, or if it "
               "mostly quotes a law. For arguments, the words just before the argument verb show whose side it is."
               "<br><br><b>JusticeLens never writes a recommended conclusion.</b> It works only with published "
               "reasons for judgment, never with transcripts, so every witness or expert summary is the judge's "
               "description, not the witness's own words.</footer></body></html>")
    return "".join(out)


# =============================================================================
# THE TEST AND RUNNING THE PROGRAM
# =============================================================================

# ---------------------------------------------------------------------------
# SETTINGS - change these and press Run
# ---------------------------------------------------------------------------
TOPIC = "burden|onus"          # words to look for; use | to mean "or"
DECISIONS_FOLDER = "decisions"  # where your .txt decisions are saved
TEST_SIZE = 15                  # passages in the hand-labelling test
TEST_SEED = 499                 # keeps the random test passages the same each time

BASE = Path(__file__).resolve().parent

EWERT_LINKS = [
    ("2015_FC_1093.txt", "https://canlii.ca/t/gl9d9"),
    ("2016_FCA_203.txt", "https://canlii.ca/t/gss4v"),
    ("2018_SCC_30.txt", "https://www.canlii.org/en/ca/scc/doc/2018/2018scc30/2018scc30.html"),
]


# ---------------------------------------------------------------------------
# The 15-passage hand-labelling test
# ---------------------------------------------------------------------------
SHEET = "test_sheet.txt"
LABEL_HELP = """Label each passage YOURSELF before you look at JusticeLens's labels.
Type ONE letter after "MY LABEL:" and save the file.
  W = the judge's summary of what a witness or expert said
  A = one side's argument
  R = the court's own reasoning
  O = none of these / other
Then run:  python justicelens.py --test
"""


def make_test(decisions, path):
    rng = random.Random(TEST_SEED)
    names = list(decisions)
    per = [TEST_SIZE // len(names) + (1 if i < TEST_SIZE % len(names) else 0) for i in range(len(names))]
    chosen = []
    for name, k in zip(names, per):
        pool = [p for p in decisions[name] if len(p.text.split()) >= 15]
        chosen += rng.sample(pool, min(k, len(pool)))
    rng.shuffle(chosen)
    out = ["JusticeLens hand-labelling test sheet", "=" * 60, LABEL_HELP, "=" * 60, ""]
    for i, p in enumerate(chosen, 1):
        out.append(f"#{i} | {p.decision} | para {p.number}")
        out.append(textwrap.fill(p.text, 90))
        out.append("MY LABEL: ")
        out.append("-" * 60)
    path.write_text("\n".join(out), encoding="utf-8")
    print(f"Test sheet saved: {path.name}  ({len(chosen)} passages)")
    print("Open it, label every passage yourself, save it, then run:  python justicelens.py --test")


def run_test(decisions, path):
    if not path.exists():
        print(f"No {path.name} yet. Make one first:  python justicelens.py --make-test")
        return
    lookup = {(p.decision, p.number): p for ps in decisions.values() for p in ps}
    rows, cur = [], None
    for line in read_text(path).splitlines():
        h = re.match(r"^#(\d+)\s*\|\s*(.+?)\s*\|\s*para\s*(\d+)", line)
        if h:
            cur = (int(h.group(1)), h.group(2), int(h.group(3)))
            continue
        lab = re.match(r"^MY LABEL:\s*([A-Za-z]?)", line)
        if lab and cur:
            rows.append((cur, lab.group(1).upper()))
            cur = None
    done = [(c_, m) for c_, m in rows if m in "WARO" and m]
    missing = len(rows) - len(done)
    if not done:
        print("No labels found yet. Type W, A, R or O after each 'MY LABEL:' and save the file.")
        return
    to_letter = {"W": "W", "A": "A", "R": "R", "N": "O"}
    matched, mismatches = 0, []
    table = {m: {j: 0 for j in "WARO"} for m in "WARO"}
    for (i, dec, num), mine in done:
        p = lookup.get((dec, num))
        if p is None:
            print(f"  #{i}: could not find {dec} para {num} - skipped")
            continue
        jl = to_letter[p.kind]
        table[mine][jl] += 1
        if jl == mine:
            matched += 1
        else:
            mismatches.append((i, dec, num, mine, jl, ", ".join(p.clues.get(p.kind, [])) or p.note))
    n = sum(sum(r.values()) for r in table.values())
    lines = [
        "JusticeLens vs. my own labels",
        "=" * 60,
        f"Passages compared: {n}" + (f"   (not labelled yet: {missing})" if missing else ""),
        f"JusticeLens matched my label on {matched} of {n} passages ({matched / n:.0%}).",
        "",
        "                    JusticeLens said:   W    A    R    O",
    ]
    names = {"W": "witness/expert", "A": "argument", "R": "reasoning", "O": "other"}
    for m in "WARO":
        r = table[m]
        lines.append(f"  I said {m} ({names[m]:<14})       {r['W']:>3}  {r['A']:>3}  {r['R']:>3}  {r['O']:>3}")
    lines += ["", "Where we disagreed:"]
    for i, dec, num, mine, jl, why in mismatches:
        lines.append(f"  #{i:<2} {dec} para {num}: I said {mine}, JusticeLens said {jl}  (clues: {why})")
    if not mismatches:
        lines.append("  none")
    lines += ["", "O = other / Not sorted. JusticeLens's labels are suggestions; mine are the reference."]
    report = "\n".join(lines)
    print(report)
    (BASE / "test_results.txt").write_text(report, encoding="utf-8")
    print("\nSaved: test_results.txt")


# ---------------------------------------------------------------------------
def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if os.name == "nt":
        os.system("")  # turns on colours in the Windows terminal

    ap = argparse.ArgumentParser(description="JusticeLens: sorts the record, does not decide.")
    ap.add_argument("--topic", help='words to look for, e.g. "burden|onus"')
    ap.add_argument("--folder", help="folder with .txt decisions")
    ap.add_argument("--make-test", action="store_true", help="make the hand-labelling test sheet")
    ap.add_argument("--test", action="store_true", help="compare JusticeLens with your labels")
    ap.add_argument("--no-open", action="store_true", help="do not open the report in a browser")
    args = ap.parse_args()

    (BASE / DECISIONS_FOLDER).mkdir(exist_ok=True)
    folder = BASE / (args.folder or DECISIONS_FOLDER)
    db = open_db(BASE / "justicelens.db")
    if folder.exists():
        load_folder(db, folder)                     # steps 1-3: READ, LABEL, STORE
    decisions = all_paragraphs(db)

    if not decisions:
        print(f"\nNo decisions found in the '{folder.name}' folder.")
        print("Save the three Ewert v. Canada decisions there as .txt files with these names:")
        for fname, link in EWERT_LINKS:
            print(f"   {fname:<18} {link}")
        print("(Open each link, Ctrl+A, Ctrl+C, paste into a new file in 'decisions', save.)")
        return

    if args.make_test:
        make_test(decisions, BASE / SHEET)
        return
    if args.test:
        run_test(decisions, BASE / SHEET)
        return

    topic = args.topic or TOPIC
    trx = topic_regex(topic)
    matches = topic_matches(db, trx)                # SQL: WHERE body REGEXP topic
    pairs = read_together(db, decisions, trx)       # SQL: self-join + subquery
    save_links(db, find_links(decisions))
    groups = link_groups(db, decisions)             # SQL: GROUP BY cited paragraph

    print_report(db, decisions, topic, trx, matches, pairs, folder, groups)    # step 4: SHOW
    out = BASE / "report.html"
    out.write_text(build_html(db, decisions, topic, trx, matches, pairs, folder, groups), encoding="utf-8")
    print(f"\nReport saved: {out.name}" + ("" if args.no_open else "  (opening in your browser)"))
    if not args.no_open:
        webbrowser.open(out.as_uri())


if __name__ == "__main__":
    main()
