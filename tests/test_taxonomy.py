from jobassist.taxonomy import canonical, find_domains, find_skills


def test_synonyms_map_to_same_canonical_skill():
    assert canonical("JS") == canonical("JavaScript") == "javascript"
    assert canonical("Selenium WebDriver") == canonical("Selenium") == "selenium"
    assert canonical("Postgres") == canonical("PostgreSQL")


def test_find_skills_returns_surface_form():
    found = find_skills("Wrote JS tests with Selenium WebDriver and Python.")
    assert found["javascript"] == "JS"
    assert found["selenium"] == "Selenium WebDriver"
    assert "python" in found


def test_java_is_not_javascript_and_vice_versa():
    assert set(find_skills("Java developer")) == {"java"}
    assert set(find_skills("JavaScript developer")) == {"javascript"}


def test_symbol_skills_match():
    found = find_skills("Set up CI/CD and ran A/B testing; some C# too.")
    assert {"ci/cd", "a/b testing", "c#"} <= set(found)


def test_unknown_words_are_not_skills():
    assert find_skills("Enjoys hiking and cooking.") == {}


def test_domains():
    assert {"ecommerce", "retail"} <= set(find_domains("an e-commerce and retail platform"))
    assert "healthcare" in find_domains("hospital networks and patient flow")
