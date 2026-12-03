---
name: koala-import
description: Import a bank or credit-card statement (CSV or Excel) into a Koala Budget bank feed. Use when the user says "import my bank statement", "upload this CSV to Koala", "load my transactions", "add these transactions to my checking account", or hands over a statement file for Koala.
---

# Import a bank statement into Koala Budget

Uses the `koala` MCP tools. Nothing is written until step 5, and only after the user agrees.

## Steps

1. **Pick the account.** Call `list_feed_accounts`. Match the statement to one account by name, institution, or the last digits in the file name. If two accounts could match, ask which one. If the statement's account does not exist yet, offer to create it with `create_account` in an asset group (bank accounts) or a liability group (cards). Find the group ids with `get_chart_of_accounts`.
2. **Read the file.** Call `inspect_bank_file` with the file's absolute path, or, for a CSV attached to the chat, with its full text as `content` (an Excel file needs a path). Pass the same `path` or `content` to every later step. From the headers and sample rows, choose a `column_mapping` with 0-based column indexes:
   - `date` is always required.
   - Use either one signed `amount` column, or separate `inflow` and `outflow` columns. Never map a running "Balance" column.
   - Map `description` to the bank's text. Map `payee` only when the file has a separate merchant or payee column.
   - Set `has_headers: false` when the first row is data.
3. **Get the sign right.** Koala reads a **positive amount as money out**. In the sample rows, look at what a purchase looks like: if purchases are negative (most bank exports), set `invert_amounts: true`. If you can't tell (all amounts positive, no type column), ask the user what one sample row is.
4. **Preview.** Call `preview_bank_import`. Show the user:
   - the date range,
   - rows to import, and the money out and money in totals (they should match the statement),
   - the potential duplicates count. These are rows already in the account with the same date, amount and description, so a re-import or an overlap with an earlier file. List a few,
   - the count of unreadable rows, and why.

   If the totals look swapped, flip `invert_amounts` and preview again. If dates fail to parse, pass an explicit `date_format` (e.g. `"%d/%m/%Y"` for day-first files) and preview again.
5. **Import.** Call `import_bank_file` with the same arguments, only once the user agrees. Duplicates are skipped. If the user wants some of them imported anyway (two genuine identical charges on the same day), pass their row numbers in `import_duplicate_rows`.
6. **Report.** Give the counts: created, skipped, unreadable, and what rules suggested or posted. Offer to categorize the new rows next; the `koala-categorize` skill covers that.

## Notes

- Category columns in the file are not imported. Categorize after the import.
- A file over 20 MB is refused. Split it by date range.
- Linking the same bank through Plaid later does not dedupe against CSV history. Tell the user if they mention Plaid.
- If a tool says the session no longer works, the user must run `koala-mcp login` in a terminal. Don't retry until they have.
