"""Selected Actions Nurse 0.1.2 signatures. See ACTIONS-NURSE-LICENSE."""
import re

SIGNATURES = {
    "python": 'ModuleNotFoundError: No module named [\'\\"][^\'\\"\\n]+[\'\\"]',
    "typescript": 'TS2305\\b|has no exported member',
    "npm": 'npm (?:error|ERR!) (?:`npm ci` can only install packages when your package\\.json and [^\\n]+ are in sync|Missing: \\S+ from lock file)',
    "disk": 'No space left on device|ENOSPC',
}


def diagnose(log):
    for line, raw in enumerate(log.splitlines(), 1):
        clean = re.sub(r"\x1b\[[0-9;]*m", "", raw)
        for kind, pattern in SIGNATURES.items():
            if re.search(pattern, clean, re.I):
                return kind, line
    return "unknown", None
