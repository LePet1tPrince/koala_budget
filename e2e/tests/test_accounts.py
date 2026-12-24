"""
E2E tests for the Chart of Accounts feature.

Covers: the drag-and-drop accounts board (home), create account, edit account,
and the shared editors for accounts, groups and payees.
The board is a React component, so these tests need the Vite dev server
(`make start-bg`) like the other React-mounted pages.
"""

import pytest
from playwright.sync_api import Page, expect

from e2e.factories import AccountFactory, AccountGroupFactory
from e2e.pages.accounts import AccountsPage
from e2e.pages.bank_feed import BankFeedPage


@pytest.mark.django_db(transaction=True)
def test_accounts_board_shows_existing_accounts(authenticated_page: Page, live_server, team):
    """Accounts created in the DB appear on the accounts board."""
    group = AccountGroupFactory(team=team)
    AccountFactory(team=team, account_group=group, name="Checking Account")
    AccountFactory(team=team, account_group=group, name="Savings Account")

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)
    accounts.select_tab("expense")

    names = accounts.get_account_names()
    assert "Checking Account" in names
    assert "Savings Account" in names
    assert accounts.get_row_count() == 2
    assert group.name in accounts.get_group_names()


@pytest.mark.django_db(transaction=True)
def test_create_account(authenticated_page: Page, live_server, team):
    """User can create a new account via the form."""
    group = AccountGroupFactory(team=team, name="Expenses")

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.create_account(
        name="Office Supplies",
        account_group_name=group.name,
        book=team.default_book,
    )

    # Should redirect back to accounts area after save
    assert f"{team.default_book.base_url}accounts/accounts" in authenticated_page.url


@pytest.mark.django_db(transaction=True)
def test_accounts_board_empty_state(authenticated_page: Page, live_server, team):
    """With no accounts, each type tab shows its section with an add-group button."""
    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)

    assert accounts.selected_tab() == "asset"
    assert authenticated_page.locator("[data-testid^='account-type-tab-']").count() == 5
    sections = authenticated_page.locator("[data-testid='account-type-section']")
    for key in ("asset", "liability", "income", "expense"):
        accounts.select_tab(key)
        assert accounts.get_row_count() == 0
        assert sections.count() == 1
        assert sections.first.get_attribute("data-account-type") == key
        assert authenticated_page.locator("[data-testid='add-group-btn']").count() == 1

    # The equity type is shown under Goals as two sections: Goals offers "New goal"
    # (the Goals page makes a goal's account), plain Equity a "new group".
    accounts.select_tab("goal")
    assert sections.count() == 2
    assert authenticated_page.locator("[data-testid='add-group-btn']").count() == 1
    assert authenticated_page.locator("[data-testid='add-goal-section-link']").count() == 1


@pytest.mark.django_db(transaction=True)
def test_cancel_create_account_returns_home(authenticated_page: Page, live_server, team):
    """Clicking Cancel on the create form takes the user back to the accounts home."""
    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_create(team.default_book)
    accounts.click_cancel()

    authenticated_page.wait_for_url(f"**{team.default_book.base_url}accounts/", timeout=5_000)
    assert authenticated_page.url.rstrip("/").endswith(f"{team.default_book.base_url}accounts")


@pytest.mark.django_db(transaction=True)
def test_add_account_inline_from_group(authenticated_page: Page, live_server, team):
    """The "+ Add account" row inside a group creates an account in that group."""
    AccountGroupFactory(team=team, name="Bank Accounts")

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)
    accounts.select_tab("expense")

    authenticated_page.locator("[data-testid='add-account-btn']").first.click()
    authenticated_page.locator("input[placeholder='New account name']").fill("Inline Chequing")
    authenticated_page.keyboard.press("Enter")

    authenticated_page.wait_for_selector("[data-testid='account-name']:has-text('Inline Chequing')")
    assert "Inline Chequing" in accounts.get_account_names()


@pytest.mark.django_db(transaction=True)
def test_add_group_inline_from_section(authenticated_page: Page, live_server, team):
    """The "+ New … group" button at the bottom of a section creates a group."""
    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)

    section = authenticated_page.locator("[data-testid='account-type-section'][data-account-type='asset']")
    section.locator("[data-testid='add-group-btn']").click()
    section.locator("input[placeholder='New group name']").fill("Real Estate")
    authenticated_page.keyboard.press("Enter")

    authenticated_page.wait_for_selector("[data-testid='group-name']:has-text('Real Estate')")
    assert "Real Estate" in accounts.get_group_names()


@pytest.mark.django_db(transaction=True)
def test_edit_account_form_prefills_name(authenticated_page: Page, live_server, team):
    """The edit form is pre-populated with the existing account name."""
    group = AccountGroupFactory(team=team)
    account = AccountFactory(team=team, account_group=group, name="My Test Account")

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto(
        f"{team.default_book.base_url}accounts/accounts/{account.pk}/update/",
        wait_for="[data-testid='account-form']",
    )

    name_value = authenticated_page.locator("[name='name']").input_value()
    assert name_value == "My Test Account"


@pytest.mark.django_db(transaction=True)
def test_account_opened_from_a_report_leads_back_to_it(authenticated_page: Page, live_server, team):
    """
    Report → account → linked account → "Back to <account>" returns through history,
    so the browser's own Back then continues to the report instead of bouncing
    between the two account pages.
    """
    from datetime import date

    from apps.accounts.models import ACCOUNT_TYPE_EXPENSE
    from e2e.factories import AssetAccountFactory, JournalEntryFactory, JournalLineFactory

    page = authenticated_page
    book = team.default_book
    expense = AccountFactory(
        team=team, name="Zed Groceries", account_group=AccountGroupFactory(team=team, account_type=ACCOUNT_TYPE_EXPENSE)
    )
    bank = AssetAccountFactory(team=team, name="Zed Chequing")
    entry = JournalEntryFactory(team=team, entry_date=date.today(), description="Weekly shop")
    JournalLineFactory(team=team, journal_entry=entry, account=expense, dr_amount="42.00")
    JournalLineFactory(team=team, journal_entry=entry, account=bank, cr_amount="42.00")

    today = date.today()
    period = f"start_date={today.replace(day=1)}&end_date={today}"
    report = f"{live_server.url}{book.base_url}reports/spending/?{period}"
    page.goto(report)
    page.get_by_role("link", name="Zed Groceries", exact=True).first.click()
    page.wait_for_url(f"**/accounts/accounts/{expense.pk}/**")
    assert page.locator("[data-testid='back-link']").inner_text().strip() == "Back to Income & Spending"
    expense_page = page.url

    page.locator("[data-testid='account-activity-table'] a", has_text="Zed Chequing").click()
    page.wait_for_url(f"**/accounts/accounts/{bank.pk}/**")
    back = page.locator("[data-testid='back-link']")
    assert back.inner_text().strip() == "Back to Zed Groceries"

    back.click()
    page.wait_for_url(expense_page)
    page.go_back()
    page.wait_for_url(report)


@pytest.mark.django_db(transaction=True)
def test_board_tab_is_remembered(authenticated_page: Page, live_server, team):
    """The selected type tab survives a reload."""
    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)
    accounts.select_tab("liability")

    accounts.goto_home(team.default_book)
    assert accounts.selected_tab() == "liability"


@pytest.mark.django_db(transaction=True)
def test_income_balance_reads_positive(authenticated_page: Page, live_server, team):
    """An income account's balance is credit-normal, so earnings show as a positive amount."""
    from datetime import date

    from apps.accounts.models import ACCOUNT_TYPE_INCOME
    from e2e.factories import AssetAccountFactory, JournalEntryFactory, JournalLineFactory

    salary = AccountFactory(
        team=team, name="Zed Salary", account_group=AccountGroupFactory(team=team, account_type=ACCOUNT_TYPE_INCOME)
    )
    bank = AssetAccountFactory(team=team, name="Zed Chequing")
    entry = JournalEntryFactory(team=team, entry_date=date.today(), description="Pay")
    JournalLineFactory(team=team, journal_entry=entry, account=bank, dr_amount=1200, cr_amount=0)
    JournalLineFactory(team=team, journal_entry=entry, account=salary, dr_amount=0, cr_amount=1200)

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)
    accounts.select_tab("income")

    balance = accounts.account_row("Zed Salary").locator("[data-testid='account-balance']").inner_text()
    assert balance.strip() == "$1,200.00"


@pytest.mark.django_db(transaction=True)
def test_hidden_account_leaves_the_inbox(authenticated_page: Page, live_server, team):
    """The eye hides an account from the Inbox account list (pickers filter it client-side)."""
    from e2e.factories import AssetAccountFactory

    AssetAccountFactory(team=team, name="Zed Chequing", has_feed=True)
    AssetAccountFactory(team=team, name="Zed Savings", has_feed=True)

    page = authenticated_page
    accounts = AccountsPage(page, live_server.url)
    accounts.goto_home(team.default_book)
    accounts.toggle_hidden("Zed Savings")

    toggle = accounts.account_row("Zed Savings").locator("[data-testid='account-visibility-toggle']")
    assert toggle.get_attribute("data-hidden") == "true"
    accounts.goto_home(team.default_book)
    assert toggle.get_attribute("data-hidden") == "true"

    from apps.accounts.models import Account

    flags = dict(Account.objects.filter(name__startswith="Zed ").values_list("name", "is_hidden"))
    assert flags == {"Zed Chequing": False, "Zed Savings": True}

    page.goto(f"{live_server.url}{team.default_book.base_url}bankfeed/")
    page.wait_for_selector("[data-testid='account-filter-btn']")
    names = BankFeedPage(page, live_server.url).filter_account_names()
    assert "Zed Chequing" in names
    assert "Zed Savings" not in names


@pytest.mark.django_db(transaction=True)
def test_rename_account_in_its_editor_from_the_board(authenticated_page: Page, live_server, team):
    """A row's pencil opens the account editor; saving renames it on the board without leaving the page."""
    group = AccountGroupFactory(team=team, name="Spending")
    AccountFactory(team=team, account_group=group, name="Grocries")

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)
    accounts.select_tab("expense")
    accounts.open_account_editor("Grocries")
    accounts.editor("account").locator("[data-testid='account-name-input']").fill("Groceries")
    accounts.save_editor("account")

    authenticated_page.wait_for_selector("[data-testid='account-name']:has-text('Groceries')")
    assert accounts.editor("account").count() == 0
    assert "Grocries" not in accounts.get_account_names()


@pytest.mark.django_db(transaction=True)
def test_more_options_carries_the_typed_name_into_the_editor(authenticated_page: Page, live_server, team):
    """ "More options…" in a group's quick add opens the full editor with the name and group already chosen."""
    AccountGroupFactory(team=team, name="Spending")

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)
    accounts.select_tab("expense")
    authenticated_page.locator("[data-testid='add-account-btn']").first.click()
    authenticated_page.locator("input[placeholder='New account name']").fill("Dining out")
    authenticated_page.locator("[data-testid='more-options-btn']").click()

    editor = accounts.editor("account")
    assert editor.locator("[data-testid='account-name-input']").input_value() == "Dining out"
    assert editor.locator("[data-testid='group-btn'][aria-checked='true']").inner_text() == "Spending"
    accounts.save_editor("account")
    authenticated_page.wait_for_selector("[data-testid='account-name']:has-text('Dining out')")


@pytest.mark.django_db(transaction=True)
def test_duplicate_name_is_shown_under_the_field(authenticated_page: Page, live_server, team):
    """The server's validation message appears under the field and the editor stays open."""
    group = AccountGroupFactory(team=team, name="Spending")
    AccountFactory(team=team, account_group=group, name="Rent")
    AccountFactory(team=team, account_group=group, name="Utilities")

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)
    accounts.select_tab("expense")
    accounts.open_account_editor("Utilities")
    accounts.editor("account").locator("[data-testid='account-name-input']").fill("Rent")
    accounts.save_editor("account")

    error = accounts.editor("account").locator("[data-testid='field-error']")
    error.wait_for()
    assert "Rent" in error.inner_text()


@pytest.mark.django_db(transaction=True)
def test_new_group_created_inside_the_account_editor(authenticated_page: Page, live_server, team):
    """ "+ New group" names a group in place; saving creates it and moves the account into it."""
    group = AccountGroupFactory(team=team, name="Living")
    account = AccountFactory(team=team, account_group=group, name="Groceries")
    AccountFactory(team=team, account_group=group, name="Rent")

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto_home(team.default_book)
    accounts.select_tab("expense")
    accounts.open_account_editor("Groceries")
    editor = accounts.editor("account")
    editor.locator("[data-testid='new-group-btn']").click()
    group_name = editor.locator("[data-testid='new-group-name-input']")
    expect(editor.locator("[data-testid='modal-save-btn']")).to_be_disabled()

    # A taken group name is refused under the picker, and nothing is saved.
    group_name.fill("Living")
    accounts.save_editor("account")
    expect(editor.locator("[data-testid='field-error']")).to_have_count(1)

    # The group is created but the account's own name is refused: the group stays picked.
    group_name.fill("Food")
    editor.locator("[data-testid='account-name-input']").fill("Rent")
    accounts.save_editor("account")
    expect(editor.locator("[data-testid='group-btn'][aria-checked='true']")).to_have_text("Food")
    expect(editor.locator("[data-testid='field-error']")).to_have_count(1)

    editor.locator("[data-testid='account-name-input']").fill("Groceries")
    accounts.save_editor("account")
    authenticated_page.wait_for_selector("[data-testid='board-toast']")

    account.refresh_from_db()
    assert account.account_group.name == "Food"
    assert account.account_group.account_type == "expense"


@pytest.mark.django_db(transaction=True)
def test_new_group_opens_its_page(authenticated_page: Page, live_server, team):
    """The Groups page's New group opens the editor; creating the group lands on the group's page."""
    book = team.default_book
    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto(f"{book.base_url}accounts/account-groups/", wait_for="[data-testid='new-group-btn']")
    authenticated_page.locator("[data-testid='new-group-btn']").click()
    editor = accounts.editor("group")
    editor.locator("[data-testid='group-name-input']").fill("Real Estate")
    editor.locator("[data-testid='type-btn-asset']").click()
    accounts.save_editor("group")

    authenticated_page.wait_for_url("**/accounts/account-groups/*/")
    assert authenticated_page.locator("[data-testid='detail-title']").inner_text() == "Real Estate"


@pytest.mark.django_db(transaction=True)
def test_delete_account_from_its_page(authenticated_page: Page, live_server, team):
    """An account page's Delete opens its editor with the question asked; confirming returns to the board."""
    group = AccountGroupFactory(team=team, name="Spending")
    account = AccountFactory(team=team, account_group=group, name="Old Category")

    accounts = AccountsPage(authenticated_page, live_server.url)
    accounts.goto(account.get_absolute_url(), wait_for="[data-testid='delete-account-btn']")
    authenticated_page.locator("[data-testid='delete-account-btn']").click()
    accounts.delete_in_editor("account")

    authenticated_page.wait_for_url(f"**{team.default_book.base_url}accounts/")
    assert not account.__class__.objects.filter(pk=account.pk).exists()
