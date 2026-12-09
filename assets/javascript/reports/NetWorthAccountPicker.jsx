/* globals gettext */
import React, { useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';

import { NetWorthReportFromJSON } from 'api-client';

import Icon from '../common/Icon';
import PickerPopover, { PanelHeading, PickerActions } from '../common/PickerPopover';
import { choiceTree, selectionLabel, selectionQuery } from './netWorthSelection';
import { pageData } from './report-data';

/** One checkbox row; `partial` draws the box half-ticked (some of what it stands for is picked). */
const PickRow = ({ checked, partial = false, onChange, label, note = null, className = '', testId }) => (
  <label
    className={`flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-base-200 ${className}`}
  >
    <input
      type="checkbox"
      className="checkbox checkbox-xs rounded-sm"
      checked={checked}
      ref={(el) => {
        if (el) el.indeterminate = partial;
      }}
      onChange={onChange}
      data-testid={testId}
    />
    <span className="min-w-0 flex-1 truncate">{label}</span>
    {note && <span className="shrink-0 truncate text-xs text-base-content/70">{note}</span>}
  </label>
);

/**
 * The Net Worth page's account filter: a tri-state tree of what you own and owe,
 * by group, by account. Ticking a side or a group ticks everything under it. The
 * page counts its selection on the server, so the choice is staged here and Apply
 * reloads the page with it (`onApply`), as the month picker does.
 *
 * Props:
 *   choices     – `account_choices` from the report (chart-of-accounts order)
 *   selectedIds – `selected_account_ids`: what the page counts now
 *   onApply     – (Set of ids) => void
 */
export const NetWorthAccountPicker = ({ choices, selectedIds, onApply }) => {
  const tree = useMemo(() => choiceTree(choices), [choices]);
  const everyId = useMemo(() => choices.map((choice) => choice.id), [choices]);
  const applied = useMemo(() => new Set(selectedIds), [selectedIds]);
  const [draft, setDraft] = useState(applied);

  const filtered = applied.size < everyId.length;
  const label = filtered ? selectionLabel(choices, applied) : gettext('All accounts');

  const stateOf = (ids) => {
    const picked = ids.filter((id) => draft.has(id)).length;
    return { checked: picked === ids.length, partial: picked > 0 && picked < ids.length };
  };
  const toggle = (ids) =>
    setDraft((previous) => {
      const next = new Set(previous);
      const allPicked = ids.every((id) => next.has(id));
      ids.forEach((id) => (allPicked ? next.delete(id) : next.add(id)));
      return next;
    });
  const unchanged = draft.size === applied.size && [...draft].every((id) => applied.has(id));

  return (
    <PickerPopover
      label={label}
      icon={<Icon name="list-filter" className="h-4 w-4 shrink-0" />}
      testId="net-worth-account-picker-trigger"
      onOpen={() => setDraft(new Set(applied))}
      onClear={filtered ? () => onApply(new Set(everyId)) : null}
      buttonClassName="btn btn-outline btn-sm font-normal max-w-64"
      panelClassName="w-80"
    >
      {({ close }) => (
        <div className="flex flex-col" data-testid="net-worth-account-picker-panel">
          <div className="flex items-center justify-between">
            <PanelHeading>{gettext('Accounts')}</PanelHeading>
            <div className="mb-2 flex gap-1">
              <button type="button" className="btn btn-ghost btn-xs" onClick={() => setDraft(new Set(everyId))}>
                {gettext('Select all')}
              </button>
              <button type="button" className="btn btn-ghost btn-xs" onClick={() => setDraft(new Set())}>
                {gettext('Clear')}
              </button>
            </div>
          </div>

          <div className="-mx-2 max-h-80 overflow-y-auto">
            {tree.map((side) => {
              const sideIds = side.groups.flatMap((group) => group.accounts.map((account) => account.id));
              return (
                <div key={side.type}>
                  <PickRow
                    {...stateOf(sideIds)}
                    onChange={() => toggle(sideIds)}
                    label={side.label}
                    className="font-semibold"
                    testId={`pick-type-${side.type}`}
                  />
                  {side.groups.map((group) => {
                    // A one-account group is one row: the account, its group beside it.
                    if (group.accounts.length === 1) {
                      const [account] = group.accounts;
                      return (
                        <PickRow
                          key={group.id}
                          checked={draft.has(account.id)}
                          onChange={() => toggle([account.id])}
                          label={account.name}
                          note={group.name}
                          className="ml-4"
                          testId={`pick-account-${account.id}`}
                        />
                      );
                    }
                    const ids = group.accounts.map((account) => account.id);
                    return (
                      <div key={group.id} className="ml-4">
                        <PickRow
                          {...stateOf(ids)}
                          onChange={() => toggle(ids)}
                          label={group.name}
                          className="font-medium"
                          testId={`pick-group-${group.id}`}
                        />
                        {group.accounts.map((account) => (
                          <PickRow
                            key={account.id}
                            checked={draft.has(account.id)}
                            onChange={() => toggle([account.id])}
                            label={account.name}
                            className="ml-4"
                            testId={`pick-account-${account.id}`}
                          />
                        ))}
                      </div>
                    );
                  })}
                </div>
              );
            })}
          </div>

          {draft.size === 0 && (
            <p className="mt-2 px-1 text-xs text-base-content/70" role="status">
              {gettext('Pick at least one account.')}
            </p>
          )}

          <PickerActions
            onCancel={close}
            applyDisabled={draft.size === 0}
            onApply={() => {
              close();
              if (!unchanged) onApply(draft);
            }}
          />
        </div>
      )}
    </PickerPopover>
  );
};

/** Reload the report counting `selected`: the page's own URL with `accounts` / `hide` set for it. */
const reloadWith = (choices) => (selected) => {
  const url = new URL(window.location);
  url.searchParams.delete('accounts');
  url.searchParams.delete('hide');
  Object.entries(selectionQuery(choices, selected)).forEach(([key, value]) => url.searchParams.set(key, value));
  window.location.href = url.toString();
};

const el = document.getElementById('net-worth-account-picker');
const report = el && pageData('net-worth-report-data', NetWorthReportFromJSON);

if (el && report) {
  createRoot(el).render(
    <NetWorthAccountPicker
      choices={report.accountChoices}
      selectedIds={report.selectedAccountIds}
      onApply={reloadWith(report.accountChoices)}
    />,
  );
}
