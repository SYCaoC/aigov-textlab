

def test_ff_ligature_repaired():
    from aigov.convert import clean_markdown
    assert "efforts to offer affordable" in clean_markdown("e8orts to o8er a8ordable access, by 2030 and 8 goals")
    assert "2030 and 8 goals" in clean_markdown("by 2030 and 8 goals")


def test_merge_broken_paragraphs():
    from aigov.convert import merge_broken_paragraphs as m
    t = ("We are taking concrete steps to:\n\nsupport Ukraine;\n\n"
         "strengthen efforts, towards the ultimate goal of a world\n\nwithout nuclear weapons for all;\n\n"
         "launch the Statement for the future; and\n\ndeliver our goal (PGII)\n\nas outlined in the documents.\n\n"
         "**A/78/L.49**\n\nprivate sector and others\n\n(a) item without end\n\n(b) next item")
    out = m(t).split("\n\n")
    assert "strengthen efforts, towards the ultimate goal of a world without nuclear weapons for all;" in out
    assert "launch the Statement for the future; and" in out           # list item kept separate
    assert "deliver our goal (PGII) as outlined in the documents." in out
    assert "private sector and others" in out                           # not glued to a page header
    assert "(b) next item" in out


def test_structured_html_keeps_headings_lists_and_accents(tmp_path):
    from aigov.html_md import read_html, structured_html_to_markdown
    html = ('<html><head><meta charset="ISO-8859-1"></head><body><p class="nav">Summits</p>'
            '<p class="title">Leaders\' Communiqu&eacute;</p><p class="subtitle">Apulia, June 14, 2024<br>'
            '<a href="x.pdf">[pdf]</a></p><h1>Preamble </h1><p>We are:</p><ul><li><p>Standing with '
            'C\xf4te d\'Ivoire;</p></li><li><p><b>Acting</b> together.</p></li></ul><h2>Haiti</h2>'
            '<p>We commit.</p><p><a href="#top">[back to top]</a></p><p>Source: Presidency</p>'
            '<table><tr><td>footer</td></tr></table></body></html>').encode("latin-1")
    f = tmp_path / "page.html"
    f.write_bytes(html)
    md = structured_html_to_markdown(read_html(f))
    assert md.startswith("# Leaders' Communiqué\n\n*Apulia, June 14, 2024*\n\n## Preamble")
    assert "- Standing with Côte d'Ivoire;\n- **Acting** together." in md
    assert "### Haiti" in md and "back to top" not in md and "footer" not in md
    assert md.rstrip().endswith("Source: Presidency")
