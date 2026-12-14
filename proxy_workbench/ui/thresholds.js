(() => {
  'use strict';
  const count = n => Number.isSafeInteger(n) && n >= 0;
  const record = value => value !== null && typeof value === 'object' && !Array.isArray(value);
  function check(valid) {
    if (!valid) throw new TypeError('Invalid threshold analysis');
  }

  function validate(data) {
    check(record(data));
    const {attempts, required, complete, partial, empty, invalid, unnumbered, levels} = data;
    check(count(attempts) && attempts >= 1 && attempts <= 100 &&
      count(required) && required >= 1 && required <= attempts &&
      [complete, partial, empty, invalid, unnumbered].every(count) &&
      Array.isArray(levels) && levels.length === attempts);
    const total = complete + partial + empty;
    const current = levels[required - 1];
    check(count(total) && record(current) && count(current.passed) && count(current.failed));

    function checkCounts(row, previous) {
      check(record(row) && [row.passed, row.failed, row.unknown].every(count) &&
        row.passed + row.failed + row.unknown === total);
      if (previous) check(row.passed <= previous.passed && row.failed >= previous.failed);
    }

    let previousTargets;
    for (const [index, level] of levels.entries()) {
      checkCounts(level, levels[index - 1]);
      const {gained, lost, targets} = level;
      check(level.required === index + 1 && count(gained) && count(lost));
      // Only a switch between two certain verdicts counts as a gain or loss.
      if (gained) check(gained <= level.passed - current.passed && gained <= current.failed - level.failed);
      if (lost) check(lost <= current.passed - level.passed && lost <= level.failed - current.failed);
      check(Array.isArray(targets) && targets.length >= 1 && targets.length <= 20 &&
        (!previousTargets || targets.length === previousTargets.size));
      const indexed = new Map();
      for (const row of targets) {
        check(record(row) && count(row.target) && row.target < targets.length && !indexed.has(row.target));
        checkCounts(row, previousTargets?.get(row.target));
        indexed.set(row.target, row);
      }
      previousTargets = indexed;
    }
  }

  function transitions(data) {
    validate(data);
    return data.levels.filter((level, index, levels) => {
      if (!index || level.required === data.required) return true;
      const previous = levels[index - 1];
      return level.passed !== previous.passed || level.failed !== previous.failed || level.unknown !== previous.unknown;
    });
  }

  function bottlenecks(level) {
    check(Array.isArray(level?.targets));
    for (const row of level.targets) check(record(row) && [row.target, row.failed, row.unknown].every(count));
    return level.targets.slice().sort((a, b) => b.failed - a.failed || b.unknown - a.unknown || a.target - b.target);
  }

  function csv(data) {
    validate(data);
    const lines = ['attempts,current_required,required,passed,failed,unknown,gained,lost'];
    for (const {required, passed, failed, unknown, gained, lost} of data.levels) {
      const fields = [data.attempts, data.required, required, passed, failed, unknown, gained, lost];
      check(fields.every(count));
      lines.push(fields.join(','));
    }
    return new Blob([lines.join('\r\n') + '\r\n'], {type: 'text/csv;charset=utf-8'});
  }

  window.PWBThresholds = {csv, transitions, bottlenecks};
})();
