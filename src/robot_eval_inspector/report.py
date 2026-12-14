"""Write a relocatable HTML report and package validated local artifacts."""

from collections import Counter
from hashlib import sha256
from html import escape
from pathlib import Path
import shutil

from .inputs import write_json


def package_artifacts(rows, root: Path, output: Path):
    root = root.resolve()
    packaged = {}
    issues = []
    for row in rows:
        entries = [row["result"], *row["attempts"]]
        for entry in entries:
            for field in ("log_path", "video_path"):
                value = entry.get(field)
                if not value or (row["run_id"], field, value) in packaged:
                    continue
                key = (row["run_id"], field, value)
                path = Path(value)
                try:
                    source = (root / path).resolve()
                    if path.is_absolute() or not source.is_relative_to(root) or not source.is_file():
                        raise ValueError("must be an existing file inside the artifact root")
                    suffix = ".txt" if field == "log_path" else source.suffix.lower()
                    if field == "video_path" and suffix not in {".mp4", ".webm", ".gif"}:
                        raise ValueError("unsupported video extension")
                    name = sha256(str(source.relative_to(root)).encode()).hexdigest()[:24]
                    relative = Path("artifacts") / (name + suffix)
                    target = output / relative
                    target.parent.mkdir(exist_ok=True)
                    if not target.resolve().is_relative_to(output.resolve()):
                        raise ValueError("artifact output escapes the report directory")
                    if target.resolve() != source:
                        shutil.copyfile(source, target)
                    packaged[key] = relative.as_posix()
                except (OSError, ValueError, RuntimeError) as exc:
                    packaged[key] = None
                    issues.append({"kind": "invalid_artifact", "run_id": row["run_id"], "message": f"{field}: {exc}"})
    return packaged, issues


def e(value):
    return escape(str(value), quote=True)


def rate(value):
    return "N/A" if value is None else f"{value:.1%}"


def table(headings, rows):
    header = "".join(f"<th scope='col'>{e(h)}</th>" for h in headings)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<div class='table'><table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>"


def group_table(records):
    return table(
        ("Group", "Expected", "Observed", "Valid", "Successes", "Success rate", "Execution errors", "Conflicts"),
        ([e(" / ".join(map(str, row["group"].values()))), row["expected"], row["observed"], row["valid"],
          row["successes"], rate(row["success_rate"]), row["execution_errors"], row["outcomes"].get("conflict", 0)]
         for row in records),
    )


def artifact_links(row, entry, packaged):
    parts = []
    for field, label in (("log_path", "Open log"), ("video_path", "Open video")):
        value = entry.get(field)
        if value:
            target = packaged.get((row["run_id"], field, value))
            parts.append(f'<a href="{e(target)}">{label}</a>' if target else f"{label[5:]} unavailable")
    return " · ".join(parts)


def run_table(rows, packaged):
    def detail(row):
        entries = row["attempts"]
        if not entries:
            return ""
        lines = "".join(
            f"<li><strong>{e(entry['attempt_id'])}</strong> · {e(entry['status'])}"
            f"{' (official)' if entry == row['result'] else ''} · {e(entry.get('failure_reason') or '—')} "
            f"{artifact_links(row, entry, packaged)}</li>"
            for entry in entries
        )
        return f"<details><summary>{len(entries)} attempt(s)</summary><ul>{lines}</ul></details>"
    return table(
        ("Run", "Task and condition", "Seed", "Outcome", "Reason", "Logs", "Attempts"),
        ([e(row["run_id"]), e(f"{row['task_id']} / {row['condition_id']}"), row["seed"],
          f"<span class='tag {e(row['outcome'])}'>{e(row['outcome'])}</span>",
          e(row["reason"]), artifact_links(row, row["result"], packaged), detail(row)] for row in rows),
    )


def write_report(output, summary, rows, packaged):
    metrics = summary["metrics"]
    kpis = "".join(
        f"<div><span>{title}</span><strong>{e(value)}</strong></div>"
        for title, value in (
            ("Planned", metrics["expected"]), ("Observed", metrics["observed"]),
            ("Coverage", rate(metrics["coverage"])), ("Valid", metrics["valid"]),
            ("Success rate", rate(metrics["success_rate"])),
        )
    )
    issues = Counter(issue["kind"] for issue in summary["issues"])
    issue_tags = " · ".join(f"{e(kind)}: {count}" for kind, count in sorted(issues.items())) or "No input issues"
    groups = "".join(
        f"<details {'open' if label in ('task', 'cohort') else ''}><summary>{e(label.replace('_', ' ').title())}</summary>"
        f"{group_table(group)}</details>" for label, group in summary["groups"].items()
    )
    comparisons = []
    for comparison in summary["comparisons"]:
        difference = comparison["right_minus_left_pp"]
        delta = "N/A" if difference is None else f"{difference:+.1f} pp"
        comparisons.append(
            f"<h3>{e(comparison['left'])} → {e(comparison['right'])}</h3>"
            f"<p>{comparison['n']} usable pairs · Right minus left {delta}</p>"
            + table(
                ("Both successful", "Left only", "Right only", "Both failed"),
                [tuple(comparison["fourfold"][key] for key in ("both_success", "left_only", "right_only", "both_failure"))],
            )
            + (f"<details><summary>{len(comparison['exclusions'])} excluded</summary>"
               + table(("Pair", "Run IDs", "Reason"), (
                   (e(item.get("pair_id", "—")), e(", ".join(item["run_ids"])), e(item["reason"]))
                   for item in comparison["exclusions"]
               )) + "</details>" if comparison["exclusions"] else "")
        )
    issue_table = table(("Kind", "Record", "Details"), (
        (e(issue["kind"]), e(issue.get("run_id") or issue.get("line") or "—"), e(issue.get("message", "")))
        for issue in summary["issues"]
    ))
    attention = [row for row in rows if row["outcome"] != "success"]
    outcome_counts = " · ".join(f"{e(kind)} <strong>{count}</strong>" for kind, count in metrics["outcomes"].items())
    provenance = " · ".join(f"{e(key)} <code>{e(value)}</code>" for key, value in summary["inputs_sha256"].items())
    html = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Robot Eval Inspector</title>
<style>
* {{box-sizing:border-box}} body {{margin:0;background:#eff6ff;color:#16304d;font:15px/1.55 system-ui,sans-serif}}
main {{max-width:1160px;margin:auto;padding:32px 22px}} header,section {{background:#fff;border:1px solid #cfdff1;border-radius:14px;padding:20px;margin:0 0 16px}}
header {{background:linear-gradient(128deg,#fff,#dceeff)}} h1,h2,h3,p {{margin:0 0 12px}} h1 {{font-size:clamp(30px,6vw,48px);line-height:1.1}}
.kpis {{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:9px;margin:18px 0}}
.kpis div {{background:#f5faff;border:1px solid #d7e5f5;padding:9px 12px;border-radius:8px}} .kpis span {{display:block}}
.kpis strong {{font-size:24px;color:#154f87}} nav {{margin:8px 0}} a {{color:#165a99}}
.table {{overflow-x:auto}} table {{width:100%;border-collapse:collapse;margin:7px 0}}
th,td {{text-align:left;padding:6px 8px;border-bottom:1px solid #dce8f4;vertical-align:top}} th {{background:#e8f2fc}}
details {{margin:6px 0}} summary {{cursor:pointer;color:#215586;font-weight:650}} details ul {{min-width:170px}}
.tag {{display:inline-block;padding:1px 5px;border-radius:5px;background:#e7edf6;white-space:nowrap}}
.tag.success {{background:#e1f4eb}} .tag.failure,.tag.error {{background:#ffe9e5}} code {{word-break:break-all}} small {{display:block}}
</style>
<main>
<header><h1>Robot Eval Inspector</h1>
<p>Run coverage, episode outcomes, and matched policy comparisons.</p>
<nav><a href="#audit">Audit</a> · <a href="#metrics">Metrics</a> · <a href="#pairs">Matched runs</a> · <a href="#episodes">Episodes</a></nav>
<div class="kpis">{kpis}</div><p>{outcome_counts or 'No planned runs'}</p>
<small>Success rate uses valid terminals only. Coverage uses unique observed planned runs.</small>
</header>
<section id="audit"><h2>Input audit</h2><p>{issue_tags}</p>
{f'<details><summary>Audit records</summary>{issue_table}</details>' if issues else ''}
<details><summary>Input fingerprints</summary><p>{provenance}</p></details></section>
<section id="metrics"><h2>Grouped metrics</h2>{groups}</section>
<section id="pairs"><h2>Matched comparisons</h2>{''.join(comparisons) or '<p>No comparison requested.</p>'}</section>
<section id="episodes"><h2>Episodes needing review</h2>{run_table(attention, packaged) if attention else '<p>No episodes need review.</p>'}
<details><summary>All {len(rows)} planned runs</summary>{run_table(rows, packaged)}</details></section>
</main></html>"""
    (output / "report.html").write_text(html, encoding="utf-8")
    write_json(output / "summary.json", {**summary, "runs": rows})
