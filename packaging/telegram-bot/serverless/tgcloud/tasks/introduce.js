// Written by packaging/telegram-bot/serverless.py from worker.js. Change it there.
import { introduce, languages } from '../lib/bot.js';

// Run it once after a deploy: npx tgcloud run tasks/introduce
export default async function () {
  for (const code of languages) await introduce(code);
  return languages.length;
}
