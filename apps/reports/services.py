from datetime import date, timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils.formats import date_format

from apps.accounts.models import (
    ACCOUNT_TYPE_ASSET,
    ACCOUNT_TYPE_EQUITY,
    ACCOUNT_TYPE_EXPENSE,
    ACCOUNT_TYPE_INCOME,
    ACCOUNT_TYPE_LIABILITY,
)
from apps.journal.models import JournalEntry, JournalLine, counted_entries
from apps.utils.months import add_months


class ReportService:
    """
    Service class for generating financial reports from journal data.
    """

    def __init__(self, book):
        self.book = book

    def get_income_statement_data(self, start_date, end_date, period=None, hide_groups=(), hide_accounts=()):
        """
        Calculate income statement data (Income vs Expenses) for the given date range.

        When period is "month", "quarter", or "year", every item/group/total also carries
        a per-period breakdown aligned with the returned 'periods' list (first day of each
        period in the range), with matching human-readable 'period_labels'.

        `hide_groups` / `hide_accounts` are ids of income and expense groups and
        accounts to leave out: of the rows and of every total and net. Goal
        spending is not filtered.

        Returns:
            dict: {
                'income': [{'account': Account, 'amount': Decimal[, 'per_period': [Decimal, ...]]}, ...],
                'expenses': [{'account': Account, 'amount': Decimal[, 'per_period': [...]]}, ...],
                'income_groups': [{'group': AccountGroup, 'accounts': [...], 'subtotal': Decimal
                                   [, 'per_period': [...]]}, ...],
                'expense_groups': [...same shape...],
                'periods': [date, ...] (empty unless period given),
                'period_labels': [str, ...] (empty unless period given),
                'total_income': Decimal,
                'total_expenses': Decimal,
                'net_profit': Decimal,
                'total_income_per_period': [Decimal, ...] (empty unless period given),
                'total_expenses_per_period': [...],
                'net_profit_per_period': [...],
                'goal_spending': {'items': [...same item shape...], 'total': Decimal,
                                  'per_period': [...]},
                'net_after_goal_spending': Decimal,
                'net_after_goal_spending_per_period': [...],
            }

        `net_profit` is the operating net (income − expenses), the figure the
        savings rate uses. Goal spending -- lines on a goal's account -- is its
        own section below it, like capital spending: a real outflow, but planned
        and paid from money set aside (docs/goals-envelopes-plan.md §4.5). Plain
        equity accounts (opening balances) are not goal spending.
        """
        # Get all journal lines in the date range (voided entries don't count)
        journal_lines = (
            JournalLine.objects.filter(
                book=self.book,
                journal_entry__entry_date__range=(start_date, end_date),
            )
            .filter(counted_entries("journal_entry__"))
            .select_related("account", "account__account_group", "journal_entry")
        )

        periods = self._period_range(start_date, end_date, period) if period else []
        goal_account_ids = self.goal_account_ids()

        income_data = []
        expense_data = []
        goal_data = []
        total_income = Decimal("0")
        total_expenses = Decimal("0")

        # Group by account and calculate balances
        account_balances = {}
        account_periodic = {}  # account -> {period start date: Decimal}

        for line in journal_lines:
            account = line.account
            account_type = account.account_group.account_type

            if account_type in (ACCOUNT_TYPE_INCOME, ACCOUNT_TYPE_EXPENSE) and (
                account.pk in hide_accounts or account.account_group_id in hide_groups
            ):
                continue

            # Calculate the net impact of this journal line
            # For income: credits increase income
            # For expenses: debits increase expenses
            if account_type == ACCOUNT_TYPE_INCOME:
                amount = line.cr_amount - line.dr_amount
            elif account_type == ACCOUNT_TYPE_EXPENSE or account.pk in goal_account_ids:
                amount = line.dr_amount - line.cr_amount
            else:
                continue  # Skip balance-sheet accounts

            if account not in account_balances:
                account_balances[account] = Decimal("0")
            account_balances[account] += amount

            if period:
                bucket = self._period_start(line.journal_entry.entry_date, period)
                per_period = account_periodic.setdefault(account, {})
                per_period[bucket] = per_period.get(bucket, Decimal("0")) + amount

        # Sort accounts and build result data
        for account, amount in account_balances.items():
            if amount != 0:  # Only include accounts with activity
                item = {"account": account, "amount": amount}
                if period:
                    per_period = account_periodic.get(account, {})
                    item["per_period"] = [per_period.get(bucket, Decimal("0")) for bucket in periods]
                account_type = account.account_group.account_type
                if account_type == ACCOUNT_TYPE_INCOME:
                    income_data.append(item)
                    total_income += amount
                elif account_type == ACCOUNT_TYPE_EXPENSE:
                    expense_data.append(item)
                    total_expenses += amount
                else:
                    goal_data.append(item)

        # Sort by the user's chart-of-accounts order
        income_data.sort(key=lambda x: (x["account"].sort_order, x["account"].name))
        expense_data.sort(key=lambda x: (x["account"].sort_order, x["account"].name))
        goal_data.sort(key=lambda x: (x["account"].sort_order, x["account"].name))
        total_goal_spending = sum((item["amount"] for item in goal_data), Decimal("0"))
        goal_spending_per_period = self._sum_periods(goal_data, len(periods)) if period else []

        net_profit = total_income - total_expenses

        total_income_per_period = self._sum_periods(income_data, len(periods)) if period else []
        total_expenses_per_period = self._sum_periods(expense_data, len(periods)) if period else []
        net_profit_per_period = [
            inc - exp for inc, exp in zip(total_income_per_period, total_expenses_per_period, strict=True)
        ]

        return {
            "income": income_data,
            "expenses": expense_data,
            "income_groups": self._group_by_account_group(income_data, len(periods) if period else None),
            "expense_groups": self._group_by_account_group(expense_data, len(periods) if period else None),
            "periods": periods,
            "period_labels": [self._period_label(bucket, period) for bucket in periods],
            "total_income": total_income,
            "total_expenses": total_expenses,
            "net_profit": net_profit,
            "total_income_per_period": total_income_per_period,
            "total_expenses_per_period": total_expenses_per_period,
            "net_profit_per_period": net_profit_per_period,
            "goal_spending": {
                "items": goal_data,
                "total": total_goal_spending,
                "per_period": goal_spending_per_period,
            },
            "net_after_goal_spending": net_profit - total_goal_spending,
            "net_after_goal_spending_per_period": [
                net - goal for net, goal in zip(net_profit_per_period, goal_spending_per_period, strict=True)
            ],
        }

    def goal_account_ids(self):
        """Accounts a `Goal` points at. Never inferred from the type: the equity type is stored as "goal"."""
        from apps.accounts.models import Account

        return set(Account.objects.filter(book=self.book, goal__isnull=False).values_list("pk", flat=True))

    @staticmethod
    def _period_start(day, period):
        """First day of the month/quarter/year containing the given date."""
        if period == "year":
            return date(day.year, 1, 1)
        if period == "quarter":
            return date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)
        return day.replace(day=1)

    @classmethod
    def _period_range(cls, start_date, end_date, period):
        """Return the first day of each month/quarter/year between the dates, inclusive."""
        step_months = {"month": 1, "quarter": 3, "year": 12}[period]
        periods = []
        current = cls._period_start(start_date, period)
        while current <= end_date:
            periods.append(current)
            month = current.month + step_months
            year = current.year + (month - 1) // 12
            month = (month - 1) % 12 + 1
            current = date(year, month, 1)
        return periods

    @staticmethod
    def _period_label(bucket, period):
        """Human-readable column label for a period start date."""
        if period == "year":
            return str(bucket.year)
        if period == "quarter":
            return f"Q{(bucket.month - 1) // 3 + 1} {bucket.year}"
        return date_format(bucket, "M Y")

    @staticmethod
    def _sum_periods(items, num_periods):
        """Element-wise sum of the 'per_period' lists across items."""
        totals = [Decimal("0")] * num_periods
        for item in items:
            for i, amount in enumerate(item["per_period"]):
                totals[i] += amount
        return totals

    @classmethod
    def _group_by_account_group(cls, items, num_periods=None):
        """
        Group [{'account': Account, 'amount': Decimal}, ...] by the account's group.

        Returns:
            list: [{'group': AccountGroup, 'accounts': [items...], 'subtotal': Decimal}, ...]
            sorted by the group's manual sort order, then name (items keep their
            incoming order within each group).
            When num_periods is given, each group also gets a 'per_period' element-wise
            subtotal of its accounts' 'per_period' lists.
        """
        groups = {}
        for item in items:
            group = item["account"].account_group
            if group.pk not in groups:
                groups[group.pk] = {"group": group, "accounts": [], "subtotal": Decimal("0")}
            groups[group.pk]["accounts"].append(item)
            groups[group.pk]["subtotal"] += item["amount"]
        result = sorted(groups.values(), key=lambda g: (g["group"].sort_order, g["group"].name))
        if num_periods is not None:
            for group_data in result:
                group_data["per_period"] = cls._sum_periods(group_data["accounts"], num_periods)
        return result

    def get_balance_sheet_data(self, as_of_date):
        """
        Calculate balance sheet data (Assets, Liabilities, Equity) as of the given date.

        Returns:
            dict: {
                'assets': [{'account': Account, 'amount': Decimal}, ...],
                'liabilities': [{'account': Account, 'amount': Decimal}, ...],
                'equity': [{'account': Account, 'amount': Decimal}, ...],
                'asset_groups': [{'group': AccountGroup, 'accounts': [...], 'subtotal': Decimal}, ...],
                'liability_groups': [...same shape...],
                'equity_groups': [...same shape...],
                'total_assets': Decimal,
                'total_liabilities': Decimal,
                'total_equity': Decimal,
                'net_worth': Decimal
            }
        """
        # Get all journal lines up to as_of_date (voided entries don't count)
        journal_lines = (
            JournalLine.objects.filter(
                book=self.book,
                journal_entry__entry_date__lte=as_of_date,
            )
            .filter(counted_entries("journal_entry__"))
            .select_related("account", "account__account_group")
        )

        # Goal accounts are left out: spending from a goal is reported on the
        # income statement, not here. Plain equity (opening balances) stays.
        goal_account_ids = self.goal_account_ids()

        asset_data = []
        liability_data = []
        equity_data = []
        total_assets = Decimal("0")
        total_liabilities = Decimal("0")
        total_equity = Decimal("0")

        # Group by account and calculate balances
        account_balances = {}

        for line in journal_lines:
            account = line.account
            account_type = account.account_group.account_type
            if account.pk in goal_account_ids:
                continue

            # Calculate account balance based on account type
            # Assets: debit balances are positive (dr - cr)
            # Liabilities/Equity: credit balances are positive (cr - dr)
            if account_type in [ACCOUNT_TYPE_ASSET]:
                amount = line.dr_amount - line.cr_amount
            elif account_type in [ACCOUNT_TYPE_LIABILITY, ACCOUNT_TYPE_EQUITY]:
                amount = line.cr_amount - line.dr_amount
            else:
                continue  # Skip other account types

            if account not in account_balances:
                account_balances[account] = Decimal("0")
            account_balances[account] += amount

        # Sort accounts and build result data
        for account, amount in account_balances.items():
            if amount != 0:  # Only include accounts with balances
                account_type = account.account_group.account_type
                if account_type == ACCOUNT_TYPE_ASSET:
                    asset_data.append({"account": account, "amount": amount})
                    total_assets += amount
                elif account_type == ACCOUNT_TYPE_LIABILITY:
                    liability_data.append({"account": account, "amount": amount})
                    total_liabilities += amount
                elif account_type == ACCOUNT_TYPE_EQUITY:
                    equity_data.append({"account": account, "amount": amount})
                    total_equity += amount

        # Sort by the user's chart-of-accounts order
        asset_data.sort(key=lambda x: (x["account"].sort_order, x["account"].name))
        liability_data.sort(key=lambda x: (x["account"].sort_order, x["account"].name))
        equity_data.sort(key=lambda x: (x["account"].sort_order, x["account"].name))

        net_worth = total_assets - total_liabilities

        return {
            "assets": asset_data,
            "liabilities": liability_data,
            "equity": equity_data,
            "asset_groups": self._group_by_account_group(asset_data),
            "liability_groups": self._group_by_account_group(liability_data),
            "equity_groups": self._group_by_account_group(equity_data),
            "total_assets": total_assets,
            "total_liabilities": total_liabilities,
            "total_equity": total_equity,
            "net_worth": net_worth,
        }

    def get_balance_composition_data(self, start_date, end_date):
        """
        Month-end running balances per account and per account group for asset and
        liability accounts (Decimal), for the Net Worth report's trend and chart.

        Returns:
            dict: {
                'labels': ['YYYY-MM-DD' month-end isoformat, ...],
                'asset_groups': [{'id': int, 'name': str, 'values': [Decimal, ...]}, ...],
                'liability_groups': [{'id': int, 'name': str, 'values': [Decimal, ...]}, ...],
                'accounts': [{'id', 'name', 'group_id', 'group_name', 'type', 'opening', 'values'}, ...],
            }
            Liabilities are amounts owed (credit balances), positive. Groups are sorted by
            final balance (largest first); groups with no balance in any month are dropped.
            Accounts are in chart-of-accounts order (assets first) and kept when they have a
            balance in any month or the day before the range (`opening`), so each month's
            change, the first month's included, can be read off them.
        """
        from django.db.models import F, Sum
        from django.db.models.functions import TruncMonth

        monthly_deltas = (
            JournalLine.objects.filter(
                book=self.book,
                journal_entry__entry_date__lte=end_date,
                account__account_group__account_type__in=[ACCOUNT_TYPE_ASSET, ACCOUNT_TYPE_LIABILITY],
            )
            .filter(counted_entries("journal_entry__"))
            .annotate(month=TruncMonth("journal_entry__entry_date"))
            .values(
                "month",
                "account_id",
                "account__name",
                "account__sort_order",
                "account__account_group_id",
                "account__account_group__name",
                "account__account_group__sort_order",
                "account__account_group__account_type",
            )
            .annotate(delta=Sum(F("dr_amount") - F("cr_amount")))
        )

        accounts = {}  # account id -> {'id', 'name', 'group_id', 'group_name', 'type', 'sort', 'deltas'}
        for row in monthly_deltas:
            month = row["month"].date() if hasattr(row["month"], "date") else row["month"]
            account_type = row["account__account_group__account_type"]
            account = accounts.setdefault(
                row["account_id"],
                {
                    "id": row["account_id"],
                    "name": row["account__name"],
                    "group_id": row["account__account_group_id"],
                    "group_name": row["account__account_group__name"],
                    "type": account_type,
                    "sort": (
                        account_type != ACCOUNT_TYPE_ASSET,
                        row["account__account_group__sort_order"],
                        row["account__account_group__name"],
                        row["account__sort_order"],
                        row["account__name"],
                    ),
                    "deltas": {},
                },
            )
            # Assets carry debit balances (dr - cr); liabilities credit balances (cr - dr)
            sign = 1 if account_type == ACCOUNT_TYPE_ASSET else -1
            account["deltas"][month] = account["deltas"].get(month, Decimal("0")) + sign * row["delta"]

        # Month axis
        months = []
        current = start_date.replace(day=1)
        while current <= end_date:
            month_end = (current + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            months.append((current, min(month_end, end_date)))
            current = (current + timedelta(days=32)).replace(day=1)

        first_month = start_date.replace(day=1)
        account_series = []
        groups = {}  # group id -> {'name', 'type', 'values': [Decimal, ...]}
        for account in sorted(accounts.values(), key=lambda a: a["sort"]):
            opening = sum((amount for month, amount in account["deltas"].items() if month < first_month), Decimal("0"))
            running = opening
            values = []
            for month_start, _month_end in months:
                running += account["deltas"].get(month_start, Decimal("0"))
                values.append(running)
            if not opening and not any(values):
                continue
            group = groups.setdefault(
                account["group_id"],
                {"name": account["group_name"], "type": account["type"], "values": [Decimal("0")] * len(months)},
            )
            group["values"] = [total + value for total, value in zip(group["values"], values, strict=True)]
            account_series.append(
                {
                    "id": account["id"],
                    "name": account["name"],
                    "group_id": account["group_id"],
                    "group_name": account["group_name"],
                    "type": account["type"],
                    "opening": opening,
                    "values": values,
                }
            )

        asset_series = []
        liability_series = []
        for group_id, group in groups.items():
            if not any(group["values"]):
                continue
            target = asset_series if group["type"] == ACCOUNT_TYPE_ASSET else liability_series
            target.append({"id": group_id, "name": group["name"], "values": group["values"]})

        for series in (asset_series, liability_series):
            series.sort(key=lambda s: s["values"][-1], reverse=True)

        return {
            "labels": [month_end.isoformat() for _start, month_end in months],
            "asset_groups": asset_series,
            "liability_groups": liability_series,
            "accounts": account_series,
        }

    def get_budget_vs_actual_chart_data(self, account, start_date, end_date):
        """
        Per-month Budgeted vs Actual (plus rolling Available) chart data for an
        income/expense account, chart-ready floats. None for other account types.

        Available follows the budget page's rollover semantics (BudgetService):
        expense: Budget - Actual + previous Available; income: Actual - Budget +
        previous Available — accumulated from the account's first budget or
        activity month, which may predate the displayed range.

        Returns:
            dict | None: {
                'labels': ['Jan 2026', ...], 'months': [date, ...],  # first of each month
                'budgeted': [float, ...], 'actual': [float, ...], 'available': [float, ...],
                'account_type': 'income' | 'expense',
            }
        """
        from django.db.models import F, Sum
        from django.db.models.functions import TruncMonth

        from apps.budget import ledger as budget_ledger

        kind = self.budget_chart_kind(account)
        if kind is None:
            return None
        if kind == "goal":
            return self._goal_chart_data(account, start_date, end_date)
        account_type = kind

        months = self._period_range(start_date, end_date, "month")
        if not months:
            return None
        month_after_last = (months[-1] + timedelta(days=32)).replace(day=1)

        # Available accumulates from the account's first budget/activity month.
        first_budget_month = budget_ledger.first_category_budget_month(self.book, [account.pk])
        first_activity_date = (
            JournalLine.objects.filter(book=self.book, account=account)
            .filter(counted_entries("journal_entry__"))
            .order_by("journal_entry__entry_date")
            .values_list("journal_entry__entry_date", flat=True)
            .first()
        )
        candidates = [months[0]]
        if first_budget_month:
            candidates.append(first_budget_month)
        if first_activity_date:
            candidates.append(first_activity_date.replace(day=1))
        first_month = min(candidates)

        budgets = {
            month: amount
            for (month, _category), amount in budget_ledger.budgeted_by_month_category(
                self.book, first_month, months[-1], [account.pk]
            ).items()
        }

        if account_type == ACCOUNT_TYPE_INCOME:
            signed_amount = F("cr_amount") - F("dr_amount")
        else:
            signed_amount = F("dr_amount") - F("cr_amount")
        actuals = {
            row["month"]: row["total"]
            for row in (
                JournalLine.objects.filter(
                    book=self.book,
                    account=account,
                    journal_entry__entry_date__gte=first_month,
                    journal_entry__entry_date__lt=month_after_last,
                )
                .filter(counted_entries("journal_entry__"))
                .annotate(month=TruncMonth("journal_entry__entry_date"))
                .values("month")
                .annotate(total=Sum(signed_amount))
            )
        }

        displayed = set(months)
        budgeted_series, actual_series, available_series = [], [], []
        available = Decimal("0")
        current = first_month
        while current < month_after_last:
            budgeted = budgets.get(current, Decimal("0"))
            actual = actuals.get(current, Decimal("0"))
            if account_type == ACCOUNT_TYPE_INCOME:
                available = actual - budgeted + available
            else:
                available = budgeted - actual + available
            if current in displayed:
                budgeted_series.append(float(budgeted))
                actual_series.append(float(actual))
                available_series.append(float(available))
            current = add_months(current, 1)

        return {
            "labels": [self._period_label(bucket, "month") for bucket in months],
            "months": months,
            "budgeted": budgeted_series,
            "actual": actual_series,
            "available": available_series,
            "account_type": account_type,
        }

    def budget_chart_kind(self, account):
        """
        Which budget chart an account's activity page draws: "goal" (Allocated vs
        Spent), "income" or "expense" (Budget vs Actual), or None for none.
        """
        if account.pk in self.goal_account_ids():
            return "goal"
        account_type = account.account_group.account_type
        if account_type not in (ACCOUNT_TYPE_INCOME, ACCOUNT_TYPE_EXPENSE):
            return None
        # Income isn't budgeted in a book that counts money only once it lands.
        if account_type == ACCOUNT_TYPE_INCOME and not self.book.budget_future_income:
            return None
        return account_type

    def _goal_chart_data(self, account, start_date, end_date):
        """
        Allocated vs Spent per month for a goal account, with the running Left
        line (allocated − spent, all time up to each month). Same shape as the
        budget chart, so the same chart draws it.
        """
        from apps.budget.models import Goal
        from apps.budget.services import goal_monthly

        months = self._period_range(start_date, end_date, "month")
        if not months:
            return None
        month_after_last = (months[-1] + timedelta(days=32)).replace(day=1)

        goal = Goal.objects.filter(book=self.book, account=account).first()
        monthly = goal_monthly(self.book, [goal], end=month_after_last)[goal.pk] if goal else {}
        allocated = {m: v["saved"] for m, v in monthly.items()}
        spent = {m: v["spent"] for m, v in monthly.items()}

        first_month = min([months[0], *allocated, *spent])
        displayed = set(months)
        allocated_series, spent_series, left_series = [], [], []
        left = Decimal("0")
        current = first_month
        while current < month_after_last:
            month_allocated = allocated.get(current, Decimal("0"))
            month_spent = spent.get(current, Decimal("0"))
            left += month_allocated - month_spent
            if current in displayed:
                allocated_series.append(float(month_allocated))
                spent_series.append(float(month_spent))
                left_series.append(float(left))
            current = add_months(current, 1)

        return {
            "labels": [self._period_label(bucket, "month") for bucket in months],
            "months": months,
            "budgeted": allocated_series,
            "actual": spent_series,
            "available": left_series,
            "account_type": "goal",
            "title": "Allocated vs Spent",
            "series_labels": {"budgeted": "Allocated", "actual": "Spent", "available": "Left"},
        }

    @staticmethod
    def build_balance_chart_data(report_data, start_date, end_date):
        """
        Chart-ready floats for the balance-over-time chart on an account activity
        page: the starting balance plus the end-of-day balance for each day with
        activity (the chart steps between them). None for income/expense accounts.
        """
        if not report_data["is_balance_account"]:
            return None
        day_balances = {}
        for transaction in report_data["transactions"]:
            day_balances[transaction["date"].isoformat()] = float(transaction["balance"])
        return {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "starting_balance": float(report_data["starting_balance"]),
            "ending_balance": float(report_data["ending_balance"]),
            "points": [{"date": day, "balance": balance} for day, balance in day_balances.items()],
        }

    def get_account_activity(self, account, start_date=None, end_date=None):
        """
        Get detailed activity for a specific account within a date range.

        Returns:
            dict: {
                'account': Account,
                'transactions': [{
                    'date': date, 'payee': str, 'payee_url': str, 'memo': str, 'amount': Decimal, 'source': str,
                    'contra_accounts': [{'name': str, 'url': str}, ...],
                    'entry_id': int, 'editable': bool,  # editable: a transaction, not a budget entry
                    'balance': Decimal,  # running balance, balance-type accounts only
                }, ...],
                'total': Decimal,
                'is_balance_account': bool,
                'starting_balance': Decimal | None,  # balance-type accounts only
                'ending_balance': Decimal | None,
            }

        For asset/liability/equity accounts the amounts are signed so that positive
        means the account's balance-sheet balance increased (assets: dr - cr,
        liabilities/equity: cr - dr), a starting balance is computed from all
        activity before start_date, and each transaction carries a running balance.
        """
        from django.db.models import F, Sum

        # Build the queryset (voided entries don't count)
        queryset = (
            JournalLine.objects.filter(
                book=self.book,
                account=account,
            )
            .filter(counted_entries("journal_entry__"))
            .select_related("journal_entry", "journal_entry__payee")
            .prefetch_related("journal_entry__lines__account__account_group")
        )

        # Apply date filter if provided
        if start_date and end_date:
            queryset = queryset.filter(journal_entry__entry_date__range=(start_date, end_date))

        # Determine account type for sign logic. A goal account is read like an
        # expense (period totals of what was spent from it), not as a balance.
        account_type = account.account_group.account_type
        is_goal = account.pk in self.goal_account_ids()
        is_balance_account = not is_goal and account_type in (
            ACCOUNT_TYPE_ASSET,
            ACCOUNT_TYPE_LIABILITY,
            ACCOUNT_TYPE_EQUITY,
        )

        # Annotate signed amount based on account type
        if is_goal:
            signed_amount = F("dr_amount") - F("cr_amount")
        elif account_type == ACCOUNT_TYPE_INCOME:
            # Income: credits increase income
            signed_amount = F("cr_amount") - F("dr_amount")
        elif account_type == ACCOUNT_TYPE_EXPENSE:
            # Expenses: debits increase expenses
            signed_amount = F("dr_amount") - F("cr_amount")
        elif account_type == ACCOUNT_TYPE_ASSET:
            # Assets: debit balances are positive
            signed_amount = F("dr_amount") - F("cr_amount")
        else:
            # Liabilities/Equity: credit balances are positive (matches the balance sheet)
            signed_amount = F("cr_amount") - F("dr_amount")

        transactions = queryset.annotate(signed_amount=signed_amount).order_by(
            "journal_entry__entry_date", "journal_entry_id", "pk"
        )

        # Starting balance: everything before the period, signed the same way
        starting_balance = None
        if is_balance_account:
            starting_balance = Decimal("0")
            if start_date:
                starting_balance = JournalLine.objects.filter(
                    book=self.book,
                    account=account,
                    journal_entry__entry_date__lt=start_date,
                ).filter(counted_entries("journal_entry__")).aggregate(balance=Sum(signed_amount))[
                    "balance"
                ] or Decimal("0")

        # Build transaction list
        transaction_list = []
        total = Decimal("0")
        running_balance = starting_balance

        # Built from the book in hand: get_absolute_url() would load each row's book and team
        url_args = self.book.url_args
        for line in transactions:
            contra_accounts = [
                {
                    "id": contra.account_id,
                    "name": contra.account.name,
                    "url": reverse("accounts:account_detail", args=[*url_args, contra.account_id]),
                }
                for contra in line.journal_entry.lines.all()
                if contra.pk != line.pk
            ]
            transaction = {
                "date": line.journal_entry.entry_date,
                "payee": line.journal_entry.payee.name if line.journal_entry.payee else "",
                "payee_id": line.journal_entry.payee_id,
                "payee_url": (
                    reverse("accounts:payee_detail", args=[*url_args, line.journal_entry.payee_id])
                    if line.journal_entry.payee_id
                    else ""
                ),
                "memo": line.journal_entry.description,
                "amount": line.signed_amount,
                "source": line.journal_entry.get_source_display(),
                "source_code": line.journal_entry.source,
                "contra_accounts": contra_accounts,
                # The account page opens the Transactions edit modal on this entry.
                # Budget entries are not transactions (`transaction_entries`), so not editable.
                "entry_id": line.journal_entry_id,
                "editable": line.journal_entry.source != JournalEntry.SOURCE_BUDGET,
            }
            if is_balance_account:
                running_balance += line.signed_amount
                transaction["balance"] = running_balance
            transaction_list.append(transaction)
            total += line.signed_amount

        return {
            "account": account,
            "transactions": transaction_list,
            "total": total,
            "is_balance_account": is_balance_account,
            "starting_balance": starting_balance,
            "ending_balance": starting_balance + total if is_balance_account else None,
        }

    def get_net_worth_trend_data_by_date_range(self, start_date, end_date):
        """
        Calculate month-end net worth for each month in the given date range, with the
        assets/liabilities breakdown behind each point.

        A single aggregated query buckets asset/liability movement by month; running
        totals then produce each month-end balance (instead of one full balance-sheet
        query per month).

        Returns:
            list: [{'date': date, 'net_worth': Decimal, 'assets': Decimal, 'liabilities': Decimal}, ...]
        """
        from django.db.models import F, Sum
        from django.db.models.functions import TruncMonth

        monthly_deltas = (
            JournalLine.objects.filter(
                book=self.book,
                journal_entry__entry_date__lte=end_date,
                account__account_group__account_type__in=[ACCOUNT_TYPE_ASSET, ACCOUNT_TYPE_LIABILITY],
            )
            .filter(counted_entries("journal_entry__"))
            .annotate(month=TruncMonth("journal_entry__entry_date"))
            .values("month", "account__account_group__account_type")
            .annotate(delta=Sum(F("dr_amount") - F("cr_amount")))
        )

        asset_deltas = {}
        liability_deltas = {}
        for row in monthly_deltas:
            month = row["month"].date() if hasattr(row["month"], "date") else row["month"]
            if row["account__account_group__account_type"] == ACCOUNT_TYPE_ASSET:
                asset_deltas[month] = row["delta"]  # debit balance: dr - cr
            else:
                liability_deltas[month] = -row["delta"]  # credit balance: cr - dr

        # Opening balances from all activity before the first month in range
        first_month = start_date.replace(day=1)
        assets = sum((amount for month, amount in asset_deltas.items() if month < first_month), Decimal("0"))
        liabilities = sum((amount for month, amount in liability_deltas.items() if month < first_month), Decimal("0"))

        trend_data = []
        current = first_month
        while current <= end_date:
            assets += asset_deltas.get(current, Decimal("0"))
            liabilities += liability_deltas.get(current, Decimal("0"))
            month_end = (current + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            trend_data.append(
                {
                    "date": min(month_end, end_date),
                    "net_worth": assets - liabilities,
                    "assets": assets,
                    "liabilities": liabilities,
                }
            )
            current = (current + timedelta(days=32)).replace(day=1)

        return trend_data
