"""Evaluation metrics from the report (sections 3.3.4 and 7.1), computed from real records.

    Functional Accuracy      = N_successful / N_generated * 100
    Deployment Success Rate  = A_successful / A_attempted * 100
"""


def _avg(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return round(sum(values) / len(values), 1) if values else None


def summarize(generations, deployments) -> dict:
    gens = list(generations or [])
    n = len(gens)
    ok = sum(1 for g in gens if g.get("functional_ok"))
    valid = sum(1 for g in gens if g.get("validation_passed"))
    metrics = [g.get("metrics") or {} for g in gens]
    by_engine = {}
    for g in gens:
        e = g.get("engine") or "error"
        b = by_engine.setdefault(e, {"generated": 0, "successful": 0})
        b["generated"] += 1
        b["successful"] += 1 if g.get("functional_ok") else 0
    for b in by_engine.values():
        b["functionalAccuracy"] = round(b["successful"] / b["generated"] * 100, 1) if b["generated"] else None

    render = [d for d in deployments or [] if d.get("provider") == "render"]
    finished = [d for d in render if d.get("status") in ("live", "failed")]
    live = sum(1 for d in finished if d.get("status") == "live")
    return {
        "generations": n,
        "functionalAccuracy": round(ok / n * 100, 1) if n else None,
        "validationPassRate": round(valid / n * 100, 1) if n else None,
        "avgValidationScore": _avg([m.get("validationScore") for m in metrics]),
        "avgHtmlCompleteness": _avg([m.get("htmlCompleteness") for m in metrics]),
        "avgSectionIntegrity": _avg([m.get("sectionIntegrity") for m in metrics]),
        "avgComponentCompleteness": _avg([m.get("componentCompleteness") for m in metrics]),
        "avgIterations": _avg([g.get("iterations") for g in gens]),
        "avgDurationMs": _avg([g.get("duration_ms") for g in gens]),
        "byEngine": by_engine,
        "deployments": {
            "attempted": len(render),
            "finished": len(finished),
            "live": live,
            "deploymentSuccessRate": round(live / len(finished) * 100, 1) if finished else None,
        },
    }
