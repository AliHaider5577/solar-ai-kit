"""Text for people, report.html, findings.csv for spreadsheets, results.json for programs."""

from __future__ import annotations

import csv
import json
import math
from html import escape
from pathlib import Path

from .facts import text_of

COLUMNS = ["what", "from", "to", "still_going", "days", "percent_less", "made_kwh", "normal_kwh", "lost_kwh",
           "lost_money"]
CSS = """body{font:16px/1.5 system-ui,sans-serif;max-width:960px;margin:32px auto;
padding:0 16px;color:#1c1e24;background:#fff}
h1{font-size:28px;margin:0}h2{font-size:20px;margin:32px 0 8px}h3{font-size:16px;margin:20px 0 4px}
.big{font-size:20px;margin:16px 0}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:8px;border-bottom:1px solid #d8dbe2}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}td.d{white-space:nowrap}
.scroll{overflow-x:auto}svg{width:100%;height:auto}.small{color:#565b66;font-size:14px}
text{font:12px system-ui,sans-serif;fill:#565b66}.key span{display:inline-block;margin-right:20px}
.key i{display:inline-block;width:20px;height:0;margin-right:6px;vertical-align:middle;border-top:2px solid}"""


def money(f: dict, currency: str) -> str:
    return f", {f['lost_money']:,.2f}{' ' + currency if currency else ''}" if "lost_money" in f else ""


def headline(r: dict, currency: str = "") -> str:
    if r["status"] == "not judged":
        return "Not enough history to judge"
    n = r.get("findings_total", len(r["findings"]) if "findings" in r else 0)
    if not n:
        return "Production looks normal for this roof and this weather"
    return f"{n} finding{'' if n == 1 else 's'}: about {r['lost_kwh']:,.0f} kWh lost{money(r, currency)}"


def line(f: dict, currency: str = "") -> str:
    when = f"Since {f['from']}" if f["still_going"] else f"{f['from']} to {f['to']}"
    how = "no production" if f["kind"] == "none" else f"about {f['percent_less']}% less than normal"
    return (f"{when}: {how}. Made {f['made_kwh']:,.0f} kWh, normal is {f['normal_kwh']:,.0f} kWh, "
            f"lost {f['lost_kwh']:,.0f} kWh{money(f, currency)}{'. Still going' if f['still_going'] else ''}")


def level(r: dict) -> str:
    if "level" not in r:
        return ""
    b = r["level"]["homes_below_percent"]
    text = (f"In its good times the system makes {r['level']['percent_of_ideal']}% of what perfect panels would make "
            "in this sunlight. The middle of the homes in our test is 82%.")
    if b <= 10:
        text += (" Fewer than 1 in 10 homes were this low. Shade all year, an old problem, or a wrong size, tilt or "
                 "direction in --panels can be the reason.")
    return text


def text(r: dict, currency: str = "", why=lambda f: []) -> list[str]:
    out = [f"{r['file']}, {r['from']} to {r['to']}: {r['days_judged']} days judged", headline(r, currency)]
    for f in r["biggest_findings"]:
        out += [f"  {line(f, currency)}", *why(f)]
    if r["findings_total"] > len(r["biggest_findings"]):
        out.append(f"  ... and {r['findings_total'] - len(r['biggest_findings'])} smaller ones")
    if level(r):
        out.append(level(r))
    return out + [f"Note: {n}" for n in r["notes"]] + [f"Sunlight: {r['sunlight']}"]


def _checks(explained: list[dict]) -> str:
    """What to check first, for the biggest findings. With an AI key also one or two plain sentences."""
    out = []
    for f in explained:
        when = f"since {f['from']}" if f["still_going"] else f"{f['from']} to {f['to']}"
        says = f"<p>{escape(f['says'])}</p>" if "says" in f else ""
        items = "".join(f"<li><b>{escape(c['title'])}.</b> {escape(c['what'])}</li>" for c in text_of(f["check"]))
        n = f.get("your_note")
        note = f"<p><b>Your note, {escape(n['title'])}:</b> {escape(n['text'])}</p>" if n else ""
        out.append(f"<h3>{escape(f['what'])}, {when}</h3><p class=small>{escape(facts_line(f['facts']))}</p>"
                   f"{says}<ul>{items}</ul>{note}")
    if not out:
        return ""
    ai = " The sentences were written by AI from the measured facts." if any("says" in f for f in explained) else ""
    return ("<h2>What to check first</h2><p class=small>These are suggestions that fit the measurements. They are not "
            f"proof of a cause.{ai}</p>" + "".join(out))


def facts_line(f: dict) -> str:
    """The measured facts in one line."""
    out = []
    if f.get("development") == "growing":
        out.append(f"growing: {f['percent_less_at_first']}% less at first, {f['percent_less_lately']}% lately")
    elif "development" in f:
        out.append("started suddenly")
    parts = f.get("percent_less_by_time_of_day", {})
    if parts:
        out.append("less in the " + ", ".join(f"{k} {v}%" for k, v in parts.items()))
    names = {"percent_less_in_clear_sun": "in clear sun", "percent_less_under_clouds": "under clouds"}
    weather = [f"{v} {f[k]}%" for k, v in names.items() if k in f]
    if weather:
        out.append("less " + ", ".join(weather))
    if f.get("percent_of_hours_without_output"):
        out.append(f"no output in {f['percent_of_hours_without_output']}% of the bright hours")
    if f.get("same_output_in_all_strong_sun"):
        out.append("the same output in all strong sun")
    return "; ".join(out)


def _path(xs: list[float], ys: list[float | None]) -> str:
    out, pen = [], False
    for x, y in zip(xs, ys, strict=True):
        out.append("" if y is None else f"{'L' if pen else 'M'}{x:.1f} {y:.1f}")
        pen = y is not None
    return "".join(out)


def _chart(s: dict, findings: list[dict]) -> str:
    weeks, made, normal = s["weeks"], s["made"], s["normal"]
    known = [v for v in made + normal if v is not None]
    if not known or len(weeks) < 2:
        return ""
    w, h, left, top, bottom = 920, 300, 56, 12, 28
    high = max(known) * 1.05 or 1
    unit = 10 ** math.floor(math.log10(high / 3))
    tick = next(unit * k for k in (1, 2, 5, 10) if high / (unit * k) <= 5)
    x = [left + (w - left - 8) * i / (len(weeks) - 1) for i in range(len(weeks))]

    def y(v):
        return None if v is None else h - bottom - (h - top - bottom) * v / high

    def at(day: str) -> int:
        return max(sum(d <= day for d in weeks) - 1, 0)

    out = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Production per week and what is normal">']
    for f in findings:
        a, b = x[at(f["from"])], x[at(f["to"])]
        out.append(f'<rect x="{a - 3:.1f}" y="{top}" width="{b - a + 6:.1f}" height="{h - top - bottom}" '
                   f'fill="#d9480f" fill-opacity=".14"><title>{escape(line(f))}</title></rect>')
    for k in range(int(high / tick) + 1):
        v = tick * k
        out.append(f'<line x1="{left}" x2="{w - 8}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#e6e8ed"/>'
                   f'<text x="{left - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{v:.3g}</text>')
    last, month = -99.0, ""
    for i, d in enumerate(weeks):
        if d[:7] != month and x[i] - last > 62 and x[i] < w - 50:
            out.append(f'<text x="{x[i]:.1f}" y="{h - 8}">{d[:7]}</text>')
            last = x[i]
        month = d[:7]
    out.append(f'<path d="{_path(x, [y(v) for v in normal])}" fill="none" stroke="#8a90a0" stroke-width="2" '
               'stroke-dasharray="5 3"/>')
    out.append(f'<path d="{_path(x, [y(v) for v in made])}" fill="none" stroke="#1c5fb8" stroke-width="2"/>')
    step = x[1] - x[0]
    for i, d in enumerate(weeks):  # hover: the numbers of the week
        if made[i] is not None:
            n = f", normal {normal[i]:,.1f} kWh" if normal[i] is not None else ""
            out.append(f'<rect x="{x[i] - step / 2:.1f}" y="{top}" width="{step:.1f}" height="{h - top - bottom}" '
                       f'fill="transparent"><title>Week from {d}: {made[i]:,.1f} kWh{n}</title></rect>')
    return "".join(out) + "</svg>"


def write(r: dict, folder: str | Path, currency: str = "", explained: list[dict] | None = None) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    public = {**r, "findings": [{k: v for k, v in f.items() if k != "index"} for f in r["findings"]]}
    (folder / "results.json").write_text(json.dumps(public, ensure_ascii=False), encoding="utf-8")
    with open(folder / "findings.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(r["findings"])
    cash = "lost_money" in r
    unit = f" {escape(currency)}" if currency else ""
    rows = "".join(
        f"<tr><td>{escape(f['what'])}{'<br><b>Still going</b>' if f['still_going'] else ''}</td>"
        f"<td class=d>{f['from']}<br>to {f['to']}</td><td class=n>{f['percent_less']}%</td>"
        f"<td class=n>{f['made_kwh']:,.0f}</td><td class=n>{f['normal_kwh']:,.0f}</td>"
        f"<td class=n>{f['lost_kwh']:,.0f}</td>"
        + (f"<td class=n>{f['lost_money']:,.2f}{unit}</td>" if cash else "") + "</tr>" for f in r["findings"])
    table = ("<div class=scroll><table><tr><th>What</th><th>When</th><th class=n>Less</th><th class=n>Made, kWh</th>"
             f"<th class=n>Normal, kWh</th><th class=n>Lost, kWh</th>{'<th class=n>Lost money</th>' if cash else ''}"
             f"</tr>{rows}</table></div>") if rows else ""
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Solar check: {escape(r['file'])}</title>
<style>{CSS}</style><h1>Solar check</h1>
<p class=small>{escape(r['file'])}, {r['from']} to {r['to']}. {r['size_kwp']:g} kWp, {r['days_judged']} days judged.</p>
<p class=big>{escape(headline(r, currency))}.</p>{table}
<h2>Production per week, kWh</h2>
<p class="small key"><span><i style="border-color:#1c5fb8"></i>made</span>
<span><i style="border-color:#8a90a0;border-top-style:dashed"></i>normal for this roof in this weather</span>
<span><i style="border-top:12px solid #f8ddd0"></i>finding</span></p>{_chart(r['series'], r['findings'])}
{_checks(explained or [])}
<h2>Compared with other homes</h2><p>{escape(level(r))}</p>
<h2>Good to know</h2><ul>{''.join(f'<li>{escape(n)}</li>' for n in r['notes'])}
<li>"Normal" is learned from this roof's own past year. A problem that was always there looks normal, except in the
comparison with other homes.</li>
<li>A finding is a reason to look, not proof of a fault. Dirt, snow, new shade, a limit set by the grid company or work
on the roof can look the same.</li>
<li>Losses below about 10% are often missed.</li></ul>
<p class=small>Sunlight: {escape(r['sunlight'])}.</p></html>"""
    out = folder / "report.html"
    out.write_text(html, encoding="utf-8")
    return out
