import {api} from 'sdk';
import {card, language} from '../lib/bot.js';

export default async function (query) {
  if (!query?.id || query.from?.is_bot !== false) return;
  await api.answerInlineQuery({inline_query_id: query.id, is_personal: true, cache_time: 300,
    results: query.offset ? [] : [await card(language(query.from.language_code))]});
}
