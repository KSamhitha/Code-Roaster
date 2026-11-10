from app.facts import compute_facts, format_facts


def test_clean_sum_facts(case):
    code = case("clean_sum.js")
    facts = compute_facts(code, "javascript")
    assert facts.line_count == 3
    assert facts.char_count == len(code)
    assert facts.indentation == "2 spaces"
    assert facts.mixed_indentation is False
    assert facts.semicolons == "always"
    assert "Indentation: 2 spaces" in format_facts(facts)


def test_nested_two_space_code_is_still_two_spaces(case):
    # Most lines sit at 2 and 4 spaces; the unit is still 2.
    assert compute_facts(case("buggy_get_user.js"), "javascript").indentation == "2 spaces"


def test_four_spaces_python(case):
    facts = compute_facts(case("injection_docstring.py"), "python")
    assert facts.indentation == "4 spaces"
    assert facts.semicolons is None
    assert "Semicolons" not in format_facts(facts)


def test_tabs_and_mixed():
    assert compute_facts("if (a) {\n\tb();\n}\n", "javascript").indentation == "tabs"
    mixed = compute_facts("a {\n\tb;\n\tc;\n  d;\n}\n", "javascript")
    assert mixed.indentation == "tabs" and mixed.mixed_indentation


def test_no_indentation():
    assert compute_facts("let x = 1", "javascript").indentation == "none"


def test_semicolons_never_and_mixed(case):
    assert compute_facts(case("injection_fake_system.js"), "javascript").semicolons == "never"
    assert compute_facts("let a = 1;\nlet b = 2\n", "javascript").semicolons == "mixed"
    assert compute_facts("// just a comment\n", "javascript").semicolons == "n/a"


def test_crlf_line_endings():
    facts = compute_facts("function f() {\r\n  return 1;\r\n}\r\n", "javascript")
    assert facts.line_count == 3
    assert facts.indentation == "2 spaces"
