import { NetWorthReportFromJSON } from 'api-client';

import { drawCompositionChart } from './net-worth-composition-chart';

import { isoDate, numbers, onReady, pageData } from './report-data';

/**
 * The Net Worth page's chart, from the `GET …/reports/api/net-worth/` body the page
 * embeds for its own months (`#net-worth-report-data`).
 */
const chartModel = (composition) => ({
  labels: composition.dates.map(isoDate),
  bands: composition.bands.map((band) => ({ name: band.name, type: band.type, values: numbers(band.values) })),
  accounts: composition.accounts.map((account) => ({
    id: account.id,
    name: account.name,
    groupId: account.groupId,
    type: account.type,
    opening: Number(account.opening),
    values: numbers(account.values),
  })),
});

onReady(() => {
  const canvas = document.getElementById('net-worth-composition-chart');
  const report = pageData('net-worth-report-data', NetWorthReportFromJSON);
  if (!canvas || !report?.composition) return;
  drawCompositionChart(canvas, chartModel(report.composition), document.getElementById('net-worth-filter'));
});
