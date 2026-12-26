"""Deterministic CI triage plans, briefs and token-budget helpers."""
import json
import re

from copybook import LANGUAGES, SCRIPTS, SPEECH_SCRIPTS
from indic import indic_to_latin, latin_to_indic, protect_tokens, restore_tokens
from rules import SIGNATURES, clean_log_line, diagnose

CATEGORIES = {
    "python": "missing-python-module",
    "typescript": "missing-typescript-export",
    "npm": "npm-lockfile-mismatch",
    "disk": "runner-disk-full",
    "unknown": "insufficient-evidence",
}

CHECKS = {
    "python": [
        "Confirm the failing step runs in the same environment that installed dependencies.",
        "Search the repository for the missing module name in Latin script.",
        "Compare the test interpreter with the package installation command.",
    ],
    "typescript": [
        "Open the failing revision and compare the imported name with the module exports.",
        "Search for TS2305 and the missing export name exactly.",
        "Rebuild after aligning the import with an actual exported symbol.",
    ],
    "npm": [
        "Compare package.json with the lockfile used by this job.",
        "Run a clean install only after the lockfile matches the manifest.",
        "Confirm CI uses npm ci rather than a lockfile-updating install.",
    ],
    "disk": [
        "Check disk usage immediately before the failing step.",
        "Inspect temporary files and build artifacts for ENOSPC.",
        "Free runner space, then rerun the same failing command.",
    ],
    "unknown": [
        "Collect the failing step and the first error with one line on either side.",
        "Remove secrets and private details before sharing the excerpt.",
        "Do not treat an exit code alone as a root cause.",
    ],
}

COMMANDS = {
    "python": [
        "python -c \"import sys; print(sys.executable)\"",
        "python -m pip show httpx",
        "python -m pytest -q",
    ],
    "typescript": [
        "npx tsc --noEmit --pretty false",
        "git grep -n TS2305",
        "npm run build",
    ],
    "npm": [
        "npm ci --dry-run",
        "git diff -- package.json package-lock.json",
        "npm ci",
    ],
    "disk": [
        "df -h",
        "du -sh . /tmp",
        "df -h .",
    ],
    "unknown": [
        "git status --short",
        "git log -1 --oneline",
        "git diff --stat HEAD~1..HEAD",
    ],
}

ROLLBACK = {
    "python": [
        "Do not delete the lockfile while diagnosing a missing module.",
        "Revert any dependency pin that was not required for the failing import.",
    ],
    "typescript": [
        "Keep the failing revision available until the export mismatch is confirmed.",
        "Revert unrelated refactors if the export check does not explain TS2305.",
    ],
    "npm": [
        "Restore the previous lockfile if a regenerated lockfile changes unrelated packages.",
        "Do not commit a lockfile update until npm ci succeeds on a clean runner.",
    ],
    "disk": [
        "Do not delete source files to free space.",
        "Restore any cache that was removed only for diagnosis.",
    ],
    "unknown": [
        "Do not change production configuration from an exit code alone.",
        "Keep the original failing log until a first error line is identified.",
    ],
}

PERSONAS = {
    "calm": "calm incident lead",
    "direct": "direct on-call engineer",
    "coach": "patient CI coach",
}

TOKEN_BUDGETS = {
    "ask": 900,
    "voice_agent": 1100,
    "content_studio": 1400,
    "prism": 1600,
    "cowork": 1800,
}

SEVERITIES = ("low", "medium", "high", "critical")
SEVERITY_PRIORITY = {
    "critical": "P0",
    "high": "P1",
    "medium": "P2",
    "low": "P3",
}
HEADINGS = {
    "python": "Missing Python module",
    "typescript": "Missing TypeScript export",
    "npm": "npm lockfile mismatch",
    "disk": "Runner disk full",
    "unknown": "Unrecognized CI failure",
}


def estimate_tokens(text):
    if not isinstance(text, str):
        raise ValueError
    pieces = re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE)
    return max(1, len(pieces)) if text.strip() else 0


def evidence_line(log, line):
    if not line:
        return None
    rows = log.splitlines()
    if not 1 <= line <= len(rows):
        return None
    return clean_log_line(rows[line - 1]).strip()


def correlate(log, report=None):
    if not isinstance(log, str) or not log.strip() or len(log) > 12000:
        raise ValueError
    kind, line = diagnose(log)
    evidence = evidence_line(log, line)
    report_kind, report_line, report_evidence = None, None, None
    if report is not None:
        if not isinstance(report, str) or len(report) > 12000:
            raise ValueError
        if report.strip():
            report_kind, report_line = diagnose(report)
            report_evidence = evidence_line(report, report_line)
            if kind == "unknown" and report_kind != "unknown":
                kind, line, evidence = report_kind, report_line, report_evidence
    confidence = 0.35 if kind == "unknown" else 0.86
    if report_kind and report_kind == kind and kind != "unknown":
        confidence = 0.93
    elif report_kind and report_kind not in (None, "unknown", kind):
        confidence = 0.62
    return {
        "kind": kind,
        "line": line,
        "evidence": evidence,
        "report_kind": report_kind,
        "report_line": report_line,
        "report_evidence": report_evidence,
        "confidence": confidence,
    }


def speech_kind(kind, evidence):
    if kind == "python" and evidence is not None:
        match = re.search(SIGNATURES["python"], evidence, re.I)
        if not match or not match[0].endswith(("'httpx'", '"httpx"')):
            return "python-module"
    return kind


def scripts_for(kind, evidence):
    return SPEECH_SCRIPTS[speech_kind(kind, evidence)]


def commands_for(kind, evidence):
    if speech_kind(kind, evidence) == "python-module":
        return [COMMANDS[kind][0], "python -m pip list", COMMANDS[kind][2]]
    return COMMANDS[kind]


def localized_checks(kind, lang, evidence=None):
    if kind not in CHECKS or lang not in LANGUAGES:
        raise ValueError
    briefing = scripts_for(kind, evidence)[lang]
    return [briefing, *CHECKS[kind]]


def prism_plan(log, report, lang):
    if lang not in LANGUAGES:
        raise ValueError
    found = correlate(log, report)
    kind = found["kind"]
    plan = {
        "product": "Sarvam Prism",
        "root_cause_category": CATEGORIES[kind],
        "kind": kind,
        "confidence": found["confidence"],
        "evidence_line": found["evidence"],
        "line": found["line"],
        "language": lang,
        "briefing": scripts_for(kind, found["evidence"])[lang],
        "verification_commands": commands_for(kind, found["evidence"]),
        "next_checks": CHECKS[kind],
        "rollback_safety_checks": ROLLBACK[kind],
        "correlated_report": {
            "kind": found["report_kind"],
            "line": found["report_line"],
            "evidence_line": found["report_evidence"],
        },
        "localized_summary": localized_checks(kind, lang, found["evidence"]),
    }
    encoded = json.dumps(plan, ensure_ascii=False)
    plan["token_estimate"] = estimate_tokens(encoded)
    plan["token_budget"] = TOKEN_BUDGETS["prism"]
    plan["within_budget"] = plan["token_estimate"] <= TOKEN_BUDGETS["prism"]
    return plan


def content_brief(kind, lang, evidence, line, persona="calm"):
    if kind not in SCRIPTS or lang not in LANGUAGES or persona not in PERSONAS:
        raise ValueError
    if evidence is not None and (not isinstance(evidence, str) or len(evidence) > 500):
        raise ValueError
    if line is not None and (not isinstance(line, int) or line < 1):
        raise ValueError
    heading = {
        "python": "Missing Python module",
        "typescript": "Missing TypeScript export",
        "npm": "npm lockfile mismatch",
        "disk": "Runner disk full",
        "unknown": "Unrecognized CI failure",
    }[kind]
    match = f"Line {line}: {evidence}" if line and evidence else "No recognized signature."
    spoken = scripts_for(kind, evidence)[lang]
    markdown = "\n".join([
        f"# CI incident brief: {heading}",
        "",
        f"- Language: {LANGUAGES[lang]}",
        f"- Voice persona: {PERSONAS[persona]}",
        f"- Category: {CATEGORIES[kind]}",
        f"- Matched evidence: {match}",
        "",
        "## Spoken summary",
        spoken,
        "",
        "## Next checks",
        *[f"{index}. {item}" for index, item in enumerate(CHECKS[kind], 1)],
        "",
        "## Verification commands",
        *[f"- `{command}`" for command in commands_for(kind, evidence)],
        "",
        "## Rollback safety",
        *[f"- {item}" for item in ROLLBACK[kind]],
        "",
        "Keep package names, file paths and error codes in Latin script.",
    ])
    comment = (
        f"**CI Readback · {heading}**\n\n"
        f"{spoken}\n\n"
        f"Evidence: `{match}`\n\n"
        "Please verify the next check against the failing revision before merging a fix."
    )
    payload = {
        "product": "Content Studio",
        "kind": kind,
        "lang": lang,
        "persona": persona,
        "spoken_summary": spoken,
        "markdown": markdown,
        "pr_comment": comment,
        "filename": f"ci-postmortem-{kind}-{lang}.md",
    }
    payload["token_estimate"] = estimate_tokens(markdown)
    payload["token_budget"] = TOKEN_BUDGETS["content_studio"]
    payload["within_budget"] = payload["token_estimate"] <= TOKEN_BUDGETS["content_studio"]
    return payload


def voice_agent_reply(kind, lang, question, history=None):
    if kind not in SPEECH_SCRIPTS or kind == "unknown" or lang not in LANGUAGES:
        raise ValueError
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        raise ValueError
    history = history or []
    if not isinstance(history, list) or len(history) > 8:
        raise ValueError
    answer = SPEECH_SCRIPTS[kind][lang]
    checks = CHECKS["python" if kind == "python-module" else kind]
    next_checks = checks[:2]
    if history:
        next_checks = checks[1:]
    return {
        "answer": answer,
        "next_checks": next_checks,
        "kind": kind,
        "lang": lang,
        "mode": "offline",
        "turns": len(history) + 1,
    }


def _clean_name(value, field, default=None):
    if value in (None, ""):
        if default is None:
            raise ValueError(f"{field} is required")
        return default
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a short name")
    name = " ".join(value.split())
    if not name or len(name) > 40 or any(ord(char) < 32 for char in name):
        raise ValueError(f"{field} must be a short name")
    return name


def normalize_collaborators(value):
    if value in (None, ""):
        return []
    if isinstance(value, str):
        items = [part.strip() for part in value.split(",")]
    elif isinstance(value, list):
        items = value
    else:
        raise ValueError("collaborators must be a list of names")
    names = []
    for item in items:
        if item in (None, ""):
            continue
        names.append(_clean_name(item, "collaborator"))
        if len(names) > 8:
            raise ValueError("collaborators accepts at most 8 names")
    return names


def cowork_workspace(log, lang, owner=None, severity="medium", collaborators=None):
    if lang not in LANGUAGES:
        raise ValueError("lang must be a supported code such as hi or hi-IN")
    if not isinstance(log, str) or not log.strip():
        raise ValueError("provide a non-empty log or text field")
    if len(log) > 12000:
        raise ValueError("log must be at most 12000 characters")
    if severity in (None, ""):
        severity = "medium"
    if not isinstance(severity, str) or severity.lower() not in SEVERITIES:
        raise ValueError("severity must be low, medium, high or critical")
    severity = severity.lower()
    owner = _clean_name(owner, "owner", default="on-call")
    team = normalize_collaborators(collaborators)
    found = correlate(log)
    kind = found["kind"]
    evidence = found["evidence"]
    line = found["line"]
    assignees = [owner, *team] or [owner]
    checklist = []
    commands = commands_for(kind, evidence)
    for index, action in enumerate(CHECKS[kind]):
        command = commands[index] if index < len(commands) else commands[-1]
        checklist.append({
            "id": f"c{index + 1}",
            "owner": assignees[index % len(assignees)],
            "action": action,
            "command": command,
            "priority": SEVERITY_PRIORITY[severity] if index == 0 else (
                "P1" if severity in {"critical", "high"} and index == 1 else "P2"
            ),
            "status": "open",
        })
    heading = HEADINGS[kind]
    match = f"Line {line}: {evidence}" if line and evidence else "No recognized signature."
    handoff = scripts_for(kind, evidence)[lang]
    roster = ", ".join(team) if team else "none listed"
    escalation = (
        f"Escalate to {owner} if the next check does not explain {heading}. "
        f"Severity is {severity}. Collaborators: {roster}. "
        "Keep package names, file paths and error codes in Latin script."
    )
    markdown = "\n".join([
        f"# Cowork incident workspace: {heading}",
        "",
        f"- Workflow: CI Readback Cowork",
        f"- Language: {LANGUAGES[lang]}",
        f"- Owner: {owner}",
        f"- Severity: {severity}",
        f"- Collaborators: {roster}",
        f"- Category: {CATEGORIES[kind]}",
        f"- Matched evidence: {match}",
        "",
        "## Team handoff",
        handoff,
        "",
        "## Assigned checklist",
        *[
            f"{index}. [{item['priority']}] {item['owner']}: {item['action']} "
            f"Verify with `{item['command']}`."
            for index, item in enumerate(checklist, 1)
        ],
        "",
        "## Escalation notes",
        escalation,
        "",
        "Share this brief with the next teammate. Do not paste secrets or the full raw log.",
    ])
    brief = {
        "product": "Cowork",
        "kind": kind,
        "lang": lang,
        "language": LANGUAGES[lang],
        "owner": owner,
        "severity": severity,
        "collaborators": team,
        "category": CATEGORIES[kind],
        "evidence_line": evidence,
        "line": line,
        "checklist": checklist,
        "handoff_summary": handoff,
        "escalation_notes": escalation,
    }
    payload = {
        **brief,
        "markdown": markdown,
        "brief": brief,
        "filename": f"cowork-incident-{kind}-{lang}.md",
        "mode": "offline",
        "privacy": "local",
    }
    encoded = json.dumps(payload, ensure_ascii=False)
    payload["token_estimate"] = estimate_tokens(encoded)
    payload["token_budget"] = TOKEN_BUDGETS["cowork"]
    payload["within_budget"] = payload["token_estimate"] <= TOKEN_BUDGETS["cowork"]
    return payload


def local_document_translation(text, source, target):
    if source not in LANGUAGES or target not in LANGUAGES:
        raise ValueError
    if not isinstance(text, str) or not text.strip() or len(text) > 12000:
        raise ValueError
    original = text.strip()
    masked, held = protect_tokens(original)
    if source == target:
        translated = original
    elif target == "en" and source != "en":
        translated = restore_tokens(indic_to_latin(masked, source), held, collapse=False)
    elif source == "en" and target != "en":
        translated = restore_tokens(latin_to_indic(masked, target), held, collapse=False)
    elif source != target:
        translated = restore_tokens(latin_to_indic(indic_to_latin(masked, source), target), held, collapse=False)
    else:
        translated = original
    return {
        "translated_text": translated[:12000],
        "source": source,
        "target": target,
        "mode": "local",
        "preserved": held,
        "privacy": "local",
    }
