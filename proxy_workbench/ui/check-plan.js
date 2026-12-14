(() => {
  'use strict';

  function simulate(plan, outcomes) {
    if (!plan || typeof plan !== 'object' || Array.isArray(plan)) throw new TypeError('Invalid plan');
    const {targets, attempts, required, allowed, fail_fast} = plan;
    if (!Number.isInteger(targets) || targets < 1 || targets > 20 ||
        !Number.isInteger(attempts) || attempts < 1 || attempts > 100 ||
        !Number.isInteger(required) || required < 1 || required > attempts ||
        allowed !== attempts - required || typeof fail_fast !== 'boolean') {
      throw new TypeError('Invalid plan');
    }
    if (!Array.isArray(outcomes) || outcomes.length !== targets) throw new TypeError('Invalid outcomes');
    for (const series of outcomes) {
      if (typeof series !== 'string' || series.length !== attempts || /[^+?-]/.test(series)) {
        throw new TypeError('Invalid outcomes');
      }
    }

    const rows = outcomes.map(() => ({passed: 0, failed: 0, remaining: attempts, needed: required, state: 'pending'}));
    const total = targets * attempts;
    let processed = 0, stop = null, next = null;
    // One round visits every target before the next attempt begins.
    while (processed < total) {
      const target = processed % targets;
      const attempt = Math.floor(processed / targets) + 1;
      const outcome = outcomes[target][attempt - 1];
      if (outcome === '?') {
        next = {target, attempt};
        break;
      }
      const row = rows[target];
      processed++;
      row.remaining--;
      if (outcome === '+') row.passed++;
      else row.failed++;
      row.needed = Math.max(0, required - row.passed);
      if (!row.needed) row.state = 'passed';
      if (row.failed > allowed) row.state = 'failed';
      if (fail_fast && row.state === 'failed' && processed < total) {
        stop = {target, attempt};
        break;
      }
    }
    const state = rows.some(row => row.state === 'failed') ? 'failed' :
      rows.every(row => row.state === 'passed') ? 'passed' : 'pending';
    return {state, processed, skipped: stop ? total - processed : 0, stop, next, rows};
  }

  window.PWBCheckPlan = {simulate};
})();
