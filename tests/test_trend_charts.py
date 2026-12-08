"""Geometry of the trends trail charts (app/services/trends.py, Chart.plot)."""

from decimal import Decimal

from app.services.trends import Chart


def chart(values, unit="%", target=None, title="Sewing efficiency"):
    bars = [(f"w{i}", v, 0) for i, v in enumerate(values)]
    return Chart(title, unit, bars, target)


def test_gaps_break_the_trail_and_are_never_drawn_as_zero():
    g = chart([Decimal(40), Decimal(50), None, Decimal(60), Decimal(70)]).plot()
    assert len(g["lines"]) == 2  # one trail before the gap, one after
    gap = g["points"][2]
    assert gap["value"] is None and gap["text"] == "no data"
    assert all(f"{gap['x']} " not in line for line in g["lines"])
    assert g["last"]["value"] == Decimal(70)


def test_a_lone_week_between_gaps_is_a_single_node_not_a_line():
    g = chart([None, Decimal(30), None]).plot()
    assert g["lines"] == [] and [p["value"] for p in g["singles"]] == [Decimal(30)]


def test_the_scale_starts_at_zero_and_keeps_the_target_on_the_chart():
    # DHU has no ceiling; a target above every value must still be inside the plot.
    g = chart(
        [Decimal("2.0"), Decimal("3.5")], unit="", target=Decimal("7.5"), title="End-line DHU"
    ).plot()
    assert g["top"] <= g["target_y"] <= g["base"]
    assert g["scale_top"] == "7.5"
    higher = chart([Decimal(10), Decimal(80)]).plot()
    first, second = higher["points"]
    assert second["y"] < first["y"] <= higher["base"]  # higher values sit higher
    assert higher["scale_top"] == "100%"


def test_values_are_shown_as_the_page_shows_them():
    c = chart([Decimal("54.6")])
    assert c.display(Decimal("54.6")) == "54.6%"
    assert c.display(None) == "—"
    assert chart([3], unit="", title="Changeovers").display(3) == "3"
