import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { AccountsApi, BudgetApi, ReportsApi } from 'api-client';
import { z } from 'zod';

import type { Koala } from '../koala.js';
import { handle } from '../result.js';
import { READ, bookArg, dateArg, idArg, monthArg, toDate } from './common.js';

const MONEY_NOTE = 'Money is a decimal string.';

export function registerReportTools(server: McpServer, koala: Koala): void {
  server.registerTool(
    'spending_report',
    {
      title: 'Income & Spending report',
      description:
        'Money in and out over a date range: summary stats, income and expenses by group and account (per ' +
        `period when columns is year/quarter/month), net, and spending from goals. ${MONEY_NOTE} Leave the dates ` +
        "out for the book's default timeframe.",
      inputSchema: {
        book: bookArg,
        start_date: dateArg.optional(),
        end_date: dateArg.optional(),
        columns: z.enum(['total', 'year', 'quarter', 'month']).optional(),
      },
      annotations: READ,
    },
    handle(async ({ book, start_date, end_date, columns }) => {
      const params = await koala.book(book);
      return koala.call(
        koala.api(ReportsApi).reportsSpendingRetrieveRaw({
          ...params,
          startDate: toDate(start_date),
          endDate: toDate(end_date),
          columns,
        }),
      );
    }),
  );

  server.registerTool(
    'net_worth_report',
    {
      title: 'Net Worth report',
      description:
        'What the book owns and owes at the end of a range of whole months and what changed since its start, by ' +
        `section, group and account, with the month-by-month trend. ${MONEY_NOTE}`,
      inputSchema: { book: bookArg, start_month: monthArg.optional(), end_month: monthArg.optional() },
      annotations: READ,
    },
    handle(async ({ book, start_month, end_month }) => {
      const params = await koala.book(book);
      return koala.call(
        koala.api(ReportsApi).reportsNetWorthRetrieveRaw({ ...params, startMonth: start_month, endMonth: end_month }),
      );
    }),
  );

  server.registerTool(
    'budget_month',
    {
      title: 'Budget for a month',
      description: `Every figure the budget page shows for one month: budgeted, activity and available per category, totals, and Unassigned. ${MONEY_NOTE}`,
      inputSchema: { book: bookArg, month: monthArg },
      annotations: READ,
    },
    handle(async ({ book, month }) => {
      const params = await koala.book(book);
      return koala.call(koala.api(BudgetApi).budgetMonthRetrieveRaw({ ...params, month }));
    }),
  );

  server.registerTool(
    'account_activity',
    {
      title: 'Account activity',
      description:
        "One account's or category's transactions over a range, signed so positive means its balance (or total) " +
        `grew, with a running balance for balance accounts. ${MONEY_NOTE}`,
      inputSchema: { book: bookArg, account_id: idArg, start_date: dateArg.optional(), end_date: dateArg.optional() },
      annotations: READ,
    },
    handle(async ({ book, account_id, start_date, end_date }) => {
      const params = await koala.book(book);
      const body = await koala.call(
        koala.api(AccountsApi).accountsAccountsActivityRaw({
          ...params,
          id: account_id,
          startDate: start_date,
          endDate: end_date,
        }),
      );
      return {
        start_date: body.start_date,
        end_date: body.end_date,
        starting_balance: body.starting_balance,
        ending_balance: body.ending_balance,
        total: body.total,
        transactions: (body.transactions || []).map((tx: any) => ({
          entry_id: tx.entry_id,
          date: tx.date,
          payee: tx.payee_name || undefined,
          memo: tx.memo || undefined,
          amount: tx.amount,
          balance: tx.balance ?? undefined,
          other_side: (tx.contra_accounts || []).map((ref: any) => ref.name),
          source: tx.source_label,
        })),
      };
    }),
  );
}
