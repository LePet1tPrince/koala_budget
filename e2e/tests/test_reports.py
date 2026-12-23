"""
E2E tests for the Reports section.

Reports are Monthly Review plus two server-rendered reports -- Income &
Spending and Net Worth -- with small React date pickers (Vite dev server
required for those, though the page structure is server-rendered).

Covers: Reports opens on Income & Spending, the sidebar popout lists the three,
Income & Spending with seeded data, export CSV button presence, the Net Worth
account picker.
"""

import re
from datetime import date

import pytest
from playwright.sync_api import Page, expect

from apps.accounts.models import ACCOUNT_TYPE_EXPENSE, ACCOUNT_TYPE_LIABILITY
from e2e.factories import (
    AccountFactory,
    AccountGroupFactory,
    AssetAccountGroupFactory,
    IncomeAccountGroupFactory,
    JournalEntryFactory,
    JournalLineFactory,
)
from e2e.pages.reports import REPORT_KEYS, ReportsPage


@pytest.mark.django_db(transaction=True)
def test_reports_opens_on_income_and_spending(authenticated_page: Page, live_server, team):
    reports = ReportsPage(authenticated_page, live_server.url)
    reports.goto(reports.home_path(team.default_book), wait_for="[data-testid='spending-report']")

    authenticated_page.wait_for_url(f"**{team.default_book.base_url}reports/spending/**", timeout=10_000)


@pytest.mark.django_db(transaction=True)
def test_reports_popout_lists_the_reports(authenticated_page: Page, live_server, team):
    reports = ReportsPage(authenticated_page, live_server.url)
    reports.goto_spending(team.default_book)

    # The popout is Alpine state: a click that lands before Alpine binds the group does nothing.
    authenticated_page.wait_for_function(
        "() => document.querySelector(\"aside [data-testid='nav-reports-toggle']\")"
        "?.closest('.side-group')?._x_dataStack"
    )
    authenticated_page.locator("aside [data-testid='nav-reports-toggle']").click()
    sidebar = authenticated_page.locator("aside")
    for key in REPORT_KEYS:
        testid = "nav-monthly-review" if key == "monthly-review" else f"nav-report-{key}"
        expect(sidebar.locator(f"[data-testid='{testid}']")).to_be_visible()
    assert sidebar.locator("[data-testid^='nav-report-']").count() == 2


@pytest.mark.django_db(transaction=True)
def test_spending_shows_summary_with_data(authenticated_page: Page, live_server, team):
    """Income & Spending renders its stats and statement when there is journal data."""
    income_group = IncomeAccountGroupFactory(team=team)
    expense_group = AccountGroupFactory(team=team, account_type=ACCOUNT_TYPE_EXPENSE)
    income_acct = AccountFactory(team=team, account_group=income_group)
    expense_acct = AccountFactory(team=team, account_group=expense_group)

    entry = JournalEntryFactory(team=team, description="Consulting Invoice", status="posted")
    JournalLineFactory(team=team, journal_entry=entry, account=income_acct, cr_amount="2000.00")
    JournalLineFactory(team=team, journal_entry=entry, account=expense_acct, dr_amount="2000.00")

    reports = ReportsPage(authenticated_page, live_server.url)
    reports.goto_spending(team.default_book)

    assert reports.has_summary()
    assert reports.has_statement()
    assert reports.has_export_btn()


@pytest.mark.django_db(transaction=True)
def test_a_monthly_value_opens_the_account_for_that_month(authenticated_page: Page, live_server, team):
    """By month, clicking May's Groceries amount opens Groceries filtered to May."""
    expense_group = AccountGroupFactory(team=team, account_type=ACCOUNT_TYPE_EXPENSE)
    bank_group = AccountGroupFactory(team=team)
    groceries = AccountFactory(team=team, account_group=expense_group, name="Zed Groceries")
    bank = AccountFactory(team=team, account_group=bank_group, name="Zed Bank")
    for day, amount, description in [
        (date(2026, 4, 9), "40.00", "April shop"),
        (date(2026, 5, 9), "55.00", "May shop"),
    ]:
        entry = JournalEntryFactory(team=team, description=description, status="posted", entry_date=day)
        JournalLineFactory(team=team, journal_entry=entry, account=groceries, dr_amount=amount)
        JournalLineFactory(team=team, journal_entry=entry, account=bank, cr_amount=amount)

    reports = ReportsPage(authenticated_page, live_server.url)
    reports.goto_spending(team.default_book, "start_date=2026-04-01&end_date=2026-05-31&columns=month")
    row = authenticated_page.locator("[data-testid='spending-expenses'] tr", has_text="Zed Groceries")
    cells = row.locator("[data-testid='period-cell']")
    expect(cells).to_have_count(2)
    cells.nth(1).click()

    authenticated_page.wait_for_url(f"**/accounts/{groceries.id}/?start_date=2026-05-01&end_date=2026-05-31*")
    expect(authenticated_page.get_by_text("May shop").first).to_be_visible()
    expect(authenticated_page.get_by_text("April shop")).to_have_count(0)


# ----------------------------------------------------------------------
# Typed dates
# ----------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_a_date_range_can_be_typed(requires_vite, authenticated_page: Page, live_server, team, book):
    """DDMMYYYY into the start box, Enter, the end box, Enter: the report reloads on that range."""
    reports = ReportsPage(authenticated_page, live_server.url)
    reports.goto_spending(book)
    reports.type_date_range("01022026", "28022026")

    assert "start_date=2026-02-01" in authenticated_page.url
    assert "end_date=2026-02-28" in authenticated_page.url
    assert reports.date_range_label() == "Feb 1, 2026 – Feb 28, 2026"


@pytest.mark.django_db(transaction=True)
def test_a_typed_date_that_does_not_exist_is_refused(requires_vite, authenticated_page: Page, live_server, team, book):
    reports = ReportsPage(authenticated_page, live_server.url)
    reports.goto_spending(book)

    assert "DDMMYYYY" in reports.typed_date_error("start", "31022026")


# ----------------------------------------------------------------------
# Net Worth chart
# ----------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_net_worth_account_picker_narrows_the_page(requires_vite, authenticated_page: Page, live_server, team):
    """Unticking an account in the picker narrows the stats, the balance sheet and the chart; a reload keeps it."""
    cash = AssetAccountGroupFactory(team=team, name="Zed Cash")
    cards = AccountGroupFactory(team=team, account_type=ACCOUNT_TYPE_LIABILITY, name="Zed Cards")
    checking = AccountFactory(team=team, account_group=cash, name="Zed Checking")
    savings = AccountFactory(team=team, account_group=cash, name="Zed Savings")
    visa = AccountFactory(team=team, account_group=cards, name="Zed Visa")
    for day, debit, credit, amount in [
        (date(2026, 1, 5), checking, savings, "1200.00"),
        (date(2026, 1, 6), savings, visa, "400.00"),
        (date(2026, 2, 5), checking, visa, "250.00"),
    ]:
        entry = JournalEntryFactory(team=team, description="Zed move", status="posted", entry_date=day)
        JournalLineFactory(team=team, journal_entry=entry, account=debit, dr_amount=amount)
        JournalLineFactory(team=team, journal_entry=entry, account=credit, cr_amount=amount)

    reports = ReportsPage(authenticated_page, live_server.url)
    reports.goto_net_worth(team.default_book, "start_month=2026-01&end_month=2026-03")
    assert reports.wait_for_chart_labels() == "figure"  # three months: every change fits as a figure
    assert reports.account_picker_label() == "All accounts"
    assert "Zed Visa" in reports.balance_sheet_text()

    # Everything except the card.
    reports.open_account_picker()
    reports.pick(f"account-{visa.id}")
    assert not reports.is_picked(f"account-{visa.id}")
    assert reports.is_picked(f"account-{checking.id}")
    reports.apply_account_picker()
    assert f"hide={visa.id}" in authenticated_page.url
    expect(authenticated_page.locator("[data-testid='net-worth-filtered']")).to_contain_text("2 of 3 accounts")
    assert reports.account_picker_label() == "Zed Cash"  # what is left is exactly one group
    assert "Zed Visa" not in reports.balance_sheet_text()
    assert "650.00" in reports.net_worth_value()  # 1450 - 800 owned, the 650 owed left out
    expect(authenticated_page.locator("[data-testid='net-worth-composition-chart']")).to_have_attribute(
        "aria-label", "Month-end balances, stacked above and below zero: Zed Cash"
    )
    expect(authenticated_page.locator("[data-testid='export-csv-btn']")).to_have_attribute(
        "href", re.compile(rf"hide={visa.id}")
    )

    authenticated_page.reload()
    reports.wait_for_chart_labels()
    assert reports.account_picker_label() == "Zed Cash"  # what is left is exactly one group
    reports.open_account_picker()
    assert not reports.is_picked(f"account-{visa.id}")
