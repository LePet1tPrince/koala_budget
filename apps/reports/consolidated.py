"""
Data for the two reports beside Monthly Review (docs/reports-consolidation.md):

- spending_report: Income & Spending -- money in/out over a range (Income Statement + Cash Flow)
- net_worth_report: Net Worth -- balances and their change over a range (Balance Sheet + Net Worth Trend)

Each builder returns a plain dict for its template; the views only parse params.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.accounts.models import (
    ACCOUNT_TYPE_ASSET,
    ACCOUNT_TYPE_EXPENSE,
    ACCOUNT_TYPE_INCOME,
    ACCOUNT_TYPE_LIABILITY,
    Account,
)
from apps.utils.months import add_months, months_between

from .services import ReportService

ZERO = Decimal("0")


def bucket_for(start_date, end_date):
    """Chart/column period for a range: monthly up to two years, then quarterly, then yearly."""
    months = months_between(start_date, end_date) + 1
    if months <= 24:
        return "month"
    if months <= 96:
        return "quarter"
    return "year"


# Statement column periods, coarsest first: the order the "By …" buttons appear in.
COLUMN_PERIODS = ("year", "quarter", "month")
COLUMN_LABELS = {
    "year": gettext_lazy("By year"),
    "quarter": gettext_lazy("By quarter"),
    "month": gettext_lazy("By month"),
}


def column_periods(start_date, end_date):
    """
    The periods worth a "By …" column view for a range: those it spans more than one
    of. "This year" gets quarter and month (not year); a range inside one quarter gets
    month only; a range inside one month gets none (Total is all there is).
    """
    return [p for p in COLUMN_PERIODS if len(ReportService._period_range(start_date, end_date, p)) > 1]


# Months per statement column period.
PERIOD_MONTHS = {"month": 1, "quarter": 3, "year": 12}


def period_bounds(periods, period, start_date, end_date):
    """
    `(first, last)` day of each statement column -- the dates an account opens on
    from that column's cell -- clamped to the report's range, so a partial first or
    last month stays partial. `periods` are the columns' first days (the income
    statement's `periods`), `period` their length.
    """
    step = PERIOD_MONTHS[period]
    return [(max(first, start_date), min(add_months(first, step) - timedelta(days=1), end_date)) for first in periods]


def _pct(part, whole):
    return part / whole * 100 if whole else None


# --- A. Income & Spending ---------------------------------------------------------


def spending_filter_options(book):
    """Every income and expense account, under its group, in chart-of-accounts order: what the report can hide."""
    accounts = (
        Account.objects.filter(book=book, account_group__account_type__in=(ACCOUNT_TYPE_INCOME, ACCOUNT_TYPE_EXPENSE))
        .select_related("account_group")
        .order_by("account_group__sort_order", "account_group__name", "account_group_id", "sort_order", "name")
    )
    groups = {}
    for account in accounts:
        group = account.account_group
        entry = groups.setdefault(
            group.pk, {"id": group.pk, "name": group.name, "type": group.account_type, "accounts": []}
        )
        entry["accounts"].append(account)
    return list(groups.values())


def spending_report(book, start_date, end_date, period=None, hide_groups=(), hide_accounts=()):
    """`period` buckets the statement columns and the chart; default `bucket_for` the range."""
    period = period or bucket_for(start_date, end_date)
    data = ReportService(book).get_income_statement_data(
        start_date, end_date, period=period, hide_groups=hide_groups, hide_accounts=hide_accounts
    )
    goal_spending = data["goal_spending"]
    num_months = months_between(start_date, end_date) + 1

    stats = {
        "income": data["total_income"],
        "expenses": data["total_expenses"],
        "goal_spending": goal_spending["total"],
        "net": data["net_profit"],
        "net_after_goals": data["net_after_goal_spending"],
        "savings_rate": _pct(data["net_profit"], data["total_income"]),
        "avg_net": data["net_after_goal_spending"] / num_months,
        "num_months": num_months,
    }

    return {
        "data": data,
        "period": period,
        "stats": stats,
        "filters": {
            "hidden_group_ids": sorted(hide_groups),
            "hidden_account_ids": sorted(hide_accounts),
            "groups": spending_filter_options(book),
        },
        "has_activity": bool(data["income"] or data["expenses"] or goal_spending["items"]),
    }


# --- B. Net Worth -----------------------------------------------------------------


def parse_id_list(value):
    """`"3,14,15"` as [3, 14, 15]; None for anything else, an empty string included."""
    parts = value.split(",") if isinstance(value, str) and value else []
    if not parts or not all(part.strip().isdigit() for part in parts):
        return None
    return [int(part) for part in parts]


@dataclass(frozen=True)
class AccountSelection:
    """
    The asset and liability accounts a Net Worth report counts: every one (the
    default), only `only`, or every one but `hide`. `hide` keeps counting accounts
    that appear later (a new range, a new account); `only` does not.
    """

    only: frozenset | None = None
    hide: frozenset = frozenset()

    @classmethod
    def from_ids(cls, accounts=None, hide=None):
        if accounts is not None:
            return cls(only=frozenset(accounts))
        return cls(hide=frozenset(hide or ()))

    @classmethod
    def from_params(cls, params):
        """`?accounts=1,2` or `?hide=6` from a page's query string; a malformed list counts everything."""
        return cls.from_ids(parse_id_list(params.get("accounts")), parse_id_list(params.get("hide")))

    @property
    def counts_everything(self):
        return self.only is None and not self.hide

    def __contains__(self, account_id):
        return account_id in self.only if self.only is not None else account_id not in self.hide

    def query(self):
        """The query parameters that say this selection again (none for everything)."""
        if self.only is not None:
            return {"accounts": ",".join(str(i) for i in sorted(self.only))}
        if self.hide:
            return {"hide": ",".join(str(i) for i in sorted(self.hide))}
        return {}


EVERY_ACCOUNT = AccountSelection()


def net_worth_report(book, start_date, end_date, selection=EVERY_ACCOUNT):
    """
    Balances at the start and end of the range, per account, group and section, plus
    the month-end trend and composition, all counting only the accounts in
    `selection`. `end_date` should already be capped at today by the caller.
    """
    service = ReportService(book)
    opening = service.get_balance_sheet_data(start_date - timedelta(days=1))
    closing = service.get_balance_sheet_data(end_date)
    data = service.get_balance_composition_data(start_date, end_date)

    def counted(items):
        return [item for item in items if item["account"].pk in selection]

    sections = [
        _balance_section("assets", counted(opening["assets"]), counted(closing["assets"])),
        _balance_section("liabilities", counted(opening["liabilities"]), counted(closing["liabilities"])),
    ]
    assets, liabilities = sections
    start_worth = assets["start"] - liabilities["start"]
    end_worth = assets["end"] - liabilities["end"]
    change = end_worth - start_worth
    trend = _trend(data, selection)

    stats = {
        "net_worth": end_worth,
        "start_net_worth": start_worth,
        "change": change,
        "pct_change": _pct(change, abs(start_worth)),
        "assets": assets["end"],
        "liabilities": liabilities["end"],
        "debt_ratio": _pct(liabilities["end"], assets["end"]),
        "num_months": len(trend),
    }
    choices = [
        {key: account[key] for key in ("id", "name", "group_id", "group_name", "type")} for account in data["accounts"]
    ]
    composition_data = net_worth_composition(data, selection)
    return {
        "sections": sections,
        "trend": trend,
        "stats": stats,
        "composition_data": composition_data if composition_data["groups"] else None,
        "account_choices": choices,
        "selected_account_ids": [choice["id"] for choice in choices if choice["id"] in selection],
    }


def _trend(data, selection):
    """Month-end net worth, assets and liabilities of the selected accounts."""
    trend = []
    for month, label in enumerate(data["labels"]):
        assets = liabilities = ZERO
        for account in data["accounts"]:
            if account["id"] not in selection:
                continue
            if account["type"] == ACCOUNT_TYPE_ASSET:
                assets += account["values"][month]
            else:
                liabilities += account["values"][month]
        trend.append(
            {
                "date": date.fromisoformat(label),
                "net_worth": assets - liabilities,
                "assets": assets,
                "liabilities": liabilities,
            }
        )
    return trend


# Band counts per side. Each side has its own validated hue order in
# net-worth-composition-chart.js; a longer tail folds into "Other". A group's
# accounts fold the same way when the chart breaks one group down.
COMPOSITION_ASSET_BANDS = 5
COMPOSITION_LIABILITY_BANDS = 3


def _band_limit(account_type):
    return COMPOSITION_ASSET_BANDS if account_type == ACCOUNT_TYPE_ASSET else COMPOSITION_LIABILITY_BANDS


def net_worth_composition(data, selection=EVERY_ACCOUNT):
    """
    Month-end balance per account group of the selected accounts, each signed as
    its contribution to net worth: assets as dr − cr, liabilities as −(amount
    owed). Summed across groups, each month is exactly the selection's net worth,
    so the chart can stack assets above zero and debts below it with the total
    line running through. A group can cross zero (an overdrawn account, a card in
    credit); the chart splits those values by sign.

    `data` is `ReportService.get_balance_composition_data`. Groups are banded
    from every account, whatever the selection, so a band's `position` (its place
    on its side, largest first; the tail folded into "Other assets"/"Other debts")
    and an account's (its place in its group, the same way) never move when the
    selection changes -- the chart colours by them.

    Returns {'labels': [iso month-end, ...],
    'groups': [{'name', 'type', 'values', 'group_ids', 'position'}],
    'accounts': [{'id', 'name', 'group_id', 'group_name', 'type', 'opening', 'values', 'position'}]}:
    groups assets first, then liabilities, each with a selected account and a
    balance; selected accounts in chart-of-accounts order, `opening` the day before
    the range.
    """
    selected = [account for account in data["accounts"] if account["id"] in selection]
    by_group = {}
    for account in selected:
        totals = by_group.setdefault(account["group_id"], [ZERO] * len(data["labels"]))
        by_group[account["group_id"]] = [total + value for total, value in zip(totals, account["values"], strict=True)]

    groups = []
    sides = (
        (ACCOUNT_TYPE_ASSET, data["asset_groups"], _("Other assets"), 1),
        (ACCOUNT_TYPE_LIABILITY, data["liability_groups"], _("Other debts"), -1),
    )
    for account_type, series, other_name, sign in sides:
        for position, band in enumerate(_fold_side(series, _band_limit(account_type), other_name)):
            members = [group_id for group_id in band["group_ids"] if group_id in by_group]
            if not members:
                continue
            values = [sign * sum(month) for month in zip(*(by_group[group_id] for group_id in members), strict=True)]
            if any(values):
                groups.append(
                    {
                        "name": band["name"],
                        "type": account_type,
                        "values": values,
                        "group_ids": band["group_ids"],
                        "position": position,
                    }
                )

    positions = _account_positions(data["accounts"])
    accounts = []
    for account in selected:
        sign = 1 if account["type"] == ACCOUNT_TYPE_ASSET else -1
        accounts.append(
            {
                **account,
                "opening": sign * account["opening"],
                "values": [sign * v for v in account["values"]],
                "position": positions[account["id"]],
            }
        )
    return {"labels": data["labels"], "groups": groups, "accounts": accounts}


def _account_positions(accounts):
    """
    Each account's place in its group: largest latest balance first, and past the
    side's band limit the tail shares the last place (it folds into one segment).
    """
    by_group = {}
    for account in accounts:
        by_group.setdefault(account["group_id"], []).append(account)
    positions = {}
    for members in by_group.values():
        limit = _band_limit(members[0]["type"])
        ranked = sorted(members, key=lambda account: abs(account["values"][-1]), reverse=True)
        for rank, account in enumerate(ranked):
            positions[account["id"]] = min(rank, limit - 1) if len(ranked) > limit else rank
    return positions


def _fold_side(series, limit, other_name):
    """
    Keep the `limit - 1` largest series (by latest absolute balance) and sum the rest
    into one. Each result names the groups it covers (`group_ids`).
    """
    if len(series) <= limit:
        return [{**s, "group_ids": [s["id"]]} for s in series]
    ranked = sorted(series, key=lambda s: abs(s["values"][-1]), reverse=True)
    head, tail = ranked[: limit - 1], ranked[limit - 1 :]
    other = [sum(values) for values in zip(*(s["values"] for s in tail), strict=True)]
    return [
        *({**s, "group_ids": [s["id"]]} for s in head),
        {"name": other_name, "values": other, "group_ids": [s["id"] for s in tail]},
    ]


def _balance_section(key, opening_items, closing_items):
    """Merge two balance-sheet item lists into group/account rows with start, end and change."""
    accounts = {}
    for item in opening_items:
        accounts.setdefault(item["account"].pk, {"account": item["account"], "start": ZERO, "end": ZERO})
        accounts[item["account"].pk]["start"] = item["amount"]
    for item in closing_items:
        accounts.setdefault(item["account"].pk, {"account": item["account"], "start": ZERO, "end": ZERO})
        accounts[item["account"].pk]["end"] = item["amount"]

    groups = {}
    for row in accounts.values():
        row["change"] = row["end"] - row["start"]
        group = row["account"].account_group
        group_data = groups.setdefault(group.pk, {"group": group, "rows": [], "start": ZERO, "end": ZERO})
        group_data["rows"].append(row)
        group_data["start"] += row["start"]
        group_data["end"] += row["end"]

    ordered = sorted(groups.values(), key=lambda g: (g["group"].sort_order, g["group"].name))
    for group_data in ordered:
        group_data["rows"].sort(key=lambda r: (r["account"].sort_order, r["account"].name))
        group_data["change"] = group_data["end"] - group_data["start"]
    start = sum((g["start"] for g in ordered), ZERO)
    end = sum((g["end"] for g in ordered), ZERO)
    return {"key": key, "groups": ordered, "start": start, "end": end, "change": end - start}
