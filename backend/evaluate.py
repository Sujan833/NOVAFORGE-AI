"""Functional-accuracy evaluation (report chapter 7).

Generates a benchmark set of applications through the real pipeline and
measures, for each one, whether
  * the frontend renders (validation passes, page served by the backend)
  * the backend API works (smoke tests on the running server.py)
  * the project structure is complete
  * the deployment configuration is valid
Accuracy = N_successful / N_generated * 100.

Usage:
    python evaluate.py                 # all benchmark prompts
    python evaluate.py --limit 5       # first 5 only
    python evaluate.py --template      # force the offline template engine

Results are written to backend/evaluation/results-<timestamp>.json and .md.
These are measured numbers for this machine and model, not the figure quoted in the report.
"""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from ai_engine import GeminiEngine
from config import Config
from pipeline import GenerationPipeline
from storage import create_store

BENCHMARK = [
    ("Bloom Bakery", "landing", "Landing page for an artisan bakery with menu, opening hours and order call-to-action", []),
    ("Ava Portfolio", "portfolio", "Portfolio for a UX designer with case studies, skills and a contact section", []),
    ("Tech Notes", "blog", "Tech blog with featured posts, categories filter and newsletter signup", []),
    ("Gem Store", "ecommerce", "Handmade jewelry store with product catalogue, cart, checkout and admin inventory", ["Authentication"]),
    ("TaskFlow", "fullstack", "Team task tracker where users add, edit, complete and delete tasks with categories", ["Authentication"]),
    ("ClinicCare", "business", "Clinic appointment booking with doctor list, booking form and admin dashboard", ["Admin Dashboard", "Contact Form"]),
    ("FitPulse", "saas", "Fitness SaaS dashboard with workout log, KPI cards and progress tracking", []),
    ("EventHub", "fullstack", "Event listing site where organisers post events and visitors register", ["Contact Form"]),
    ("RecipeBox", "custom", "Recipe sharing app with search, recipe cards and the ability to save favourites", ["File Upload"]),
    ("Library Desk", "fullstack", "Library management: catalogue of books, borrow and return status, member login", ["Authentication", "Admin Dashboard"]),
    ("Launch Ads", "ads", "Campaign site for a new phone launch with countdown, features and pre-order form", []),
    ("Hotel Breeze", "business", "Beach hotel site with rooms, amenities, gallery and booking enquiry form", ["Contact Form"]),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=len(BENCHMARK))
    ap.add_argument("--template", action="store_true", help="use the offline template engine")
    args = ap.parse_args()

    engine = GeminiEngine(api_key="" if args.template else None)
    store = create_store()
    pipeline = GenerationPipeline(engine, store)
    rows = []
    for name, ptype, desc, feats in BENCHMARK[: args.limit]:
        t0 = time.time()
        try:
            res = pipeline.run({"projectName": f"eval-{name}", "projectType": ptype, "description": desc, "features": feats})
            f = res["functional"]
            row = {
                "project": name, "type": ptype, "engine": res["engine"], "iterations": res["iterations"],
                "validationScore": res["validation"]["metrics"]["validationScore"],
                "frontend": res["validation"]["passed"] and f["runtime"]["checks"].get("frontend_served", {}).get("ok", False),
                "backend": f["runtime"]["ok"], "structure": f["structure"]["ok"], "deploy": f["deploy_config"]["ok"],
                "success": res["validation"]["passed"] and f["ok"], "seconds": round(time.time() - t0, 1),
            }
        except Exception as exc:
            row = {"project": name, "type": ptype, "engine": None, "success": False, "error": str(exc)[:200],
                   "seconds": round(time.time() - t0, 1)}
        rows.append(row)
        print(f"{'PASS' if row['success'] else 'FAIL'}  {name:<14} {ptype:<10} engine={row.get('engine')} "
              f"score={row.get('validationScore')} iters={row.get('iterations')} {row['seconds']}s")

    n = len(rows)
    ok = sum(r["success"] for r in rows)
    pct = lambda k: round(sum(1 for r in rows if r.get(k)) / n * 100, 1) if n else 0  # noqa: E731
    summary = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "model": engine.model_name if engine.configured else "template-engine",
        "generated": n, "successful": ok, "functionalAccuracy": round(ok / n * 100, 1) if n else 0,
        "frontendAccuracy": pct("frontend"), "backendAccuracy": pct("backend"),
        "structureValid": pct("structure"), "deployReady": pct("deploy"),
    }
    out_dir = Config.ROOT_DIR / "backend" / "evaluation"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    (out_dir / f"results-{stamp}.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    md = [f"# NovaForge evaluation {summary['date']}", "", f"Engine/model: {summary['model']}", "",
          "| Metric | Value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in summary.items() if k not in ("date", "model")]
    md += ["", "| Project | Type | Engine | Score | Iterations | Frontend | Backend | Structure | Deploy | Result |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['project']} | {r['type']} | {r.get('engine')} | {r.get('validationScore')} | {r.get('iterations')} | "
                  f"{r.get('frontend')} | {r.get('backend')} | {r.get('structure')} | {r.get('deploy')} | "
                  f"{'PASS' if r['success'] else 'FAIL'} |")
    (out_dir / f"results-{stamp}.md").write_text("\n".join(md) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
