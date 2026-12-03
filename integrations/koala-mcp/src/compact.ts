/**
 * The API's JSON trimmed to what a conversation needs: ids, names, dates and
 * money. Flags appear only when set. Input is the raw (snake_case) body; money
 * stays a decimal string.
 */

type Json = Record<string, any>;

/** `obj` without its null, undefined and false values. */
function present(obj: Json): Json {
  return Object.fromEntries(
    Object.entries(obj).filter(([, value]) => value !== null && value !== undefined && value !== false),
  );
}

const isZero = (amount: string | null | undefined) => !amount || Number(amount) === 0;

/**
 * One Inbox row. `amount` is unsigned with a `direction`: "out" is money leaving
 * the account (Koala stores it positive), "in" is money arriving.
 */
export function feedRow(row: Json): Json {
  const out = !isZero(row.outflow);
  const rule = row.rule_match;
  return present({
    // The serializer sends a feed row's id as a string; every write takes it as a number.
    id: Number(row.id),
    date: row.posted_date,
    account: row.account ? { id: row.account.id, name: row.account.name } : null,
    payee: row.payee,
    description: row.description,
    merchant: row.merchant_name && row.merchant_name !== row.payee ? row.merchant_name : null,
    amount: out ? row.outflow : row.inflow,
    direction: out ? 'out' : 'in',
    category: row.category ? { id: row.category.id, name: row.category.name } : null,
    splits: row.is_split
      ? (row.splits || []).map((leg: Json) => ({
          category_id: leg.category_id,
          category: leg.category_name,
          amount: leg.amount,
        }))
      : null,
    rule_suggestion:
      rule && rule.category_id
        ? present({
            rule: rule.rule_name,
            status: rule.status,
            category_id: rule.category_id,
            category: rule.category_name,
          })
        : null,
    pending: row.is_pending,
    reconciled: row.is_reconciled,
    void: row.is_void,
    editable: row.is_editable === false ? 'no' : null,
  });
}

/**
 * A suggested duplicate transfer: both legs as feed rows, and what Match would do with them
 * (`ready` with the leg kept and the leg voided, or why it is blocked).
 */
export function transferPair(pair: Json): Json {
  const { proposal } = pair;
  return {
    outflow: feedRow(pair.outflow),
    inflow: feedRow(pair.inflow),
    amount: pair.amount,
    date_gap_days: pair.date_gap_days,
    match:
      proposal.status === 'ready'
        ? { ready: true, keep_id: proposal.keep_id, archive_id: proposal.archive_id, why: proposal.message }
        : { ready: false, blocked: proposal.message, code: proposal.code },
  };
}

export function page(body: Json, pageNumber: number, mapRow: (row: Json) => Json): Json {
  return {
    count: body.count,
    page: pageNumber,
    next_page: body.next ? pageNumber + 1 : null,
    results: (body.results || []).map(mapRow),
  };
}

export function feedAccount(account: Json): Json {
  return present({
    id: account.id,
    name: account.name,
    type: account.account_type,
    group: account.account_group_name,
    institution: account.institution_name || null,
    balance: account.balance,
    uncategorized: account.uncategorized_count,
    latest_transaction: account.latest_transaction_date,
    last_reconciled: account.latest_reconciled_date,
    archived: account.is_archived,
  });
}

/**
 * What a feed row can be categorized to, ranked by how often it has been chosen
 * (`used_out` / `used_in`: times picked for money out / in), plus the payees and
 * the groups a new category can go in.
 */
export function pickers(body: Json): Json {
  const usage = new Map<number, Json>((body.category_usage || []).map((u: Json) => [u.account_id, u]));
  const categories = (body.accounts || [])
    .filter((account: Json) => !account.is_archived)
    .map((account: Json) =>
      present({
        id: account.id,
        name: account.name,
        type: account.account_type,
        group: account.account_group_name,
        goal_left: account.is_goal ? account.goal_left : null,
        hidden: account.is_hidden,
        used_out: usage.get(account.id)?.outflow || null,
        used_in: usage.get(account.id)?.inflow || null,
      }),
    );
  return {
    categories,
    payees: (body.payees || []).map((payee: Json) => ({ id: payee.id, name: payee.name })),
    groups: (body.account_groups || [])
      .filter((group: Json) => !group.is_archived)
      .map((group: Json) => ({ id: group.id, name: group.name, type: group.account_type })),
  };
}

/** The chart of accounts: type sections, then groups, then accounts, in board order. */
export function board(body: Json): Json {
  return {
    sections: (body.sections || []).map((section: Json) => ({
      type: section.account_type,
      label: section.label,
      groups: (section.groups || []).map((group: Json) =>
        present({
          id: group.id,
          name: group.name,
          system: group.is_system,
          accounts: (group.accounts || []).map((account: Json) =>
            present({
              id: account.id,
              name: account.name,
              balance: account.balance,
              institution: account.institution_name,
              goal: account.is_goal,
              hidden: account.is_hidden,
              system: account.is_system,
            }),
          ),
        }),
      ),
    })),
  };
}
