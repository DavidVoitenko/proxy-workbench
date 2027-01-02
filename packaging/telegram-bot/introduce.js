import {tasks} from 'sdk';
import {introduce, languages} from '../lib/bot.js';

export default async function ({at = 0, url} = {}) {
  if (!Number.isInteger(at) || at < 0 || at >= languages.length) throw Error('Invalid language index');
  let delay = 1, next = at + 1;
  try {
    await introduce(languages[at], url);
  } catch (error) {
    const wait = error?.parameters?.retry_after;
    if (!Number.isInteger(wait) || wait < 1 || wait >= 86400) throw error;
    delay = wait + 1;
    next = at;
  }
  const nextArgs = next === 0 && url !== undefined ? {at: next, url} : {at: next};
  if (next < languages.length) await tasks.enqueue('introduce', nextArgs, {delay});
  return next;
}
