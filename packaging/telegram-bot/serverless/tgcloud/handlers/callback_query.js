// Written by packaging/telegram-bot/serverless.py from worker.js. Change it there.
import { answer } from '../lib/bot.js';

export default callback_query => answer({callback_query});
