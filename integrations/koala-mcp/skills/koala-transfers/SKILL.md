---
name: koala-transfers
description: Find and match duplicate transfers in the Koala Budget bank feed, where one move between the user's own accounts was reported by both banks. Use when the user says "match my transfers", "find duplicate transfers", "I moved money to savings and it shows twice", "clean up transfers", or before categorizing a feed that holds transfers.
---

# Match duplicate transfers in Koala Budget

Uses the `koala` MCP tools. This is the Inbox's **Match** button: Koala decides which leg to keep and which to void, by the same rules as the web app. Nothing is written until the user agrees.

## Why

A transfer from chequing to savings is reported by both banks: money out of chequing, money in to savings. Categorizing both rows makes two journal entries and counts the move twice. Match keeps one row, categorized as the transfer to the other account, so one entry books both accounts, and voids the other row.

## Steps

1. **Find the pairs.** Call `list_transfer_matches` (pass `account_id` to limit it to one account). Each pair has an `outflow` and an `inflow` row, the `amount`, `date_gap_days`, and `match`.
2. **Show them.** One table: date, from account → to account, amount, days apart, and what Match will do:
   - `match.ready: true`: "keep the row in <account of keep_id>, void the one in <account of archive_id>", with `match.why`.
   - `match.ready: false`: "can't match: <match.blocked>". Common reasons are a reconciled row or a split. These need the web app; leave them.

   Flag pairs that may not be one transfer: descriptions that don't mention a transfer, or two unrelated payments of the same amount.
3. **Wait for the user.** They choose which pairs to match, which are not transfers, and which to leave.
4. **Match.** Call `match_transfers` with `{outflow_id, inflow_id, archive_id}` for each chosen ready pair, using the `archive_id` shown. Never swap `archive_id` to keep the other leg: Koala picks it. If a pair comes back refused because the proposal changed, call `list_transfer_matches` again and show that pair afresh.
5. **Dismiss.** For pairs the user says are not one transfer, call `dismiss_transfer_matches` so Koala stops suggesting them.
6. **Report.** Give the count matched, dismissed, and left, and why. A voided row can be restored from the Inbox's Voided view.

## Notes

- A transfer with only one row in the feed (the other bank isn't imported) isn't a duplicate. Categorize that row to the other account with `categorize`, and Koala adds the other side.
- Koala refuses a pair in a closed period ("closed through …"). Relay the message and don't work around it.
