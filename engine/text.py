"""Script detection, normalising and comparing words. Harakat and ZWJ/ZWNJ are never stripped from output."""
import difflib
import re
import unicodedata

BANGLA = re.compile(r"[\u0980-\u09FF]")
ARABIC = re.compile(r"[\u0621-\u064A\u0660-\u0669\u0671-\u06D3\u06F0-\u06F9]")
LATIN = re.compile(r"[A-Za-z]")
MARKS = re.compile(r"[\u064B-\u065F\u0670\u06D6-\u06ED\u08D3-\u08FF\u0640]")
UNREADABLE = "[অস্পষ্ট]"


def nfc(text):
    return unicodedata.normalize("NFC", text)


def bare(word):
    """Arabic letters only, for matching two readings of the same word."""
    return "".join(ARABIC.findall(MARKS.sub("", word)))


def cut_loop(text):
    """Loop guard: cut output that repeats the same 1-8 words over and over. Returns (text, was_cut)."""
    stuck = re.search(r"([^\s.\-_…\u0640*=]{1,6}?)\1{7,}", text)  # the same letters over and over
    if stuck:
        return (text[:stuck.start()] + stuck.group(1) * 2).strip(), True
    words = text.split()
    for size in range(1, 9):
        for start in range(len(words) - size * 4 + 1):
            chunk = words[start:start + size]
            if not any(bare(w) or BANGLA.search(w) for w in chunk):
                continue  # rows of dots or dashes are printed blanks
            if all(words[start + i * size:start + (i + 1) * size] == chunk for i in range(1, 4)):
                return " ".join(words[:start + size]), True
    return text, False


def merge_readings(lines, page_text):
    """Compare line-by-line Arabic with the whole-page reading.

    lines: list of word lists. Same letters: the page form (better harakat) is taken. Different letters or
    extra words: the page form is taken only if the page reading did not lose much of the page.
    A word of the line reading is never deleted.
    Returns (merged word lists, per line {word index: doubt reason}, number of page words used nowhere).
    """
    flat = [(i, w) for i, ws in enumerate(lines) for w in ws]
    page = nfc(page_text).split()
    ours, theirs = [bare(w) or w for _, w in flat], [bare(w) or w for w in page]
    healthy = len(theirs) >= 0.85 * len(ours)
    ops = difflib.SequenceMatcher(None, ours, theirs, autojunk=False).get_opcodes()
    matched = {b + k for tag, a1, _, b, b2 in ops if tag == "equal" for k in range(b2 - b)}
    unmatched = {a for tag, a1, a2, _, _ in ops if tag != "equal" for a in range(a1, a2)}
    result = [[[w, None]] for _, w in flat]  # per word of the line reading: [form, doubt]
    core = re.compile(r"[\u0621-\u0655\u0670-\u06D3\u06D6-\u06ED]+")

    def same_word(a, form):
        old, new = core.findall(flat[a][1]), core.findall(form)
        if flat[a][1] != form and len(old) == 1 and len(new) == 1:  # keep the line reading's punctuation
            result[a][0] = [flat[a][1].replace(old[0], new[0]), "harakat"]

    used = set(matched)
    for tag, a1, a2, b1, b2 in ops:
        if tag == "equal":
            for k in range(a2 - a1):
                if bare(flat[a1 + k][1]):
                    same_word(a1 + k, page[b1 + k])
            continue
        for a in range(a1, a2):
            if bare(flat[a][1]):
                result[a][0][1] = "letters"
        if not healthy:
            continue
        if tag == "replace" and a2 - a1 == b2 - b1:
            for a, b in zip(range(a1, a2), range(b1, b2)):
                if bare(flat[a][1]) and bare(page[b]) and difflib.SequenceMatcher(None, ours[a], theirs[b]).ratio() >= 0.5:
                    result[a][0] = [page[b], "letters"]
                    used.add(b)
        elif tag == "insert" and b2 - b1 <= 3 and flat:
            at = max(a1 - 1, 0)
            near = {ours[a] for a in unmatched if flat[a][0] == flat[at][0]}  # same line: moved, not missing
            add = [b for b in range(b1, b2) if bare(page[b]) and theirs[b] not in near]
            result[at] += [[page[b], "added"] for b in add]
            used.update(add)
    merged, doubts = [[] for _ in lines], [{} for _ in lines]
    for (i, _), forms in zip(flat, result):
        for form, doubt in forms:
            if doubt:
                doubts[i][len(merged[i])] = doubt
            merged[i].append(form)
    for a, (i, w) in enumerate(flat):  # a moved word (tables) may still have a partner elsewhere
        pos = merged[i].index(w) if w in merged[i] else None
        if pos is not None and doubts[i].get(pos) == "letters":
            b = next((k for k, t in enumerate(theirs) if k not in used and t == ours[a]), None)
            if b is not None:
                used.add(b)
                del doubts[i][pos]
                if page[b] != w:
                    doubts[i][pos] = "harakat"
    return merged, doubts, sum(bool(bare(w)) for k, w in enumerate(page) if k not in used)
