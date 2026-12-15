'use strict';

const snapshots = JSON.parse(document.querySelector('#snapshots').textContent);
const refresh = document.querySelector('#refresh');
const clock = document.querySelector('#snapshot-time');
const cards = [...document.querySelectorAll('[data-metric]')];
const lastVerified = new Map();
let next = 0;

function showTime(node, at, fullDate) {
  node.dateTime = at;
  node.textContent = (fullDate ? at.slice(0, 10) + ' ' : '') + at.slice(11, 16) + ' UTC';
}

function applySnapshot() {
  const { at, counts } = snapshots[next];
  showTime(clock, at, true);

  for (const card of cards) {
    const name = card.dataset.metric;
    const current = Object.prototype.hasOwnProperty.call(counts, name);
    if (current) lastVerified.set(name, { at, count: counts[name] });

    const observation = lastVerified.get(name);
    const observed = card.querySelector('time');
    const state = current ? 'Current' : (observation ? 'Stale' : 'Unavailable');
    card.dataset.freshness = state.toLowerCase();
    card.querySelector('.count').textContent = observation ? String(observation.count) : '—';
    card.querySelector('.freshness').textContent = state;
    observed.parentElement.hidden = !observation;
    if (observation) showTime(observed, observation.at, observation.at.slice(0, 10) !== at.slice(0, 10));
  }

  next += 1;
  refresh.disabled = next === snapshots.length;
}

refresh.addEventListener('click', applySnapshot);
applySnapshot();
