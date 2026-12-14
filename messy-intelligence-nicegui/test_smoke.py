"""Smoke test with NiceGUI's simulated User (no browser): opens the
Messy Input page, loads the bundled sample, organises it, and checks
the verified numbers reach the Organised Data, Dashboard, Rules and
Assistant pages."""
import pytest
from nicegui import ui
from nicegui.testing import User

import main  # noqa: F401  (registers all pages)


@pytest.mark.asyncio
async def test_sample_flow(user: User):
    await user.open("/")
    await user.should_see("Messy Input")
    user.find(content="Load the bundled sample").click()
    user.find(content="Organise this data").click()
    await user.should_see("30 records organised")
    # lands on Organised Data
    await user.should_see("Organised Data")
    await user.should_see("Wireless Mouse")

    await user.open("/dashboard")
    await user.should_see("TOTAL AMOUNT")
    await user.should_see("266,200")
    await user.should_see("Coverage: 28 of 30")
    await user.should_see("Range over open discrepancies")
    await user.should_see("260,700")
    await user.should_see("KPI drill-down")

    await user.open("/review")
    await user.should_see("Review Queue")
    await user.should_see("Unknown — required field missing")
    await user.should_see("Discrepancy — confirmed")

    await user.open("/quality")
    await user.should_see("Quality Overview")
    await user.should_see("Capture-Evidence Quality Index: 95.3")
    await user.should_see("Checks run")

    await user.open("/rules")
    await user.should_see("TOTAL RULES")
    tables = user.find(kind=ui.table).elements
    rule_names = [r["rule"] for t in tables for r in t.rows]
    assert any("Quantity x unit price" in n for n in rule_names), \
        rule_names

    await user.open("/dataset-quality")
    await user.should_see("Organised Records")
    await user.should_see("Anomaly Detection")

    await user.open("/investigations")
    await user.should_see("12 investigations")

    await user.open("/assistant")
    user.find(content="What is the total amount?").click()
    await user.should_see("266,200")

    await user.open("/reports")
    await user.should_see("Reports & Downloads")
    await user.should_see("Data dictionary CSV")
    await user.should_see("Provenance CSV (per cell)")



@pytest.mark.asyncio
async def test_mini_rail_renders(user: User):
    """Click the drawer's collapse control and confirm the icon-rail
    (mini) drawer renders without errors (this code path only runs in
    mini mode, so it needs its own exercise)."""
    await user.open("/")
    await user.should_see("Messy Input")
    user.find(content="Collapse to icon rail").click()
    # menu group labels are gone in rail mode; page content still fine
    await user.should_not_see("INPUT")
    await user.should_see("Messy data")


@pytest.mark.asyncio
async def test_sample_b_teach_flow(user: User):
    """Sample B: shorthand amounts start unknown; one gated teach
    click fills them (preview + replay gate + re-organise)."""
    await user.open("/")
    await user.should_see("What it refuses to do")
    user.find(content="Load Sample B (teach demo)").click()
    user.find(content="Organise this data").click()
    await user.should_see("7 records organised")
    await user.open("/dashboard")
    await user.should_see("4,050")  # only the 2 normal amounts
    await user.open("/patterns")
    await user.should_see("Desktop-first")
    user.find(content="Teach Sample B pattern (preview + gate)").click()
    await user.should_see("Preview: 5 match(es), 5 new fill(s)")
    await user.open("/dashboard")
    await user.should_see("26,400")  # all 7 amounts now admitted
    await user.open("/patterns")
    user.find(content="Undo pattern change").click()
    await user.should_see("Pattern change undone")
