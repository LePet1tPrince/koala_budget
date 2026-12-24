"""
What Income & Spending leaves out. The API and the CSV export take it as
`?hide_groups=1,2&hide_accounts=3`; the page remembers it per book in a cookie
the filter control writes (`assets/javascript/reports/SpendingFilter.jsx`).
"""

# "<group ids>|<account ids>", each dot-separated: commas are not allowed in a cookie value.
COOKIE_NAME = "spending_hidden"


def parse_ids(value, separator=","):
    """The ids in a separated list; anything that isn't a number is ignored."""
    return {int(part) for part in (value or "").split(separator) if part.isascii() and part.isdigit()}


def hidden_from_query(params):
    return {
        "hide_groups": parse_ids(params.get("hide_groups")),
        "hide_accounts": parse_ids(params.get("hide_accounts")),
    }


def hidden_from_cookie(request):
    groups, _, accounts = request.COOKIES.get(COOKIE_NAME, "").partition("|")
    return {"hide_groups": parse_ids(groups, "."), "hide_accounts": parse_ids(accounts, ".")}
