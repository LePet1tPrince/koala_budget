'use strict';
/**
 * Net worth by month: a diverging stacked bar per month-end. Every segment is
 * signed by what it does to net worth -- assets stack up from zero, debts stack
 * down from it -- so a bar's top is what you own, its bottom what you owe, and a
 * line marks their total wherever the two sides are both drawn.
 *
 * A filter (`#net-worth-filter`) narrows the chart to an account type, a group or
 * one account. Above every bar sits the selection's change from the month before;
 * the label shrinks to fit the bar's slot -- arrow beside `+$1,235`, then arrow over
 * `+$1.2K`, then the coloured arrow alone, then nothing (`pickTier`).
 *
 * A group or account can cross zero (an overdrawn account, a card in credit):
 * its part on the unexpected side is its own dataset, stacked beyond the bands
 * on their natural side and hatched; the legend and tooltip still treat it as one.
 *
 * Hue order is per side and was run through the dataviz palette validator in
 * both modes (adjacent segments, including the pair meeting at zero):
 *   light: #e34948 #4a3aa7 #e87ba4 | #2a78d6 #eb6834 #1baf7a #eda100 #008300
 *   dark:  #e66767 #9085e9 #d55181 | #3987e5 #d95926 #199e70 #c98500 #008300
 * (listed bottom → top). Each side folds its tail into "Other" to fit: the
 * server folds groups (5 asset bands, 3 debt bands), `foldAccounts` a group's accounts.
 */
import Chart from 'chart.js/auto';
import { formatMoney, formatMoneyShort, toCents } from '../common/amount';
import { GRID, getInk, getSurface, isDarkTheme, monthLabel } from './chart-theme';

// Nearest zero first.
const ASSET_HUES = {
  light: ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#008300'],
  dark: ['#3987e5', '#d95926', '#199e70', '#c98500', '#008300'],
};
const DEBT_HUES = {
  light: ['#e87ba4', '#4a3aa7', '#e34948'],
  dark: ['#d55181', '#9085e9', '#e66767'],
};

const GAP = 2; // px of surface between stacked segments
const LABEL_FONT_SIZE = 11;
const LABEL_SPACING = 4; // px kept clear between neighbouring labels
const ARROW_WIDTH = 8;
const ARROW_HEIGHT = 6;
const ARROW_TEXT_GAP = 3;
const TOP_ROOM = 30; // px above the plot for the tallest label: an arrow over a figure

const hueFor = (type, slot) => {
  const hues = (type === 'asset' ? ASSET_HUES : DEBT_HUES)[isDarkTheme() ? 'dark' : 'light'];
  return hues[Math.min(slot, hues.length - 1)];
};

// The theme's own up/down colours, the ones the report table's change cells use.
const statusColor = (name, fallback) =>
  getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim() || fallback;

const hatches = new Map();
function hatch(color) {
  if (hatches.has(color)) return hatches.get(color);
  const tile = document.createElement('canvas');
  tile.width = 8;
  tile.height = 8;
  const ctx = tile.getContext('2d');
  ctx.globalAlpha = 0.25;
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, 8, 8);
  ctx.globalAlpha = 1;
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(-2, 2);
  ctx.lineTo(2, -2);
  ctx.moveTo(0, 8);
  ctx.lineTo(8, 0);
  ctx.moveTo(6, 10);
  ctx.lineTo(10, 6);
  ctx.stroke();
  const pattern = ctx.createPattern(tile, 'repeat');
  hatches.set(color, pattern);
  return pattern;
}

/** Sum aligned value lists in cents, so a long stack never drifts by a float's worth. */
const sumCents = (lists, length) => {
  const totals = new Array(length).fill(0);
  lists.forEach((values) => values.forEach((value, i) => (totals[i] += toCents(value))));
  return totals;
};

/**
 * A group's accounts as segments: the side's hue count at most, largest latest
 * balance first, the rest summed into one "Other" segment in the last hue.
 */
function foldAccounts(accounts, otherName) {
  const limit = (accounts[0].type === 'asset' ? ASSET_HUES : DEBT_HUES).light.length;
  const ranked = [...accounts].sort((a, b) => Math.abs(b.values.at(-1)) - Math.abs(a.values.at(-1)));
  const segments = ranked.map((account, slot) => ({ ...account, slot }));
  if (segments.length <= limit) return segments;
  const tail = segments.slice(limit - 1);
  const other = sumCents(
    tail.map((account) => account.values),
    tail[0].values.length,
  ).map((cents) => cents / 100);
  return [
    ...segments.slice(0, limit - 1),
    { name: otherName, type: accounts[0].type, values: other, slot: limit - 1, members: tail.map((a) => a.id) },
  ];
}

/**
 * What a filter value (`all`, `type:asset`, `group:7`, `account:12`) puts on the
 * chart: the stacked `segments` (each {name, type, values, slot}) and the
 * selection's month-end `totals` with the balance the month before (`opening`),
 * both from its accounts.
 */
function selectionData(model, value, otherName) {
  const [kind, key] = value.split(':');
  let accounts = model.accounts;
  let segments;
  if (kind === 'type') {
    accounts = accounts.filter((account) => account.type === key);
    segments = model.bands.filter((band) => band.type === key);
  } else if (kind === 'group' || kind === 'account') {
    const id = Number(key);
    const groupId = kind === 'group' ? id : model.accounts.find((account) => account.id === id)?.groupId;
    const folded = foldAccounts(
      model.accounts.filter((account) => account.groupId === groupId),
      otherName,
    );
    if (kind === 'group') {
      accounts = model.accounts.filter((account) => account.groupId === groupId);
      segments = folded;
    } else {
      accounts = model.accounts.filter((account) => account.id === id);
      // An account keeps the colour it has in its group's view.
      const slot = folded.find((segment) => segment.id === id || segment.members?.includes(id))?.slot ?? 0;
      segments = accounts.map((account) => ({ ...account, slot }));
    }
  } else {
    segments = model.bands;
  }
  const length = model.labels.length;
  const totals = sumCents(
    accounts.map((account) => account.values),
    length,
  );
  const opening = accounts.reduce((cents, account) => cents + toCents(account.opening), 0);
  return {
    segments,
    totals: totals.map((cents) => cents / 100),
    deltas: totals.map((cents, i) => (cents - (i === 0 ? opening : totals[i - 1])) / 100),
  };
}

/**
 * One bar dataset per (segment, side) with any value: first every segment's part
 * on its natural side (assets up, debts down), then the crossed parts, so each
 * stack runs natural segments from zero outwards and crossed ones beyond them.
 * A line for the total joins them when any month draws on both sides.
 */
function buildDatasets(segments, totals, totalLabel) {
  const natural = [];
  const crossed = [];
  segments.forEach((segment, index) => {
    const up = segment.type === 'asset';
    const own = segment.values.map((v) => ((up ? v > 0 : v < 0) ? v : null));
    const other = segment.values.map((v) => ((up ? v < 0 : v > 0) ? v : null));
    if (own.some((v) => v !== null)) natural.push({ index, data: own, crossed: false });
    if (other.some((v) => v !== null)) crossed.push({ index, data: other, crossed: true });
  });
  const parts = [...natural, ...crossed];
  const primary = new Set();
  const bars = parts.map((part) => {
    const isPrimary = !primary.has(part.index);
    primary.add(part.index);
    return {
      type: 'bar',
      label: segments[part.index].name,
      data: part.data,
      segment: part.index,
      crossed: part.crossed,
      primary: isPrimary,
      stack: 'balances',
      maxBarThickness: 24,
      borderRadius: 4,
      borderSkipped: 'start',
      order: 1,
    };
  });

  const length = totals.length;
  const mixed = Array.from({ length }, (_, i) => {
    const values = bars.map((bar) => bar.data[i]).filter((v) => v !== null);
    return values.some((v) => v > 0) && values.some((v) => v < 0);
  }).some(Boolean);
  if (!mixed) return bars;
  return [
    ...bars,
    {
      type: 'line',
      label: totalLabel,
      data: totals,
      stack: 'total',
      isTotal: true,
      borderWidth: 2,
      pointRadius: 3,
      pointBorderWidth: 2,
      pointHoverRadius: 5,
      tension: 0,
      fill: false,
      order: 0,
    },
  ];
}

/** Per month: the index of the outermost bar dataset on each side, and the top of the up stack. */
function stackEdges(datasets, length) {
  return Array.from({ length }, (_, i) => {
    const edge = { top: null, bottom: null, upTotal: 0 };
    datasets.forEach((dataset, index) => {
      if (dataset.type !== 'bar') return;
      const v = dataset.data[i];
      if (v > 0) {
        edge.top = index;
        edge.upTotal += v;
      } else if (v < 0) {
        edge.bottom = index;
      }
    });
    return edge;
  });
}

// Every colour is set here, before the chart exists and again on a theme flip:
// a dataset left without one would be painted by Chart.js's own Colors plugin.
function applyColors(chart, canvas) {
  const ink = getInk(canvas);
  const surface = getSurface(canvas);
  const state = chart.$netWorth;
  state.ink = ink;
  state.up = statusColor('success', '#0aac23');
  state.down = statusColor('error', '#dc3c3d');
  chart.data.datasets.forEach((dataset) => {
    if (dataset.isTotal) {
      dataset.borderColor = ink;
      dataset.backgroundColor = ink;
      dataset.pointBackgroundColor = ink;
      dataset.pointBorderColor = surface;
      dataset.pointHoverBackgroundColor = ink;
      dataset.pointHoverBorderColor = surface;
      return;
    }
    const segment = state.segments[dataset.segment];
    const color = hueFor(segment.type, segment.slot);
    dataset.segmentColor = color;
    dataset.backgroundColor = dataset.crossed ? hatch(color) : color;
    // The gap between stacked segments is a surface-coloured edge on each
    // segment's far side -- none on the outermost one, which keeps its rounded end.
    dataset.borderColor = surface;
    dataset.borderWidth = (ctx) => {
      const v = ctx.raw;
      const edge = chart.$netWorth.edges[ctx.dataIndex];
      if (!v || !edge) return 0;
      if (v > 0) return ctx.datasetIndex === edge.top ? 0 : { top: GAP, right: 0, bottom: 0, left: 0 };
      return ctx.datasetIndex === edge.bottom ? 0 : { top: 0, right: 0, bottom: GAP, left: 0 };
    };
  });
  chart.options.plugins.legend.labels.color = ink;
  chart.options.scales.x.ticks.color = ink;
  chart.options.scales.y.ticks.color = ink;
  chart.options.scales.y.grid.color = GRID;
}

const labelFont = () => `600 ${LABEL_FONT_SIZE}px ${Chart.defaults.font.family}`;

/**
 * The richest change label that fits every month's slot: the arrow beside the
 * whole figure, then the arrow over a compact one, then the arrow alone; null
 * when even the arrow would collide. One tier for every bar, so neighbouring
 * labels never mix styles.
 */
const TIERS = [
  { name: 'figure', text: (d) => formatMoneyShort(d, { plus: true }), stacked: false },
  { name: 'compact', text: (d) => formatMoneyShort(d, { plus: true, compact: true }), stacked: true },
];
const labelWidth = (ctx, tier, delta) =>
  ctx.measureText(tier.text(delta)).width + (tier.stacked ? 0 : ARROW_WIDTH + ARROW_TEXT_GAP);

function pickTier(ctx, deltas, slot) {
  const room = slot - LABEL_SPACING;
  const fitting = TIERS.find((tier) => Math.max(...deltas.map((d) => labelWidth(ctx, tier, d))) <= room);
  if (fitting) return fitting;
  return ARROW_WIDTH <= room ? { name: 'arrow', text: null } : null;
}

function drawArrow(ctx, x, bottom, delta, state) {
  ctx.beginPath();
  if (delta > 0) {
    ctx.fillStyle = state.up;
    ctx.moveTo(x - ARROW_WIDTH / 2, bottom);
    ctx.lineTo(x + ARROW_WIDTH / 2, bottom);
    ctx.lineTo(x, bottom - ARROW_HEIGHT);
  } else if (delta < 0) {
    ctx.fillStyle = state.down;
    ctx.moveTo(x - ARROW_WIDTH / 2, bottom - ARROW_HEIGHT);
    ctx.lineTo(x + ARROW_WIDTH / 2, bottom - ARROW_HEIGHT);
    ctx.lineTo(x, bottom);
  } else {
    // No change: a short level dash in ink.
    ctx.fillStyle = state.ink;
    ctx.globalAlpha = 0.5;
    ctx.rect(x - ARROW_WIDTH / 2, bottom - ARROW_HEIGHT / 2 - 1, ARROW_WIDTH, 2);
  }
  ctx.fill();
  ctx.globalAlpha = 1;
}

/** The zero baseline over the bars, and each month's change from the month before above its bar. */
const changeLabels = {
  id: 'netWorthChangeLabels',
  afterDatasetsDraw(chart) {
    const state = chart.$netWorth;
    if (!state) return;
    const { ctx, chartArea, scales } = chart;
    const { x, y } = scales;

    const zero = y.getPixelForValue(0);
    if (zero >= chartArea.top && zero <= chartArea.bottom) {
      ctx.save();
      ctx.strokeStyle = state.ink;
      ctx.globalAlpha = 0.6;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(chartArea.left, Math.round(zero) + 0.5);
      ctx.lineTo(chartArea.right, Math.round(zero) + 0.5);
      ctx.stroke();
      ctx.restore();
    }

    const { deltas, edges } = state;
    const slot = deltas.length > 1 ? Math.abs(x.getPixelForValue(1) - x.getPixelForValue(0)) : chartArea.width;
    ctx.save();
    ctx.font = labelFont();
    const tier = pickTier(ctx, deltas, slot);
    // Which tier drew, for tests and inspection: figure / compact / arrow / none.
    const drawn = tier ? tier.name : 'none';
    if (chart.canvas.dataset.changeLabels !== drawn) chart.canvas.dataset.changeLabels = drawn;
    if (!tier) {
      ctx.restore();
      return;
    }
    const lift = state.hasTotal ? 8 : 4; // clear of the total line's point
    ctx.textBaseline = 'alphabetic';
    deltas.forEach((delta, i) => {
      const centre = x.getPixelForValue(i);
      const bottom = y.getPixelForValue(edges[i].upTotal) - lift;
      if (!tier.text) {
        drawArrow(ctx, centre, bottom, delta, state);
        return;
      }
      const text = tier.text(delta);
      const width = labelWidth(ctx, tier, delta);
      // Centred on the bar, but never past the canvas edge at either end.
      const left = Math.min(Math.max(centre - width / 2, 0), chart.width - width);
      ctx.fillStyle = state.ink;
      ctx.textAlign = 'left';
      if (tier.stacked) {
        ctx.fillText(text, left, bottom);
        drawArrow(ctx, left + width / 2, bottom - LABEL_FONT_SIZE - ARROW_TEXT_GAP, delta, state);
      } else {
        ctx.fillText(text, left + ARROW_WIDTH + ARROW_TEXT_GAP, bottom);
        drawArrow(ctx, left + ARROW_WIDTH / 2, bottom - 2, delta, state);
      }
    });
    ctx.restore();
  },
};

/**
 * The Net Worth chart. `model`: {labels: [ISO month end], bands: [{name, type, values}],
 * accounts: [{id, name, groupId, type, opening, values}]} -- numbers, signed as the
 * contribution to net worth. `filter`: the `<select>` of `all` / `type:…` / `group:…` /
 * `account:…` options, each optionally with a `data-label` naming its total.
 */
export function drawCompositionChart(canvas, model, filter) {
  if (!model.bands.length) return;
  // A band's hue is its place on its own side, fixed here so a filter never repaints it.
  const slots = { asset: 0, liability: 0 };
  model = { ...model, bands: model.bands.map((band) => ({ ...band, slot: slots[band.type]++ })) };
  const otherName = canvas.dataset.otherLabel || 'Other accounts';
  const changeName = canvas.dataset.changeLabel || 'Change from previous month';
  const baseAria = canvas.getAttribute('aria-label') || '';

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    layout: { padding: { top: TOP_ROOM } },
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: {
        labels: {
          usePointStyle: true,
          pointStyle: 'rectRounded',
          boxHeight: 8,
          // One entry per segment (a segment may be two datasets), then the line.
          generateLabels: (c) => {
            const state = c.$netWorth;
            if (!state) return []; // the first, empty draw before `show`
            const items = state.segments.map((segment) => {
              const color = hueFor(segment.type, segment.slot);
              return {
                text: segment.name,
                fillStyle: color,
                strokeStyle: color,
                fontColor: c.options.plugins.legend.labels.color,
                hidden: false,
              };
            });
            const total = c.data.datasets.find((d) => d.isTotal);
            if (total) {
              items.push({
                text: total.label,
                fillStyle: total.borderColor,
                strokeStyle: total.borderColor,
                fontColor: c.options.plugins.legend.labels.color,
                pointStyle: 'line',
                lineWidth: 2,
                hidden: false,
              });
            }
            return items;
          },
        },
        // The filter narrows the chart; the legend only names what is drawn.
        onClick: () => {},
      },
      tooltip: {
        // One line per segment with its whole signed balance, whichever part is hovered.
        filter: (item) => {
          if (item.dataset.isTotal || !item.dataset.primary) return false;
          return item.chart.$netWorth.segments[item.dataset.segment].values[item.dataIndex] !== 0;
        },
        itemSort: (a, b) => a.dataset.segment - b.dataset.segment,
        callbacks: {
          label: (item) => {
            const segment = item.chart.$netWorth.segments[item.dataset.segment];
            return `${segment.name}: ${formatMoney(segment.values[item.dataIndex])}`;
          },
          labelColor: (item) => {
            const color = item.dataset.segmentColor;
            return { borderColor: color, backgroundColor: color };
          },
          footer: (items) => {
            if (!items.length) return '';
            const state = items[0].chart.$netWorth;
            const i = items[0].dataIndex;
            const delta = state.deltas[i];
            const lines = [];
            if (state.segments.length > 1) lines.push(`${state.totalLabel}: ${formatMoney(state.totals[i])}`);
            lines.push(`${changeName}: ${delta > 0 ? '+' : ''}${formatMoney(delta)}`);
            return lines;
          },
        },
      },
    },
    scales: {
      x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true } },
      y: {
        stacked: true,
        border: { display: false },
        grid: {},
        // One style per axis: compact once the axis reaches 10,000 either way.
        ticks: {
          callback(value) {
            return formatMoneyShort(value, { compact: Math.max(Math.abs(this.max), Math.abs(this.min)) >= 10000 });
          },
        },
      },
    },
  };

  const chart = new Chart(canvas, {
    type: 'bar',
    data: { labels: model.labels.map(monthLabel), datasets: [] },
    options,
    plugins: [changeLabels],
  });

  const show = (value) => {
    const option = filter?.querySelector(`option[value="${CSS.escape(value)}"]`);
    const totalLabel = option?.dataset.label || option?.textContent.trim() || '';
    const { segments, totals, deltas } = selectionData(model, value, otherName);
    const datasets = buildDatasets(segments, totals, totalLabel);
    chart.$netWorth = {
      segments,
      totals,
      deltas,
      totalLabel,
      hasTotal: datasets.some((d) => d.isTotal),
      edges: stackEdges(datasets, model.labels.length),
    };
    chart.data.datasets = datasets;
    // A single segment with no total line needs no legend: the filter names it.
    chart.options.plugins.legend.display = segments.length > 1 || chart.$netWorth.hasTotal;
    applyColors(chart, canvas);
    canvas.setAttribute('aria-label', totalLabel ? `${baseAria}: ${totalLabel}` : baseAria);
    chart.update();
  };

  // The filter's choice rides in the URL (`?show=`), so it survives the month picker's reload.
  const params = new URLSearchParams(window.location.search);
  const initial = params.get('show');
  if (filter && initial && filter.querySelector(`option[value="${CSS.escape(initial)}"]`)) filter.value = initial;
  show(filter ? filter.value : 'all');

  filter?.addEventListener('change', () => {
    const url = new URL(window.location);
    if (filter.value === 'all') url.searchParams.delete('show');
    else url.searchParams.set('show', filter.value);
    window.history.replaceState(null, '', url);
    show(filter.value);
  });

  new MutationObserver(() => {
    applyColors(chart, canvas);
    chart.update('none');
  }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

  return chart;
}
