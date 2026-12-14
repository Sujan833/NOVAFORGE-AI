import itertools

import backend_generator as bg
import project_writer as pw

ALL = ["Database", "Authentication", "Admin Dashboard", "Contact Form", "File Upload", "Orders & Bookings"]


def test_every_feature_combination_compiles():
    for n in range(len(ALL) + 1):
        for combo in itertools.combinations(ALL, n):
            code = bg.generate_backend_code("Demo \"App\"", "custom", combo)
            compile(code, "server.py", "exec")


def test_resolve_features():
    assert bg.resolve_features("ecommerce", []) == ["Database", "Orders & Bookings", "Contact Form"]
    assert bg.resolve_features("restaurant", []) == ["Database", "Orders & Bookings", "Contact Form"]
    assert bg.resolve_features("portfolio", []) == ["Contact Form"]
    assert "Database" in bg.resolve_features("custom", ["Authentication"])


def test_render_yaml_and_requirements():
    y = bg.generate_render_yaml("My Cool App!")
    assert "name: my-cool-app" in y and "startCommand: gunicorn server:app" in y
    assert "gunicorn" in bg.generate_requirements()


def test_generated_backend_runs_full_smoke_test(tmp_path):
    feats = ["Database", "Authentication", "Contact Form", "Admin Dashboard", "File Upload", "Orders & Bookings"]
    files = {
        "index.html": "<!DOCTYPE html><html><head><title>t</title></head><body>hi</body></html>",
        "style.css": "body{}", "app.js": "console.log(1)",
        "server.py": bg.generate_backend_code("Demo", "fullstack", feats),
        "requirements.txt": bg.generate_requirements(), "render.yaml": bg.generate_render_yaml("demo"),
    }
    pdir = pw.write_project("Demo", files)
    result = pw.functional_check(pdir, feats)
    assert result["ok"], result
    assert set(result["runtime"]["checks"]) >= {"frontend_served", "health", "crud_items", "auth", "contact", "admin", "orders"}
    assert not (pdir / "database.db").exists()  # smoke test must not touch the project's own DB


def test_write_project_refuses_path_traversal():
    import pytest
    with pytest.raises(ValueError):
        pw.write_project("ok", {"../escape.txt": "x"})
