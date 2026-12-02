---
name: koala-reports
description: Answer questions about money in a Koala Budget book from its reports — spending by category, income vs expenses, net worth, budget status, an account's activity. Use when the user asks "how much did I spend on groceries", "what's my net worth", "am I over budget this month", "compare this quarter to last", or "show my savings rate" for Koala.
---

# Read Koala Budget reports

Uses the `koala` MCP tools. All of them are read-only.

## Which tool answers what

| Question | Tool | Arguments |
|---|---|---|
| Spending or income by category, net, savings rate, over a range | `spending_report` | `start_date`, `end_date` (YYYY-MM-DD); `columns`: `month`/`quarter`/`year` for a trend, `total` for one figure |
| What I own and owe, and how it changed | `net_worth_report` | `start_month`, `end_month` (YYYY-MM) |
| Budget for a month: assigned, spent, available, overspent, Unassigned | `budget_month` | `month` (YYYY-MM) |
| Every transaction in one account or category | `account_activity` | `account_id` (from `get_chart_of_accounts`), dates |
| What is still uncategorized | `list_feed_transactions` | none needed |

## Reading the numbers

- Money is a decimal string ("1234.50"). Add it up exactly; don't round until the final answer.
- `spending_report` figures are positive for money in (income) and money out (expenses). `net` is income minus expenses. `goal_spending` is spending paid from savings goals, kept apart from ordinary expenses.
- `per_period` lists line up with the `periods` list.
- `budget_month`: `available` below zero means overspent. `unassigned` is money not yet given a job.
- Uncategorized transactions are missing from category totals. If the inbox has rows in the range, say so and offer to categorize them (the `koala-categorize` skill).

## Answering

Lead with the figure asked for. Then give the two or three lines that explain it (largest categories, biggest change). Name the date range used. For comparisons, call the report for each range and show both. When the user does not name a range, use the current month for budget questions and the year to date for spending.

A tool error saying the answer is too large means the range or columns were too wide. Narrow them and ask again.
