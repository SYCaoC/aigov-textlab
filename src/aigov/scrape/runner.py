"""Run the source registry and keep a manifest that feeds ``aigov convert``.

Output layout::

    raw/
    ├── manifest.csv            one row per document (also the metadata file for convert)
    ├── manual_downloads.csv    documents to fetch by hand (robots.txt / login)
    ├── scrape_log.csv          every attempt of this run, with status and errors
    ├── gdc/UN-GDC-2024-V1-ZD.pdf
    └── coe_convention/...
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

import pandas as pd

from ..io import load_yaml
from .base import PoliteSession, RobotsDisallowed, safe_filename, sha256_file
from .links import extract_links

META_FIELDS = ["doc_id", "mechanism_id", "actor", "doc_type", "variable_pool", "stage",
               "version_order", "date", "language"]
MANIFEST_COLUMNS = ["file", *META_FIELDS, "source_id", "source_url", "retrieved_at",
                    "sha256", "bytes", "verify", "note"]
INHERITED = [f for f in META_FIELDS if f != "doc_id"] + ["verify"]

MONTHS = ("january february march april may june july august september october november "
          "december").split()
DATE_RE = re.compile(r"(\d{1,2})(?:\s*-\s*\d{1,2})?\s+(" + "|".join(MONTHS) + r"),?\s+(\d{4})", re.I)


URL_DATE_RE = re.compile(r"/(\d{2})(\d{2})(\d{2})-[^/]*$")


def date_from_url(url: str) -> str | None:
    """G7 Information Centre style: .../2024apulia/240614-apulia-communique.html -> 2024-06-14."""
    m = URL_DATE_RE.search(url or "")
    if not m:
        return None
    yy, mm, dd = (int(x) for x in m.groups())
    if 1 <= mm <= 12 and 1 <= dd <= 31:
        return f"{2000 + yy:04d}-{mm:02d}-{dd:02d}"
    return None


def date_from_text(text: str) -> str | None:
    """First 'D Month YYYY' (or 'D-D Month YYYY') in text, as ISO date."""
    m = DATE_RE.search(text or "")
    if not m:
        return None
    day, month, year = int(m.group(1)), MONTHS.index(m.group(2).lower()) + 1, int(m.group(3))
    return f"{year:04d}-{month:02d}-{day:02d}"


def load_sources(path: str | None = None) -> dict[str, Any]:
    cfg = load_yaml(path, "sources.yaml")
    defaults = cfg.get("defaults", {})
    sources = cfg["sources"]
    for sid, src in sources.items():
        src.setdefault("id", sid)
        src["_defaults"] = defaults
    return sources


def _doc_meta(src: dict, doc: dict) -> dict:
    meta = {k: src["_defaults"][k] for k in src["_defaults"] if k in META_FIELDS}
    meta.update({k: src[k] for k in INHERITED if k in src})
    meta.update({k: v for k, v in doc.items() if k != "url"})
    meta["date"] = str(meta["date"]) if meta.get("date") is not None else None
    return meta


def plan_source(src: dict, session: PoliteSession | None = None) -> list[dict]:
    """Expand a source into concrete download jobs (page_links fetches its seed pages)."""
    kind = src["kind"]
    if kind == "documents":
        return [{**_doc_meta(src, d), "url": d["url"]} for d in src["documents"]]
    if kind == "manual":
        return []
    if kind != "page_links":
        raise ValueError(f"Unknown source kind: {kind}")
    if session is None:
        raise ValueError("page_links sources need a session to read the seed page")
    jobs, seen = [], set()
    seeds = src.get("seeds") or [src["seed"]]
    by_text = {k.lower(): v for k, v in (src.get("doc_type_by_text") or {}).items()}
    for seed in seeds:
        html, final = session.get_text(seed)
        links = extract_links(html, final, src.get("url_pattern"), src.get("text_pattern"),
                              src.get("exclude_pattern"))
        for link in links:
            if link.url in seen:
                continue
            seen.add(link.url)
            parts = [x for x in urlparse(link.url).path.split("/") if x]
            slug = safe_filename("_".join(parts[-2:]) if len(parts) > 1 else (parts or ["index"])[0], 70)
            slug = re.sub(r"\.(html?|pdf)$", "", slug, flags=re.I)
            meta = _doc_meta(src, {"doc_id": f"{src['id_prefix']}-{slug}"})
            meta["doc_type"] = by_text.get(link.text.lower(), meta.get("doc_type"))
            meta["date"] = (meta.get("date") or date_from_text(link.context) or date_from_text(link.text)
                            or date_from_url(link.url))
            meta.setdefault("stage", "final" if meta.get("doc_type") == "final" else None)
            meta["note"] = f"{link.context} | {link.text}".strip(" |")[:200]
            jobs.append({**meta, "url": link.url})
            if src.get("max_docs") and len(jobs) >= src["max_docs"]:
                return jobs
    return jobs


def manual_rows(src: dict) -> list[dict]:
    rows = []
    for d in src.get("documents", []):
        meta = _doc_meta(src, d)
        rows.append({**meta, "source_id": src["id"], "portal": src.get("portal", ""),
                     "symbol": d.get("symbol", ""),
                     "save_as": f"{src['id']}/{meta['doc_id']}.pdf"})
    return rows


def read_manifest(path: Path) -> pd.DataFrame:
    if path.exists():
        return pd.read_csv(path, dtype=str, keep_default_na=False)
    return pd.DataFrame(columns=MANIFEST_COLUMNS)


def _upsert(manifest: pd.DataFrame, row: dict) -> pd.DataFrame:
    row = {c: ("" if row.get(c) is None else str(row.get(c))) for c in MANIFEST_COLUMNS}
    keep = manifest[manifest["doc_id"] != row["doc_id"]] if not manifest.empty else manifest
    return pd.concat([keep, pd.DataFrame([row])], ignore_index=True)


def register_manual(out: Path, manifest: pd.DataFrame, rows: Iterable[dict]) -> tuple[pd.DataFrame, list[dict]]:
    """Add manually saved files to the manifest; return still-missing rows."""
    missing = []
    for r in rows:
        stem = out / Path(r["save_as"]).with_suffix("")
        found = sorted(stem.parent.glob(stem.name + ".*")) if stem.parent.exists() else []
        if not found:
            missing.append(r)
            continue
        p = found[0]
        manifest = _upsert(manifest, {**r, "file": str(p.relative_to(out)), "source_url": r.get("portal"),
                                      "retrieved_at": "manual", "sha256": sha256_file(p),
                                      "bytes": p.stat().st_size})
    return manifest, missing


def run_sources(out_dir: str | Path, source_ids: list[str] | None = None, *,
                sources: dict | None = None, session: PoliteSession | None = None,
                dry_run: bool = False, overwrite: bool = False) -> dict[str, pd.DataFrame]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sources = sources or load_sources()
    selected = source_ids or list(sources)
    unknown = set(selected) - set(sources)
    if unknown:
        raise KeyError(f"Unknown source(s): {sorted(unknown)}; run `aigov scrape list`")
    session = session or PoliteSession()
    manifest_path = out / "manifest.csv"
    manifest = read_manifest(manifest_path)
    seen = {h: f for h, f in zip(manifest.get("sha256", []), manifest.get("file", [])) if h}
    log, manual = [], []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    for sid in selected:
        src = sources[sid]
        if src["kind"] == "manual":
            manual.extend(manual_rows(src))
            continue
        try:
            jobs = plan_source(src, session)
        except RobotsDisallowed as exc:
            log.append({"source_id": sid, "url": str(exc), "status": "robots_disallowed",
                        "error": "seed page disallowed by robots.txt", "time": now})
            continue
        except Exception as exc:  # seed page unreachable: log and continue
            log.append({"source_id": sid, "url": src.get("seed") or src.get("seeds"),
                        "status": "error", "error": f"seed page: {exc}", "time": now})
            continue
        for job in jobs:
            if dry_run:
                log.append({"source_id": sid, "doc_id": job["doc_id"], "url": job["url"],
                            "status": "planned", "time": now})
                continue
            rec = session.download(job["url"], out / sid, job["doc_id"], seen, overwrite)
            log.append({"source_id": sid, "doc_id": job["doc_id"], "url": job["url"],
                        "status": rec.status, "http_status": rec.http_status, "bytes": rec.n_bytes,
                        "error": rec.error or (f"same content as {rec.duplicate_of}" if rec.duplicate_of else ""),
                        "time": rec.retrieved_at or now})
            if rec.path is not None:
                old = manifest[manifest["doc_id"] == job["doc_id"]] if not manifest.empty else manifest
                retrieved = rec.retrieved_at or (old["retrieved_at"].iloc[0] if len(old) else "")
                manifest = _upsert(manifest, {**job, "file": str(rec.path.relative_to(out)),
                                              "source_id": sid, "source_url": job["url"],
                                              "retrieved_at": retrieved, "sha256": rec.sha256,
                                              "bytes": rec.n_bytes})
            elif rec.status in ("robots_disallowed", "error"):
                # robots.txt forbids access, or the site refused or could not be reached after
                # all retries (403, DNS failure): list it for manual download with the reason
                reason = ("robots.txt disallows automated access" if rec.status == "robots_disallowed"
                          else f"download failed after retries: {(rec.error or '')[:120]}")
                manual.append({**job, "source_id": sid, "portal": job["url"], "symbol": "",
                               "reason": reason, "save_as": f"{sid}/{job['doc_id']}.pdf"})

    manifest, still_missing = register_manual(out, manifest, manual)
    manifest = manifest.sort_values(["source_id", "doc_id"]).reset_index(drop=True)
    missing_df = pd.DataFrame(still_missing)
    log_df = pd.DataFrame(log)
    if not dry_run:
        manifest.to_csv(manifest_path, index=False, encoding="utf-8")
        missing_df.to_csv(out / "manual_downloads.csv", index=False, encoding="utf-8")
        log_df.to_csv(out / "scrape_log.csv", index=False, encoding="utf-8")
    return {"manifest": manifest, "manual": missing_df, "log": log_df}
