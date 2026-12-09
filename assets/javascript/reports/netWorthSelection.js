/* globals gettext, interpolate */
/**
 * The Net Worth report's account selection: which of `account_choices` it counts
 * (`selected_account_ids`), said in words and as the page's `?accounts=` / `?hide=`.
 * The picker and the chart share these so they name a selection the same way.
 */

const t = (text) => (typeof gettext === 'function' ? gettext(text) : text);
const fill = (text, values) =>
  typeof interpolate === 'function'
    ? interpolate(text, values, true)
    : text.replace(/%\((\w+)\)s/g, (_, key) => values[key]);

const TYPE_LABELS = { asset: () => t('Assets'), liability: () => t('Liabilities') };

/** Choices (chart-of-accounts order) as sides → groups → accounts. */
export function choiceTree(choices) {
  const sides = [];
  choices.forEach((choice) => {
    let side = sides.find((s) => s.type === choice.type);
    if (!side) {
      side = { type: choice.type, label: TYPE_LABELS[choice.type](), groups: [] };
      sides.push(side);
    }
    let group = side.groups.find((g) => g.id === choice.groupId);
    if (!group) {
      group = { id: choice.groupId, name: choice.group, accounts: [] };
      side.groups.push(group);
    }
    group.accounts.push({ id: choice.id, name: choice.name });
  });
  return sides;
}

/**
 * A selection in words: "Net worth" for every account, else the one account, the
 * whole group or the whole side it is, "All except …" for one or two left out,
 * else "3 of 11 accounts".
 */
export function selectionLabel(choices, selected) {
  const picked = choices.filter((choice) => selected.has(choice.id));
  if (picked.length === choices.length) return t('Net worth');
  if (!picked.length) return t('No accounts');
  if (picked.length === 1) return picked[0].name;
  const whole = (test) => picked.every(test) && choices.filter(test).length === picked.length;
  const { groupId, type } = picked[0];
  if (whole((choice) => choice.groupId === groupId)) return picked[0].group;
  if (whole((choice) => choice.type === type)) return TYPE_LABELS[type]();
  const left = choices.filter((choice) => !selected.has(choice.id));
  if (left.length <= 2) return fill(t('All except %(names)s'), { names: left.map((choice) => choice.name).join(', ') });
  return fill(t('%(count)s of %(total)s accounts'), { count: picked.length, total: choices.length });
}

/**
 * The query parameters for a selection, the shorter of the two: `hide` (every
 * account but these, so one opened later is counted) or `accounts` (only these).
 */
export function selectionQuery(choices, selected) {
  const picked = choices.filter((choice) => selected.has(choice.id)).map((choice) => choice.id);
  const left = choices.filter((choice) => !selected.has(choice.id)).map((choice) => choice.id);
  if (!left.length) return {};
  return left.length <= picked.length ? { hide: left.join(',') } : { accounts: picked.join(',') };
}
