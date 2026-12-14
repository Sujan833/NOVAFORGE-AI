import validator as val
from conftest import BAD_HTML, GOOD_HTML


def test_good_document_passes_all_checks():
    report = val.validate(GOOD_HTML, uses_backend=True)
    assert report.passed, report.failures
    m = report.metrics
    assert m["htmlCompleteness"] == 100.0
    assert m["sectionIntegrity"] == 100.0
    assert m["componentCompleteness"] == 100.0
    assert m["validationScore"] == round(m["checksPassed"] / m["checksTotal"] * 100, 1)


def test_bad_document_is_flagged():
    report = val.validate(BAD_HTML)
    failed = {c.id for c in report.checks if not c.passed}
    assert not report.passed
    assert {"html_core", "sections", "no_base", "no_images", "safe_navigation", "fetch_fallback"} <= failed
    assert report.metrics["sectionIntegrity"] == 50.0  # 1 of 2 sections empty


def test_rule_fixes_repair_bad_document():
    fixed, applied = val.apply_rule_fixes(BAD_HTML, "Demo")
    assert "<base" not in fixed.lower()
    # unverified images are swapped for a matching photo from the verified library
    import image_library
    srcs = __import__("re").findall(r'<img[^>]+src="([^"]+)"', fixed)
    assert srcs and all(image_library.is_library_url(s) for s in srcs)
    assert 'href="/"' not in fixed and "_top" not in fixed
    assert val.SAFE_FETCH_MARKER in fixed
    report = val.validate(fixed)
    assert report.passed, report.failures
    assert applied


def test_data_url_images_are_kept():
    html = GOOD_HTML.replace("<h2>Products</h2>", '<h2>Products</h2><img src="data:image/png;base64,iVBORw0KGgo=" alt="x">')
    fixed, _ = val.apply_rule_fixes(html)
    assert "data:image/png;base64" in fixed


def test_split_and_join_roundtrip():
    page, css, js = val.split_document(GOOD_HTML)
    assert '<link rel="stylesheet" href="style.css">' in page
    assert '<script src="app.js"></script>' in page
    assert "<style" not in page and "scroll-behavior" in css and "fetch('/api/items')" in js
    joined = val.join_document(page, css, js)
    assert val.validate(joined, uses_backend=True).passed


def test_backend_compile_check():
    ok = val.validate(GOOD_HTML, backend_code="x = 1\n")
    bad = val.validate(GOOD_HTML, backend_code="def broken(:\n")
    assert ok.passed and not bad.passed


def test_script_rendered_images_are_left_alone():
    html = GOOD_HTML.replace("</main>", "</main><script>const t = `<img src=\"${p.image}\" alt=\"x\">`;</script>")
    fixed, _ = val.apply_rule_fixes(html)
    assert "${p.image}" in fixed


def test_archetype_feature_checks_drive_refinement():
    import site_planner as sp
    import site_renderer as sr
    report = val.validate(GOOD_HTML, uses_backend=True, site_type="ecommerce")
    assert report.passed and report.needs_work  # structurally fine, but no cart/checkout yet
    shop = sr.render(sp.plan_site("Kicks", "sneaker store online", "ecommerce"))
    report = val.validate(shop, uses_backend=True, site_type="ecommerce")
    assert report.passed and not report.needs_work, report.failures
