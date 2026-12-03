---
name: koala-categorize
description: Categorize uncategorized Koala Budget bank-feed transactions in bulk, with suggestions the user approves first. Use when the user says "categorize my transactions", "clean up my inbox", "what's uncategorized in Koala", "sort last month's spending into categories", or "fix the payees".
---

# Categorize the Koala Budget bank feed

Uses the `koala` MCP tools. The user approves a plan before anything is written.

## Steps

1. **Duplicate transfers first.** Call `list_transfer_matches`. If it finds pairs, follow the `koala-transfers` skill before going on: categorizing both legs of one transfer counts it twice.
2. **Gather the rows.** Call `list_feed_transactions` (default: uncategorized only; `page_size` 200). Follow `next_page` until you have them all, or stop at the range the user asked for (`start_date`/`end_date`, `account_ids`). Note each row's `rule_suggestion`, if any.
3. **Gather the options.** Call `get_category_options` once. `used_out`/`used_in` say how often a category was picked for money out or money in. Prefer well-used categories, and never put money out into an income category (or money in into an expense) unless it is plainly a refund.
4. **Gather Koala's suggestions.** Call `suggest_categories` for the row ids, at most 50 ids per call. A `payee` or `description` match backed by several prior `times` is strong. A `similar` match is weaker.
5. **Group and propose.** Group the rows by payee, or by cleaned-up description when there is no payee (strip store numbers and card suffixes: "TRADER JOES #552" → "Trader Joe's"). For each group, choose a category, from strongest to weakest evidence:
   1. A rule suggestion.
   2. A strong history suggestion.
   3. Your own judgement from the merchant and the user's categories.

   Show **one table**: group, rows, total, proposed category, and why (rule / history ×N / judgement). Put low-confidence groups last, marked "?", and say what you would need to know. Transfers between the user's own accounts go to the other account (an asset or liability in the options), not to an expense.
6. **Wait for approval.** The user may change categories, skip groups, or ask for a new category. Create one with `create_account` in an expense or income group (`groups` in the options) only when they agree.
7. **Write.** Call `categorize` once per category, with all its row ids (at most 1000 per call). If the user also wants clean payee names, call `edit_transactions` with `payee` for each group. That creates the payee if it is new.
8. **Report.** Give the count categorized per category, and anything still uncategorized and why.

## Refusals

Koala refuses, and changes nothing in that call, when a row is in a closed period ("closed through …") or reconciled. Relay the message. Retry without the refused rows only if the user wants that. Never try to change the closed period yourself.

## Notes

- Koala learns from every categorization: rules may propose themselves later in the web app's Rules page.
- Split transactions (one row across several categories) are not supported by these tools. Leave those rows for the web app and say so.
