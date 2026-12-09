"""Tests for the three consolidated reports (docs/reports-consolidation.md)."""

from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import (
    ACCOUNT_TYPE_ASSET,
    ACCOUNT_TYPE_EXPENSE,
    ACCOUNT_TYPE_INCOME,
    ACCOUNT_TYPE_LIABILITY,
    Account,
    AccountGroup,
)
from apps.budget.ledger import set_budget, set_goal_allocation
from apps.budget.models import Goal
from apps.journal.models import JournalEntry, JournalLine
from apps.teams.models import Team
from apps.teams.roles import ROLE_ADMIN
from apps.users.models import CustomUser
from apps.utils.months import add_months

from .consolidated import AccountSelection, bucket_for, net_worth_report, spending_report


class ConsolidatedReportsBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.team = Team.objects.create(name="Consolidated", slug="consolidated")
        cls.book = cls.team.default_book
        cls.book.budget_future_income = True
        cls.book.save()
        cls.user = CustomUser.objects.create_user(username="cons", email="cons@example.com", password="pw123456!")
        cls.team.membership_set.create(user=cls.user, role=ROLE_ADMIN)

        def group(name, account_type):
            return AccountGroup.objects.create(book=cls.book, name=name, account_type=account_type)

        cls.bank_group = group("Zq Bank", ACCOUNT_TYPE_ASSET)
        cls.card_group = group("Zq Cards", ACCOUNT_TYPE_LIABILITY)
        cls.pay_group = group("Zq Pay", ACCOUNT_TYPE_INCOME)
        cls.home_group = group("Zq Home", ACCOUNT_TYPE_EXPENSE)
        cls.bank = Account.objects.create(book=cls.book, name="Zq Checking", account_group=cls.bank_group)
        cls.card = Account.objects.create(book=cls.book, name="Zq Visa", account_group=cls.card_group)
        cls.salary = Account.objects.create(book=cls.book, name="Zq Salary", account_group=cls.pay_group)
        cls.rent = Account.objects.create(book=cls.book, name="Zq Rent", account_group=cls.home_group)
        cls.food = Account.objects.create(book=cls.book, name="Zq Food", account_group=cls.home_group)

    @classmethod
    def post(cls, day, debit, credit, amount):
        entry = JournalEntry.objects.create(book=cls.book, entry_date=day, description="t")
        JournalLine.objects.create(book=cls.book, journal_entry=entry, account=debit, dr_amount=Decimal(amount))
        JournalLine.objects.create(book=cls.book, journal_entry=entry, account=credit, cr_amount=Decimal(amount))
        return entry

    def setUp(self):
        self.client.login(username="cons", password="pw123456!")

    def url(self, name):
        return reverse(f"reports:{name}", args=self.book.url_args)


class HelpersTest(TestCase):
    def test_bucket_for_range_length(self):
        self.assertEqual(bucket_for(date(2026, 1, 1), date(2027, 12, 31)), "month")
        self.assertEqual(bucket_for(date(2026, 1, 1), date(2028, 1, 1)), "quarter")
        self.assertEqual(bucket_for(date(2016, 1, 1), date(2026, 1, 1)), "year")

    def test_shift_month_crosses_years(self):
        self.assertEqual(add_months(date(2026, 1, 1), -1), date(2025, 12, 1))
        self.assertEqual(add_months(date(2026, 12, 1), 1), date(2027, 1, 1))


class SpendingReportTest(ConsolidatedReportsBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.post(date(2026, 1, 5), cls.bank, cls.salary, "3000.00")
        cls.post(date(2026, 1, 6), cls.rent, cls.bank, "1200.00")
        cls.post(date(2026, 2, 3), cls.food, cls.card, "300.00")

    def test_totals_match_the_income_statement(self):
        report = spending_report(self.book, date(2026, 1, 1), date(2026, 2, 28))
        stats = report["stats"]
        self.assertEqual(stats["income"], Decimal("3000.00"))
        self.assertEqual(stats["expenses"], Decimal("1500.00"))
        self.assertEqual(stats["net"], Decimal("1500.00"))
        self.assertEqual(stats["savings_rate"], Decimal("50"))
        self.assertEqual(stats["avg_net"], Decimal("750.00"))
        self.assertEqual(report["period"], "month")
        data = report["data"]
        self.assertEqual(data["total_income_per_period"], [Decimal("3000.00"), Decimal("0")])
        self.assertEqual(data["total_expenses_per_period"], [Decimal("1200.00"), Decimal("300.00")])
        self.assertEqual(data["net_after_goal_spending_per_period"], [Decimal("1800.00"), Decimal("-300.00")])
        self.assertEqual(len(data["expenses"]), 2)
        self.assertTrue(report["has_activity"])

    def test_empty_range_has_no_charts(self):
        report = spending_report(self.book, date(2020, 1, 1), date(2020, 1, 31))
        self.assertFalse(report["has_activity"])
        self.assertIsNone(report["stats"]["savings_rate"])

    def test_view_renders_and_links_accounts_with_range_and_return_to(self):
        response = self.client.get(
            self.url("spending"), {"start_date": "2026-01-01", "end_date": "2026-02-28", "columns": "period"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["by_period"])
        self.assertEqual(response.context["period"], "month")  # legacy `columns=period`: the range's default bucket
        detail = reverse("accounts:account_detail", args=[*self.book.url_args, self.rent.pk])
        self.assertContains(response, f"{detail}?start_date=2026-01-01&amp;end_date=2026-02-28&amp;return_to=")
        self.assertContains(response, "Jan 2026")

    def test_by_month_cells_link_to_the_account_for_that_month(self):
        response = self.client.get(
            self.url("spending"), {"start_date": "2026-01-01", "end_date": "2026-02-28", "columns": "month"}
        )
        detail = reverse("accounts:account_detail", args=[*self.book.url_args, self.food.pk])
        self.assertContains(response, f"{detail}?start_date=2026-02-01&amp;end_date=2026-02-28&amp;return_to=")
        self.assertContains(response, f"{detail}?start_date=2026-01-01&amp;end_date=2026-01-31&amp;return_to=")
        food = next(
            item
            for group in response.context["data"]["expense_groups"]
            for item in group["accounts"]
            if item["account"] == self.food
        )
        self.assertEqual(
            food["period_cells"],
            [
                (Decimal("0"), "start_date=2026-01-01&end_date=2026-01-31"),
                (Decimal("300.00"), "start_date=2026-02-01&end_date=2026-02-28"),
            ],
        )

    def test_period_cells_are_clamped_to_the_range(self):
        """A range starting mid-month opens the first month from the range's own start."""
        response = self.client.get(
            self.url("spending"), {"start_date": "2026-01-06", "end_date": "2026-02-10", "columns": "month"}
        )
        detail = reverse("accounts:account_detail", args=[*self.book.url_args, self.rent.pk])
        self.assertContains(response, f"{detail}?start_date=2026-01-06&amp;end_date=2026-01-31&amp;return_to=")
        self.assertContains(response, f"{detail}?start_date=2026-02-01&amp;end_date=2026-02-10&amp;return_to=")

    def test_quarter_cells_span_the_quarter(self):
        response = self.client.get(
            self.url("spending"), {"start_date": "2026-01-01", "end_date": "2026-06-30", "columns": "quarter"}
        )
        self.assertEqual(response.context["period"], "quarter")
        self.assertEqual(response.context["data"]["period_labels"], ["Q1 2026", "Q2 2026"])
        detail = reverse("accounts:account_detail", args=[*self.book.url_args, self.rent.pk])
        self.assertContains(response, f"{detail}?start_date=2026-01-01&amp;end_date=2026-03-31&amp;return_to=")

    def test_year_cells_span_the_year(self):
        response = self.client.get(
            self.url("spending"), {"start_date": "2025-03-01", "end_date": "2026-02-28", "columns": "year"}
        )
        self.assertEqual(response.context["data"]["period_labels"], ["2025", "2026"])
        detail = reverse("accounts:account_detail", args=[*self.book.url_args, self.rent.pk])
        self.assertContains(response, f"{detail}?start_date=2026-01-01&amp;end_date=2026-02-28&amp;return_to=")
        self.assertContains(response, f"{detail}?start_date=2025-03-01&amp;end_date=2025-12-31&amp;return_to=")

    def test_column_views_offered_are_the_periods_the_range_spans_more_than_one_of(self):
        def keys(start, end):
            response = self.client.get(self.url("spending"), {"start_date": start, "end_date": end})
            return [option["key"] for option in response.context["column_options"]]

        self.assertEqual(keys("2026-01-01", "2026-11-03"), ["total", "quarter", "month"])  # this year
        self.assertEqual(keys("2026-08-04", "2026-11-03"), ["total", "quarter", "month"])  # 3 months over Q3/Q4
        self.assertEqual(keys("2026-07-01", "2026-09-30"), ["total", "month"])  # one quarter
        self.assertEqual(keys("2025-11-01", "2026-01-31"), ["total", "year", "quarter", "month"])
        self.assertEqual(keys("2026-05-01", "2026-05-31"), ["total"])  # one month

    def test_one_month_range_shows_no_column_switch(self):
        response = self.client.get(self.url("spending"), {"start_date": "2026-05-01", "end_date": "2026-05-31"})
        self.assertNotContains(response, 'data-testid="spending-columns"')

    def test_a_column_view_the_range_does_not_span_falls_back_to_total(self):
        """The date picker keeps `columns`: By year carried onto This year shows Total."""
        response = self.client.get(
            self.url("spending"), {"start_date": "2026-01-01", "end_date": "2026-11-03", "columns": "year"}
        )
        self.assertFalse(response.context["by_period"])
        self.assertTrue(next(o for o in response.context["column_options"] if o["key"] == "total")["active"])
        self.assertNotContains(response, 'data-testid="period-cell"')

    def test_column_buttons_keep_the_range_and_mark_the_active_one(self):
        response = self.client.get(
            self.url("spending"), {"start_date": "2026-01-01", "end_date": "2026-06-30", "columns": "month"}
        )
        options = {o["key"]: o for o in response.context["column_options"]}
        self.assertTrue(options["month"]["active"])
        self.assertFalse(options["quarter"]["active"])
        self.assertEqual(options["quarter"]["qs"], "start_date=2026-01-01&end_date=2026-06-30&columns=quarter")
        self.assertEqual(options["total"]["qs"], "start_date=2026-01-01&end_date=2026-06-30")

    def test_total_columns_have_no_period_cells(self):
        response = self.client.get(self.url("spending"), {"start_date": "2026-01-01", "end_date": "2026-02-28"})
        self.assertNotContains(response, 'data-testid="period-cell"')

    def test_view_defaults_to_year_to_date(self):
        response = self.client.get(self.url("spending"))
        self.assertEqual(response.context["start_date"], date(date.today().year, 1, 1))
        self.assertEqual(response.context["end_date"], date.today())

    def test_bad_dates_fall_back_to_default(self):
        response = self.client.get(self.url("spending"), {"start_date": "nope", "end_date": "2026-01-01"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["start_date"], date(date.today().year, 1, 1))

    def test_requires_membership(self):
        self.client.logout()
        self.assertNotEqual(self.client.get(self.url("spending")).status_code, 200)


class NetWorthReportTest(ConsolidatedReportsBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.post(date(2025, 12, 20), cls.bank, cls.salary, "1000.00")  # before the range
        cls.post(date(2026, 1, 5), cls.bank, cls.salary, "3000.00")
        cls.post(date(2026, 2, 3), cls.food, cls.card, "300.00")

    def test_start_end_and_change_per_account_and_section(self):
        report = net_worth_report(self.book, date(2026, 1, 1), date(2026, 2, 28))
        assets, liabilities = report["sections"]
        self.assertEqual(
            (assets["start"], assets["end"], assets["change"]), (Decimal("1000"), Decimal("4000"), Decimal("3000"))
        )
        self.assertEqual(liabilities["end"], Decimal("300.00"))
        card_row = liabilities["groups"][0]["rows"][0]
        self.assertEqual((card_row["start"], card_row["change"]), (Decimal("0"), Decimal("300.00")))

        stats = report["stats"]
        self.assertEqual(stats["start_net_worth"], Decimal("1000.00"))
        self.assertEqual(stats["net_worth"], Decimal("3700.00"))
        self.assertEqual(stats["change"], Decimal("2700.00"))
        self.assertEqual(stats["pct_change"], Decimal("270"))
        self.assertEqual([point["net_worth"] for point in report["trend"]], [Decimal("4000.00"), Decimal("3700.00")])

    def test_composition_bands_sum_to_net_worth(self):
        report = net_worth_report(self.book, date(2026, 1, 1), date(2026, 2, 28))
        composition = report["composition_data"]
        by_name = {g["name"]: g for g in composition["groups"]}
        self.assertEqual(by_name["Zq Bank"]["type"], "asset")
        self.assertEqual(by_name["Zq Cards"]["values"], [0.0, -300.0])  # a debt pulls net worth down
        for month, point in enumerate(report["trend"]):
            self.assertAlmostEqual(sum(g["values"][month] for g in composition["groups"]), float(point["net_worth"]))

    def test_composition_keeps_the_sign_of_a_group_that_crosses_zero(self):
        # The card is paid 500 on a 300 balance: 200 in credit, which adds to net worth.
        self.post(date(2026, 3, 2), self.card, self.bank, "500.00")
        composition = net_worth_report(self.book, date(2026, 1, 1), date(2026, 3, 31))["composition_data"]
        card = next(g for g in composition["groups"] if g["name"] == "Zq Cards")
        self.assertEqual(card["values"], [0.0, -300.0, 200.0])

    def test_composition_accounts_are_signed_with_an_opening(self):
        composition = net_worth_report(self.book, date(2026, 1, 1), date(2026, 2, 28))["composition_data"]
        by_id = {a["id"]: a for a in composition["accounts"]}
        checking, visa = by_id[self.bank.pk], by_id[self.card.pk]
        self.assertEqual((checking["type"], checking["group_id"]), ("asset", self.bank_group.pk))
        self.assertEqual((checking["opening"], checking["values"]), (1000.0, [4000.0, 4000.0]))
        self.assertEqual((visa["opening"], visa["values"]), (0.0, [0.0, -300.0]))  # owed: negative
        # Accounts sum to net worth each month, and their openings to the day before the range.
        report = net_worth_report(self.book, date(2026, 1, 1), date(2026, 2, 28))
        for month, point in enumerate(report["trend"]):
            self.assertAlmostEqual(sum(a["values"][month] for a in composition["accounts"]), float(point["net_worth"]))
        self.assertEqual(sum(a["opening"] for a in composition["accounts"]), float(report["stats"]["start_net_worth"]))

    def test_composition_keeps_an_account_that_closes_at_the_range_start(self):
        # Paid off before the range: no balance in it, but its first month still changed from 300 owed.
        self.post(date(2025, 12, 1), self.food, self.card, "300.00")
        self.post(date(2026, 1, 3), self.card, self.bank, "300.00")
        composition = net_worth_report(self.book, date(2026, 1, 1), date(2026, 1, 31))["composition_data"]
        visa = next(a for a in composition["accounts"] if a["id"] == self.card.pk)
        self.assertEqual((visa["opening"], visa["values"]), (-300.0, [0.0]))

    def test_account_choices_list_every_account_whatever_the_selection(self):
        report = net_worth_report(
            self.book, date(2026, 1, 1), date(2026, 2, 28), AccountSelection.from_ids(hide=[self.card.pk])
        )
        self.assertEqual(
            [(c["id"], c["group_id"], c["type"]) for c in report["account_choices"]],
            [(self.bank.pk, self.bank_group.pk, "asset"), (self.card.pk, self.card_group.pk, "liability")],
        )
        self.assertEqual(report["selected_account_ids"], [self.bank.pk])

    def test_a_selection_narrows_every_figure(self):
        # Without the card: what you own alone.
        report = net_worth_report(
            self.book, date(2026, 1, 1), date(2026, 2, 28), AccountSelection.from_ids(hide=[self.card.pk])
        )
        assets, liabilities = report["sections"]
        self.assertEqual(liabilities["groups"], [])
        self.assertEqual(assets["end"], Decimal("4000.00"))
        stats = report["stats"]
        self.assertEqual((stats["net_worth"], stats["start_net_worth"]), (Decimal("4000.00"), Decimal("1000.00")))
        self.assertEqual((stats["liabilities"], stats["debt_ratio"]), (Decimal("0"), Decimal("0")))
        self.assertEqual([p["net_worth"] for p in report["trend"]], [Decimal("4000.00"), Decimal("4000.00")])
        composition = report["composition_data"]
        self.assertEqual([g["name"] for g in composition["groups"]], ["Zq Bank"])
        self.assertEqual([a["id"] for a in composition["accounts"]], [self.bank.pk])

        # Only the card: what you owe alone.
        report = net_worth_report(
            self.book, date(2026, 1, 1), date(2026, 2, 28), AccountSelection.from_ids(accounts=[self.card.pk])
        )
        self.assertEqual(report["stats"]["net_worth"], Decimal("-300.00"))
        self.assertEqual(report["sections"][0]["groups"], [])
        self.assertEqual([p["liabilities"] for p in report["trend"]], [Decimal("0"), Decimal("300.00")])

    def test_positions_do_not_move_with_the_selection(self):
        house_group = AccountGroup.objects.create(book=self.book, name="Zq Property", account_type=ACCOUNT_TYPE_ASSET)
        house = Account.objects.create(book=self.book, name="Zq House", account_group=house_group)
        savings = Account.objects.create(book=self.book, name="Zq Savings", account_group=self.bank_group)
        self.post(date(2026, 1, 2), house, self.salary, "90000.00")
        self.post(date(2026, 1, 3), savings, self.salary, "50.00")

        def positions(selection):
            composition = net_worth_report(self.book, date(2026, 1, 1), date(2026, 2, 28), selection)[
                "composition_data"
            ]
            bands = {g["name"]: g["position"] for g in composition["groups"]}
            accounts = {a["name"]: a["position"] for a in composition["accounts"]}
            return bands, accounts

        bands, accounts = positions(AccountSelection())
        self.assertEqual(bands, {"Zq Property": 0, "Zq Bank": 1, "Zq Cards": 0})
        self.assertEqual((accounts["Zq Checking"], accounts["Zq Savings"]), (0, 1))
        # Without the house the bank keeps its place, so its colour.
        bands, accounts = positions(AccountSelection.from_ids(hide=[house.pk, self.bank.pk]))
        self.assertEqual(bands, {"Zq Bank": 1, "Zq Cards": 0})
        self.assertEqual(accounts["Zq Savings"], 1)

    def test_selection_params(self):
        self.assertEqual(AccountSelection.from_params({"hide": "6,2"}).query(), {"hide": "2,6"})
        self.assertEqual(AccountSelection.from_params({"accounts": "3"}).query(), {"accounts": "3"})
        everything = AccountSelection.from_params({"hide": "house"})  # malformed: counts everything
        self.assertTrue(everything.counts_everything)
        self.assertIn(99, everything)
        self.assertNotIn(6, AccountSelection.from_params({"hide": "6"}))

    def test_page_counts_the_selection(self):
        response = self.client.get(
            self.url("net_worth"), {"start_month": "2026-01", "end_month": "2026-02", "hide": str(self.card.pk)}
        )
        self.assertContains(response, 'id="net-worth-account-picker"')
        self.assertContains(response, 'data-testid="net-worth-filtered"')
        self.assertEqual(response.context["stats"]["net_worth"], Decimal("4000.00"))
        self.assertNotContains(response, "Zq Visa</a>")  # the balance sheet drops it
        self.assertContains(response, f"hide={self.card.pk}")  # the CSV export link keeps it

        response = self.client.get(self.url("net_worth"), {"start_month": "2026-01", "end_month": "2026-02"})
        self.assertNotContains(response, 'data-testid="net-worth-filtered"')

    def test_export_narrowed_to_the_selection(self):
        response = self.client.get(
            self.url("export_balance_sheet"), {"as_of_date": "2026-02-28", "hide": str(self.card.pk)}
        )
        body = response.content.decode()
        self.assertIn("Selected accounts only", body)
        self.assertNotIn("Zq Visa", body)
        self.assertNotIn("EQUITY", body)
        self.assertIn(",Net Worth,4000.00", body)

        body = self.client.get(self.url("export_balance_sheet"), {"as_of_date": "2026-02-28"}).content.decode()
        self.assertIn("Zq Visa", body)
        self.assertIn("EQUITY", body)

    def test_composition_folds_a_long_tail(self):
        from .consolidated import _fold_side

        series = [{"id": i, "name": f"G{i}", "values": [float(i)]} for i in range(1, 8)]
        folded = _fold_side(series, 5, "Other")
        self.assertEqual([g["name"] for g in folded], ["G7", "G6", "G5", "G4", "Other"])
        self.assertEqual(folded[-1]["values"], [6.0])  # 1 + 2 + 3
        self.assertEqual((folded[0]["group_ids"], folded[-1]["group_ids"]), ([7], [3, 2, 1]))

    def test_end_matches_the_balance_sheet(self):
        from .services import ReportService

        report = net_worth_report(self.book, date(2026, 1, 1), date(2026, 2, 28))
        sheet = ReportService(self.book).get_balance_sheet_data(date(2026, 2, 28))
        self.assertEqual(report["stats"]["net_worth"], sheet["net_worth"])
        self.assertEqual(report["stats"]["assets"], sheet["total_assets"])

    def test_view_caps_range_at_today(self):
        response = self.client.get(self.url("net_worth"), {"start_month": "2026-01", "end_month": "2099-12"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["end_date"], date.today())
        self.assertContains(response, "Zq Visa")

    def test_requires_membership(self):
        self.client.logout()
        self.assertNotEqual(self.client.get(self.url("net_worth")).status_code, 200)


class PlanFixture(ConsolidatedReportsBase):
    """June 2026: Food over this month's budget but covered by May's rollover, Rent overspent, one goal."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        may, june = date(2026, 5, 1), date(2026, 6, 1)
        set_budget(cls.book, cls.food, may, Decimal("400"))
        set_budget(cls.book, cls.food, june, Decimal("400"))
        set_budget(cls.book, cls.rent, june, Decimal("1000"))
        set_budget(cls.book, cls.salary, june, Decimal("3000"))
        cls.post(date(2026, 5, 10), cls.food, cls.bank, "100.00")  # 300 rolls into June
        cls.post(date(2026, 6, 10), cls.food, cls.bank, "600.00")  # over June's 400, covered by rollover
        cls.post(date(2026, 6, 11), cls.rent, cls.bank, "1100.00")  # overspent
        cls.post(date(2026, 6, 1), cls.bank, cls.salary, "2500.00")
        cls.goal = Goal.objects.create(
            book=cls.book, name="Zq Car", target_amount=Decimal("1200"), target_date=date(2026, 11, 30)
        )
        set_goal_allocation(cls.book, cls.goal, may, Decimal("200"))
        set_goal_allocation(cls.book, cls.goal, june, Decimal("100"))


class BudgetPageProgressBarTest(PlanFixture):
    """The per-category bars moved from the report onto the budget page itself."""

    def rows(self):
        response = self.client.get(reverse("budget:budget_home", args=self.book.url_args), {"month": "2026-06-01"})
        self.assertEqual(response.status_code, 200)
        return {
            row["category"].name: row
            for section in response.context["sections"]
            for group in section["groups"]
            for row in group["rows"]
        }, response

    def test_expense_bar_counts_the_rollover(self):
        rows, response = self.rows()
        food = rows["Zq Food"]["meter"]
        self.assertEqual(food["width"], 86)  # 600 of 400 budgeted + 300 rolled in
        self.assertFalse(food["over"])  # over this month's budget, but nothing is wrong
        self.assertContains(response, 'data-testid="budget-meter"')

    def test_overspent_bar_is_full_and_red(self):
        rent = self.rows()[0]["Zq Rent"]["meter"]
        self.assertEqual((rent["width"], rent["over"], rent["label"]), (100, True, "110%"))

    def test_income_bar_is_received_of_expected(self):
        salary = self.rows()[0]["Zq Salary"]["meter"]
        self.assertEqual((salary["width"], salary["income"], salary["over"]), (83, True, False))

    def test_unbudgeted_category_shows_no_percentage(self):
        from apps.budget.figures import meter as budget_meter

        meter = budget_meter("expense", Decimal("0"), Decimal("40"), Decimal("-40"))
        self.assertEqual((meter["label"], meter["width"], meter["over"]), ("—", 100, True))
        self.assertEqual(budget_meter("expense", Decimal("0"), Decimal("0"), Decimal("0"))["width"], 0)

    def test_autosave_returns_the_new_bar(self):
        import json

        response = self.client.post(
            reverse("budget:api_amount", args=self.book.url_args),
            data=json.dumps({"category_id": self.rent.pk, "month": "2026-06", "amount": "2200"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        rows = [
            row
            for section in response.json()["figures"]["sections"]
            for group in section["groups"]
            for row in group["rows"]
        ]
        meter = next(row["meter"] for row in rows if row["category_id"] == self.rent.pk)
        self.assertEqual((meter["width"], meter["label"], meter["over"]), (50, "50%", False))


class ReturnToLabelTest(ConsolidatedReportsBase):
    def test_account_page_links_back_to_the_report(self):
        report_path = self.url("spending") + "?start_date=2026-01-01&end_date=2026-01-31"
        detail = reverse("accounts:account_detail", args=[*self.book.url_args, self.rent.pk])
        response = self.client.get(detail, {"return_to": report_path})
        self.assertContains(response, "Back to Income &amp; Spending")
