"""Name normalisation shared by the MP/party-official matcher and the AEC donor matcher.

Entity names in ABR/ASIC/AEC/GrantConnect differ in punctuation, legal suffixes and trust phrasing:
    "The Trustee for the SMITH FAMILY TRUST"
    "Smith Holdings Pty Ltd ATF Smith Family Trust"
    "SMITH HOLDINGS PTY. LIMITED as trustee for The Smith Family Trust"
    "Smith Family Trust"
All of the above should yield trust_name == "smith family" so they can be joined.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Legal-form tokens stripped for comparison (order matters: longest phrases first).
_SUFFIXES = [
    r"proprietary limited", r"pty\.? ?ltd\.?", r"pty\.? ?limited", r"proprietary", r"pty\.?",
    r"limited", r"ltd\.?", r"incorporated", r"inc\.?", r"corporation", r"corp\.?",
    r"co-operative", r"cooperative", r"co-op", r"association", r"assoc\.?",
    r"no liability", r"n\.?l\.?", r"l\.?l\.?c\.?", r"plc",
]
_SUFFIX_RE = re.compile(r"\b(?:" + "|".join(_SUFFIXES) + r")(?=\W|$)", re.I)

# Trust phrasing.
_TRUSTEE_FOR_RE = re.compile(
    r"^(?:the\s+)?trustees?\s+for\s+(?:the\s+)?(?P<trust>.+)$", re.I)
_ATF_RE = re.compile(
    r"^(?P<trustee>.+?)\s+(?:atf|a\.t\.f\.?|as\s+trustees?\s+for|as\s+the\s+trustees?\s+for|trustees?\s+for|in\s+its\s+capacity\s+as\s+trustee\s+(?:of|for))\s+(?:the\s+)?(?P<trust>.+)$",
    re.I)
_TRUST_WORDS = r"(?:family|discretionary|unit|investment|super(?:annuation)?\s+fund|superannuation|super|hybrid|testamentary|charitable|property|business|trading)"
_TRUST_TAIL_RE = re.compile(rf"(?:\s+{_TRUST_WORDS})*\s+trust(?:\s+(?:no\.?\s*)?\d+)?\s*$", re.I)
_TRUST_TAIL_TOKENS = {"family", "discretionary", "unit", "investment", "superannuation", "super", "fund",
                      "hybrid", "testamentary", "charitable", "property", "business", "trading", "trust"}

_STOP = {"the", "and", "of", "&"}

# Honorifics/post-nominals stripped from person names ("Dr Monique Ryan MP", "Hon. Anthony Albanese").
_HONORIFICS = {
    "mr", "mrs", "ms", "miss", "mx", "dr", "prof", "professor", "hon", "honourable", "the", "sir", "dame",
    "rev", "senator", "sen", "mp", "am", "ao", "ac", "obe", "mbe", "qc", "kc", "sc", "oam", "psm", "csc",
}


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def basic(s: str | None) -> str:
    """lowercase, ascii-fold, & → and, strip trailing (notes), strip punctuation, collapse whitespace."""
    if not s:
        return ""
    s = re.sub(r"\s*\([^)]*\)\s*$", "", fold(s))
    s = s.lower().replace("&", " and ").replace("’", "'")
    s = re.sub(r"['`]", "", s)
    s = re.sub(r"[^a-z0-9.\- ]+", " ", s)
    s = re.sub(r"(?<![a-z])\.|\.(?![a-z])", " ", s)  # stray dots
    return re.sub(r"\s+", " ", s).strip()


def strip_legal(s: str) -> str:
    s = _SUFFIX_RE.sub(" ", s)
    s = re.sub(r"[.\-]", " ", s)
    toks = [t for t in s.split() if t not in _STOP]
    # collapse runs of 2+ single letters (initialisms split by dots): 'i f p holdings' -> 'ifp holdings'
    out: list[str] = []
    run: list[str] = []
    for t in toks + [""]:
        if len(t) == 1 and t.isalpha():
            run.append(t)
            continue
        if run:
            out.append("".join(run) if len(run) > 1 else run[0])
            run = []
        if t:
            out.append(t)
    return " ".join(out)


@dataclass(frozen=True)
class NormName:
    norm: str                 # comparable full name (legal suffixes removed)
    trust_name: str | None    # trust identity, e.g. "smith family" for any Smith Family Trust phrasing
    trustee: str | None       # normalised trustee (company or person) if stated


def _trust_core(trust: str) -> str:
    """'smith family trust no 2' -> 'smith family'. Keeps one descriptive word (family/unit/...) so that
    'Smith Family Trust' and 'Smith Unit Trust' stay distinct."""
    t = basic(trust)
    t = re.sub(r"\s+(no\.?\s*)?\d+\s*$", "", t)
    t = re.sub(r"\s+trust\s*$", "", t)
    return strip_legal(t)


def normalise(name: str | None) -> NormName:
    b = basic(name)
    if not b:
        return NormName("", None, None)
    trust = trustee = None
    m = _TRUSTEE_FOR_RE.match(b)
    if m:
        trust = m.group("trust")
    else:
        m = _ATF_RE.match(b)
        if m:
            trustee, trust = m.group("trustee"), m.group("trust")
        elif _TRUST_TAIL_RE.search(b):
            trust = b
    trust_name = _trust_core(trust) if trust else None
    if trust_name == "":
        trust_name = None
    trustee_n = strip_legal(trustee) if trustee else None
    norm = trust_name if trust_name else strip_legal(b)
    return NormName(norm, trust_name, trustee_n or None)


def tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[\s\-]+", s) if t]


# ------------------------------------------------------------------ person names

@dataclass(frozen=True)
class PersonName:
    given: tuple[str, ...]    # normalised given names, in order
    surname: str
    raw: str

    @property
    def first(self) -> str:
        return self.given[0] if self.given else ""


def parse_person(raw: str, surname_first: bool | None = None) -> PersonName | None:
    """Parse 'DANIEL, Zoe' / 'Dr Monique Ryan MP' / 'Anthony John Abbott'."""
    if not raw:
        return None
    s = fold(raw)
    s = re.sub(r"\([^)]*\)", " ", s)  # nicknames in brackets
    if surname_first is None:
        surname_first = "," in s
    if surname_first and "," in s:
        sur, _, giv = s.partition(",")
        given = [t for t in tokens(basic(giv)) if t not in _HONORIFICS]
        sur_toks = [t for t in tokens(basic(sur)) if t not in _HONORIFICS]
        surname = " ".join(sur_toks)
    else:
        toks = [t for t in tokens(basic(s)) if t not in _HONORIFICS]
        if len(toks) < 2:
            return None
        surname, given = toks[-1], toks[:-1]
    given = [g.strip(".") for g in given if g.strip(".")]
    if not surname or not given:
        return None
    return PersonName(tuple(given), surname, raw)


_SURNAME_PARTICLES = {"van", "von", "de", "di", "da", "del", "la", "le", "mac", "st"}
