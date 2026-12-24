/* globals ngettext, interpolate */

import { AApi } from 'api-client';
import { apiJson, getApiConfiguration } from '../api';
import { formatMoney } from '../common/amount';

/*
  The Inbox figures in the app chrome (templates/web/components/app_nav_menu_items.html
  and the mobile dock), refreshed after a write without a page load. The nav is
  rendered twice (sidebar and mobile menu), so every match is updated.
*/

const each = (selector, update) => document.querySelectorAll(selector).forEach(update);

function show(state) {
  each('[data-nav-inbox-count]', (el) => {
    el.textContent = state.inbox_count;
    el.hidden = state.inbox_count === 0;
    if (el.title) {
      el.title = interpolate(
        ngettext(
          'Sort %s transaction in Categorize Mode',
          'Sort %s transactions in Categorize Mode',
          state.inbox_count,
        ),
        [state.inbox_count],
      );
    }
  });
  state.feed_institutions
    .flatMap((institution) => institution.accounts)
    .forEach((account) => {
      const count = account.uncategorized_count;
      each(`[data-nav-account-count="${account.id}"]`, (el) => {
        el.textContent = count > 99 ? '99+' : count;
        el.parentElement.hidden = count === 0;
      });
      each(`[data-nav-account-balance="${account.id}"]`, (el) => {
        el.textContent = formatMoney(account.balance);
      });
    });
}

let latest = 0;

/** Re-read the nav figures for `book`. A failure leaves the ones on screen. */
export async function refreshInboxNav(book) {
  latest += 1;
  const request = latest;
  try {
    const api = new AApi(getApiConfiguration(window.location.origin));
    const state = await apiJson(api.navStateRetrieveRaw(book.params));
    if (request === latest) show(state);
  } catch (err) {
    console.error('Failed to refresh the Inbox figures in the nav:', err);
  }
}
