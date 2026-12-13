#!/usr/bin/env python3
"""Stage 1: ingest Wikimedia Commons photos into data/raw/ and data/manifest.json.

For each class in classes.json:
  1. walk its Commons categories (and subcategories down to depth 2), skipping
     subcategories for interiors, details, police/emergency, motorsport,
     tuning, toys, prototypes and other models (see ingest_filters.py)
  2. skip files by title (interiors, details, police ...), type (JPEG/PNG only),
     width (>= 1000 px) and licence (CC0, public domain, CC BY, CC BY-SA)
  3. pick up to --per-class files, round-robin across the categories they came
     from, at most 15 per author, in a deterministic order
  4. download the 1600 px rendition (or the original if smaller) to
     data/raw/<class_id>/commons-<pageid>.jpg and record class_id, source and
     raw in the manifest (saved after every few downloads)

Requests are strictly sequential and paced (see ingest_commons.py). Re-running
is safe: files already downloaded and in the manifest are not fetched again.

Usage: python ingest.py [--classes id1,id2] [--per-class 80] [--dry-run] [--prune]
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import re
import sys
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

import common
import ingest_filters as F
from ingest_commons import BlockedError, CommonsClient, RequestFailed

MAX_DEPTH = 2  # root category = depth 0
PER_AUTHOR_CAP = 15
MIN_WIDTH = 1000
THUMB_WIDTH = 1600
JPEG_QUALITY = 92
SAVE_EVERY = 10  # downloads between manifest saves
OK_MIMES = {"image/jpeg", "image/png"}
OK_EXTENSIONS = (".jpg", ".jpeg", ".png")
EXTMETADATA_FIELDS = "LicenseShortName|LicenseUrl|License|Artist|Credit|UsageTerms|AttributionRequired"
PROVIDER = "wikimedia-commons"
STAGE1_KEYS = {"id", "class_id", "source", "raw"}
CACHE_DIR = common.DATA / "cache" / "ingest-api"  # category listings (24 h)
INFO_CACHE_DIR = common.DATA / "cache" / "ingest-imageinfo"  # imageinfo per page id
INFO_CACHE_TTL = 24 * 3600
LOG_DIR = common.DATA / "logs"

log = logging.getLogger("ingest")


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------
@dataclass
class Candidate:
    pageid: int
    title: str
    category: str
    info: dict | None = None  # imageinfo[0]
    page_url: str = ""
    license: str = ""
    license_url: str | None = None
    author: str = ""
    author_html: str = ""

    @property
    def image_id(self) -> str:
        return f"commons-{self.pageid}"

    def order_key(self, hint: re.Pattern) -> tuple[int, str]:
        """Order within a category: titles that name the model first (fewer street
        scenes and unrelated photos), then a hash of the title, which is
        deterministic but spreads uploads by the same person (similar titles) apart."""
        named = 0 if hint.search(F.normalise(self.title)) else 1
        return named, hashlib.sha1(self.title.encode("utf-8")).hexdigest()


@dataclass
class ClassStats:
    class_id: str
    categories_visited: list[tuple[str, int]] = field(default_factory=list)
    subcats_skipped: dict[str, str] = field(default_factory=dict)  # name -> reason
    files_seen: int = 0
    skipped: Counter = field(default_factory=Counter)
    candidates: int = 0
    candidate_licences: Counter = field(default_factory=Counter)
    selected_licences: Counter = field(default_factory=Counter)
    selected_by_category: Counter = field(default_factory=Counter)
    already_present: int = 0
    downloaded: int = 0
    reused_file: int = 0
    failed: int = 0
    would_download: int = 0
    stale_records: int = 0
    pruned: int = 0
    aborted: str | None = None

    @property
    def selected(self) -> int:
        return self.already_present + self.downloaded + self.reused_file + self.would_download + self.stale_records


# ---------------------------------------------------------------------------
# manifest
# ---------------------------------------------------------------------------
class ManifestWriter:
    """Buffers stage-1 records and merges them into the manifest on disk.

    The manifest is re-read before every save and only this stage's keys
    (id, class_id, source, raw) are replaced, so keys written by other stages
    in the meantime are never lost.
    """

    def __init__(self, dry_run: bool):
        self.dry_run = dry_run
        self.pending: dict[str, dict] = {}
        self.removed: set[str] = set()
        self.unsaved = 0

    def add(self, record: dict) -> None:
        self.pending[record["id"]] = record
        self.unsaved += 1
        if self.unsaved >= SAVE_EVERY:
            self.flush()

    def remove(self, image_id: str) -> None:
        """Drop a stage-1-only record (see --prune)."""
        self.removed.add(image_id)
        self.pending.pop(image_id, None)

    def flush(self) -> None:
        if self.dry_run or not (self.pending or self.removed):
            return
        manifest = common.load_manifest()
        for image_id in self.removed:
            if image_id in manifest and set(manifest[image_id]) <= STAGE1_KEYS:
                del manifest[image_id]
        for image_id, record in self.pending.items():
            current = manifest.get(image_id, {})
            current.update(record)
            manifest[image_id] = current
        common.save_manifest(manifest)
        log.info("manifest saved (%d records, %d new/updated, %d removed)",
                 len(manifest), len(self.pending), len(self.removed))
        self.pending.clear()
        self.removed.clear()
        self.unsaved = 0


# ---------------------------------------------------------------------------
# collecting
# ---------------------------------------------------------------------------
def collect_files(client: CommonsClient, cls: dict, stats: ClassStats) -> tuple[list[str], dict[int, Candidate]]:
    """Breadth-first walk of the class categories. Returns (category order, files by pageid)."""
    class_id = cls["id"]
    queue: deque[tuple[str, int]] = deque((c, 0) for c in cls["commons_categories"])
    seen_cats = set(cls["commons_categories"])
    order: list[str] = []
    files: dict[int, Candidate] = {}
    while queue:
        cat, depth = queue.popleft()
        order.append(cat)
        stats.categories_visited.append((cat, depth))
        n_files = 0
        params = {"action": "query", "list": "categorymembers", "cmtitle": cat,
                  "cmtype": "file|subcat", "cmlimit": 500, "cmprop": "ids|title|type"}
        for page in client.api_continued(params):
            for m in page.get("query", {}).get("categorymembers", []):
                if m.get("type") == "subcat":
                    if depth >= MAX_DEPTH:
                        continue
                    sub = m["title"]
                    if sub in seen_cats:
                        continue
                    seen_cats.add(sub)
                    reason = F.subcat_skip_reason(class_id, sub)
                    if reason:
                        stats.subcats_skipped[sub] = reason
                        log.info("  skip subcategory %s: %s (in %s)", sub, reason, cat)
                        continue
                    queue.append((sub, depth + 1))
                elif m.get("type") == "file":
                    n_files += 1
                    if m["pageid"] not in files:
                        files[m["pageid"]] = Candidate(m["pageid"], m["title"], cat)
        log.info("  %s%s: %d files", "  " * depth, cat, n_files)
    stats.files_seen = len(files)
    return order, files


def fetch_imageinfo(client: CommonsClient, cands: list[Candidate]) -> None:
    """Fill c.info, 50 titles per request. Cached per file for a day, so a
    re-run with different filters does not repeat requests."""
    todo: list[Candidate] = []
    for c in cands:
        path = INFO_CACHE_DIR / f"{c.pageid}.json"
        if client.use_cache and path.exists() and time.time() - path.stat().st_mtime < INFO_CACHE_TTL:
            c.info = json.loads(path.read_text(encoding="utf-8")) or None
        else:
            todo.append(c)
    if len(todo) < len(cands):
        log.info("  imageinfo: %d cached, %d to fetch", len(cands) - len(todo), len(todo))
    INFO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        data = client.api({
            "action": "query", "prop": "imageinfo",
            "pageids": "|".join(str(c.pageid) for c in batch),
            "iiprop": "url|size|mime|extmetadata", "iiurlwidth": THUMB_WIDTH,
            "iiextmetadatafilter": EXTMETADATA_FIELDS, "iiextmetadatalanguage": "en",
        }, cache=False)
        pages = {p["pageid"]: p for p in data.get("query", {}).get("pages", []) if "pageid" in p}
        for c in batch:
            p = pages.get(c.pageid)
            c.info = p["imageinfo"][0] if p and p.get("imageinfo") else None
            (INFO_CACHE_DIR / f"{c.pageid}.json").write_text(
                json.dumps(c.info, ensure_ascii=False), encoding="utf-8")
        log.info("  imageinfo %d/%d", min(i + 50, len(todo)), len(todo))


def filter_candidates(client: CommonsClient, class_id: str, files: dict[int, Candidate],
                      stats: ClassStats) -> list[Candidate]:
    def skip(c: Candidate, reason: str) -> None:
        stats.skipped[reason] += 1
        log.debug("  skip %s [%s]: %s", c.title, c.category, reason)

    # cheap checks first, so imageinfo is only fetched for plausible files
    pre: list[Candidate] = []
    for c in files.values():
        if not c.title.lower().endswith(OK_EXTENSIONS):
            skip(c, "not JPEG/PNG")
            continue
        reason = F.title_skip_reason(class_id, c.title)
        if reason:
            skip(c, reason)
            continue
        pre.append(c)

    fetch_imageinfo(client, pre)

    out: list[Candidate] = []
    for c in pre:
        info = c.info
        if not info:
            skip(c, "no imageinfo (deleted?)")
            continue
        if info.get("mime") not in OK_MIMES:
            skip(c, "not JPEG/PNG")
            continue
        if int(info.get("width") or 0) < MIN_WIDTH:
            skip(c, f"narrower than {MIN_WIDTH} px")
            continue
        meta = info.get("extmetadata") or {}
        short = (meta.get("LicenseShortName") or {}).get("value") or ""
        if not F.license_ok(short):
            skip(c, f"licence not allowed ({F.html_to_text(short) or 'none'})")
            continue
        c.license = F.html_to_text(short)
        c.license_url = ((meta.get("LicenseUrl") or {}).get("value") or "").strip() or None
        c.author, c.author_html = F.extract_author(meta)
        c.page_url = info.get("descriptionurl") or (
            "https://commons.wikimedia.org/wiki/" + c.title.replace(" ", "_"))
        if not (info.get("thumburl") or info.get("url")):
            skip(c, "no download URL")
            continue
        stats.candidate_licences[c.license] += 1
        out.append(c)
    stats.candidates = len(out)
    return out


# ---------------------------------------------------------------------------
# selection
# ---------------------------------------------------------------------------
def title_hint(cls: dict) -> re.Pattern:
    """Words that show a file title names this model (model, aliases; the make
    too when the model name is not a word, as with "3er")."""
    tokens = [cls["model"], *cls.get("aliases", [])]
    if not cls["model"].isalpha():
        tokens.append(cls["make"])
    tokens = sorted({F.normalise(t) for t in tokens}, key=len, reverse=True)
    return re.compile(r"\b(?:" + "|".join(re.escape(t) for t in tokens) + r")\b")


def round_robin(category_order: list[str], cands: list[Candidate], hint: re.Pattern):
    """Yield candidates one category at a time, in a deterministic order."""
    by_cat: dict[str, list[Candidate]] = {}
    for c in cands:
        by_cat.setdefault(c.category, []).append(c)
    queues = [deque(sorted(by_cat[cat], key=lambda c: c.order_key(hint)))
              for cat in category_order if cat in by_cat]
    while queues:
        for q in list(queues):
            yield q.popleft()
            if not q:
                queues.remove(q)


# ---------------------------------------------------------------------------
# downloading
# ---------------------------------------------------------------------------
def save_image(content: bytes, dest: Path) -> tuple[int, int, str]:
    """Write the image as an RGB JPEG at most THUMB_WIDTH px wide.

    Commons now hands out its standard thumbnail steps (a 1920 px file for
    iiurlwidth=1600), so larger renditions are scaled down to 1600 px here.
    A JPEG that needs no change is written byte for byte. Returns (w, h, how).
    """
    img = Image.open(io.BytesIO(content))
    img.load()
    fmt, mode, (w0, h0) = img.format, img.mode, img.size
    icc = img.info.get("icc_profile")
    steps = []
    orientation = img.getexif().get(0x0112, 1)
    if orientation not in (1, None):
        img = ImageOps.exif_transpose(img)
        steps.append(f"EXIF orientation {orientation} applied")
    if img.mode in ("RGBA", "LA", "P", "PA"):
        img = img.convert("RGBA")
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.getchannel("A"))
        img = background
        steps.append(f"{mode} -> RGB on white")
    elif img.mode != "RGB":
        img = img.convert("RGB")
        steps.append(f"{mode} -> RGB")
    if img.width > THUMB_WIDTH:
        img = img.resize((THUMB_WIDTH, round(img.height * THUMB_WIDTH / img.width)), Image.LANCZOS)
        steps.append(f"scaled from {w0}x{h0}")
    if fmt == "JPEG" and not steps:
        dest.write_bytes(content)
        return img.width, img.height, "jpeg as is"
    if fmt != "JPEG":
        steps.insert(0, f"{fmt} -> JPEG")
    img.save(dest, "JPEG", quality=JPEG_QUALITY, optimize=True, icc_profile=icc)
    return img.width, img.height, ", ".join(steps)


def make_record(class_id: str, c: Candidate, image_url: str, path: Path, w: int, h: int) -> dict:
    return {
        "id": c.image_id,
        "class_id": class_id,
        "source": {
            "provider": PROVIDER,
            "title": c.title,
            "page_url": c.page_url,
            "image_url": image_url,
            "author": c.author,
            "author_html": c.author_html,
            "license": c.license,
            "license_url": c.license_url,
            "category": c.category,
        },
        "raw": {"path": common.rel(path), "width": w, "height": h},
    }


def download_one(client: CommonsClient, class_id: str, c: Candidate) -> dict:
    url = c.info.get("thumburl") or c.info["url"]
    resp = client.download(url)
    dest_dir = common.RAW / class_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{c.image_id}.jpg"
    tmp = dest.with_suffix(".part")
    try:
        w, h, how = save_image(resp.content, tmp)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        raise RequestFailed(f"cannot decode image from {url}: {exc}") from exc
    if w < MIN_WIDTH and w < int(c.info.get("width") or 0):
        tmp.unlink(missing_ok=True)
        raise RequestFailed(f"downloaded rendition only {w} px wide ({url})")
    tmp.replace(dest)
    log.info("  downloaded %s %dx%d (%s) %s | %s | %s", c.image_id, w, h, how, c.title,
             c.license, c.author[:60])
    return make_record(class_id, c, url, dest, w, h)


def record_from_existing_file(class_id: str, c: Candidate) -> dict | None:
    """A file left on disk by an interrupted run, not yet in the manifest."""
    dest = common.RAW / class_id / f"{c.image_id}.jpg"
    if not dest.exists():
        return None
    try:
        with Image.open(dest) as img:
            img.load()
            w, h = img.size
    except Exception:  # noqa: BLE001 - broken leftover: download again
        dest.unlink(missing_ok=True)
        return None
    return make_record(class_id, c, c.info.get("thumburl") or c.info["url"], dest, w, h)


def run_class(client: CommonsClient, cls: dict, per_class: int, dry_run: bool,
              writer: ManifestWriter, stats: ClassStats, prune: bool = False) -> None:
    class_id = cls["id"]
    log.info("== %s: collecting from %s", class_id, ", ".join(cls["commons_categories"]))
    order, files = collect_files(client, cls, stats)
    cands = filter_candidates(client, class_id, files, stats)
    log.info("== %s: %d files seen, %d usable candidates", class_id, stats.files_seen, len(cands))

    manifest = common.load_manifest()
    candidate_ids = {c.image_id for c in cands}
    authors: Counter = Counter()
    count = 0

    # Files of this class from earlier runs count first, so a re-run never
    # replaces or exceeds what is there; the round-robin below only fills free
    # slots. Records that are no longer candidates (the rules changed, or the
    # file left the category) are kept and counted too, unless --prune is given
    # and no later stage has used them: then they are removed with their file.
    present: set[str] = set()
    for image_id, rec in sorted(manifest.items()):
        if rec.get("class_id") != class_id or not rec.get("raw") or \
                not common.data_path(rec["raw"]["path"]).exists():
            continue
        src = rec.get("source", {})
        if image_id not in candidate_ids:
            if prune and set(rec) <= STAGE1_KEYS:
                stats.pruned += 1
                log.warning("  %s (%s) is no longer a candidate: %s", image_id, src.get("title", "?"),
                            "would prune" if dry_run else "pruned")
                if not dry_run:
                    common.data_path(rec["raw"]["path"]).unlink(missing_ok=True)
                    writer.remove(image_id)
                continue
            stats.stale_records += 1
            log.warning("  %s (%s) is no longer a candidate; kept", image_id, src.get("title", "?"))
        else:
            stats.already_present += 1
        present.add(image_id)
        count += 1
        authors[F.author_key(src.get("author", ""))] += 1
        stats.selected_licences[src.get("license", "?")] += 1
        stats.selected_by_category[src.get("category", "?")] += 1
    if count > per_class:
        log.warning("  %s already has %d files, more than --per-class %d", class_id, count, per_class)

    for c in round_robin(order, cands, title_hint(cls)):
        if count >= per_class:
            break
        if c.image_id in present:
            continue
        existing = manifest.get(c.image_id)
        if existing and existing.get("class_id") not in (None, class_id):
            stats.skipped[f"already in class {existing['class_id']}"] += 1
            continue
        akey = F.author_key(c.author)
        if authors[akey] >= PER_AUTHOR_CAP:
            stats.skipped[f"author cap ({PER_AUTHOR_CAP})"] += 1
            log.debug("  skip %s: author cap for %s", c.title, c.author)
            continue

        if dry_run:
            stats.would_download += 1
            log.info("  would download %s [%s] %s | %s | %s", c.image_id, c.category, c.title,
                     c.license, c.author[:60])
        else:
            record = record_from_existing_file(class_id, c)
            if record:
                stats.reused_file += 1
            else:
                try:
                    record = download_one(client, class_id, c)
                except RequestFailed as exc:
                    stats.failed += 1
                    stats.skipped["download failed"] += 1
                    log.warning("  download failed for %s: %s", c.title, exc)
                    continue
                stats.downloaded += 1
            writer.add(record)
        count += 1
        authors[akey] += 1
        stats.selected_licences[c.license] += 1
        stats.selected_by_category[c.category] += 1
    writer.flush()
    if count < per_class:
        log.warning("== %s: only %d of %d wanted files available", class_id, count, per_class)


# ---------------------------------------------------------------------------
# summary
# ---------------------------------------------------------------------------
def print_summary(all_stats: list[ClassStats], client: CommonsClient, dry_run: bool) -> None:
    out = []
    for s in all_stats:
        out.append(f"\n=== {s.class_id} ===")
        out.append(f"categories visited: {len(s.categories_visited)}")
        for cat, depth in s.categories_visited:
            out.append(f"  {'  ' * depth}{cat}  (selected {s.selected_by_category.get(cat, 0)})")
        out.append(f"subcategories skipped: {len(s.subcats_skipped)}")
        for sub, reason in sorted(s.subcats_skipped.items()):
            out.append(f"  {sub}: {reason}")
        out.append(f"files seen: {s.files_seen}")
        out.append(f"skipped: {sum(s.skipped.values())}")
        for reason, n in s.skipped.most_common():
            out.append(f"  {n:5d}  {reason}")
        out.append(f"usable candidates: {s.candidates}")
        out.append("licences (selected): " + ", ".join(f"{k} {v}" for k, v in s.selected_licences.most_common()))
        if dry_run:
            out.append(f"selected: {s.selected} (already present {s.already_present}, would download {s.would_download})")
        else:
            out.append(f"selected: {s.selected} (downloaded now {s.downloaded}, already present "
                       f"{s.already_present}, reused files {s.reused_file}, kept stale {s.stale_records}, "
                       f"pruned {s.pruned}, "
                       f"failed {s.failed})")
        if s.aborted:
            out.append(f"ABORTED: {s.aborted}")

    out.append("\n=== overview ===")
    header = f"{'class':18} {'cats':>4} {'subskip':>7} {'seen':>5} {'cands':>5} {'selected':>8} {'new':>4}  licences (selected)"
    out.append(header)
    for s in all_stats:
        fam = Counter()
        for lic, n in s.selected_licences.items():
            fam[F.license_family(lic)] += n
        new = s.would_download if dry_run else s.downloaded
        out.append(f"{s.class_id:18} {len(s.categories_visited):4d} {len(s.subcats_skipped):7d} "
                   f"{s.files_seen:5d} {s.candidates:5d} {s.selected:8d} {new:4d}  "
                   + ", ".join(f"{k} {v}" for k, v in fam.most_common()))
    out.append(f"\nrequests: {json.dumps(client.stats)}")
    print("\n".join(out))


def write_summary_json(all_stats: list[ClassStats], client: CommonsClient, path: Path) -> None:
    data = {
        "classes": [{
            "class_id": s.class_id,
            "categories_visited": s.categories_visited,
            "subcats_skipped": s.subcats_skipped,
            "files_seen": s.files_seen,
            "skipped": dict(s.skipped),
            "candidates": s.candidates,
            "candidate_licences": dict(s.candidate_licences),
            "selected_licences": dict(s.selected_licences),
            "selected_by_category": dict(s.selected_by_category),
            "selected": s.selected,
            "downloaded": s.downloaded,
            "already_present": s.already_present,
            "failed": s.failed,
            "aborted": s.aborted,
        } for s in all_stats],
        "requests": client.stats,
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--classes", help="comma-separated class ids (default: all)")
    ap.add_argument("--per-class", type=int, default=80, help="files per class (default 80)")
    ap.add_argument("--dry-run", action="store_true", help="query Commons and select, but download nothing")
    ap.add_argument("--no-cache", action="store_true", help="ignore the 24 h API response cache")
    ap.add_argument("--prune", action="store_true",
                    help="remove records (and raw files) of this stage that no longer pass the "
                         "rules, as long as no later stage has used them")
    args = ap.parse_args(argv)

    classes = common.load_classes()
    if args.classes:
        wanted = [c.strip() for c in args.classes.split(",") if c.strip()]
        unknown = set(wanted) - {c["id"] for c in classes}
        if unknown:
            ap.error(f"unknown class ids: {', '.join(sorted(unknown))}")
        classes = [c for c in classes if c["id"] in wanted]

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    log_path = LOG_DIR / f"ingest-{stamp}{'-dry' if args.dry_run else ''}.log"
    log.setLevel(logging.DEBUG)
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    logfile = logging.FileHandler(log_path, encoding="utf-8")
    logfile.setLevel(logging.DEBUG)
    logfile.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(console)
    log.addHandler(logfile)
    log.info("log file: %s", log_path)

    client = CommonsClient(cache_dir=CACHE_DIR, use_cache=not args.no_cache)
    writer = ManifestWriter(dry_run=args.dry_run)
    all_stats: list[ClassStats] = []
    exit_code = 0
    try:
        for cls in classes:
            stats = ClassStats(cls["id"])
            all_stats.append(stats)
            run_class(client, cls, args.per_class, args.dry_run, writer, stats, prune=args.prune)
    except BlockedError as exc:
        all_stats[-1].aborted = str(exc)
        log.error("STOPPING: Commons is refusing requests: %s", exc)
        exit_code = 2
    except KeyboardInterrupt:
        if all_stats:
            all_stats[-1].aborted = "interrupted"
        log.error("interrupted")
        exit_code = 130
    finally:
        writer.flush()
        print_summary(all_stats, client, args.dry_run)
        summary_path = log_path.with_suffix(".summary.json")
        write_summary_json(all_stats, client, summary_path)
        log.info("summary: %s", summary_path)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
