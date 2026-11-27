"""Tests for evidence-flow. They use the examples in examples/ and contact nothing."""
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "checkout"
sys.path.insert(0, str(ROOT))

from evidence_flow import EvidenceError, importer, mcp_server, model, package, postmortem, render, snapshot  # noqa: E402


def load(name):
    return json.loads((EX / name).read_text(encoding="utf-8"))


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.spec = model.check_spec(load("spec.json"), EX)
        self.raw = load("incident.json")

    def page(self, raw=None, spec=True):
        return render.page(self.spec if spec else None, model.check_overlay(raw or self.raw, self.spec if spec else None, EX))

    def test_diagram_timeline_and_tiles(self):
        html = self.page()
        self.assertIn('class="item edge s-fail"', html)
        self.assertIn('class="item node k-app s-fail"', html)
        for label, value in (("Time to detect", "35 min"), ("Time to resolve", "2 h 15 min"),
                             ("Time on tracks ruled out", "20 min"), ("First track to main cause", "25 min")):
            self.assertIn(f'<div class="k">{label} [derived]</div><div class="v">{value}</div>', html)
        self.assertIn("(main cause)", html)
        self.assertIn("no evidence yet", html)  # the open hypothesis
        self.assertIn("(snapshot, SHA-256", html)

    def test_public_example_renders_with_derived_times(self):
        cf = ROOT / "examples" / "cloudflare-2025-11-18"
        spec = model.check_spec(json.loads((cf / "spec.json").read_text(encoding="utf-8")), cf)
        raw = json.loads((cf / "incident.json").read_text(encoding="utf-8"))
        html = render.page(spec, model.check_overlay(raw, spec, cf))
        for label, value in (("Time to detect", "11 min"), ("Time to resolve", "5 h 46 min"),
                             ("Time on tracks ruled out", "2 h 05 min"), ("First track to main cause", "2 h 52 min")):
            self.assertIn(f'<div class="k">{label} [derived]</div><div class="v">{value}</div>', html)
        content = json.loads((cf / "postmortem.json").read_text(encoding="utf-8"))
        postmortem.check(content, postmortem.DEFAULT_TEMPLATE)
        self.assertIn("Track ruled out after 2 h 05 min", postmortem.markdown(content, postmortem.DEFAULT_TEMPLATE))

    def test_overlapping_ruled_out_tracks_count_once(self):
        # 10:05-10:25 and 10:10-10:20 overlap: 20 minutes, not 30.
        self.assertIn('<div class="k">Time on tracks ruled out [derived]</div><div class="v">20 min</div>', self.page())

    def test_text_is_escaped(self):
        raw = copy.deepcopy(self.raw)
        raw["title"] = "<script>alert(1)</script>"
        raw["timeline"]["events"][0]["v"] = "<img src=x onerror=alert(1)>"
        html = self.page(raw)
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertNotIn("<img src=x", html)

    def test_overlay_without_spec_renders_timeline_only(self):
        raw = copy.deepcopy(self.raw)
        for key in ("marks", "notes", "spec"):
            raw.pop(key)
        raw["sources"].update(load("spec.json")["sources"])
        raw["timeline"]["lanes"] = [{"id": "q", "label": "Queue"}, "response"]
        for bar in raw["timeline"]["bars"]:
            bar["lane"] = "q" if bar["lane"] != "response" else "response"
        overlay = model.check_overlay(raw, None, EX)
        html = render.page(None, overlay)
        self.assertNotIn('class="item', html)
        self.assertIn("Timeline", html)

    def test_rules(self):
        def broken(change):
            raw = copy.deepcopy(self.raw)
            change(raw)
            return raw
        tl = lambda f: lambda r: f(r["timeline"])
        cases = {
            "unknown source in a note": lambda r: r["notes"]["worker"].append({"v": "x", "source": "nope"}),
            "note without source": lambda r: r["notes"]["worker"].append({"v": "x"}),
            "mark on unknown id": lambda r: r["marks"].update(nope="fail"),
            "unknown status": lambda r: r["marks"].update(worker="red"),
            "finding without label": lambda r: r["findings"].append("Orders were late."),
            "source name clash": lambda r: r["sources"].update(runbook={"title": "x", "text": "y"}),
            "time format": tl(lambda t: t["events"][0].update(t="2026-03-14 09:30")),
            "event outside window": tl(lambda t: t["events"][0].update(t="2026-03-14T08:00")),
            "mark twice": tl(lambda t: t["events"][1].update(marks=["start"])),
            "mark before start": tl(lambda t: t["events"][0].update(t="2026-03-14T10:50")),
            "lead outside response": tl(lambda t: t["bars"][0].update(status="lead")),
            "ruled out without because": tl(lambda t: t["hypotheses"][0].pop("because")),
            "ruled out without source": tl(lambda t: t["hypotheses"][0].pop("source")),
            "open with closed": tl(lambda t: t["hypotheses"][3].update(closed="2026-03-14T11:00")),
            "main not confirmed": tl(lambda t: t["hypotheses"][0].update(main=True)),
            "two main": tl(lambda t: t["hypotheses"].append(dict(t["hypotheses"][2]))),
            "tz missing": tl(lambda t: t.pop("tz")),
        }
        for name, change in cases.items():
            with self.subTest(case=name), self.assertRaises(EvidenceError):
                model.check_overlay(broken(change), self.spec, EX)

    def test_spec_rules(self):
        raw = load("spec.json")
        raw["nodes"][0]["facts"][0]["source"] = "nope"
        with self.assertRaises(EvidenceError):
            model.check_spec(raw, EX)
        raw = load("spec.json")
        raw["kinds"]["app"]["color"] = "red;}body{display:none"
        with self.assertRaises(EvidenceError):
            model.check_spec(raw, EX)


class SnapshotTests(unittest.TestCase):
    def test_changed_snapshot_is_refused_everywhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = json.loads((EX / "snapshots" / "db-pool.json").read_text())
            snap["content"] = snap["content"].replace("37", "3")
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps(snap))
            with self.assertRaises(EvidenceError):
                snapshot.load_verified(bad)
            with self.assertRaises(EvidenceError):
                package.build("x", "", {"evidence": [str(bad)]}, str(Path(tmp) / "a.zip"))
            self.assertFalse((Path(tmp) / "a.zip").exists())

    def test_create_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = Path(tmp) / "r.csv"
            result.write_text("a,b\n1,2\n")
            path = snapshot.save(snapshot.create_from_file(result, "select a, b"), Path(tmp) / "s.json")
            self.assertEqual(snapshot.load_verified(path)["content_type"], "text/csv")
            with self.assertRaises(EvidenceError):
                snapshot.create("x", "  ")


class PostmortemTests(unittest.TestCase):
    def setUp(self):
        self.c = load("postmortem.json")
        self.tpl = postmortem.DEFAULT_TEMPLATE

    def test_output_has_derived_times_tracks_and_lessons(self):
        postmortem.check(self.c, self.tpl)
        page, md = postmortem.page(self.c, self.tpl), postmortem.markdown(self.c, self.tpl)
        self.assertIn("<td>Time to detect [derived]</td><td>35 min</td>", page)
        self.assertIn("<td>First track to main cause [derived]</td><td>25 min</td>", page)
        self.assertIn("Would have been ruled out sooner with: pool and queue metrics", md)
        self.assertLess(page.index(">Response<"), page.index("Tracks followed"))
        self.assertLess(page.index("Tracks followed"), page.index(">Recovery<"))

    def test_refuses_content_that_leaves_the_template(self):
        cases = {
            "section missing": lambda c: c["sections"].pop(2),
            "field renamed": lambda c: c["fields"][0].__setitem__(0, "Lead"),
            "ruled out without lesson": lambda c: c["tracks"][0].pop("sooner"),
            "confirmed without evidence": lambda c: c["tracks"][1].pop("evidence"),
            "bad milestone": lambda c: c["milestones"].update(begin="2026-03-14 09:00"),
            "image with a path": lambda c: c.update(images={"Impact": ["../x.png"]}),
        }
        for name, change in cases.items():
            c = copy.deepcopy(self.c)
            change(c)
            with self.subTest(case=name), self.assertRaises(EvidenceError):
                postmortem.check(c, self.tpl)

    def test_custom_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            tpl_path = Path(tmp) / "t.json"
            tpl_path.write_text(json.dumps({"fields": ["Owner"], "sections": ["Fault", "Response", "Lessons"],
                                            "response_section": "Response", "lessons_section": "Lessons",
                                            "whys": ["Why?"], "action_columns": ["Item", "Owner"]}))
            tpl = postmortem.load_template(str(tpl_path))
            c = postmortem.skeleton(tpl, "T")
            postmortem.check(c, tpl)
            self.assertIn("<h2>5 whys</h2>", postmortem.page(c, tpl))


class ImportTests(unittest.TestCase):
    def test_markdown_timeline_and_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "o.json"
            overlay, problems = importer.to_overlay(str(EX / "third-party-postmortem.md"), "UTC", "2026-03-14", str(out))
            events = overlay["timeline"]["events"]
            self.assertEqual(len(events), 6)
            self.assertEqual(events[1], {"t": "2026-03-14T10:05", "v": "On-call: Alert: oldest order over 10 minutes", "source": "document"})
            self.assertIn("approximate", events[-1]["v"])
            out.write_text(json.dumps(overlay))
            model.check_overlay(overlay, None, Path(tmp))  # the document source resolves from the overlay's folder
            content, more = importer.to_content(str(EX / "third-party-postmortem.md"), postmortem.DEFAULT_TEMPLATE)
            self.assertIn("heading not in the template, not imported: 'Ideas'", more)
            impact = dict(content["sections"])["Impact"]
            self.assertEqual(impact, ["About 30,000 orders shipped later than promised."])
            postmortem.check(content, postmortem.DEFAULT_TEMPLATE)

    def test_timeline_table_without_a_timeline_heading(self):
        text = ("# Outage\n\n## What happened\n\nText.\n\n| Service | Impact |\n|---|---|\n| API | 5xx |\n\n"
                "## Follow-up\n\n- Fix it\n\n| Time (UTC) | Status | Description |\n|---|---|---|\n"
                "| 10:00 | Normal. | Change deployed. |\n| 10:15-11:00 | Investigating. | Looked at the cache. |\n"
                "| 11:30 | Resolved. | All good. |\n")
        with tempfile.TemporaryDirectory() as d:
            md = Path(d) / "post.md"
            md.write_text(text, encoding="utf-8")
            overlay, problems = importer.to_overlay(str(md), "UTC", "2026-01-05", str(Path(d) / "o.json"))
            content, _ = importer.to_content(str(md), postmortem.DEFAULT_TEMPLATE)
        events = overlay["timeline"]["events"]
        self.assertEqual([e["t"][11:] for e in events], ["10:00", "10:15", "11:30"])
        self.assertEqual(events[1]["v"], "Investigating. Looked at the cache. (10:15-11:00 in the document)")
        self.assertTrue(any("found by its time column" in p for p in problems))
        self.assertEqual(content["timeline"][0], ["10:00", "", "Normal. Change deployed."])

    def test_clock_times_need_a_date_and_roll_over_midnight(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "d.md"
            doc.write_text("# X\n\n## Timeline\n\n| Time | What |\n|---|---|\n| 23:50 | a |\n| 00:10 | b |\n| soon | c |\n")
            _, problems = importer.to_overlay(str(doc), "UTC")
            self.assertTrue(any("--date" in p for p in problems))
            overlay, problems = importer.to_overlay(str(doc), "UTC", "2026-01-05")
            self.assertEqual([e["t"] for e in overlay["timeline"]["events"]], ["2026-01-05T23:50", "2026-01-06T00:10"])
            self.assertTrue(any("'soon'" in p for p in problems))


class PackageTests(unittest.TestCase):
    def test_zip_index_and_markdown_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "report.md"
            md.write_text("# Report <x>\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
            out = package.build("Pack <x>", "", {"report": [str(md)], "evidence": [str(EX / "snapshots" / "db-pool.json")]},
                                str(Path(tmp) / "a.zip"))
            with zipfile.ZipFile(out) as z:
                names, index = set(z.namelist()), z.read("index.html").decode()
        self.assertEqual(names, {"index.html", "2-reports/report.md", "2-reports/report.html", "5-evidence/db-pool.json"})
        self.assertIn("Pack &lt;x&gt;", index)
        self.assertIn("(verified)", index)


class CliAndMcpTests(unittest.TestCase):
    def test_cli_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run([sys.executable, "-m", "evidence_flow", "render", "--spec", str(EX / "spec.json"),
                                  "--overlay", str(EX / "incident.json"), "--out", str(Path(tmp) / "p.html")],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            bad = subprocess.run([sys.executable, "-m", "evidence_flow", "render", "--out", str(Path(tmp) / "p.html")],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            self.assertNotIn("Traceback", bad.stderr)

    def test_mcp_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "p.html"
            msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "render", "arguments": {
                        "spec": str(EX / "spec.json"), "overlay": str(EX / "incident.json"), "out": str(out)}}},
                    {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "verify_snapshot", "arguments": {"path": "nope.json"}}},
                    {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "guide", "arguments": {}}}]
            stdout = io.StringIO()
            mcp_server.serve(io.StringIO("\n".join(json.dumps(m) for m in msgs) + "\n"), stdout)
            replies = [json.loads(line) for line in stdout.getvalue().splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4, 5])  # no reply to the notification
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "evidence-flow")
        self.assertIn("render", {t["name"] for t in replies[1]["result"]["tools"]})
        self.assertFalse(replies[2]["result"]["isError"], replies[2])
        self.assertTrue(replies[3]["result"]["isError"])
        self.assertIn("The evidence rules", replies[4]["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
