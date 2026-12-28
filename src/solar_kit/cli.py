"""The solar-kit command."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__

OPTIONS = ("unit", "price", "column", "timezone", "sunlight", "strictness", "since")


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="short machine-readable output")
    system = argparse.ArgumentParser(add_help=False)
    s = system.add_argument_group("about the system")
    s.add_argument("files", nargs="+", type=Path, help="CSV files from your inverter: a time and a production column")
    s.add_argument("--place", required=True, metavar="LAT,LON", help="where the panels are, for example 45.46,9.19")
    s.add_argument("--panels", required=True, action="append", metavar="KWP,TILT,DIRECTION",
                   help="size, tilt in degrees and direction, for example 4.2,35,S. Repeat it for a second roof side")
    s.add_argument("--timezone", help="time zone of the times in the file, for example Europe/Rome or UTC")
    s.add_argument("--unit", choices=["kwh", "wh", "kw", "w", "total", "today"], default="kwh",
                   help="kwh/wh = energy per step (default kwh), kw/w = power, total = a counter that only goes up, "
                        "today = a counter that starts again every day")
    s.add_argument("--column", help="name of the production column, if there is more than one")
    s.add_argument("--price", type=float, help="what one kWh is worth to you, for example 0.25")
    s.add_argument("--currency", default="", help="only for the text, for example EUR")
    s.add_argument("--since", metavar="DATE", help="only show findings that reach this date or later")
    s.add_argument("--sunlight", choices=["auto", "satellite", "nasa"], default="auto",
                   help="satellite = Open-Meteo, free for non-commercial use; nasa = worldwide, about 3 months behind")
    s.add_argument("--strictness", choices=["sensitive", "normal", "careful"], default="normal",
                   help="sensitive finds more and gives more false alarms, careful the opposite")
    s.add_argument("--out", type=Path, help="also write a report into this folder")

    p = argparse.ArgumentParser(prog="solar-kit", description="Finds lost solar production. No AI key needed.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("check", parents=[system, common], help="check the production of a solar system (no AI)",
                       epilog="Example: solar-kit check 2025.csv 2026.csv --place 45.46,9.19 --panels 4.2,35,S "
                              "--timezone Europe/Rome --price 0.25 --currency EUR --out report")
    s.add_argument("--strict", action="store_true", help="exit with code 1 if there is a finding")
    s = sub.add_parser("facts", parents=[system, common], help="check, plus what to look at first (no AI)")
    s.add_argument("--top", type=int, default=3, help="how many of the biggest findings, 1 to 5 (default 3)")
    s.add_argument("--notes", type=Path, help="your own notes about the system (.md or .txt)")

    s = sub.add_parser("explain", parents=[system, common], help="the same in plain words, with your own AI key")
    s.add_argument("--top", type=int, default=3, help="how many of the biggest findings, 1 to 5 (default 3)")
    s.add_argument("--notes", type=Path, help="notes about the system (.md or .txt). They are sent to the AI")
    s.add_argument("--provider", choices=["gemini", "openai", "claude", "local"], default="gemini")
    s.add_argument("--model", help="another model of the same provider")
    s.add_argument("--url", help="address of a local model server (only with --provider local)")
    s.add_argument("--max-tokens", type=int, default=10_000, help="never use more than this (default 10000)")
    s.add_argument("--estimate", action="store_true", help="only show the highest possible cost, send nothing")
    s.add_argument("--yes", action="store_true", help="do not ask before sending")

    s = sub.add_parser("skills", parents=[common], help="add the skills to your AI assistant")
    s.add_argument("--for", dest="agent", choices=["claude", "codex", "all"], default="all",
                   help="claude = .claude/skills, codex = .agents/skills (also read by some other tools)")
    s.add_argument("--only", nargs="+", metavar="SKILL", help="check, explain (default: both)")
    s.add_argument("--project", type=Path, default=Path("."), help="project folder to add them to")
    s.add_argument("--user", action="store_true", help="add them for all your projects instead")
    sub.add_parser("usage", parents=[common], help="tokens and money used so far with your AI key")
    return p


def _money(dollars: float | None) -> str:
    return "price unknown" if dollars is None else f"${dollars:.4f}"


def _confirm(a: argparse.Namespace):
    def ask(e: dict) -> bool:
        if a.estimate or a.yes:
            return a.yes and not a.estimate
        if a.json or not sys.stdin.isatty():
            return False
        where = "a model on your own computer" if a.provider == "local" else f"{e['provider']} ({e['model']})"
        notes = f" and {e['notes_sent']} of your notes" if e["notes_sent"] else ""
        print(f"This sends the measured facts{notes} to {where}. Your readings and your place are not sent.\n"
              f"At most {e['tokens_at_most']} tokens, {_money(e['cost_at_most_usd'])}.")
        return input("Send? [y/N] ").strip().lower() in ("y", "yes")
    return ask


def _why(f: dict) -> list[str]:
    from . import facts, report

    if "facts" not in f:
        return []
    out = [f"    Measured: {report.facts_line(f['facts'])}"] if f["facts"] else []
    if "says" in f:
        out.append(f"    AI: {f['says']}")
    if "note" in f:
        out.append(f"    {f['note']}")
    out += [f"    Check: {c['title']}. {c['what']}" for c in facts.text_of(f["check"])]
    if "your_note" in f:
        out.append(f"    Your note, {f['your_note']['title']}: {f['your_note']['text']}")
    return out + [""]


def _run(a: argparse.Namespace) -> tuple[dict, list[str], bool]:
    """Result, text for people, and whether there was a finding."""
    from . import explain, facts, kit, report
    from .kit import HOME

    if a.command == "usage":
        r = explain.usage(HOME)
        lines = [f"{x['model']}: {x['calls']} calls, {x['input_tokens']:,} tokens in, {x['output_tokens']:,} out, "
                 f"{_money(x['cost_usd'])}" for x in r]
        return {"usage": r}, lines or ["No AI calls yet."], False
    if a.command == "skills":
        from .skills import install_skills
        r = install_skills(a.agent, a.only, Path.home() if a.user else a.project)
        return {"added": r}, [f"Added {x}" for x in r] + ["Restart your AI assistant so it finds them."], False

    if a.command != "check" and not 1 <= a.top <= 5:
        raise ValueError("--top must be between 1 and 5.")
    notes = explain.load_notes(a.notes) if getattr(a, "notes", None) else []
    client = None
    if a.command == "explain":
        from .llm import AIClient, load_env
        load_env()
        client = AIClient(a.provider, a.model, a.url)  # a missing key should fail before the work starts
    full, details = kit.analyse(a.files, a.place, a.panels, **{k: getattr(a, k) for k in OPTIONS})
    north = kit.place(a.place)[0] >= 0
    r = kit.short(full, a.top if a.command != "check" else 5)
    explained, extra = [], []
    if a.command != "check":
        explained = facts.add(full, details, a.top, north)
        if client:
            e = explain.explain(explained, client, notes, HOME, a.max_tokens, _confirm(a))
            explained = e.pop("findings")
            r |= e
            if "stopped" in e:
                extra.append(f"AI: {e['stopped']}")
            if "used" in e:
                u = e["used"]
                extra.append(f"AI use: {u['input_tokens'] + u['output_tokens']} tokens, {_money(u['cost_usd'])}")
            elif "from_cache" in e:
                extra.append("AI use: none, this answer was saved before.")
            elif "estimate" in e:
                x = e["estimate"]
                extra.append(f"At most {x['tokens_at_most']} tokens, {_money(x['cost_at_most_usd'])}, {x['model']}")
        r["biggest_findings"] = explained
    text = report.text(r, a.currency, _why) + extra
    if a.command == "facts" and notes:
        text += ["Your notes:"] + [f"  {n['title']}: {n['text']}" for n in notes]
    if a.out:
        if a.command == "check":
            explained = facts.add(full, details, 3, north)
        r["report"] = str(report.write(full, a.out, a.currency, explained))
        text.append(f"Report: {r['report']}")
    if a.command != "check":  # programs and assistants get the text of the checks, not only their names
        r["biggest_findings"] = [{**f, "check": facts.text_of(f["check"])} for f in explained]
        if a.command == "facts" and notes:
            r["your_notes"] = notes
    return r, text, bool(full["findings"])


def main(argv: list[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    try:
        r, text, found = _run(a)
    except (ValueError, OSError) as e:
        print(json.dumps({"error": str(e)}) if a.json else f"Error: {e}", file=sys.stdout if a.json else sys.stderr)
        return 2
    print(json.dumps(r, separators=(",", ":"), ensure_ascii=False) if a.json else "\n".join(text))
    return int(getattr(a, "strict", False) and found)


if __name__ == "__main__":
    sys.exit(main())
