"""Name, title, licence and author rules for ingest.py.

All matching is done on a normalised name: the "Category:"/"File:" prefix and
the file extension removed, underscores, hyphens and dots turned into spaces,
case folded. Word-boundary matches are used throughout so that, for example,
"Motor Show" or "Motorsport" does not count as "Motor" (engine), "Grace" does
not count as "race" and "M340i" does not count as "M3".
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser


def normalise(name: str) -> str:
    name = re.sub(r"^(category|file):", "", name.strip(), flags=re.I)
    name = re.sub(r"\.(jpe?g|png|gif|tiff?|svg|webp|webm|ogv|pdf)$", "", name, flags=re.I)
    name = re.sub(r"[_\-,()\[\]]+", " ", name)
    return re.sub(r"\s+", " ", name).strip().casefold()


def _rx(*patterns: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.I)


# "motor" means engine in German, but not in "Motor Show", "Motorshow" (no word
# boundary anyway), "Motor Company", "General Motors" ...
_MOTOR = r"\bmotor\b(?!\s+(?:show|salon|expo|fair|festival|week|city|trend|museum|club|vehicles?|cars?|company|sport|classics?|days?|world|welt|messe|park|village|news|magazine|review))(?<!general motor)"

# ---------------------------------------------------------------------------
# Subcategories to skip: (reason, pattern), checked in this order.
# ---------------------------------------------------------------------------
SUBCAT_SKIP_RULES: list[tuple[str, re.Pattern]] = [
    ("interior/engine/detail", _rx(
        r"\binteriors?\b", r"\binnen", r"\binterieur\b", r"\bcockpits?\b", r"\bdashboards?\b",
        r"\barmaturenbrett", r"\bengines?\b", r"\bengine bay", _MOTOR, r"\bmotorraum",
        r"\bwheels?\b", r"\brims?\b", r"\bfelgen?\b", r"\btyres?\b", r"\btires?\b",
        r"\bbadges?\b", r"\bemblems?\b", r"\blogos?\b", r"\blights?\b", r"\blamps?\b",
        r"\bheadlights?\b", r"\btail ?lights?\b", r"\bscheinwerfer", r"\brückleuchten?",
        r"\bdetails?\b", r"\bseats?\b(?!\s+(?:le[oó]n|ibiza|arona|ateca|tarraco|alhambra|toledo|mii|cupra))",
        r"\bsteering\b", r"\bkeys?\b", r"\btrunks?\b", r"\bkofferraum", r"\bgearbox",
        r"\bgear (?:lever|stick|knob)", r"\bgrilles?\b", r"\bmirrors?\b",
        r"\binfotainment", r"\bparts?\b", r"\bcomponents?\b",
    )),
    ("police/emergency/military", _rx(
        r"\bpolic", r"polizei", r"\bpoliti", r"\bgarda\b", r"guardia di finanza", r"\bpolis\b", r"\bpolicj", r"\bpolícia",
        r"\bpolicía", r"\bpolizia", r"\bpoliisi", r"\bpolitsei", r"\bcarabinieri", r"\bgendarm",
        r"\bguardia civil", r"\bmossos", r"\bertzaintza", r"\brendőr", r"\bmilitsiya",
        r"\bemergency", r"\bambulan", r"\brescue", r"rettung", r"notarzt", r"\bkrankenwagen",
        r"\bsanität", r"\bred cross", r"\brotes kreuz", r"\bčervený kříž", r"\bzáchrann",
        r"feuerwehr", r"\bfire (?:service|brigade|department|engines?|fighting|rescue)", r"\bfirefight", r"\bhasič", r"\bpompiers?\b", r"\bbomberos\b",
        r"\bvigili del fuoco", r"\bbrandweer", r"\bmilitary", r"\bmilitär", r"\barmy\b",
        r"\barmed forces", r"\bbundeswehr", r"\bbundesheer", r"\bair force", r"\bnavy\b",
        r"\bcoast ?guard", r"\bborder (?:guard|police|patrol)", r"\bcustoms\b", r"\bzoll\b",
        r"\bsecurity\b", r"\bmarshals?\b", r"\bsheriff",
    )),
    ("motorsport/tuning", _rx(
        r"\bmotorsports?\b", r"\brally", r"\brallye", r"\bracing\b", r"\brace\b", r"\braces\b",
        r"\brace ?cars?\b", r"\brennwagen", r"\brennsport", r"\bwrc\b", r"\btcr\b", r"\bbtcc\b",
        r"\bdtm\b", r"\bwtcr\b", r"\bwtcc\b", r"\bgt[34]\b", r"\bcup cars?\b", r"\btouring cars?\b",
        r"\bdrift", r"\btuning\b", r"\btuned\b", r"\bmodified\b", r"\bcustom", r"\bwidebody\b",
        r"\bstance", r"\bessen motor show\b", r"\bsema\b", r"\bart cars?\b", r"\bsafety cars?\b",
        r"\bpace cars?\b", r"\bcompetition\b", r"\btune\b", r"\br5\b", r"\brally2\b",
        r"\bngtc\b",
    )),
    ("scale model/toy/prototype", _rx(
        r"\bscale models?\b", r"\bmodel cars?\b", r"\bmodellautos?\b", r"\bmodelle\b",
        r"\btoys?\b", r"\bspielzeug", r"\blego\b", r"\bdie ?cast", r"\bminiatures?\b",
        r"\bhot wheels\b", r"\bmatchbox\b", r"\bbburago\b", r"\bmaisto\b", r"\bsiku\b",
        r"\bherpa\b", r"\bwiking\b", r"\bpaper models?\b", r"\bpapercraft", r"\bdrawings?\b",
        r"\billustrations?\b", r"\bprototyp", r"\bproto\b", r"\bcamouflag", r"\berlkönig", r"\bdisguised\b",
        r"\btest (?:cars?|vehicles?|mules?)\b", r"\bspy\b", r"\bconcepts?\b",
        r"\bpre ?production\b", r"\bmock ?ups?\b",
    )),
    ("not a photo of the car", _rx(
        r"\bvideos?\b", r"\baudio\b", r"\bsounds?\b", r"\bdocuments?\b", r"\bbrochures?\b",
        r"\badvertis", r"\bmanuals?\b", r"\bcrash(?:ed)? tests?\b", r"\bcrash(?:es|ed)?\b",
        r"\baccidents?\b", r"\bwrecks?\b", r"\bdamaged\b", r"\bburn(?:ed|t|ing|out)\b", r"\bassembly\b",
        r"\bproduction line", r"\bfactory\b", r"\bwerk\b", r"\bcutaway",
    )),
]

# Per class: other models or generations that sit in or near the category.
# Body variants of the same generation (Variant/Combi/Touring, GTI/GTD/GTE/R/RS,
# e-Golf, Alltrack, Scout, LCI/facelift) are kept.
# Generation numbers: Roman numerals are reliable; Arabic ones are only checked
# for the neighbouring generations, and not when they are part of an engine size
# ("Golf 1.4 TSI"), a door count ("Golf 5-door") or a trailing photo number
# ("e-Golf 1.jpg", "VW-Golf (2)").
_NUM_END = r"\b(?![.,]\d|\s*(?:doors?|dr|t[uü]e?rer|portes?|puertas?)\b)(?=\s+\D)"


def _gen(model: str, roman: str, arabic: str) -> str:
    return rf"\b{model} (?:(?:{roman})\b|[{arabic}]{_NUM_END})"


OTHER_MODEL_RULES: dict[str, re.Pattern] = {
    "vw-golf-7": _rx(r"\bsportsvan\b", _gen("golf", "viii|vi|v|iv|iii|ii|i", "68"),
                     r"\bmk ?[1-68]\b", r"\bgolf plus\b", r"\bcabrio", r"\bjetta\b", r"\bsagitar\b",
                     r"\br ?400\b"),
    "vw-golf-8": _rx(r"\bsportsvan\b", _gen("golf", "vii|vi|v|iv|iii|ii|i", "67"),
                     r"\bmk ?[1-7]\b", r"\bjetta\b", r"\bsagitar\b", r"\bid ?3\b",
                     r"\b19[5-9]\d\b"),
    "vw-polo-6": _rx(r"\bvirtus\b", r"\bpolo sedan\b", r"\bsedan\b", r"\bvivo\b",
                     _gen("polo", "v|iv|iii|ii|i", "5"), r"\bmk ?[1-5]\b",
                     r"\bpolo r wrc\b", r"\bameo\b", r"\bvento\b", r"\bnivus\b", r"\bt ?cross\b",
                     r"\bpolo track\b"),  # Latin-American derivative with its own front end
    "skoda-octavia-4": _rx(_gen("octavia", "iii|ii|i", "3"), r"\boctavia tour\b", r"\bmk ?[1-3]\b",
                           r"\bwrc\b", r"\bkodiaq\b", r"\bsuperb\b", r"\bscala\b",
                           r"\bkaroq\b", r"\benyaq\b", r"סופרב"),
    "bmw-3-g20": _rx(r"\bm3\b", r"\bg80\b", r"\bg81\b", r"\bm4\b", r"\bg82\b", r"\bg83\b",
                     r"\bg22\b", r"\bg23\b", r"\bg26\b", r"\bi4\b", r"\b4 series\b", r"\b4er\b",
                     r"\bf30\b", r"\bf31\b", r"\bf34\b", r"\bf80\b", r"\be9[0-3]\b", r"\be46\b",
                     r"\bgran turismo\b", r"\bgt\b"),
}


def subcat_skip_reason(class_id: str, category: str) -> str | None:
    name = normalise(category)
    for reason, rx in SUBCAT_SKIP_RULES:
        m = rx.search(name)
        if m:
            return f"{reason} ({m.group(0).strip()!r})"
    other = OTHER_MODEL_RULES.get(class_id)
    if other:
        m = other.search(name)
        if m:
            return f"different model/generation ({m.group(0).strip()!r})"
    return None


# ---------------------------------------------------------------------------
# File titles to skip: interiors, details, police and similar.
# ---------------------------------------------------------------------------
TITLE_SKIP_RULES: list[tuple[str, re.Pattern]] = [
    ("interior", _rx(r"\binterior", r"\binnen", r"\bint[ée]rieur", r"\binterni\b", r"\bcockpit\b",
                     r"\bdashboard\b", r"\barmaturenbrett", r"\binnenraum", r"\btableau de bord\b",
                     r"\bcruscotto\b", r"\btablero\b", r"\bvolant\b", r"\bvolante\b",
                     r"\bsi[èe]ges?\b", r"\bir ?\d*$")),  # "VW Polo GTI IR1" = Innenraum
    ("engine", _rx(r"\bengine", _MOTOR, r"\bmotorraum", r"\bmoteur\b", r"\bmotore\b",
                   r"\bmotorruimte", r"\bunder ?the ?hood\b", r"\bunder ?the ?bonnet\b")),
    ("detail", _rx(r"\btrunk\b", r"\bkofferraum", r"\bbadges?\b", r"\blogos?\b", r"\bemblems?\b",
                   r"\bwheels?\b", r"\brims?\b", r"\bfelgen?\b", r"\bdetails?\b", r"\bkeys?\b",
                   r"\bseats?\b(?!\s+(?:le[oó]n|ibiza|arona|ateca|tarraco|alhambra|toledo|mii))",
                   r"\bsitze?\b", r"\bsteering\b", r"\blenkrad", r"\bheadlights?\b",
                   r"\btail ?lights?\b", r"\bscheinwerfer", r"\brückleuchten?", r"\bgrille\b",
                   r"\bgear ?(?:lever|stick|knob|shift)", r"\bschalthebel", r"\binfotainment",
                   r"\bclose ?up\b", r"\bnahaufnahme", r"door ?handle", r"türgriff", r"\bhinges?\b",
                   r"\bplates?\b", r"\bkennzeichen", r"\bnummernschild", r"\bgearbox", r"\bgetriebe",
                   r"\bboot\b", r"\bgauges?\b", r"\binstrument", r"\btacho", r"\bspeedometer",
                   r"\bfuel (?:filler|cap|door|flap)", r"\btankdeckel", r"motorhaube",
                   r"\bhead ?lamps?\b", r"\btail ?lamps?\b", r"\brear ?lights?\b", r"\blamps?\b",
                   r"\bmatrix led\b", r"\binfo display\b", r"\b(?:digital|virtual) cockpit\b",
                   r"\btouch ?screen", r"\bexhausts?\b", r"\bauspuff", r"\btail ?pipes?\b",
                   r"\bbrakes?\b", r"\bcalipers?\b", r"\bbremse", r"\bcoffre\b", r"\bjantes?\b",
                   r"\bmaletero\b", r"\bllantas?\b", r"\bbagagliaio\b", r"\bcerchi\b")),
    ("police/emergency", _rx(r"\bpolice\b", r"polizei", r"\bpolicij", r"\brendőr", r"\bgarda\b",
                             r"\bpoliti\b", r"guardia di finanza", r"\bpolitsei\b", r"\bpolicie\b", r"\bpolícia\b",
                             r"\bpolicía\b", r"\bpolizia\b", r"\bpolicja\b", r"\bpolitie\b",
                             r"\bpoliisi\b", r"\bpolis\b", r"\bgendarmerie\b", r"\bcarabinieri\b",
                             r"feuerwehr", r"\bambulan", r"notarzt", r"rettungs", r"rettungswagen",
                             r"\bhasiči\b", r"\bmilitary\b", r"\bbundeswehr\b", r"\bbundesheer\b")),
    ("motorsport/tuning", _rx(r"\brally", r"\brallye\b", r"\bracing\b", r"\brace ?car\b",
                              r"\bwrc\b", r"\bbtcc\b", r"\btuning\b", r"\btuned\b", r"\bwidebody\b",
                              r"\boettinger\b", r"\babt\b", r"\bmanhart\b", r"\bac schnitzer\b",
                              r"\bhamann\b", r"\bmtm\b", r"\bmansory\b", r"\bliberty walk\b",
                              r"\bessen motor show\b", r"\bems 20\d\d\b")),  # Essen Motor Show: tuning show
    ("team/event livery", _rx(r"\btour (?:de |à |of )?france\b", r"\btour de\b", r"\btour à\b", r"\btdf\b",
                              r"\b(?:team|support|follow) cars?\b", r"\bcaravane\b", r"\bétape\b",
                              r"\bjours de dunkerque\b", r"\bcycling\b", r"\bgiro d", r"\bvuelta\b",
                              r"\brundt\b", r"\bli[eè]ge bastogne", r"\bgp\b", r"\bgrand prix\b")),
    ("toy/prototype", _rx(r"\bscale model\b", r"\bmodel car\b", r"\bmodellauto", r"\btoy\b",
                          r"\blego\b", r"\bdie ?cast\b", r"\bminiature\b", r"\bbburago\b",
                          r"\bprototyp", r"\berlkönig", r"\bcamouflag", r"\b1:\d\d\b")),
    ("not a photo of the car", _rx(r"\bcrash ?test\b", r"\baccident\b", r"\bwreck", r"\bunfall\b",
                                   r"\bbrochure\b", r"\bscreenshot\b", r"\bdiagram\b")),
]


def title_skip_reason(class_id: str, title: str) -> str | None:
    name = normalise(title)
    for reason, rx in TITLE_SKIP_RULES:
        m = rx.search(name)
        if m:
            return f"title: {reason}"
    other = OTHER_MODEL_RULES.get(class_id)
    if other:
        m = other.search(name)
        if m:
            return "title: different model/generation"
    return None


# ---------------------------------------------------------------------------
# Licences: CC0, public domain, CC BY and CC BY-SA (any version or port).
# ---------------------------------------------------------------------------
_LICENSE_OK = re.compile(
    r"^(?:"
    r"cc0(?: 1\.0)?(?: universal)?"
    r"|public domain(?: mark)?(?: 1\.0)?"
    r"|pd(?: .*)?"
    r"|cc by(?: sa)?(?: \d(?:\.\d)?(?:, ?\d(?:\.\d)?)*)?(?: [a-z]{2,3}| unported| generic| international)?"
    r")$")


def normalise_license(short_name: str) -> str:
    s = html.unescape(short_name or "").strip().casefold()
    s = re.sub(r"[_\-]+", " ", s)
    return re.sub(r"\s+", " ", s)


def license_ok(short_name: str) -> bool:
    s = normalise_license(short_name)
    if not s or "nc" in s.split() or "nd" in s.split():
        return False
    return bool(_LICENSE_OK.match(s))


def license_family(short_name: str) -> str:
    s = normalise_license(short_name)
    if s.startswith("cc0"):
        return "CC0"
    if s.startswith("public domain") or s.startswith("pd"):
        return "Public domain"
    if s.startswith("cc by sa"):
        return "CC BY-SA"
    if s.startswith("cc by"):
        return "CC BY"
    return "other"


# ---------------------------------------------------------------------------
# Authors
# ---------------------------------------------------------------------------
class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self._skip += 1
        elif tag in ("br", "p", "div", "li"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("style", "script") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(value: str) -> str:
    if not value:
        return ""
    parser = _TextExtractor()
    try:
        parser.feed(value)
        parser.close()
        text = "".join(parser.parts)
    except Exception:  # noqa: BLE001 - malformed HTML: fall back to a regex strip
        text = html.unescape(re.sub(r"<[^>]+>", " ", value))
    return re.sub(r"\s+", " ", text).strip()


UNKNOWN_AUTHOR = "Unknown author (see source page)"


def extract_author(extmetadata: dict) -> tuple[str, str]:
    """Return (author plain text, author_html) from imageinfo extmetadata."""
    for key in ("Artist", "Credit"):
        raw = (extmetadata.get(key) or {}).get("value") or ""
        text = html_to_text(raw)
        if text and text.casefold() not in ("unknown", "unknown author", "anonymous"):
            return text, raw.strip()
    return UNKNOWN_AUTHOR, ""


def author_key(author: str) -> str:
    """Key for the per-author cap: case-folded, without a leading "User:" or
    copyright sign (the same photographer appears as "M 93" and "© M 93")."""
    key = re.sub(r"^(?:user:|©|\(c\)|copyright\b)\s*", "", author.casefold().strip())
    return re.sub(r"\s+", " ", key).strip()
