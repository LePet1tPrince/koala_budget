import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { SpendingReportFromJSON } from 'api-client';

import Icon from '../common/Icon';
import PickerPopover, { PickerActions } from '../common/PickerPopover';

import { pageData } from './report-data';

// Read by `apps/reports/filters.py`; the path keeps it to this book's report.
const remember = (groups, accounts) => {
  const value = groups.size || accounts.size ? `${[...groups].join('.')}|${[...accounts].join('.')}` : '';
  const maxAge = value ? 60 * 60 * 24 * 365 : 0;
  document.cookie = `spending_hidden=${value}; path=${window.location.pathname}; max-age=${maxAge}; SameSite=Lax`;
};

const Checkbox = ({ checked, indeterminate = false, onChange, className = '', children }) => (
  <label className={`flex items-center gap-2 cursor-pointer py-0.5 ${className}`}>
    <input
      type="checkbox"
      className="checkbox checkbox-xs"
      checked={checked}
      ref={(input) => {
        if (input) input.indeterminate = indeterminate;
      }}
      onChange={onChange}
    />
    <span>{children}</span>
  </label>
);

const FilterPanel = ({ filters, close }) => {
  const [groups, setGroups] = useState(() => new Set(filters.hiddenGroupIds));
  const [accounts, setAccounts] = useState(() => new Set(filters.hiddenAccountIds));

  const toggleGroup = (group) => {
    const show = groups.has(group.id) || group.accounts.some((a) => accounts.has(a.id));
    const nextGroups = new Set(groups);
    const nextAccounts = new Set(accounts);
    group.accounts.forEach((a) => nextAccounts.delete(a.id));
    if (show) nextGroups.delete(group.id);
    else nextGroups.add(group.id);
    setGroups(nextGroups);
    setAccounts(nextAccounts);
  };

  const toggleAccount = (group, account) => {
    const nextGroups = new Set(groups);
    const nextAccounts = new Set(accounts);
    if (nextGroups.delete(group.id)) {
      // Showing one account of a hidden group: the others stay hidden one by one.
      group.accounts.forEach((a) => a.id !== account.id && nextAccounts.add(a.id));
    } else if (!nextAccounts.delete(account.id)) {
      nextAccounts.add(account.id);
    }
    setGroups(nextGroups);
    setAccounts(nextAccounts);
  };

  const apply = () => {
    remember(groups, accounts);
    close();
    window.location.reload();
  };

  const sections = [
    ['income', 'Income'],
    ['expense', 'Expenses'],
  ];

  return (
    <div className="flex flex-col gap-3 w-72 max-w-full" data-testid="spending-filter-panel">
      <button
        type="button"
        className="link link-primary text-sm self-start"
        onClick={() => {
          setGroups(new Set());
          setAccounts(new Set());
        }}
      >
        Show all
      </button>
      <div className="max-h-80 overflow-y-auto text-sm">
        {sections.map(([type, label]) => (
          <fieldset key={type} className="mb-3">
            <legend className="font-bold mb-1">{label}</legend>
            {filters.groups
              .filter((group) => group.type === type)
              .map((group) => {
                const groupHidden = groups.has(group.id);
                const numHidden = group.accounts.filter((a) => accounts.has(a.id)).length;
                return (
                  <div key={group.id}>
                    <Checkbox
                      className="font-semibold"
                      checked={!groupHidden && numHidden === 0}
                      indeterminate={!groupHidden && numHidden > 0 && numHidden < group.accounts.length}
                      onChange={() => toggleGroup(group)}
                    >
                      {group.name}
                    </Checkbox>
                    {group.accounts.map((account) => (
                      <Checkbox
                        key={account.id}
                        className="pl-6"
                        checked={!groupHidden && !accounts.has(account.id)}
                        onChange={() => toggleAccount(group, account)}
                      >
                        {account.name}
                      </Checkbox>
                    ))}
                  </div>
                );
              })}
          </fieldset>
        ))}
      </div>
      <PickerActions onCancel={close} onApply={apply} />
    </div>
  );
};

const SpendingFilter = ({ filters }) => {
  const numHidden = filters.hiddenGroupIds.length + filters.hiddenAccountIds.length;
  return (
    <PickerPopover
      label={numHidden ? `Filter (${numHidden} hidden)` : 'Filter'}
      icon={<Icon name="filter" className="w-4 h-4" />}
      testId="spending-filter-trigger"
      panelClassName="w-max"
    >
      {({ close }) => <FilterPanel filters={filters} close={close} />}
    </PickerPopover>
  );
};

const el = document.getElementById('spending-filter');
const report = pageData('spending-report-data', SpendingReportFromJSON);
if (el && report) createRoot(el).render(<SpendingFilter filters={report.filters} />);
