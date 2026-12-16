from aigov.hedging import HedgeAnalyzer
from aigov.io import Document
from aigov.segment import segment_document


def test_modal_strength_longest_phrase():
    h = HedgeAnalyzer()
    assert h.analyze("Each Party shall ensure access.")["modal_primary"] == 3
    assert h.analyze("Each Party shall seek to ensure access.")["modal_primary"] == 2
    assert h.analyze("Each Party should consider establishing a body.")["modal_primary"] == 1
    assert h.analyze("Parties may adopt measures.")["modal_primary"] == 1
    assert h.analyze("Signed in May 2024.")["modal_primary"] == 0


def test_hedge_categories():
    r = HedgeAnalyzer().analyze(
        "Each Party shall, to the extent possible and in accordance with its domestic law, act as appropriate.")
    assert r["hedge_count"] == 3
    assert r["hedge_discretionary"] == 1 and r["hedge_domestic_deference"] == 1 and r["hedge_conditional"] == 1


def test_chinese_modals():
    h = HedgeAnalyzer()
    assert h.analyze("各缔约方应当确保透明度。", "zh")["modal_primary"] == 3
    assert h.analyze("鼓励各国酌情制定国家战略。", "zh")["modal_primary"] == 1
    assert h.analyze("推动人工智能应用。", "zh")["modal_primary"] == 0   # 应用 is not a modal


def test_segment_resolution_and_treaty():
    body = """# Title

*The General Assembly,*

*Recalling* earlier work on artificial intelligence,

1. *Encourages* Member States to act;

2. *Requests* the Secretary-General to report.

## Article 3 – Oversight

1. Each Party shall designate an authority.
2. Each Party shall report annually.
"""
    rows = segment_document(Document("X", body, {"mechanism_id": "M"}))
    types = [(r["article"], r["para"], r["clause_type"]) for r in rows]
    assert types == [(None, None, "preamble"), (None, None, "preamble"),
                     (None, "1", "operative"), (None, "2", "operative"),
                     ("3", "1", "operative"), ("3", "2", "operative")]
    assert rows[0]["mechanism_id"] == "M"


def test_sentence_unit_for_declarations():
    body = "We commit to promote safe AI. We will support international standards.\n"
    rows = segment_document(Document("D", body, {}), unit="sentence")
    assert [r["text"] for r in rows] == ["We commit to promote safe AI.", "We will support international standards."]


def test_un_pdf_noise_page_break_and_chapeau():
    from aigov.hedging import HedgeAnalyzer
    from aigov.segment import segment_corpus
    body = """A/RES/78/265

Distr.: General 1 April 2024

_Recalling_ its resolutions on information and communications technologies and

> 1 Resolution 217 A (III).

24-05969 (E)    050424

**2/16**

the Tunis Agenda for the Information Society,<sup>5</sup>

# 11. We commit, by 2030, to:

(a) Develop targets and metrics for universal connectivity;

(b) Invest in resilient digital infrastructure;

12. We encourage cooperation on data.
"""
    df = HedgeAnalyzer().annotate(segment_corpus([Document("U", body, {"language": "en"})]))
    texts = list(df["text"])
    assert texts[0].startswith("Recalling") and texts[0].endswith("Information Society,")
    assert not any(t.startswith(("A/RES", "Distr", "24-05969", "2/16", ">")) for t in texts)
    items = df[df["para"].isin(["a", "b"])]
    assert (items["modal_primary"] == 2).all() and (items["modal_source"] == "chapeau").all()
    assert df.loc[df["para"] == "11", "modal_primary"].iloc[0] == 2
