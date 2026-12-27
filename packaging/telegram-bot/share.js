import {api, cache, EndpointError} from 'sdk';
import {card, language} from '../lib/bot.js';

// Serverless verifies the caller. Never take a recipient or message from the browser.
export default async function (_, {initData}) {
  const user = initData?.user;
  if (!Number.isSafeInteger(user?.id) || user.id < 1 ||
      await cache.incr('card:' + user.id, 1, {ttl: 60}) > 6) throw new EndpointError('Unavailable');
  const result = await card(language(user.language_code));
  const prepared = await api.savePreparedInlineMessage({user_id: user.id, result,
    allow_user_chats: true, allow_group_chats: true});
  return {id: prepared.id};
}
