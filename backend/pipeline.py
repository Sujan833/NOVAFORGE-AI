"""End-to-end generation pipeline - the AI drives every step.

    requirements
      -> 1. ANALYSE & PLAN   the AI classifies the archetype, infers flows, designs the
                             information architecture, design system and all copy (JSON brief)
      -> 2. GENERATE         the AI writes the complete site from its brief (+ 3-bullet summary)
      -> 3. SELF-REVIEW      the AI inspects its own code as a design lead / QA engineer and fixes it
      -> 4. VALIDATE/REFINE  automated checks (structure, JS syntax, archetype features such as cart,
                             filters, booking); failures go back to the AI, up to N iterations
      -> rule-based corrections (security, verified images)
    -> split into index.html / style.css / app.js
    -> generate server.py / requirements.txt / render.yaml (+ /api/orders etc.)
    -> functional (deployment) validation -> persist metadata

When no AI is reachable (no key, quota, outage) a deterministic "studio" build from
the offline plan keeps the builder usable; the UI says so clearly.
"""

import time
from typing import Optional

import backend_generator as bg
import project_writer as pw
import site_planner as sp
import site_renderer as sr
import validator as val
from ai_engine import AIUnavailableError, GeminiEngine, classify_ai_error, clean_llm_output
from config import Config
from prompt_builder import (
    SYSTEM_INSTRUCTION,
    Requirements,
    acquire_requirements,
    build_generation_prompt,
    build_refinement_prompt,
    build_review_prompt,
    extract_summary,
)


def _studio_html(plan: dict) -> str:
    """Offline safety net: render the plan with the built-in studio layouts."""
    return sr.render(plan)


def _template_html(req: Requirements) -> str:
    """Kept for backwards compatibility (copilot / tests): offline plan + studio render."""
    return _studio_html(sp.plan_site(req.project_name, req.description, req.project_type))


def _studio_summary(plan: dict) -> list:
    t = plan.get("design_tokens") or {}
    flows = {
        "restaurant": "menu filters + search, pickup-order cart with checkout, table/workshop reservations",
        "ecommerce": "category filters, search & sort, quick-view, wishlist, cart drawer and checkout",
        "saas": "email signup, monthly/yearly pricing toggle with plan signup modal, FAQ accordion",
        "business": "service cards that preselect the booking form, online booking, FAQ, contact",
        "portfolio": "filterable project grid with detail modal, experience timeline, contact form",
    }.get(plan.get("type"), "forms and navigation")
    return [
        f"{plan.get('archetype') or plan.get('type', 'site').title()} for {plan.get('brand')}: single-page "
        f"frontend + Flask/SQLite backend ({', '.join(plan.get('_features') or [])})",
        f"Design system: {t.get('heading')} / {t.get('body')} type, primary {t.get('primary')} on "
        f"{t.get('bg')}, {t.get('hero')} hero, {'dark' if t.get('dark') else 'light'} theme",
        f"Interactions: {flows}; every form posts to the API with an offline fallback",
    ]


class _Done(Exception):
    """Internal: stop the AI loop early with the current (valid) result."""


class GenerationPipeline:
    def __init__(self, engine: Optional[GeminiEngine] = None, store=None):
        self.engine = engine or GeminiEngine()
        self.store = store

    def _ai_status(self, req, gen) -> dict:
        """What the UI shows about who built the site, and why the AI was not used if it wasn't."""
        if gen["aiError"]:
            info = classify_ai_error(gen["aiError"], self._provider())
            return dict(info, ok=False, engine=gen["engine"],
                        fallback="The offline studio engine built this site instead, so it is NOT AI-designed.")
        if gen["engine"] == "studio":
            if req.mode == "studio":
                return {"ok": True, "kind": "studio", "engine": "studio", "title": "Instant studio build",
                        "message": "Built offline without AI, as requested."}
            return dict(classify_ai_error("no api key"), ok=False, engine="studio",
                        fallback="The offline studio engine built this site instead, so it is NOT AI-designed.")
        if "studio-repair" in (gen["engine"] or ""):
            return {"ok": False, "kind": "repair", "engine": gen["engine"], "title": "AI output failed checks",
                    "message": "The AI's page failed critical checks after refinement, so the studio engine rebuilt it."}
        return {"ok": True, "kind": "ai", "engine": gen["engine"], "model": gen["model"],
                "title": f"Designed by {gen['engine'].title()} ({gen['model']})",
                "message": "Analysed, planned, built and self-reviewed by the AI."}

    def _provider(self) -> str:
        name = getattr(self.engine, "provider", "gemini")
        return "gemini" if name == "custom" else name

    def _ask(self, prompt: str, temperature: float = 0.7):
        raw = self.engine.generate(prompt, SYSTEM_INSTRUCTION, temperature)
        return raw, extract_summary(raw), clean_llm_output(raw)

    # ------------------------------------------------------------------
    def generate_html(self, req: Requirements, log: list) -> dict:
        """Returns {html, engine, model, iterations, report, fixes, plan, summary, aiError}."""
        ai_error = None
        use_ai = req.mode != "studio" and self.engine.configured
        started = time.time()
        budget = Config.GENERATION_BUDGET_SECONDS

        def time_left() -> float:
            return budget - (time.time() - started)

        # 1. analyse & plan
        plan = sp.plan_site(req.project_name, req.description, req.project_type,
                            self.engine if use_ai else None, log)
        if plan.get("_ai_error"):
            ai_error = plan["_ai_error"]
        # the archetype decides which backend features the site gets
        req.project_type = plan["type"]
        req.features = bg.resolve_features(plan["type"], req.requested_features)
        plan["_features"] = req.features
        site_type = plan["type"]

        engine_used, model, html, summary = None, None, "", []
        iterations = 0
        report = None
        if use_ai and not ai_error:
            try:
                # 2. generate
                raw, summary, html = self._ask(build_generation_prompt(req, plan), 0.75)
                engine_used, model = self._provider(), self.engine.model_name
                iterations = 1
                report = val.validate(html, uses_backend=True, site_type=site_type, features=req.requested_features, request=req.description)
                log.append(f"{engine_used} ({model}) wrote {len(html)} bytes · checks {report.metrics['validationScore']}%")

                # 3. self-review (the AI critiques and fixes its own work)
                if time_left() < 150:
                    log.append("Skipping self-review to stay within the time budget")
                    raise _Done()
                review_raw = self.engine.generate(build_review_prompt(req, plan, html, report.failures),
                                                  SYSTEM_INSTRUCTION, 0.4)
                if "NO_CHANGES" in review_raw[:200] and "<html" not in review_raw.lower():
                    log.append("Self-review: launch-ready, no changes")
                else:
                    reviewed = clean_llm_output(review_raw)
                    new_report = val.validate(reviewed, uses_backend=True, site_type=site_type, features=req.requested_features, request=req.description)
                    if len(reviewed) > 500 and new_report.metrics["validationScore"] >= report.metrics["validationScore"]:
                        html, report = reviewed, new_report
                        summary = extract_summary(review_raw) or summary
                        log.append(f"Self-review applied improvements · checks {report.metrics['validationScore']}%")
                    else:
                        log.append("Self-review output was weaker; kept the first version")
                iterations += 1

                # 4. refine against automated checks
                while report.needs_work and iterations < Config.MAX_REFINEMENT_ITERATIONS + 1:
                    if time_left() < 150:
                        log.append("Stopping refinement to stay within the time budget")
                        break
                    iterations += 1
                    log.append(f"Refining: {'; '.join(report.failures[:5])}")
                    raw, s2, fixed = self._ask(build_refinement_prompt(req, html, report.failures), 0.3)
                    new_report = val.validate(fixed, uses_backend=True, site_type=site_type, features=req.requested_features, request=req.description) if len(fixed) > 500 else None
                    if new_report and (new_report.passed or not report.passed) and \
                            new_report.metrics["validationScore"] >= report.metrics["validationScore"] - 5:
                        html, summary, report = fixed, s2 or summary, new_report
                    log.append(f"Iteration {iterations} checks {report.metrics['validationScore']}%")
            except _Done:
                pass
            except AIUnavailableError as exc:
                ai_error = str(exc)
                log.append(f"AI unavailable: {ai_error[:200]}")
                if not report or not report.passed:
                    html = ""

        if not html:
            if not Config.ALLOW_TEMPLATE_FALLBACK and use_ai:
                raise AIUnavailableError(ai_error or "No AI provider is configured")
            html = _studio_html(plan)
            engine_used, model = "studio", None
            iterations = max(iterations, 1)
            log.append("Built with the offline studio engine" + (" (AI unavailable)" if ai_error else ""))

        hint = f"{plan.get('niche', '')} {plan.get('type', '')}"
        html, fixes = val.apply_rule_fixes(html, req.project_name, image_hint=hint)
        if fixes:
            log.append("Rule-based fixes: " + ", ".join(fixes))
        report = val.validate(html, uses_backend=True, site_type=site_type, features=req.requested_features, request=req.description)
        if not report.passed and engine_used != "studio":
            # Last resort so the user always gets a working site.
            log.append("AI output still failing critical checks; using the studio build: " + "; ".join(report.failures[:3]))
            html, fixes2 = val.apply_rule_fixes(_studio_html(plan), req.project_name, image_hint=hint)
            fixes += fixes2
            engine_used = (engine_used or "studio") + "+studio-repair"
            report = val.validate(html, uses_backend=True, site_type=site_type, features=req.requested_features, request=req.description)
            summary = []
        if not summary:
            summary = _studio_summary(plan)
        return {
            "html": html, "engine": engine_used, "model": model, "iterations": iterations,
            "report": report, "fixes": fixes, "aiError": ai_error, "plan": plan, "summary": summary,
        }

    # ------------------------------------------------------------------
    def run(self, payload: dict, log: Optional[list] = None) -> dict:
        started = time.time()
        req = acquire_requirements(payload)
        log = log if log is not None else []
        log.append(f"Requirements: type={req.project_type}, features={req.features or 'none'}")
        try:
            gen = self.generate_html(req, log)
            page, css, js = val.split_document(gen["html"])
            plan = gen["plan"]
            log.append("Adding the database and API: " + ", ".join(req.features or ["Flask server"]))
            backend_code = bg.generate_backend_code(req.project_name, req.project_type, req.features,
                                                    seed_items=(plan or {}).get("items"))
            files = {
                "index.html": page,
                "style.css": css,
                "app.js": js,
                "server.py": backend_code,
                "requirements.txt": bg.generate_requirements(),
                "render.yaml": bg.generate_render_yaml(req.safe_name),
                "README.md": pw.make_readme(req.project_name, req.description, bg.api_contract(req.features),
                                            summary=gen["summary"]),
            }
            # final validation includes the backend compile check
            report = val.validate(gen["html"], backend_code=backend_code, uses_backend=True, site_type=plan["type"], features=req.requested_features, request=req.description)
            log.append("Saving project files")
            pdir = pw.write_project(req.safe_name, files)
            log.append("Running functional tests on the API and pages")
            functional = pw.functional_check(pdir, req.features)
            log.append("Functional check " + ("passed" if functional["ok"] else "FAILED"))

            meta = {
                "request": req.to_dict(),
                "engine": gen["engine"],
                "model": gen["model"],
                "iterations": gen["iterations"],
                "validation": report.to_dict(),
                "fixes": gen["fixes"],
                "summary": gen["summary"],
                "siteType": plan["type"],
                "archetype": plan.get("archetype") or plan.get("niche"),
                "plan": {k: v for k, v in plan.items() if not k.startswith("_") and k != "design_tokens"},
                "functional": functional,
                "apiContract": bg.api_contract(req.features),
                "log": log,
            }
            ai_status = self._ai_status(req, gen)
            meta["aiStatus"] = ai_status
            pw.save_metadata(pdir, meta)
            duration = int((time.time() - started) * 1000)
            if self.store:
                self.store.upsert_project({
                    "name": req.safe_name, "display_name": req.project_name, "project_type": req.project_type,
                    "description": req.description, "tech_stack": req.tech_stack,
                    "backend_framework": req.backend_framework, "features": req.features,
                    "engine": gen["engine"], "validation": report.metrics,
                })
                self.store.log_generation({
                    "project": req.safe_name, "request": req.to_dict(), "engine": gen["engine"], "model": gen["model"],
                    "iterations": gen["iterations"], "validation_passed": report.passed, "metrics": report.metrics,
                    "functional_ok": functional["ok"], "functional": functional, "duration_ms": duration,
                    "error": gen["aiError"],
                })
            return {
                "success": True,
                "projectName": req.safe_name,
                "displayName": req.project_name,
                "code": {"html": page, "css": css, "js": js, "backend": backend_code, "files": files},
                "validation": report.to_dict(),
                "functional": functional,
                "engine": gen["engine"],
                "model": gen["model"],
                "iterations": gen["iterations"],
                "features": req.features,
                "summary": gen["summary"],
                "siteType": plan["type"],
                "archetype": plan.get("archetype") or plan.get("niche"),
                "vibe": plan.get("vibe"),
                "apiContract": bg.api_contract(req.features),
                "warning": None if ai_status["ok"] else
                f"{ai_status['title']}: {ai_status['message']} {ai_status.get('fallback', '')}".strip(),
                "aiStatus": ai_status,
                "log": log,
                "durationMs": duration,
            }
        except Exception as exc:
            if self.store:
                self.store.log_generation({
                    "project": req.safe_name, "request": req.to_dict(), "engine": None, "iterations": 0,
                    "validation_passed": False, "functional_ok": False, "error": str(exc)[:500],
                    "duration_ms": int((time.time() - started) * 1000),
                })
            raise
