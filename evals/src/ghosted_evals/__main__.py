"""make evals: python -m ghosted_evals all | smoke | E1 ... E9 [--no-model]"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import UTC, datetime

from ghosted_engine.config import get_settings
from ghosted_engine.shop.runner import build_engine

from ghosted_evals import suites
from ghosted_evals.common import REPORTS, SuiteResult


def render(results: list[SuiteResult], mode: str, model: str, seconds: float) -> str:
    lines = [
        "# Ghosted eval report",
        "",
        f"Generated {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')} with `python -m ghosted_evals {mode}` in {seconds:.0f} s. Model chain: {model}.",
        "",
        "Datasets are versioned in `evals/datasets` (v1, synthetic, labelled by construction). Bars are from the brief; a missed bar is reported as missed, with the fallback behaviour.",
        "",
        "| Suite | Bar | Result | Key numbers |",
        "| --- | --- | --- | --- |",
    ]
    for r in results:
        status = "pass" if r.passed else ("not measured" if r.passed is None else "**miss**")
        key = "; ".join(f"{k}: {v}" for k, v in list(r.metrics.items())[:3])
        lines.append(f"| {r.id} {r.title} | {r.bar} | {status} | {key} |")
    if mode != "smoke" and not any(r.id == "E4" for r in results):
        lines.append(
            "| E4 Form completion | 40 fixtures, >= 90% success, 100% stop on CAPTCHA | not run | "
            "Cut for time. The form engine runs on Northwind in every Lab shop and stops on "
            "CAPTCHA and payment fields (E5, engine tests), but the 40-fixture suite does not exist yet. |"
        )
    for r in results:
        lines += ["", f"## {r.id} {r.title}", "", f"Bar: {r.bar}.", ""]
        lines += [f"- {k}: {v}" for k, v in r.metrics.items()]
        for n in r.notes:
            lines.append(f"- Note: {n}")
        if r.failures:
            lines += ["", "Misses (first 15):", ""] + [f"- `{f}`" for f in r.failures]
    return "\n".join(lines) + "\n"


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("which", nargs="*", default=["all"])
    ap.add_argument("--no-model", action="store_true")
    args = ap.parse_args()
    wanted = {w.upper() for w in args.which}
    smoke = "SMOKE" in wanted
    if "ALL" in wanted:
        wanted = {f"E{i}" for i in range(1, 10)} - {"E4"}
    if smoke:
        wanted = {"E1", "E5", "E7"}
    settings = get_settings()
    use_model = not (args.no_model or smoke)
    engine, db = build_engine(settings)
    gateway = engine.gateway if use_model else None
    model = (
        ", ".join(f"{p.name}:{p.model}" for p in gateway.eligible(True))
        if gateway
        else "none (deterministic stages only)"
    )
    started = time.monotonic()
    results: list[SuiteResult] = []
    order = ["E1", "E2", "E3", "E5", "E6", "E7", "E8", "E9"]
    for sid in order:
        if sid not in wanted:
            continue
        t = time.monotonic()
        if sid == "E1":
            r = suites.e1()
        elif sid == "E2":
            r = await suites.e2(gateway)
        elif sid == "E3":
            r = await suites.e3(gateway)
        elif sid == "E5":
            r = suites.e5()
        elif sid == "E6":
            r = await suites.e6(gateway)
        elif sid == "E7":
            r = await suites.e7(gateway, runs=5)
        elif sid == "E8":
            r = await suites.e8(engine.sm)
        else:
            r = await suites.e9(engine.sm)
        results.append(r)
        print(
            f"{r.id} {'PASS' if r.passed else 'n/a' if r.passed is None else 'MISS'} ({time.monotonic() - t:.0f}s) {r.metrics}",
            flush=True,
        )
    await db.dispose()
    mode = "smoke" if smoke else " ".join(args.which)
    md = render(results, mode, model, time.monotonic() - started)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "runs").mkdir(exist_ok=True)
    name = "smoke.md" if smoke else "latest.md"
    (REPORTS / name).write_text(md)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    (REPORTS / "runs" / f"{stamp}.json").write_text(
        json.dumps([r.__dict__ for r in results], indent=1)
    )
    if smoke and any(r.passed is False for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
