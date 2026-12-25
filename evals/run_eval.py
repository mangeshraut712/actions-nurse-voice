#!/usr/bin/env python3
"""Stdlib-only 10-language CI Readback evaluation harness."""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from copybook import LANGUAGES, PROMPTS, SCRIPTS, UI, public_copy  # noqa: E402
from indic import local_transliterate  # noqa: E402
from rules import diagnose  # noqa: E402
from triage import (TOKEN_BUDGETS, content_brief, estimate_tokens,  # noqa: E402
                    prism_plan, voice_agent_reply)

SAMPLES = {
    "python": "Run pytest\nModuleNotFoundError: No module named 'httpx'\nProcess completed with exit code 2.",
    "typescript": 'src/index.ts(3,10): error TS2305: Module "./api" has no exported member "fetchUser".',
    "npm": "npm error Missing: lodash@4.17.21 from lock file",
    "disk": "Error: ENOSPC: no space left on device, write",
    "unknown": "Process completed with exit code 1.",
}
IDENTIFIERS = {
    "python": "httpx",
    "typescript": "TS2305",
    "npm": "package.json",
    "disk": "ENOSPC",
}
TRANSLIT_SAMPLES = {
    "hi": "पायथन को मॉड्यूल httpx नहीं मिला।",
    "mr": "पायथनला मॉड्यूल httpx सापडलं नाही.",
    "bn": "পাইথন মডিউল httpx খুঁজে পায়নি।",
    "ta": "பைதான் httpx தொகுதியைக் கண்டுபிடிக்கவில்லை.",
    "te": "పైథాన్‌కు httpx మాడ్యూల్ దొరకలేదు.",
    "gu": "પાયથોનને મોડ્યુલ httpx મળ્યું નહીં.",
    "kn": "ಪೈಥಾನ್‌ಗೆ httpx ಮಾಡ್ಯೂಲ್ ಸಿಗಲಿಲ್ಲ.",
    "ml": "പൈത്തണിന് httpx മൊഡ്യൂൾ കണ്ടെത്താനായില്ല.",
    "pa": "ਪਾਈਥਨ ਨੂੰ ਮੋਡੀਊਲ httpx ਨਹੀਂ ਮਿਲਿਆ।",
    "en": "Python couldn't find the module httpx. Error TS2305 stays Latin.",
}


def check(name, passed, detail):
    return {"name": name, "passed": bool(passed), "detail": detail}


def evaluate_language(lang, live=False):
    checks = []
    for kind, log in SAMPLES.items():
        found, line = diagnose(log)
        checks.append(check(f"{lang}:{kind}:rule", found == kind and (line is None) == (kind == "unknown"),
                            {"kind": found, "line": line}))
        script = SCRIPTS[kind][lang]
        checks.append(check(f"{lang}:{kind}:script", 0 < len(script) <= 500, {"chars": len(script)}))
        identifier = IDENTIFIERS.get(kind)
        if identifier:
            checks.append(check(f"{lang}:{kind}:latin", identifier in script, {"identifier": identifier}))
        budget = estimate_tokens(script)
        checks.append(check(f"{lang}:{kind}:budget", budget <= TOKEN_BUDGETS["ask"],
                            {"tokens": budget, "budget": TOKEN_BUDGETS["ask"]}))
    checks.append(check(f"{lang}:prompts", len(PROMPTS[lang]) == 3 and all(PROMPTS[lang]),
                        {"count": len(PROMPTS[lang])}))
    checks.append(check(f"{lang}:ui", set(UI[lang]) >= {"buildLog", "briefing", "ask", "dictate"},
                        {"keys": sorted(UI[lang])}))
    sample = TRANSLIT_SAMPLES[lang]
    converted = local_transliterate(sample, lang, "en" if lang != "en" else "hi")
    checks.append(check(f"{lang}:transliterate-httpx", "httpx" in converted["transliterated_text"],
                        {"text": converted["transliterated_text"]}))
    if lang == "en":
        checks.append(check(f"{lang}:transliterate-ts2305", "TS2305" in converted["transliterated_text"],
                            {"text": converted["transliterated_text"]}))
    plan = prism_plan(SAMPLES["python"], SAMPLES["python"], lang)
    checks.append(check(f"{lang}:prism", plan["kind"] == "python" and plan["evidence_line"]
                        and "httpx" in plan["evidence_line"] and plan["within_budget"],
                        {"category": plan["root_cause_category"], "tokens": plan["token_estimate"]}))
    brief = content_brief("python", lang, plan["evidence_line"], plan["line"], "calm")
    checks.append(check(f"{lang}:studio", "httpx" in brief["markdown"] and brief["within_budget"],
                        {"tokens": brief["token_estimate"]}))
    reply = voice_agent_reply("python", lang, "What should I check first?")
    checks.append(check(f"{lang}:voice-agent", "httpx" in reply["answer"] and reply["next_checks"],
                        {"checks": reply["next_checks"]}))
    if live:
        checks.append(live_transliterate(lang, sample))
    passed = all(item["passed"] for item in checks)
    return {"language": lang, "passed": passed, "checks": checks,
            "score": sum(item["passed"] for item in checks), "total": len(checks)}


def live_transliterate(lang, sample):
    key = os.getenv("SARVAM_API_KEY", "").strip()
    if not key:
        return check(f"{lang}:live-transliterate", False, {"error": "SARVAM_API_KEY missing"})
    payload = json.dumps({
        "input": sample,
        "source_language_code": f"{lang}-IN",
        "target_language_code": "en-IN" if lang != "en" else "hi-IN",
        "numerals_format": "international",
    }).encode()
    req = urllib.request.Request("https://api.sarvam.ai/transliterate", payload, {
        "Content-Type": "application/json", "api-subscription-key": key,
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read(65536))
        text = data.get("transliterated_text", "")
        return check(f"{lang}:live-transliterate", "httpx" in text, {"text": text})
    except Exception as exc:
        return check(f"{lang}:live-transliterate", False, {"error": type(exc).__name__})


def markdown_table(rows):
    lines = ["| Language | Checks | Score | Identifiers | Prism | Studio | Voice agent |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        lookup = {item["name"].split(":")[-1]: item["passed"] for item in row["checks"]}
        lines.append("| {language} | {total} | {score}/{total} | {latin} | {prism} | {studio} | {agent} |".format(
            language=row["language"], total=row["total"], score=row["score"],
            latin="pass" if lookup.get("latin") else "fail",
            prism="pass" if lookup.get("prism") else "fail",
            studio="pass" if lookup.get("studio") else "fail",
            agent="pass" if lookup.get("voice-agent") else "fail",
        ))
    return "\n".join(lines)


def build_report(live=False):
    copy = public_copy()
    languages = [evaluate_language(lang, live=live) for lang in LANGUAGES]
    report = {
        "mode": "live" if live else "offline",
        "languages": list(LANGUAGES),
        "passed": all(item["passed"] for item in languages),
        "score": sum(item["score"] for item in languages),
        "total": sum(item["total"] for item in languages),
        "copybook_languages": list(copy["languages"]),
        "results": languages,
    }
    report["markdown"] = markdown_table(languages)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evaluate CI Readback across 10 Indian languages.")
    parser.add_argument("--offline", action="store_true", help="Run deterministic checks with no network.")
    parser.add_argument("--live", action="store_true", help="Also call Sarvam when SARVAM_API_KEY is set.")
    parser.add_argument("--json", action="store_true", help="Print the JSON report only.")
    args = parser.parse_args(argv)
    live = bool(args.live and not args.offline)
    report = build_report(live=live)
    languages = report["results"]
    table = report["markdown"]
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(table)
        print()
        print(f"{report['score']}/{report['total']} checks passed in {report['mode']} mode.")
        if not report["passed"]:
            failed = [item["name"] for row in languages for item in row["checks"] if not item["passed"]]
            print("Failed: " + ", ".join(failed))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
