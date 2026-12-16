from aigov.lexicon import Entry, Lexicon


def test_longest_match_wins_and_no_double_count():
    lex = Lexicon.from_mapping({"state": ["sovereignty", "state sovereignty"]})
    hits = lex.find("We defend state sovereignty and sovereignty.")
    assert [h.text for h in hits] == ["state sovereignty", "sovereignty"]


def test_wildcard_and_word_boundary():
    lex = Lexicon.from_mapping({"corp": ["innovat*"]})
    assert len(lex.find("Innovation and innovative firms innovate")) == 3
    assert lex.find("reinnovation") == []


def test_case_sensitive_regex_entry():
    lex = Lexicon.from_mapping({"ai": ["re:(?-i:AI)", "re:(?-i:LAWS)"]})
    assert len(lex.find("AI and LAWS")) == 2
    assert lex.find("national laws said ai") == []


def test_chinese_entries_without_boundaries():
    lex = Lexicon.from_mapping({"state": ["国家安全", "主权"], "ind": ["人权"]})
    counts = lex.count("维护国家安全和网络主权，尊重人权。", weighted=False)
    assert counts == {"ind": 1.0, "state": 2.0}


def test_weights():
    lex = Lexicon([Entry("privacy", "ind", 2.0), Entry("consent", "ind", 1.0)])
    assert lex.count("privacy and consent") == {"ind": 3.0}
