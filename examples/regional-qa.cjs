'use strict';
/*
 * Playwright Test adapter for Proxy Workbench regional QA of your own site.
 *
 * Reads the artifact written by
 *   python -m proxy_workbench.regional_projects ... --out regional-projects.json
 * and returns a Playwright `projects` array, one project per verified
 * 127.0.0.1 group port. Nothing else is changed: no locale, time zone,
 * user agent, headers or retries are set here.
 *
 * Throws (so CI fails instead of passing with zero tests) when the artifact is
 * missing, malformed, stale, records an error, lists no verified port, or is
 * strict and lists skipped ports.
 *
 *   // playwright.config.js
 *   const { regionalProjects } = require('./regional-qa.cjs');
 *   module.exports = { projects: regionalProjects('regional-projects.json') };
 *
 * A test reads its country from testInfo.project.metadata.regionQa.country.
 * No dependencies; Node.js 18 or newer.
 */
const fs = require('node:fs');

const SCHEMA = 1;
const KIND = 'proxy-workbench/regional-projects';
const HOST = '127.0.0.1';
const MAX_BYTES = 256 * 1024;
const MAX_ENTRIES = 64;
const MIN_MAX_AGE = 60;
const MAX_MAX_AGE = 24 * 3600;
const CLOCK_SKEW = 60;
const NAME = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$/;
const COUNTRY = /^[A-Z]{2}$/;
const REASON = /^[a-z0-9_]{1,64}$/;
const DOC_KEYS = ['error', 'generated_at', 'kind', 'max_age_seconds', 'projects', 'schema',
  'skipped', 'strict'];
const PROJECT_KEYS = ['country', 'name', 'port'];
const SKIPPED_KEYS = ['country', 'name', 'reason'];

class RegionalProjectsError extends Error {
  constructor(code, detail) {
    super(detail ? `regional QA: ${code}: ${detail}` : `regional QA: ${code}`);
    this.name = 'RegionalProjectsError';
    this.code = code;
  }
}

function fail(code, detail) {
  throw new RegionalProjectsError(code, detail);
}

function isPlainObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    && Object.getPrototypeOf(value) === Object.prototype;
}

function exactKeys(value, keys, where) {
  if (!isPlainObject(value)) fail('invalid_schema', `${where} must be an object`);
  const actual = Object.keys(value).sort();
  if (actual.length !== keys.length || actual.some((key, index) => key !== keys[index])) {
    fail('invalid_schema', `${where} must have exactly: ${keys.join(', ')}`);
  }
}

function isInt(value, min, max) {
  return Number.isSafeInteger(value) && value >= min && value <= max;
}

function checkEntry(row, keys, where, names) {
  exactKeys(row, keys, where);
  if (typeof row.name !== 'string' || !NAME.test(row.name)) fail('invalid_schema', `${where}.name`);
  if (typeof row.country !== 'string' || !COUNTRY.test(row.country) || row.country === 'ZZ') {
    fail('invalid_schema', `${where}.country`);
  }
  if (names.has(row.name)) fail('invalid_schema', `duplicate name ${row.name}`);
  names.add(row.name);
}

/** Validate a parsed artifact. Returns it unchanged or throws RegionalProjectsError. */
function validateArtifact(doc, options = {}) {
  exactKeys(doc, DOC_KEYS, 'artifact');
  if (doc.schema !== SCHEMA || doc.kind !== KIND) fail('invalid_schema', 'unknown schema or kind');
  if (!isInt(doc.generated_at, 1, Number.MAX_SAFE_INTEGER)) fail('invalid_schema', 'generated_at');
  if (!isInt(doc.max_age_seconds, MIN_MAX_AGE, MAX_MAX_AGE)) fail('invalid_schema', 'max_age_seconds');
  if (typeof doc.strict !== 'boolean') fail('invalid_schema', 'strict');
  if (doc.error !== null && (typeof doc.error !== 'string' || !REASON.test(doc.error))) {
    fail('invalid_schema', 'error');
  }
  for (const key of ['projects', 'skipped']) {
    if (!Array.isArray(doc[key]) || doc[key].length > MAX_ENTRIES) fail('invalid_schema', key);
  }
  const names = new Set();
  const ports = new Set();
  doc.projects.forEach((row, index) => {
    checkEntry(row, PROJECT_KEYS, `projects[${index}]`, names);
    if (!isInt(row.port, 1, 65535)) fail('invalid_schema', `projects[${index}].port`);
    if (ports.has(row.port)) fail('invalid_schema', `duplicate port ${row.port}`);
    ports.add(row.port);
  });
  doc.skipped.forEach((row, index) => {
    checkEntry(row, SKIPPED_KEYS, `skipped[${index}]`, names);
    if (typeof row.reason !== 'string' || !REASON.test(row.reason) || row.reason === 'ok') {
      fail('invalid_schema', `skipped[${index}].reason`);
    }
  });

  const nowSeconds = Math.floor((options.now === undefined ? Date.now() : options.now) / 1000);
  let limit = doc.max_age_seconds;
  if (options.maxAgeSeconds !== undefined) {
    if (!isInt(options.maxAgeSeconds, 1, MAX_MAX_AGE)) fail('invalid_option', 'maxAgeSeconds');
    limit = Math.min(limit, options.maxAgeSeconds);
  }
  const age = nowSeconds - doc.generated_at;
  if (age < -CLOCK_SKEW) fail('artifact_from_future', `generated ${-age}s ahead of this clock`);
  if (age > limit) fail('artifact_stale', `generated ${age}s ago, limit ${limit}s; run the check again`);

  if (doc.error !== null) fail(doc.error, 'the regional check did not complete');
  if (doc.projects.length === 0) {
    const reasons = doc.skipped.map((row) => `${row.name} ${row.country}: ${row.reason}`).join('; ');
    fail('no_verified_ports', reasons || 'the profile listed no ports');
  }
  if ((doc.strict || options.strict === true) && doc.skipped.length > 0) {
    fail('unverified_ports', doc.skipped.map((row) => `${row.name} ${row.country}: ${row.reason}`).join('; '));
  }
  return doc;
}

/** Read and validate the artifact file. */
function loadRegionalArtifact(file, options = {}) {
  let stat;
  try {
    stat = fs.lstatSync(file);
  } catch (error) {
    fail('artifact_missing', String(file));
  }
  if (!stat.isFile()) fail('artifact_missing', `${file} is not a regular file`);
  if (stat.size > MAX_BYTES) fail('invalid_schema', 'artifact is too large');
  let doc;
  try {
    doc = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (error) {
    fail('invalid_schema', 'artifact is not valid JSON');
  }
  return validateArtifact(doc, options);
}

/**
 * Playwright projects, one per verified port.
 * options: now (ms), maxAgeSeconds (only lowers the artifact limit), strict,
 *          project (base project fields such as testDir or testMatch; must not set use.proxy),
 *          log (function for skipped ports, default console.warn; null to silence).
 */
function regionalProjects(file, options = {}) {
  const doc = loadRegionalArtifact(file, options);
  const base = options.project === undefined ? {} : options.project;
  if (!isPlainObject(base)) fail('invalid_option', 'project');
  if (base.use !== undefined && !isPlainObject(base.use)) fail('invalid_option', 'project.use');
  if (base.use && base.use.proxy !== undefined) fail('invalid_option', 'project.use.proxy is set by the adapter');
  const log = options.log === undefined ? console.warn : options.log;
  if (log) {
    for (const row of doc.skipped) log(`regional QA skipped ${row.name} ${row.country}: ${row.reason}`);
  }
  return doc.projects.map((row) => ({
    ...base,
    name: `region-${row.name}-${row.country}`,
    use: { ...(base.use || {}), proxy: { server: `http://${HOST}:${row.port}` } },
    metadata: { ...(base.metadata || {}), regionQa: { name: row.name, country: row.country, port: row.port } },
  }));
}

module.exports = { RegionalProjectsError, validateArtifact, loadRegionalArtifact, regionalProjects };

if (require.main === module) {
  // CI precheck: node regional-qa.cjs regional-projects.json [--strict]
  const args = process.argv.slice(2);
  const file = args.find((arg) => !arg.startsWith('--'));
  try {
    if (!file) fail('usage', 'node regional-qa.cjs <artifact.json> [--strict]');
    const projects = regionalProjects(file, { strict: args.includes('--strict') });
    process.stdout.write(`${JSON.stringify(projects, null, 2)}\n`);
  } catch (error) {
    process.stderr.write(`${error.message}\n`);
    process.exitCode = 1;
  }
}
