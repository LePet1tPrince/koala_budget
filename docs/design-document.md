# Koala Budget — Design Document

This document is the living record of all UI/UX decisions made in the project. Agents must read this before making any UI or design decision, and append new decisions here after each feature.

---

## Color System

Koala Budget uses **DaisyUI 5** semantic color tokens on top of Tailwind CSS 4. Do not use raw Tailwind color utilities (e.g. `bg-blue-500`) in UI components — always use DaisyUI semantic tokens so theming works correctly.

| Token | Usage |
|-------|-------|
| `primary` | Main CTAs, active nav items, key interactive elements |
| `secondary` | Supporting actions, secondary buttons |
| `accent` | Highlights, badges, progress indicators |
| `neutral` | Cards, panels, secondary backgrounds |
| `base-100/200/300` | Page background layers |
| `success` | Positive amounts, completed goals, passing states |
| `warning` | Budget at-risk, approaching limits |
| `error` | Negative balances, failed states, destructive actions |
| `info` | Tooltips, informational banners |

**Financial amounts:**
- Positive balance / income: `text-success`
- Negative balance / expense: `text-error`
- Zero / neutral: `text-base-content`

---

## Typography

- Font stack: system UI fonts (Tailwind default)
- Headings: DaisyUI `.text-xl` / `.text-2xl` with `font-semibold`
- Body: `text-base` (16px)
- Small labels: `text-sm text-base-content/70`
- Monospace (amounts, account numbers): `font-mono`

---

## Component Patterns

### Tables
- Use Material-Table (Material UI) for data-heavy views (accounts, transactions, journal entries)
- Always include: sort, filter, and a row-level action menu
- Empty state: centered text with a CTA button to create the first item

### Forms
- Use DaisyUI `form-control`, `label`, `input`, `select`, `textarea` classes
- Inline validation with `text-error` below the field
- Submit buttons: `btn btn-primary`
- Cancel/back: `btn btn-ghost`

### Modals
- DaisyUI `modal` component
- Always trap focus and close on backdrop click
- Destructive confirmations use `btn btn-error` confirm button

### Cards
- DaisyUI `card card-bordered` for data panels
- `card-title` with optional icon prefix
- Actions in `card-actions justify-end`

### Navigation
- Top nav for global actions (team switcher, user menu)
- Left sidebar for section navigation (accounts, budget, reports, etc.)
- Active nav item: `menu-active` DaisyUI class

### Badges / Status Indicators
- Goal progress: DaisyUI `progress` bar with `accent` color
- Transaction status: `badge badge-success` / `badge badge-warning` / `badge badge-error`

---

## Layout and Spacing

- Page content max-width: `max-w-7xl mx-auto`
- Standard section padding: `p-6` (desktop) / `p-4` (mobile)
- Card gap in grids: `gap-4` (compact) / `gap-6` (spacious)
- Form field spacing: `space-y-4`
- Table row height: default Material-Table (dense mode for transaction lists)
- Responsive breakpoints: Tailwind defaults (sm: 640px, md: 768px, lg: 1024px, xl: 1280px)

---

## User Flows

### Transaction Categorization
1. Uncategorized transactions appear in the Bank Feed inbox
2. User selects account + payee → creates JournalEntry
3. Categorized transaction disappears from inbox
4. AI auto-suggest is available; user confirms or overrides

### Categorize Mode
1. Ways in: the Inbox button or `C` (opens over the Inbox), the Inbox count in the nav, "Sort them now" on Home, and the toast after an import or a bank refresh that brought new rows
2. Quick wins first, when at least two merchant groups have a confident guess: one press files them all
3. Then one card per merchant group: Enter takes the first suggestion, `1`–`9` a chip, → skips to a pile offered at the end, Ctrl/⌘+Z undoes, Escape twice leaves; on a phone, swipe right to file, left to skip
4. Each pick shows what it did (the category's month against its budget, a goal's balance) with Undo, and — when a rule would have done it — offers the rule
5. The end screen says how many, how much and how long, and offers the skipped pile

### Transaction Rules
1. A rule's suggestion shows in the Category cell as an italic category with a ✓ and a wand badge; it supersedes the history-based suggestion
2. An auto-posted row shows the wand badge marked AUTO; the badge opens a panel naming the rule with Undo (auto-post) or Not this time (suggestion) and Edit rule
3. After a manual categorization that a rule could repeat, a toast offers "Always categorize X as Y?" — Create rule / Customize (opens the builder pre-filled) / No (never asked again for that merchant)
4. Changing what a rule did offers "Update the rule" / "Just this once"
5. Rules live under Manage → Rules: an ordered list (drag, or the up/down buttons) with Auto and On toggles, plain-language summaries and stats; the builder tests the draft live against the feed and the book's history

### Budget Entry
1. User navigates to Budget for current month
2. Each expense account row shows allocated vs. spent
3. Click cell to enter budget amount inline
4. Each row's background is its progress bar: a light `success` fill, `error` once overspent. Income is the reverse: `error` until the expected amount is received, then `success`

### Goal Savings
1. User creates a Goal with target amount and target date
2. System auto-creates an equity account in 3000s range
3. Monthly allocations tracked via GoalAllocation
4. Progress bar shown on goal card

### Plaid Connection
1. User clicks "Connect Bank" → Plaid Link modal
2. On success, PlaidItem + PlaidAccounts created
3. Initial sync runs; transactions appear in inbox
4. Incremental sync runs on subsequent visits

---

## Decisions Log

| Date | Decision | Rationale |
|------|----------|-----------|
| Project start | DaisyUI semantic tokens only — no raw Tailwind colors | Enables theming, consistent palette |
| Project start | Material-Table for data grids | Built-in sort/filter/pagination, mature library |
| Project start | Positive amounts = outflow (Plaid convention) | Matches Plaid API; consistent throughout |
| Project start | Team-level multi-tenancy with role-based access | SaaS model; supports shared household budgets |
| Project start | Double-entry bookkeeping | Financial integrity; enables full reporting |
| 2026-06-04 | Accounts filter state passed as `return_type` query param on outbound links; no client-side storage | Stateless, bookmarkable, no JS dependency |
| 2026-06-04 | Hidden `<input type="hidden" name="return_type">` in account edit form to survive POST redirect | Preserves filter through form submission without URL manipulation in the view |
| 2026-06-04 | Invalid/unrecognized `return_type` values are passed through; the account list view silently ignores them | Avoids 400 errors on stale/external links; degrades gracefully to unfiltered list |
| 2026-06-12 | Team home is a dashboard: net worth hero, "N transactions to review" banner, budget/goals snapshot, recent activity; onboarding checklist until accounts+transactions+budget all exist | One-number-per-screen principle; replaces Pegasus boilerplate (`docs/style-audit.md`) |
| 2026-06-12 | Nav order: Home, Inbox (Bank Feed + uncategorized badge), Transactions, Budget, Goals, Reports, AI Chat, then a Settings group (Accounts, team, profile) | Daily tasks first; admin/setup demoted; Goals promoted to top level |
| 2026-06-12 | Breadcrumbs removed from app pages; pages use a title + single primary action header | App is one level deep; breadcrumbs added noise, not orientation |
| 2026-06-12 | Accounts home = grouped account list with balances (balance-sheet order) + tab row to Groups/Payees/Institutions; Reports home = link list | Hub pages with N cards × 2 buttons replaced by single-CTA lists |
| 2026-06-12 | Mobile: bottom dock (DaisyUI `dock`) with Home/Inbox/Transactions/Budget/Reports on `< lg` screens | Sidebar is desktop-only; dock beats the hamburger for daily phone tasks |
| 2026-06-12 | `inbox_count` exposed globally via `apps.bank_feed.context_processors.inbox_count` (uncategorized, unarchived bank transactions for `request.team`) | Powers nav badge + dashboard banner without per-view wiring |
| 2026-09-18 | Transactions table: column filters and sorting run server-side, never on the loaded rows | The table pages in on scroll, so a client-side filter would offer the first page's payees and quietly hide the rest of the ledger |
| 2026-09-18 | A column's value list comes from a `facets/` endpoint that drops that column's own filter but honours every other one | The counts then describe what ticking a value would show, and a ticked value can still be un-ticked |
| 2026-09-18 | Column menu stages its selection and commits on Apply, rather than filtering on each tick | Each commit is a round trip to the whole ledger; ticking six payees shouldn't cost six of them |
| 2026-09-18 | Chevron is always visible (muted), not revealed on row hover | It is the only affordance for the filter menu; hiding it until hover makes the feature undiscoverable |
| 2026-09-18 | Sort labels are per column ("Newest first", "Largest first") rather than "Ascending"/"Descending" | "Ascending" describes a date or an amount poorly |
| 2026-09-18 | Dates and the two account columns present their values as a tree (year → month → day; account type → group → account) | A two-year ledger has ~500 distinct dates but two years; the chart of accounts already has the hierarchy people think in |
| 2026-09-18 | A branch is its own filter value (`2025`, `2025-03`, `t:income`, `g:12`), not shorthand the client expands into leaves | Selecting three years would otherwise put a thousand values in the query string |
| 2026-09-18 | A node covered by a ticked ancestor renders checked and **disabled**, with a tooltip naming the ancestor | Subtracting one month from a selected year needs a filter language that can say "except"; untick the ancestor instead |
| 2026-09-18 | Applied filters are stored as `{value, label}` pairs, not bare values | Nothing on the client could turn `g:12` or `2025-03` back into "Employment Income" or "Mar 2025" for the chip |
| 2026-09-18 | Menu header is `Select all · Clear` (staged selection), footer is `Cancel · Apply`; the chip bar keeps the global `Clear all` | A long selection can be thrown away and restarted without closing the menu, and neither Clear is confusable with the other |
| 2026-09-18 | A column's annotations are applied only when that column is sorted, filtered or faceted | They are correlated subqueries; an unfiltered list has no reason to pay for any of them |
| 2026-09-22 | A split is one entry: one bank line at the total, one counter line per leg | The shape `apps.ynab_import` already builds; inventing a second shape would mean an imported split and a made one behaving differently |
| 2026-09-22 | Split legs carry a **signed** amount; a leg takes the same side as its sign, the bank line the opposite side of the total | Balances for any mix of signs, which is what a refund inside a purchase and a gross paycheque with deductions both need |
| 2026-09-22 | The bank line is updated in place across every split edit, never deleted and recreated | It carries `is_reconciled`/`is_cleared`; recreating it silently unreconciles a transaction the user confirmed against a statement |
| 2026-09-22 | Re-apportioning a reconciled split is allowed; changing its total is not | Reconciliation is a fact about the bank line, whose amount does not move when legs are re-apportioned. Freezing categories after reconciling would be wrong and annoying |
| 2026-09-22 | Bulk categorize and batch edit **refuse** a split, checked before the loop | Silently collapsing a four-way split because it was caught in a select-all is destructive; all-or-nothing keeps one split from half-applying the batch |
| 2026-09-22 | Collapsing a split requires an explicit `remove_split` flag | Otherwise any request that happened to omit `splits` would fold the user's apportionment into one category — which is exactly the bug this feature fixed |
| 2026-09-22 | The first leg is seeded with the whole total when a split starts | `Remaining` then starts at `$0.00` and goes negative as you over-assign; two blank legs would greet the user with the full amount outstanding before they had done anything wrong |
| 2026-09-22 | The "Split" marker beside a description is derived at render time, never stored in `JournalEntry.description` | The description is user-editable and full-text-searchable: storing the word leaves a lie behind after an unsplit, and starts matching searches for the user's own text |
| 2026-09-22 | A split is never a transfer: `sync_transfer` no-ops on entries with more than two lines | A transfer is a two-line movement with one counterpart; a split has several, and mirroring an arbitrary one invents a transaction no bank reported |
| 2026-09-23 | The Transactions page presents a journal entry as an **account** and a **category**, never a debit and a credit | Making a row editable is where the hidden double-entry is hardest to hold; an edit form that said "debit" would give the whole thing away |
| 2026-09-23 | Which line is the account is resolved by an ordered rule set (`apps/journal/services/sides.py`), not a heuristic | Guessing wrong is not cosmetic: an edit applied to the wrong line moves money between the wrong two accounts |
| 2026-09-23 | Amounts are twin **Money out / Money in** boxes that clear each other, matching the Bank Feed modal | A user who has learned one of the two editors has learned both |
| 2026-09-23 | Bank-backed rows obey the Bank Feed's own field rules here (Plaid sets date and amount; reconciling locks amount and account) | Two editors that disagree about what is locked would teach the user that the locks are arbitrary |
| 2026-09-23 | `SplitEditor` is reused as-is from the Bank Feed rather than reimplemented | It was written presentational for exactly this; a second leg table would be a second set of rounding and balance bugs |
| 2026-09-23 | Delete confirms inline in the modal footer, not in a second dialog | A confirm dialog stacked on a `<dialog>` fights the top layer, and the question is small enough to ask in place |
| 2026-09-23 | Deleting a bank-backed transaction returns it to the feed as uncategorized rather than removing it | The bank reported it; the next sync would bring it back, so "delete" can only honestly mean "un-categorize" |
| 2026-09-23 | The modal takes a `transactions` **array** and a field whose values differ shows blank and is omitted from the save | Batch editing then becomes a caller change, not a second modal that could drift out of step with this one |
| 2026-09-23 | A saved row is patched into the list in place, except when the edit touched a column that is filtered, sorted or date-ranged — then the list refetches | Otherwise editing a date out of the active range leaves a row on screen the filter says should not be there |
| 2026-09-23 | The row is clickable, but the per-row pencil button is the real control | A `<tr>` with a click handler is not reachable by keyboard or screen reader; the button is, and it is where a selection checkbox will mirror |
| 2026-11-05 | Recurring transactions: a "Make recurring" checkbox on Add Transaction; the entered transaction is the first occurrence and each later one is written to the feed **on its date**, not ahead of it | A future-dated row would count toward balances before the money moved; writing on the date keeps the feed a record of what happened |
| 2026-11-05 | Recurring schedules are managed on a plain server-rendered list (`bankfeed/recurring/`) with Stop only — no editing | Stopping keeps history intact and covers the common case; editing a schedule raises "what about the ones already written?", deferred until asked for |
| 2026-11-05 | Sidebar "Accounts" group renamed "Manage", its section header dropped; Recurring transactions joins Accounts/Groups/Payees/Institutions/Reconciliations as a tab | The group already held more than accounts; one label instead of a header plus a same-purpose link |
| 2026-11-12 | Rules suggest by default; auto-post is opt-in per rule, offered after 5 unchanged confirmations and withdrawn after 2 overrides in the last 10 | Trust is earned per rule; a wrong automatic categorization costs more than a confirm click |
| 2026-11-12 | Editing a rule re-suggests on existing rows but never auto-posts them unless the user picks "Save and apply to N" | A rule change must not silently rewrite many transactions |
| 2026-11-12 | Rules are a Manage tab, not a top-level nav item | Configured occasionally; used through the Inbox |
| 2026-11-20 | Accounts, groups, payees and institutions are created and edited in one family of React editors (`accounts/react/manage/`), opened from the board, the Manage lists and every detail page | The board, the list pages and the detail pages each had their own form (inline, Django dialog, full page) with different fields, labels and error handling; one editor per object means one set of rules to learn |
| 2026-11-20 | Manage editors follow the transaction editor: muted labels over full-width controls, the error under its field, Delete on the left confirming in the footer, Cancel and Save on the right | The same layout everywhere the user edits a thing; a server validation error keeps the editor open instead of bouncing to a separate page |
| 2026-11-20 | A detail page's Delete opens the item's editor with the question already asked; there is no separate delete dialog | Keeps the one-dialog rule (2026-09-23) and shows the server's refusal (a group with accounts, a payee on transactions) in place |
| 2026-11-20 | A short choice (account type, group) is a row of buttons; a fixed one (a group with accounts, a goal account) is shown as a label, not disabled buttons | Disabled buttons hid which one was chosen |
| 2026-11-20 | The board's rows and group headers get a hover pencil; "More options…" in a quick add opens the editor with the typed name and group | Editing no longer means leaving the board; the quick add stays the fast path |
| 2026-11-23 | Email notifications page under Settings → Me: two checkboxes (bank connection alerts, overspending alerts), Save, and an "Always sent" card naming billing and sign-in mail | One preference per alert family the user can act on; billing notices can't be turned off, so they are stated rather than shown as a disabled toggle |
| 2026-11-23 | Unsubscribe link asks before acting (GET shows a confirm button; POST unsubscribes) and shows the address masked | Mail scanners follow links; the page is reachable without signing in, so it doesn't print the full address |
| 2026-11-23 | Overspending email is one digest per book listing every overspent category, sent when a category is newly overspent this month | One email per category would flood a bad month; a digest that repeats only on news stays readable |
| 2026-11-26 | Categorize Mode's unit is a merchant group (account, direction, merchant signature), filed with one pick; rows can be unticked and come back as the next card | The same merchant recurs; a modal asking "these too?" after every pick interrupted the flow it was meant to speed up |
| 2026-11-26 | Quick wins open the queue only for confident guesses (a rule, or ≥ 2 filings that are ≥ 80% one category) and show each one ticked before filing | One press for the easy part is the speed-up; showing the list keeps it a decision, not an automation |
| 2026-11-26 | Enter with an empty search files only a *suggestion*; the frequent-category chips need their digit | A stray Enter must never file to a category that is merely popular |
| 2026-11-26 | Escape leaves only on a second press, with "Everything you filed is saved" | Leaving mid-queue on a reflex Escape cost more than one extra key |
| 2026-11-26 | Picks are shown at once and saved behind them; every pick has Undo | Waiting on the server per card made the queue feel slow; undo makes speed safe |
| 2026-11-26 | Fun from feel and meaning (the card flying into its category, the budget it lands in, a session summary), not counters | The streak counter and confetti every 10 were cut as noise in the UX audit; confetti stays on the end screen only |
| 2026-11-26 | Categorize Mode opens over the Inbox with its own URL pushed | No page load to get in; reload and the browser's Back still behave like a page |
| 2026-12-23 | The Inbox has no account cards; the nav's Inbox submenu shows each account's review count and balance, and the table's account filter picks accounts | The cards repeated two existing pickers and pushed the transactions down the page |
