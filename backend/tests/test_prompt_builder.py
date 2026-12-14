import pytest

from prompt_builder import (SYSTEM_INSTRUCTION, acquire_requirements, build_generation_prompt, build_refinement_prompt,
                            extract_summary, safe_project_name)


def test_requires_description():
    with pytest.raises(ValueError):
        acquire_requirements({"projectName": "x", "description": "  "})


def test_normalises_input_and_infers_features():
    req = acquire_requirements({
        "projectName": "My Shop!! ../etc", "projectType": "ECOMMERCE",
        "description": "A store with user login and a contact form", "techStack": "HTML, CSS",
    })
    assert req.safe_name == "My-Shop-etc"
    assert req.project_type == "ecommerce"
    assert req.tech_stack == ["HTML", "CSS"]  # still accepted for older clients
    assert {"Database", "Authentication", "Contact Form", "Orders & Bookings"} <= set(req.features)
    assert req.mode == "ai"


def test_legacy_and_unknown_types_are_normalised():
    assert acquire_requirements({"projectType": "rocket", "description": "d"}).project_type == "auto"
    assert acquire_requirements({"projectType": "fullstack", "description": "d"}).project_type == "auto"
    assert acquire_requirements({"projectType": "blog", "description": "d"}).project_type == "portfolio"
    assert acquire_requirements({"projectType": "ai", "description": "d"}).project_type == "saas"
    assert acquire_requirements({"description": "d", "mode": "studio"}).mode == "studio"


def test_portfolio_keeps_requested_features():
    req = acquire_requirements({"projectType": "portfolio", "description": "my portfolio",
                                "features": ["Authentication"]})
    assert "Contact Form" in req.features and "Authentication" in req.features


def test_prompt_contains_documented_rules():
    import site_planner as sp
    req = acquire_requirements({"projectName": "Gym", "projectType": "business", "description": "gym members app"})
    plan = sp.plan_site(req.project_name, req.description, req.project_type)
    prompt = build_generation_prompt(req, plan)
    for rule in ("one complete html document", "<style>", "responsive", "semantic", "smooth scrolling",
                 "localstorage", "<base>", "/api/orders", "/api/contact", "booking form", "fonts.googleapis.com",
                 "images.unsplash.com"):
        assert rule.lower() in prompt.lower(), rule
    assert "relative" in prompt.lower()


def test_system_instruction_is_the_architect_brief():
    assert "Principal Full-Stack Architect" in SYSTEM_INSTRUCTION
    assert "zero dead ends" in SYSTEM_INSTRUCTION and "NOVAFORGE-SUMMARY" in SYSTEM_INSTRUCTION


def test_summary_is_extracted():
    raw = "<!-- NOVAFORGE-SUMMARY\n- Archetype: cafe\n- Design: warm\n- Flows: cart\n-->\n<!DOCTYPE html><html></html>"
    assert extract_summary(raw) == ["Archetype: cafe", "Design: warm", "Flows: cart"]
    assert extract_summary("<html></html>") == []


def test_refinement_prompt_lists_failures():
    req = acquire_requirements({"description": "d"})
    p = build_refinement_prompt(req, "<html></html>", ["No empty sections: empty sections: #1"])
    assert "No empty sections" in p and "<html></html>" in p


def test_safe_project_name_defaults():
    assert safe_project_name("   ") == "Website"
    assert safe_project_name("a/b\\c") == "a-b-c"
