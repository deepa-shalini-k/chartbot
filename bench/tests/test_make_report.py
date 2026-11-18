"""The report generator reads a run folder and needs no API."""
from bench.tools import make_report


def test_report_has_every_section(run_dir, tmp_path):
    text = make_report.build(run_dir)
    for heading in ("## Overall", "## Dev vs holdout", "## By difficulty bucket", "## By chart type", "## By failure layer",
                    "## Top 10 systematic failure patterns", "## Decline precision and recall", "## CVD compliance", "## Latency and tokens", "## Flakiness"):
        assert heading in text, heading
    out = tmp_path / "r.md"
    assert make_report.main([str(run_dir), "--out", str(out), "--compare", str(run_dir)]) == 0
    assert "## Overall" in out.read_text(encoding="utf-8")


def test_decline_stats_counts_recall_and_false_declines(run_dir):
    tp, fn, fp, expected = make_report.decline_stats(make_report.read(run_dir))
    assert expected == 1 and tp == 1 and fn == 0 and fp == 0  # the weather prompt declines; the three plots do not
