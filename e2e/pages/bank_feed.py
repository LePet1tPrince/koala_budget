"""Page Object Model for the Bank Feed page (React-rendered)."""

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from .base import BasePage


class BankFeedPage(BasePage):
    def path(self, book) -> str:
        return f"{book.base_url}bankfeed/"

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def goto(self, book):
        """Navigate to the bank feed page and wait for the React app to mount."""
        console_msgs = []
        failed_urls = []
        self.page.on("console", lambda msg: console_msgs.append(f"[{msg.type}] {msg.text}"))
        self.page.on("requestfailed", lambda req: failed_urls.append(f"{req.failure} {req.url}"))

        self.page.goto(self.url(self.path(book)))
        # The server skeleton stands in until the feed accounts and pickers load
        # from the API; then React mounts over it (or over a load-error card).
        try:
            self.page.wait_for_selector("#line-app", timeout=15_000)
            self.page.wait_for_selector("[data-testid='bank-feed-skeleton']", state="detached", timeout=15_000)
        except Exception:
            print(f"\n[BankFeedPage] Page HTML snippet:\n{self.page.content()[:3000]}")
            print("\n[BankFeedPage] Console messages:\n" + "\n".join(console_msgs[-20:]))
            print("\n[BankFeedPage] Failed requests:\n" + "\n".join(failed_urls))
            raise

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def filter_account_names(self) -> list[str]:
        """The accounts the table's account filter offers."""
        self.page.locator("[data-testid='account-filter-btn']").click()
        options = self.page.locator("[data-testid^='account-filter-']:not([data-testid$='-btn'])")
        options.first.wait_for(timeout=5_000)
        names = [name.strip() for name in options.all_inner_texts()]
        self.page.keyboard.press("Escape")
        return names[1:]  # "All accounts" comes first

    def nav_account_count(self, account_id: int):
        """The sidebar's review badge on one Inbox account (hidden at zero)."""
        return self.page.locator(f"[data-nav-flyout] [data-testid='nav-inbox-account-count-{account_id}']")

    def nav_account_balance(self, account_id: int):
        return self.page.locator(f"[data-nav-flyout] [data-testid='nav-inbox-account-balance-{account_id}']")

    def open_inbox_nav(self):
        """Open the sidebar's Inbox popout."""
        self.page.locator("[data-nav-flyout] [data-testid='nav-inbox-toggle']").hover()

    def is_filter_visible(self) -> bool:
        return self.page.locator("[data-testid='quick-filters-btn']").is_visible()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def select_account(self, account_id: int):
        """Filter the Inbox to one account, whatever it was filtered to."""
        self.page.locator("[data-testid='account-filter-btn']").click()
        self.page.locator("[data-testid='account-filter-all']").click()
        self.toggle_account_filter(account_id)

    def toggle_account_filter(self, account_id: int):
        """Tick or untick one account in the table's account filter."""
        self.page.locator("[data-testid='account-filter-btn']").click()
        self.page.locator(f"[data-testid='account-filter-{account_id}']").click()
        self.page.keyboard.press("Escape")
        self.wait_for_rows()

    def heading(self) -> str:
        return self.page.locator("[data-testid='feed-heading']").inner_text().strip()

    def has_account_column(self) -> bool:
        return self.page.get_by_role("columnheader", name="Account").count() > 0

    def row_account(self, transaction_id: int) -> str:
        return self.page.locator(f"[data-testid='feed-row-account-{transaction_id}']").inner_text().strip()

    def has_row(self, transaction_id: int) -> bool:
        return self.page.locator(f"[data-testid='feed-row-{transaction_id}']").count() > 0

    def open_csv_upload(self, csv_path: str):
        """Open the CSV wizard from the table's "More actions" menu and hand it a file."""
        self.page.get_by_role("button", name="More actions").click()
        self.page.get_by_text("Upload CSV/Excel", exact=True).click()
        self.page.locator("[data-testid='csv-file-input']").set_input_files(csv_path)

    def click_add_transaction(self):
        """Click the add-transaction button to open the edit modal."""
        self.page.locator("[data-testid='add-transaction-btn']").click()
        self.page.wait_for_selector("[data-testid='edit-transaction-modal']", timeout=5_000)

    def close_modal(self):
        self.page.locator("[data-testid='modal-cancel-btn']").click()

    def click_filter(self, mode: str):
        """Click a filter toggle. mode is one of: to-review, reconciled, uncategorized, voided.

        "voided" is a standalone toggle button; the others live inside the
        "Quick Filters" dropdown menu and require opening it first.
        """
        if mode == "voided":
            self.page.locator("[data-testid='filter-voided']").click()
        else:
            self.page.locator("[data-testid='quick-filters-btn']").click()
            self.page.locator(f"[data-testid='filter-{mode}']").click()
            self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(300)

    # ------------------------------------------------------------------
    # Table rows
    #
    # MaterialTable renders a plain <table>; these read it positionally rather
    # than by testid so the same assertions hold once the table is rewritten.
    # ------------------------------------------------------------------

    def wait_for_table(self):
        self.page.wait_for_selector("table tbody tr", timeout=10_000)

    def row_descriptions(self) -> list[str]:
        """Visible rows' description text, which the tests use as row identity."""
        self.page.wait_for_timeout(300)  # let the client-side filter settle
        rows = self.page.locator("table tbody tr")
        out = []
        for i in range(rows.count()):
            text = rows.nth(i).inner_text()
            if text.strip():
                out.append(text)
        return out

    def has_row_matching(self, needle: str) -> bool:
        return any(needle in text for text in self.row_descriptions())

    def quick_filters_disabled(self) -> bool:
        return self.page.locator("[data-testid='quick-filters-btn']").is_disabled()

    # ------------------------------------------------------------------
    # Selection + batch action bar
    #
    # The bar carries no testids, so it is addressed the way a user sees it:
    # by the accessible name of each button. That keeps these assertions
    # valid across the MUI → daisyUI rewrite, which changes the markup but
    # not the labels.
    # ------------------------------------------------------------------

    def select_row(self, transaction_id: int):
        self.page.locator(f"[data-testid='feed-row-{transaction_id}'] input[type=checkbox]").check()
        self.page.wait_for_timeout(300)

    def deselect_row(self, transaction_id: int):
        self.page.locator(f"[data-testid='feed-row-{transaction_id}'] input[type=checkbox]").uncheck()
        self.page.wait_for_timeout(300)

    def select_all_rows(self):
        self.page.locator("[data-testid='select-all']").check()
        self.page.wait_for_timeout(300)

    def select_all_matching(self):
        """After selecting the page: extend the selection to every row the filters match."""
        self.page.locator("[data-testid='select-all-matching']").click()
        self.page.wait_for_selector("[data-testid='select-all-matching']", state="detached", timeout=10_000)

    def selected_count(self) -> int:
        return int(self.page.locator("[data-testid='selected-count']").inner_text().split()[0])

    def batch_button(self, name: str):
        """A button in the batch action bar, by its visible label."""
        return self.page.get_by_role("button", name=name, exact=True)

    def batch_buttons(self) -> list[str]:
        """Labels of every enabled-or-disabled button the bar is showing."""
        candidates = ["Bulk Edit", "Void", "Restore", "Delete", "Reconcile", "Unreconcile", "Duplicate", "Export"]
        return [name for name in candidates if self.batch_button(name).count() and self.batch_button(name).is_visible()]

    # ------------------------------------------------------------------
    # Possible duplicate transfers (inline chip + panel)
    # ------------------------------------------------------------------

    def match_chip(self, transaction_id: int):
        return self.page.locator(f"[data-testid='transfer-match-chip-{transaction_id}']")

    def has_match_chip(self, transaction_id: int) -> bool:
        return self.match_chip(transaction_id).count() > 0

    def open_match(self, transaction_id: int):
        """Open the inline possible-transfer panel under a row."""
        self.match_chip(transaction_id).click()
        self.match_panel().wait_for(timeout=5_000)

    def match_panel(self):
        return self.page.locator("[data-testid='transfer-match-panel']")

    def match_counterpart_text(self) -> str:
        return " ".join(self.match_panel().locator("[data-testid='transfer-match-counterpart']").all_inner_texts())

    def match_outcome_text(self) -> str:
        """What Match will do, or (when it can't) why not."""
        outcome = self.match_panel().locator(
            "[data-testid='transfer-match-outcome'], [data-testid='transfer-match-blocked']"
        )
        return outcome.inner_text()

    def match_button(self):
        return self.match_panel().locator("[data-testid='transfer-match-btn']")

    def not_a_match_button(self):
        return self.match_panel().locator("[data-testid='transfer-dismiss-btn']")

    def goto_counterpart_button(self):
        return self.match_panel().get_by_role("button", name="Go to other side")

    # ------------------------------------------------------------------
    # Split transactions
    # ------------------------------------------------------------------

    def open_row(self, transaction_id: int):
        """Click a feed row to open it in the edit modal."""
        self.page.locator(f"[data-testid='feed-row-{transaction_id}']").click()
        self.page.wait_for_selector("[data-testid='edit-transaction-modal']", timeout=5_000)

    def split_badge_text(self, transaction_id: int) -> str:
        return self.page.locator(f"[data-testid='split-badge-{transaction_id}']").inner_text()

    def has_split_badge(self, transaction_id: int) -> bool:
        return self.page.locator(f"[data-testid='split-badge-{transaction_id}']").count() > 0

    def start_split(self):
        self.page.locator("[data-testid='start-split-btn']").click()
        self.page.wait_for_selector("[data-testid='split-editor']", timeout=5_000)

    def has_split_editor(self, timeout: int = 5_000) -> bool:
        """
        Whether the edit modal shows the split editor. A split row's legs are set by
        the modal's effect after it first paints, so give the editor a moment to appear
        rather than reading the DOM the instant the modal is visible.
        """
        try:
            self.page.locator("[data-testid='split-editor']").wait_for(state="visible", timeout=timeout)
        except PlaywrightTimeoutError:
            return False
        return True

    def split_editor_closed(self) -> bool:
        """The split editor has gone (after Remove split), waiting for the re-render."""
        try:
            self.page.locator("[data-testid='split-editor']").wait_for(state="detached", timeout=5_000)
        except PlaywrightTimeoutError:
            return False
        return True

    def split_leg_count(self) -> int:
        return self.page.locator("[data-testid^='split-amount-']").count()

    def split_amounts(self) -> list[str]:
        return self.page.locator("[data-testid^='split-amount-']").evaluate_all("els => els.map((el) => el.value)")

    def set_split_amount(self, index: int, value: str):
        field = self.page.locator(f"[data-testid='split-amount-{index}']")
        field.fill(value)
        field.blur()

    def choose_split_category(self, index: int, name: str):
        """Pick a category in one leg's combobox.

        The option is a `button[role=option]`, not the `<li>` wrapping it —
        clicking the wrapper looks like it works (the input shows the typed
        text) but never commits a selection.
        """
        self.page.locator(f"[data-testid='split-category-{index}']").click()
        self.page.locator(f"[data-testid='split-category-{index}']").fill(name)
        self.page.get_by_role("option", name=name, exact=False).first.click()

    def choose_category(self, name: str):
        """Pick the edit modal's category (unsplit transaction)."""
        field = self.page.locator("[data-testid='transaction-category']")
        field.click()
        field.fill(name)
        self.page.get_by_role("option", name=name, exact=False).first.click()

    def add_split_leg(self):
        self.page.locator("[data-testid='split-add-btn']").click()

    def remove_split_leg(self, index: int):
        self.page.locator(f"[data-testid='split-remove-{index}']").click()

    def remove_split(self):
        self.page.locator("[data-testid='remove-split-btn']").click()

    def split_remaining(self) -> str:
        return self.page.locator("[data-testid='split-remaining']").inner_text().strip()

    def assign_split_remainder(self):
        self.page.locator("[data-testid='split-remaining']").click()

    def save_disabled(self) -> bool:
        return self.page.locator("[data-testid='modal-save-btn']").is_disabled()

    def save_modal(self):
        self.page.locator("[data-testid='modal-save-btn']").click()
        self.page.wait_for_selector("[data-testid='edit-transaction-modal']", state="detached", timeout=10_000)
        self.wait_for_saves()

    def save_modal_expecting_error(self):
        """Press Save on a modal the form will refuse; it stays open."""
        self.page.locator("[data-testid='modal-save-btn']").click()
        self.page.wait_for_timeout(300)

    def wait_for_rows(self):
        """Wait for the page of rows the current filters ask for.

        The table keeps the previous page on screen while the next one loads,
        behind a small spinner in the select-all strip.
        """
        self.page.wait_for_timeout(100)
        self.page.wait_for_selector("[data-testid='feed-refetching']", state="detached", timeout=10_000)

    def next_page(self):
        self.page.get_by_role("button", name="Next page").click()
        self.wait_for_rows()

    def set_page_size(self, size: int):
        self.page.locator("[data-testid='rows-per-page']").select_option(str(size))
        self.wait_for_rows()

    def pager_total(self) -> int:
        """The row count the pager reports ("1–10 of 450" -> 450)."""
        return int(self.page.locator("[data-testid='pager-range']").inner_text().rsplit(" ", 1)[-1])

    def wait_for_saves(self):
        """Wait for the feed's background writes to reach the server.

        An edit closes the modal and shows in the row at once, then saves in the
        background behind a "Saving…" marker. A test that reads the database
        must wait for that marker to go.
        """
        self.page.wait_for_selector("[data-testid='feed-saving']", state="detached", timeout=10_000)
