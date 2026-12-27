// Written by packaging/telegram-bot/serverless.py from worker.js. Change it there.
import { tasks } from 'sdk';
import { introduce, languages } from '../lib/bot.js';

// Run it once after a deploy: npx tgcloud run tasks/introduce
// One run has three seconds, so every language is a run of its own and calls the next one.
export default async function ({at = 0} = {}) {
  let delay = 1, next = at + 1;
  try {
    await introduce(languages[at]);
  } catch (error) {
    if (!error?.parameters?.retry_after) throw error;
    delay = error.parameters.retry_after + 1;
    next = at;
  }
  if (next < languages.length) await tasks.enqueue('introduce', {at: next}, {delay});
  return next;
}
