from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import ACCOUNT_TYPE_ASSET, ACCOUNT_TYPE_EXPENSE, ACCOUNT_TYPE_INCOME, Account, AccountGroup
from apps.books.services import create_book
from apps.journal.models import JournalEntry, JournalLine
from apps.teams.models import Team
from apps.teams.roles import ROLE_ADMIN
from apps.users.models import CustomUser

from .filters import COOKIE_NAME, parse_ids

RANGE = {"start_date": "2026-03-01", "end_date": "2026-03-31"}


class SpendingFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = CustomUser.objects.create(username="filter@example.com", email="filter@example.com")
        cls.team = Team.objects.create(name="Filter", slug="filter-team")
        cls.team.members.add(cls.user, through_defaults={"role": ROLE_ADMIN})
        cls.book = create_book(cls.team, "Home")

        def account(name, group_name, account_type):
            group, _ = AccountGroup.objects.get_or_create(
                book=cls.book, name=group_name, defaults={"account_type": account_type}
            )
            return Account.objects.create(book=cls.book, name=name, account_group=group)

        cash = account("Test cash", "Test assets", ACCOUNT_TYPE_ASSET)
        cls.salary = account("Test salary", "Test pay", ACCOUNT_TYPE_INCOME)
        cls.pension = account("Test pension", "Test retirement", ACCOUNT_TYPE_INCOME)
        cls.food = account("Test food", "Test living", ACCOUNT_TYPE_EXPENSE)
        for category, amount, income in ((cls.salary, 1000, True), (cls.pension, 400, True), (cls.food, 300, False)):
            entry = JournalEntry.objects.create(book=cls.book, entry_date=date(2026, 3, 10), description="x")
            debit, credit = (cash, category) if income else (category, cash)
            JournalLine.objects.create(book=cls.book, journal_entry=entry, account=debit, dr_amount=Decimal(amount))
            JournalLine.objects.create(book=cls.book, journal_entry=entry, account=credit, cr_amount=Decimal(amount))

    def setUp(self):
        self.client.force_login(self.user)

    def url(self, name):
        return reverse(f"reports:{name}", args=self.book.url_args)

    def test_parse_ids_ignores_junk(self):
        self.assertEqual(parse_ids("1,x,-2,,3"), {1, 3})

    def test_api_hides_account_from_every_total(self):
        data = self.client.get(self.url("api_spending"), {**RANGE, "hide_accounts": str(self.pension.pk)}).json()
        self.assertEqual(data["income"]["total"], "1000.00")
        self.assertEqual(data["net"], "700.00")
        self.assertEqual([g["name"] for g in data["income"]["groups"]], ["Test pay"])
        self.assertEqual(data["filters"]["hidden_account_ids"], [self.pension.pk])
        names = [a["name"] for g in data["filters"]["groups"] for a in g["accounts"]]
        self.assertIn("Test pension", names)

    def test_api_hides_groups(self):
        hidden = f"{self.pension.account_group_id},{self.food.account_group_id}"
        data = self.client.get(self.url("api_spending"), {**RANGE, "hide_groups": hidden}).json()
        self.assertEqual(data["stats"]["income"], "1000.00")
        self.assertEqual(data["stats"]["expenses"], "0.00")

    def test_page_reads_cookie_and_export_link_carries_it(self):
        self.client.cookies[COOKIE_NAME] = f"|{self.pension.pk}"
        response = self.client.get(self.url("spending"), RANGE)
        self.assertEqual(response.context["stats"]["income"], Decimal("1000"))
        self.assertContains(response, f"hide_accounts={self.pension.pk}")
        self.assertContains(response, 'data-testid="spending-filtered"')

    def test_export_leaves_hidden_out(self):
        response = self.client.get(
            self.url("export_income_statement"), {**RANGE, "hide_accounts": str(self.pension.pk)}
        )
        self.assertNotIn("Test pension", response.content.decode())
        self.assertIn("Total Income,1000.00", response.content.decode())

    def test_non_member_is_refused(self):
        self.client.force_login(CustomUser.objects.create(username="other@example.com"))
        response = self.client.get(self.url("api_spending"), RANGE)
        self.assertIn(response.status_code, (403, 404))
