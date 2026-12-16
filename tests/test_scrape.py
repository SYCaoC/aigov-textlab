from pathlib import Path

import pandas as pd
import pytest
import requests

from aigov.scrape.base import PoliteSession, extension_for, safe_filename
from aigov.scrape.links import extract_links
from aigov.scrape.runner import date_from_text, plan_source, run_sources

FIXTURES = Path(__file__).parent / "fixtures"
CAI_HTML = (FIXTURES / "cai_page.html").read_text()
PDF = b"%PDF-1.4 fake pdf body"


class FakeHTTP(requests.Session):
    """Serves canned responses; records requested URLs. No network access."""

    def __init__(self, routes, robots="User-agent: *\nAllow: /\n"):
        super().__init__()
        self.routes, self.robots, self.calls = routes, robots, []

    def get(self, url, **kwargs):
        self.calls.append(url)
        resp = requests.Response()
        resp.url = url
        if url.endswith("/robots.txt"):
            resp.status_code, resp._content = (200, self.robots.encode()) if self.robots else (404, b"")
            return resp
        route = self.routes.get(url)
        if route is None:
            resp.status_code, resp._content = 404, b"not found"
            return resp
        if isinstance(route, list):          # sequence of responses for retry tests
            route = route.pop(0) if len(route) > 1 else route[0]
        status, ctype, body = route
        resp.status_code, resp._content = status, body
        resp.headers["Content-Type"] = ctype
        return resp


def session(routes, **kw):
    robots = kw.pop("robots", "User-agent: *\nAllow: /\n")
    return PoliteSession(session=FakeHTTP(routes, robots), sleep=lambda s: None, delay=0, **kw)


def test_extract_links_with_context():
    links = extract_links(CAI_HTML, "https://www.coe.int/en/web/artificial-intelligence/cai",
                          text_pattern="^meeting report$|^list of participants$", exclude_pattern="cai-bu-")
    assert [l.url.split("/")[-1] for l in links] == ["1680a6d913", "1680ad1458", "4880298a52"]
    assert links[2].context == "7th Meeting, 24-26 October 2023"
    rel = extract_links('<a href="/doc.pdf">x</a>', "https://ex.org/a/b.html", url_pattern=r"\.pdf$")
    assert rel[0].url == "https://ex.org/doc.pdf"


def test_date_from_text():
    assert date_from_text("7th Meeting, 24-26 October 2023") == "2023-10-24"
    assert date_from_text("1st Meeting, 4 - 6 April, 2022") == "2022-04-04"
    assert date_from_text("no date here") is None


def test_filename_and_extension():
    assert safe_filename("Global%20Digital Compact (EN).pdf") == "Global_Digital_Compact_EN_.pdf"
    assert extension_for("https://rm.coe.int/1680afae3c", "application/pdf") == ".pdf"
    assert extension_for("https://x.org/a.htm", "") == ".html"


def test_robots_disallow_is_respected():
    s = session({"https://lib.org/doc": (200, "application/pdf", PDF)},
                robots="User-agent: *\nDisallow: /\n")
    rec = s.download("https://lib.org/doc", "/tmp/never_written", "X")
    assert rec.status == "robots_disallowed"
    assert "https://lib.org/doc" not in s.session.calls


def test_retry_then_success(tmp_path):
    url = "https://ex.org/a.pdf"
    s = session({url: [(503, "text/plain", b"busy"), (200, "application/pdf", PDF)]}, retries=2)
    rec = s.download(url, tmp_path, "A")
    assert rec.status == "downloaded" and rec.path.read_bytes() == PDF
    assert s.session.calls.count(url) == 2


def test_skip_existing_and_duplicates(tmp_path):
    routes = {"https://ex.org/1.pdf": (200, "application/pdf", PDF),
              "https://ex.org/2.pdf": (200, "application/pdf", PDF)}
    s = session(routes)
    seen = {}
    assert s.download("https://ex.org/1.pdf", tmp_path, "ONE", seen).status == "downloaded"
    assert s.download("https://ex.org/2.pdf", tmp_path, "TWO", seen).status == "duplicate"
    assert s.download("https://ex.org/1.pdf", tmp_path, "ONE", seen).status == "skipped_exists"


SOURCES = {
    "conv": {"id": "conv", "kind": "documents", "mechanism_id": "M", "variable_pool": "DV",
             "_defaults": {"language": "en"},
             "documents": [
                 {"doc_id": "M-V1", "url": "https://ex.org/v1.pdf", "doc_type": "draft",
                  "stage": "zero", "version_order": 1, "date": "2023-01-06"},
                 {"doc_id": "M-V2", "url": "https://ex.org/missing.pdf", "doc_type": "final",
                  "version_order": 2}]},
    "meet": {"id": "meet", "kind": "page_links", "seed": "https://www.coe.int/cai",
             "mechanism_id": "M", "variable_pool": "PROCESS", "doc_type": "meeting_report",
             "id_prefix": "MTG", "text_pattern": "^meeting report$|^list of participants$",
             "exclude_pattern": "cai-bu-", "doc_type_by_text": {"List of participants": "participants_list"},
             "_defaults": {"language": "en"}},
    "man": {"id": "man", "kind": "manual", "variable_pool": "DV", "portal": "https://lib.org",
            "_defaults": {"language": "en"},
            "documents": [{"doc_id": "RES-1", "symbol": "A/RES/1", "mechanism_id": "R", "doc_type": "final"}]},
}


def routes_for_sources():
    r = {"https://ex.org/v1.pdf": (200, "application/pdf", PDF),
         "https://www.coe.int/cai": (200, "text/html; charset=utf-8", CAI_HTML.encode())}
    for i, u in enumerate(["https://rm.coe.int/cai-2022-lp1-fin/1680a6d913",
                           "https://rm.coe.int/cai-2023-lp5-final/1680ad1458",
                           "https://rm.coe.int/cai-2023-24-draft-meeting-report-cai-7/4880298a52"]):
        r[u] = (200, "application/pdf", PDF + bytes([i]))
    return r


def test_plan_page_links_metadata():
    jobs = plan_source(SOURCES["meet"], session(routes_for_sources()))
    by_type = {j["doc_id"]: (j["doc_type"], j["date"]) for j in jobs}
    assert by_type["MTG-cai-2023-24-draft-meeting-report-cai-7_4880298a52"] == ("meeting_report", "2023-10-24")
    assert by_type["MTG-cai-2022-lp1-fin_1680a6d913"] == ("participants_list", None) or \
        by_type["MTG-cai-2022-lp1-fin_1680a6d913"][0] == "participants_list"


def test_run_sources_end_to_end(tmp_path):
    s = session(routes_for_sources())
    res = run_sources(tmp_path, sources=SOURCES, session=s)
    man = pd.read_csv(tmp_path / "manifest.csv", dtype=str, keep_default_na=False)
    assert set(man["doc_id"]) >= {"M-V1", "MTG-cai-2023-24-draft-meeting-report-cai-7_4880298a52"}
    assert man.set_index("doc_id").loc["M-V1", "file"] == "conv/M-V1.pdf"
    assert man.set_index("doc_id").loc["M-V1", "stage"] == "zero"
    log = res["log"].set_index("doc_id")
    assert log.loc["M-V2", "status"] == "error"
    # failed downloads (after retries) and robots-blocked documents both go to the manual list
    manual = res["manual"].set_index("save_as")
    assert sorted(manual.index) == ["conv/M-V2.pdf", "man/RES-1.pdf"]
    assert manual.loc["conv/M-V2.pdf", "reason"].startswith("download failed")

    # the user saves the manual file; a second run registers it and skips existing downloads
    (tmp_path / "man").mkdir()
    (tmp_path / "man" / "RES-1.pdf").write_bytes(PDF + b"res")
    res2 = run_sources(tmp_path, sources=SOURCES, session=session(routes_for_sources()))
    assert list(res2["manual"]["save_as"]) == ["conv/M-V2.pdf"]   # RES-1 registered; M-V2 still failing
    assert "RES-1" in set(res2["manifest"]["doc_id"])
    assert (res2["log"].set_index("doc_id").loc["M-V1", "status"]) == "skipped_exists"


def test_manifest_feeds_convert(tmp_path):
    pytest.importorskip("trafilatura")
    from aigov.convert import convert_corpus
    from aigov.io import load_corpus
    html = ("<html><body><article><h1>Leaders statement on AI</h1><p>We commit to promote safe, secure "
            "and trustworthy artificial intelligence and will support international standards for AI "
            "governance in accordance with national circumstances.</p><p>We encourage organisations to "
            "adopt voluntary codes of conduct where appropriate and to share best practices.</p>"
            "</article></body></html>").encode()
    srcs = {"g7": {"id": "g7", "kind": "documents", "mechanism_id": "G7", "variable_pool": "DV",
                   "_defaults": {"language": "en"},
                   "documents": [{"doc_id": "G7-X", "url": "https://g7.org/x.html", "doc_type": "final",
                                  "date": "2023-10-30"}]}}
    raw = tmp_path / "raw"
    run_sources(raw, sources=srcs, session=session({"https://g7.org/x.html": (200, "text/html", html)}))
    report = convert_corpus(raw, tmp_path / "corpus", raw / "manifest.csv")
    assert (report["status"] == "ok").all()
    doc = load_corpus(tmp_path / "corpus")[0]
    assert doc.doc_id == "G7-X" and doc.get("mechanism_id") == "G7" and "sha256" in doc.meta
    assert "bytes" not in doc.meta


def test_date_from_url():
    from aigov.scrape.runner import date_from_url
    assert date_from_url("https://www.g7.utoronto.ca/summit/2024apulia/240614-apulia-communique.html") == "2024-06-14"
    assert date_from_url("https://rm.coe.int/1680afae3c") is None
