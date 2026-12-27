// "Is VPN on?" page. Nothing is requested or opened until the user clicks Check.
// Proxy Workbench receives and stores nothing. All untrusted network text is rendered via textContent.
(() => {
  'use strict';

  const TRACE_URL = 'https://www.cloudflare.com/cdn-cgi/trace';
  // The same service by address, so that it answers over IPv4 or over IPv6 only.
  const TRACE_BY_KIND = {4: 'https://1.1.1.1/cdn-cgi/trace', 6: 'https://[2606:4700:4700::1111]/cdn-cgi/trace'};
  const TRACE_MAX_BYTES = 16384;
  const TRACE_TIMEOUT_MS = 8000;
  const WEBRTC_TIMEOUT_MS = 3000;

  // -- helpers start --
  const TZ_ZONES = {"AD":"Europe/Andorra","AE":"Asia/Dubai","AF":"Asia/Kabul","AG":"America/Antigua|America/Port_of_Spain|America/Puerto_Rico","AI":"America/Anguilla|America/Port_of_Spain|America/Puerto_Rico","AL":"Europe/Tirane","AM":"Asia/Yerevan","AO":"Africa/Luanda|Europe/Lagos","AQ":"Antarctica/Casey|Antarctica/Davis|Antarctica/DumontDUrville|Antarctica/Mawson|Antarctica/McMurdo|Antarctica/Palmer|Antarctica/Rothera|Antarctica/Syowa|Antarctica/Troll|Antarctica/Vostok|Pacific/Auckland","AR":"America/Argentina/Buenos_Aires|America/Argentina/Catamarca|America/Argentina/Cordoba|America/Argentina/Jujuy|America/Argentina/La_Rioja|America/Argentina/Mendoza|America/Argentina/Rio_Gallegos|America/Argentina/Salta|America/Argentina/San_Juan|America/Argentina/San_Luis|America/Argentina/Tucuman|America/Argentina/Ushuaia|America/Buenos_Aires|America/Catamarca|America/Cordoba|America/Jujuy|America/Mendoza|America/Rosario","AS":"Pacific/Pago_Pago|Pacific/Samoa","AT":"Europe/Vienna","AU":"Antarctica/Macquarie|Australia/ACT|Australia/Adelaide|Australia/Brisbane|Australia/Broken_Hill|Australia/Canberra|Australia/Darwin|Australia/Eucla|Australia/Hobart|Australia/LHI|Australia/Lindeman|Australia/Lord_Howe|Australia/Melbourne|Australia/NSW|Australia/North|Australia/Perth|Australia/Queensland|Australia/South|Australia/Sydney|Australia/Tasmania|Australia/Victoria|Australia/West|Australia/Yancowinna","AW":"America/Aruba|America/Puerto_Rico","AX":"Europe/Helsinki|Europe/Mariehamn","AZ":"Asia/Baku","BA":"Europe/Belgrade|Europe/Sarajevo","BB":"America/Barbados","BD":"Asia/Dacca|Asia/Dhaka","BE":"Europe/Brussels","BF":"Africa/Abidjan|Africa/Ouagadougou","BG":"Europe/Sofia","BH":"Asia/Bahrain|Asia/Qatar","BI":"Africa/Bujumbura|Africa/Maputo","BJ":"Africa/Porto-Novo|Europe/Lagos","BL":"America/Port_of_Spain|America/Puerto_Rico|America/St_Barthelemy","BM":"Atlantic/Bermuda","BN":"Asia/Brunei","BO":"America/La_Paz","BQ":"America/Kralendijk|America/Puerto_Rico","BR":"America/Araguaina|America/Bahia|America/Belem|America/Boa_Vista|America/Campo_Grande|America/Cuiaba|America/Eirunepe|America/Fortaleza|America/Maceio|America/Manaus|America/Noronha|America/Porto_Acre|America/Porto_Velho|America/Recife|America/Rio_Branco|America/Santarem|America/Sao_Paulo","BS":"America/Nassau|America/Toronto","BT":"Asia/Thimbu|Asia/Thimphu","BW":"Africa/Gaborone|Africa/Maputo","BY":"Europe/Minsk","BZ":"America/Belize","CA":"America/Atikokan|America/Blanc-Sablon|America/Cambridge_Bay|America/Coral_Harbour|America/Creston|America/Dawson|America/Dawson_Creek|America/Edmonton|America/Fort_Nelson|America/Glace_Bay|America/Goose_Bay|America/Halifax|America/Inuvik|America/Iqaluit|America/Moncton|America/Montreal|America/Phoenix|America/Rankin_Inlet|America/Regina|America/Resolute|America/St_Johns|America/Swift_Current|America/Toronto|America/Vancouver|America/Whitehorse|America/Winnipeg|Canada/Atlantic|Canada/Central|Canada/Eastern|Canada/Mountain|Canada/Newfoundland|Canada/Pacific|Canada/Saskatchewan|Canada/Yukon","CC":"Indian/Cocos","CD":"Africa/Kinshasa|Africa/Lubumbashi|Africa/Maputo|Europe/Lagos","CF":"Africa/Bangui|Europe/Lagos","CG":"Africa/Brazzaville|Europe/Lagos","CH":"Europe/Zurich","CI":"Africa/Abidjan","CK":"Pacific/Rarotonga","CL":"America/Coyhaique|America/Punta_Arenas|America/Santiago|Pacific/Easter","CM":"Africa/Douala|Europe/Lagos","CN":"Asia/Chongqing|Asia/Chungking|Asia/Harbin|Asia/Kashgar|Asia/Shanghai|Asia/Urumqi|PRC","CO":"America/Bogota","CR":"America/Costa_Rica","CU":"America/Havana|Cuba","CV":"Atlantic/Cape_Verde","CW":"America/Curacao|America/Puerto_Rico","CX":"Asia/Bangkok|Indian/Christmas","CY":"Asia/Famagusta|Asia/Nicosia","CZ":"Europe/Prague","DE":"Europe/Berlin|Europe/Busingen|Europe/Zurich","DJ":"Africa/Djibouti|Africa/Nairobi","DK":"Europe/Berlin|Europe/Copenhagen","DM":"America/Dominica|America/Port_of_Spain|America/Puerto_Rico","DO":"America/Santo_Domingo","DZ":"Africa/Algiers","EC":"America/Guayaquil|Pacific/Galapagos","EE":"Europe/Tallinn","EG":"Africa/Cairo|Egypt","EH":"Africa/El_Aaiun","ER":"Africa/Asmara|Africa/Asmera|Africa/Nairobi","ES":"Africa/Ceuta|Atlantic/Canary|Europe/Madrid","ET":"Africa/Addis_Ababa|Africa/Nairobi","FI":"Europe/Helsinki","FJ":"Pacific/Fiji","FK":"Atlantic/Stanley","FM":"Pacific/Chuuk|Pacific/Kosrae|Pacific/Pohnpei|Pacific/Ponape|Pacific/Truk|Pacific/Yap","FO":"Atlantic/Faeroe|Atlantic/Faroe","FR":"Europe/Paris","GA":"Africa/Libreville|Europe/Lagos","GB":"Europe/Belfast|Europe/London|GB|GB-Eire","GD":"America/Grenada|America/Port_of_Spain|America/Puerto_Rico","GE":"Asia/Tbilisi","GF":"America/Cayenne","GG":"Europe/Guernsey","GH":"Africa/Abidjan|Africa/Accra","GI":"Europe/Gibraltar","GL":"America/Danmarkshavn|America/Godthab|America/Nuuk|America/Scoresbysund|America/Thule","GM":"Africa/Abidjan|Africa/Banjul","GN":"Africa/Abidjan|Africa/Conakry","GP":"America/Guadeloupe|America/Port_of_Spain|America/Puerto_Rico","GQ":"Africa/Malabo|Europe/Lagos","GR":"Europe/Athens","GS":"Atlantic/South_Georgia","GT":"America/Guatemala","GU":"Pacific/Guam","GW":"Africa/Bissau","GY":"America/Guyana","HK":"Asia/Hong_Kong|Hongkong","HN":"America/Tegucigalpa","HR":"Europe/Belgrade|Europe/Zagreb","HT":"America/Port-au-Prince","HU":"Europe/Budapest","ID":"Asia/Jakarta|Asia/Jayapura|Asia/Makassar|Asia/Pontianak|Asia/Ujung_Pandang","IE":"Eire|Europe/Dublin","IL":"Asia/Jerusalem|Asia/Tel_Aviv|Israel","IM":"Europe/Isle_of_Man","IN":"Asia/Calcutta|Asia/Kolkata","IO":"Indian/Chagos","IQ":"Asia/Baghdad","IR":"Asia/Tehran|Iran","IS":"Atlantic/Reykjavik|Iceland","IT":"Europe/Rome","JE":"Europe/Jersey","JM":"America/Jamaica|Jamaica","JO":"Asia/Amman","JP":"Asia/Tokyo|Japan","KE":"Africa/Nairobi","KG":"Asia/Bishkek","KH":"Asia/Bangkok|Asia/Phnom_Penh","KI":"Pacific/Kanton|Pacific/Kiritimati|Pacific/Tarawa","KM":"Africa/Nairobi|Indian/Comoro","KN":"America/Port_of_Spain|America/Puerto_Rico|America/St_Kitts","KP":"Asia/Pyongyang","KR":"Asia/Seoul|ROK","KW":"Asia/Kuwait|Asia/Riyadh","KY":"America/Cayman|America/Panama","KZ":"Asia/Almaty|Asia/Aqtau|Asia/Aqtobe|Asia/Atyrau|Asia/Oral|Asia/Qostanay|Asia/Qyzylorda","LA":"Asia/Bangkok|Asia/Vientiane","LB":"Asia/Beirut","LC":"America/Port_of_Spain|America/Puerto_Rico|America/St_Lucia","LI":"Europe/Vaduz|Europe/Zurich","LK":"Asia/Colombo","LR":"Africa/Monrovia","LS":"Africa/Johannesburg|Africa/Maseru","LT":"Europe/Vilnius","LU":"Europe/Luxembourg","LV":"Europe/Riga","LY":"Africa/Tripoli|Libya","MA":"Africa/Casablanca","MC":"Europe/Monaco|Europe/Paris","MD":"Europe/Chisinau|Europe/Tiraspol","ME":"Europe/Belgrade|Europe/Podgorica","MF":"America/Marigot|America/Port_of_Spain|America/Puerto_Rico","MG":"Africa/Nairobi|Indian/Antananarivo","MH":"Pacific/Kwajalein|Pacific/Majuro","MK":"Europe/Belgrade|Europe/Skopje","ML":"Africa/Abidjan|Africa/Bamako|Africa/Timbuktu","MM":"Asia/Rangoon|Asia/Yangon","MN":"Asia/Hovd|Asia/Ulaanbaatar|Asia/Ulan_Bator","MO":"Asia/Macao|Asia/Macau","MP":"Pacific/Guam|Pacific/Saipan","MQ":"America/Martinique","MR":"Africa/Abidjan|Africa/Nouakchott","MS":"America/Montserrat|America/Port_of_Spain|America/Puerto_Rico","MT":"Europe/Malta","MU":"Indian/Mauritius","MV":"Indian/Maldives","MW":"Africa/Blantyre|Africa/Maputo","MX":"America/Bahia_Banderas|America/Cancun|America/Chihuahua|America/Ciudad_Juarez|America/Hermosillo|America/Matamoros|America/Mazatlan|America/Merida|America/Mexico_City|America/Monterrey|America/Ojinaga|America/Santa_Isabel|America/Tijuana","MY":"Asia/Kuala_Lumpur|Asia/Kuching|Asia/Singapore","MZ":"Africa/Maputo","NA":"Africa/Windhoek","NC":"Pacific/Noumea","NE":"Africa/Niamey|Europe/Lagos","NF":"Pacific/Norfolk","NG":"Africa/Lagos|Europe/Lagos","NI":"America/Managua","NL":"Europe/Amsterdam","NO":"Atlantic/Jan_Mayen|Europe/Berlin|Europe/Oslo","NP":"Asia/Kathmandu|Asia/Katmandu","NR":"Pacific/Nauru","NU":"Pacific/Niue","NZ":"NZ|NZ-CHAT|Pacific/Auckland|Pacific/Chatham","OM":"Asia/Dubai|Asia/Muscat","PA":"America/Panama","PE":"America/Lima","PF":"Pacific/Gambier|Pacific/Marquesas|Pacific/Tahiti","PG":"Pacific/Bougainville|Pacific/Port_Moresby","PH":"Asia/Manila","PK":"Asia/Karachi","PL":"Europe/Warsaw|Poland","PM":"America/Miquelon","PN":"Pacific/Pitcairn","PR":"America/Puerto_Rico","PS":"Asia/Gaza|Asia/Hebron","PT":"Atlantic/Azores|Atlantic/Madeira|Europe/Lisbon|Portugal","PW":"Pacific/Palau","PY":"America/Asuncion","QA":"Asia/Qatar","RE":"Indian/Reunion","RO":"Europe/Bucharest","RS":"Europe/Belgrade","RU":"Asia/Anadyr|Asia/Barnaul|Asia/Chita|Asia/Irkutsk|Asia/Kamchatka|Asia/Khandyga|Asia/Krasnoyarsk|Asia/Magadan|Asia/Novokuznetsk|Asia/Novosibirsk|Asia/Omsk|Asia/Sakhalin|Asia/Srednekolymsk|Asia/Tomsk|Asia/Ust-Nera|Asia/Vladivostok|Asia/Yakutsk|Asia/Yekaterinburg|Europe/Astrakhan|Europe/Kaliningrad|Europe/Kirov|Europe/Moscow|Europe/Samara|Europe/Saratov|Europe/Ulyanovsk|Europe/Volgograd|W-SU","RW":"Africa/Kigali|Africa/Maputo","SA":"Asia/Riyadh","SB":"Pacific/Guadalcanal","SC":"Indian/Mahe","SD":"Africa/Khartoum","SE":"Europe/Berlin|Europe/Stockholm","SG":"Asia/Kuala_Lumpur|Asia/Singapore|Singapore","SH":"Africa/Abidjan|Atlantic/St_Helena","SI":"Europe/Belgrade|Europe/Ljubljana","SJ":"Arctic/Longyearbyen","SK":"Europe/Bratislava|Europe/Prague","SL":"Africa/Abidjan|Africa/Freetown","SM":"Europe/Rome|Europe/San_Marino","SN":"Africa/Abidjan|Africa/Dakar","SO":"Africa/Mogadishu|Africa/Nairobi","SR":"America/Paramaribo","SS":"Africa/Juba","ST":"Africa/Sao_Tome","SV":"America/El_Salvador","SX":"America/Lower_Princes|America/Puerto_Rico","SY":"Asia/Damascus","SZ":"Africa/Johannesburg|Africa/Mbabane","TC":"America/Grand_Turk","TD":"Africa/Ndjamena","TF":"Indian/Kerguelen","TG":"Africa/Abidjan|Africa/Lome","TH":"Asia/Bangkok","TJ":"Asia/Dushanbe","TK":"Pacific/Fakaofo","TL":"Asia/Dili","TM":"Asia/Ashgabat|Asia/Ashkhabad","TN":"Africa/Tunis","TO":"Pacific/Tongatapu","TR":"Asia/Istanbul|Europe/Istanbul|Turkey","TT":"America/Port_of_Spain|America/Puerto_Rico","TV":"Pacific/Funafuti","TW":"Asia/Taipei|ROC","TZ":"Africa/Dar_es_Salaam|Africa/Nairobi","UA":"Europe/Kiev|Europe/Kyiv|Europe/Simferopol|Europe/Uzhgorod|Europe/Zaporozhye","UG":"Africa/Kampala|Africa/Nairobi","UM":"Pacific/Johnston|Pacific/Midway|Pacific/Pago_Pago|Pacific/Wake","US":"America/Adak|America/Anchorage|America/Atka|America/Boise|America/Chicago|America/Denver|America/Detroit|America/Fort_Wayne|America/Indiana/Indianapolis|America/Indiana/Knox|America/Indiana/Marengo|America/Indiana/Petersburg|America/Indiana/Tell_City|America/Indiana/Vevay|America/Indiana/Vincennes|America/Indiana/Winamac|America/Indianapolis|America/Juneau|America/Kentucky/Louisville|America/Kentucky/Monticello|America/Knox_IN|America/Los_Angeles|America/Louisville|America/Menominee|America/Metlakatla|America/New_York|America/Nome|America/North_Dakota/Beulah|America/North_Dakota/Center|America/North_Dakota/New_Salem|America/Phoenix|America/Shiprock|America/Sitka|America/Yakutat|Pacific/Honolulu|US/Alaska|US/Arizona|US/Central|US/East-Indiana|US/Eastern|US/Hawaii|US/Indiana-Starke|US/Michigan|US/Mountain|US/Pacific","UY":"America/Montevideo","UZ":"Asia/Samarkand|Asia/Tashkent","VA":"Europe/Rome|Europe/Vatican","VC":"America/Port_of_Spain|America/Puerto_Rico|America/St_Vincent","VE":"America/Caracas","VG":"America/Port_of_Spain|America/Puerto_Rico|America/Tortola","VI":"America/Puerto_Rico|America/St_Thomas","VN":"Asia/Bangkok|Asia/Ho_Chi_Minh|Asia/Saigon","VU":"Pacific/Efate","WF":"Pacific/Wallis","WS":"Pacific/Apia","YE":"Asia/Aden|Asia/Riyadh","YT":"Africa/Nairobi|Indian/Mayotte","ZA":"Africa/Johannesburg","ZM":"Africa/Lusaka|Africa/Maputo","ZW":"Africa/Harare|Africa/Maputo"};
  const TZ_OFFSETS = {"AD":[60,120],"AE":[240],"AF":[270],"AG":[-240],"AI":[-240],"AL":[60,120],"AM":[240],"AO":[60],"AQ":[-180,0,120,180,300,420,480,600,720,780],"AR":[-180],"AS":[-660],"AT":[60,120],"AU":[480,525,570,600,630,660],"AW":[-240],"AX":[120,180],"AZ":[240],"BA":[60,120],"BB":[-240],"BD":[360],"BE":[60,120],"BF":[0],"BG":[120,180],"BH":[180],"BI":[120],"BJ":[60],"BL":[-240],"BM":[-240,-180],"BN":[480],"BO":[-240],"BQ":[-240],"BR":[-300,-240,-180,-120],"BS":[-300,-240],"BT":[360],"BW":[120],"BY":[180],"BZ":[-360],"CA":[-480,-420,-360,-300,-240,-210,-180,-150],"CC":[390],"CD":[60,120],"CF":[60],"CG":[60],"CH":[60,120],"CI":[0],"CK":[-600],"CL":[-360,-300,-240,-180],"CM":[60],"CN":[360,480],"CO":[-300],"CR":[-360],"CU":[-300,-240],"CV":[-60],"CW":[-240],"CX":[420],"CY":[120,180],"CZ":[60,120],"DE":[60,120],"DJ":[180],"DK":[60,120],"DM":[-240],"DO":[-240],"DZ":[60],"EC":[-360,-300],"EE":[120,180],"EG":[120,180],"EH":[60],"ER":[180],"ES":[0,60,120],"ET":[180],"FI":[120,180],"FJ":[720],"FK":[-180],"FM":[600,660],"FO":[0,60],"FR":[60,120],"GA":[60],"GB":[0,60],"GD":[-240],"GE":[240],"GF":[-180],"GG":[0,60],"GH":[0],"GI":[60,120],"GL":[-240,-180,-120,-60,0],"GM":[0],"GN":[0],"GP":[-240],"GQ":[60],"GR":[120,180],"GS":[-120],"GT":[-360],"GU":[600],"GW":[0],"GY":[-240],"HK":[480],"HN":[-360],"HR":[60,120],"HT":[-300,-240],"HU":[60,120],"ID":[420,480,540],"IE":[0,60],"IL":[120,180],"IM":[0,60],"IN":[330],"IO":[360],"IQ":[180],"IR":[210],"IS":[0],"IT":[60,120],"JE":[0,60],"JM":[-300],"JO":[180],"JP":[540],"KE":[180],"KG":[360],"KH":[420],"KI":[720,780,840],"KM":[180],"KN":[-240],"KP":[540],"KR":[540],"KW":[180],"KY":[-300],"KZ":[300],"LA":[420],"LB":[120,180],"LC":[-240],"LI":[60,120],"LK":[330],"LR":[0],"LS":[120],"LT":[120,180],"LU":[60,120],"LV":[120,180],"LY":[120],"MA":[60],"MC":[60,120],"MD":[120,180],"ME":[60,120],"MF":[-240],"MG":[180],"MH":[720],"MK":[60,120],"ML":[0],"MM":[390],"MN":[420,480],"MO":[480],"MP":[600],"MQ":[-240],"MR":[0],"MS":[-240],"MT":[60,120],"MU":[240],"MV":[300],"MW":[120],"MX":[-480,-420,-360,-300],"MY":[480],"MZ":[120],"NA":[120],"NC":[660],"NE":[60],"NF":[660,720],"NG":[60],"NI":[-360],"NL":[60,120],"NO":[60,120],"NP":[345],"NR":[720],"NU":[-660],"NZ":[720,765,780,825],"OM":[240],"PA":[-300],"PE":[-300],"PF":[-600,-570,-540],"PG":[600,660],"PH":[480],"PK":[300],"PL":[60,120],"PM":[-180,-120],"PN":[-480],"PR":[-240],"PS":[120,180],"PT":[-60,0,60],"PW":[540],"PY":[-180],"QA":[180],"RE":[240],"RO":[120,180],"RS":[60,120],"RU":[120,180,240,300,360,420,480,540,600,660,720],"RW":[120],"SA":[180],"SB":[660],"SC":[240],"SD":[120],"SE":[60,120],"SG":[480],"SH":[0],"SI":[60,120],"SJ":[60,120],"SK":[60,120],"SL":[0],"SM":[60,120],"SN":[0],"SO":[180],"SR":[-180],"SS":[120],"ST":[0],"SV":[-360],"SX":[-240],"SY":[180],"SZ":[120],"TC":[-300,-240],"TD":[60],"TF":[300],"TG":[0],"TH":[420],"TJ":[300],"TK":[780],"TL":[540],"TM":[300],"TN":[60],"TO":[780],"TR":[180],"TT":[-240],"TV":[720],"TW":[480],"TZ":[180],"UA":[120,180],"UG":[180],"UM":[-660,-600,720],"US":[-600,-540,-480,-420,-360,-300,-240],"UY":[-180],"UZ":[300],"VA":[60,120],"VC":[-240],"VE":[-240],"VG":[-240],"VI":[-240],"VN":[420],"VU":[660],"WF":[720],"WS":[780],"YE":[180],"YT":[180],"ZA":[120],"ZM":[120],"ZW":[120]};
  const KNOWN_ZONES = new Set();
  for (const list of Object.values(TZ_ZONES)) {
    for (const name of list.split('|')) KNOWN_ZONES.add(name);
  }

  function isValidIpv4(ip) {
    if (typeof ip !== 'string') return false;
    const parts = ip.split('.');
    if (parts.length !== 4) return false;
    return parts.every(part => /^(?:0|[1-9]\d{0,2})$/.test(part) && Number(part) <= 255);
  }

  function expandIpv6(ip) {
    if (typeof ip !== 'string' || !ip || ip.length > 45 || !ip.includes(':')) return null;
    if (!/^[0-9a-fA-F:.]+$/.test(ip)) return null;
    const halves = ip.split('::');
    if (halves.length > 2 || (halves.length === 2 && halves[0].includes('.'))) return null;
    const parseSide = side => {
      if (!side) return [];
      const out = [];
      const tokens = side.split(':');
      for (let i = 0; i < tokens.length; i += 1) {
        const tok = tokens[i];
        if (tok.includes('.')) {
          if (i !== tokens.length - 1 || !isValidIpv4(tok)) return null;
          const octets = tok.split('.').map(Number);
          out.push(((octets[0] << 8) | octets[1]).toString(16));
          out.push(((octets[2] << 8) | octets[3]).toString(16));
        } else if (/^[0-9a-fA-F]{1,4}$/.test(tok)) {
          out.push(tok.toLowerCase());
        } else {
          return null;
        }
      }
      return out;
    };
    const left = parseSide(halves[0]);
    if (!left) return null;
    if (halves.length === 1) return left.length === 8 ? left : null;
    const right = parseSide(halves[1]);
    if (!right) return null;
    const fill = 8 - left.length - right.length;
    if (fill < 1) return null;
    return [...left, ...Array(fill).fill('0'), ...right];
  }

  function isValidIp(ip) {
    return isValidIpv4(ip) || expandIpv6(ip) !== null;
  }

  const ipv4FromWords = (high, low) => [high >> 8, high & 255, low >> 8, low & 255].join('.');

  function mappedIpv4(groups) {
    const vals = groups.map(g => parseInt(g, 16));
    if (!vals.slice(0, 5).every(v => v === 0) || vals[5] !== 0xffff) return null;
    return ipv4FromWords(vals[6], vals[7]);
  }

  function isPublicIp(ip) {
    if (typeof ip !== 'string') return false;
    const clean = ip.trim().toLowerCase();
    if (!clean || clean.endsWith('.local')) return false;
    if (isValidIpv4(clean)) {
      const [a, b] = clean.split('.').map(Number);
      if (a === 0 || a === 10 || a === 127) return false;
      if (a === 100 && b >= 64 && b <= 127) return false;
      if (a === 169 && b === 254) return false;
      if (a === 172 && b >= 16 && b <= 31) return false;
      if (a === 192 && b === 168) return false;
      if (a === 198 && (b === 18 || b === 19)) return false; // TUN and synthetic DNS addresses
      if (a >= 224) return false;
      return true;
    }
    const groups = expandIpv6(clean);
    if (!groups) return false;
    const vals = groups.map(g => parseInt(g, 16));
    const mapped = mappedIpv4(groups);
    if (mapped) return isPublicIp(mapped);
    const first = vals[0];
    if (vals.slice(0, 6).every(v => v === 0)) return false;
    if (first === 0x64 && vals[1] === 0xff9b) {
      if (vals[2] === 1) return false;
      if (vals.slice(2, 6).every(v => v === 0)) return isPublicIp(ipv4FromWords(vals[6], vals[7]));
    }
    if (first === 0x2002) return isPublicIp(ipv4FromWords(vals[1], vals[2]));
    if ((first & 0xfe00) === 0xfc00) return false;
    if ((first & 0xff80) === 0xfe80) return false;
    if ((first & 0xff00) === 0xff00) return false;
    return true;
  }

  function parseTrace(text) {
    if (typeof text !== 'string' || !text || text.length > 16384) return null;
    let ip = null;
    let loc = null;
    for (const raw of text.split(/\r?\n/)) {
      const eq = raw.indexOf('=');
      if (eq < 1) continue;
      const key = raw.slice(0, eq).trim();
      const val = raw.slice(eq + 1).trim();
      if (key === 'ip') {
        if (ip !== null || val.length > 45) return null;
        ip = val;
      }
      if (key === 'loc') {
        if (loc !== null || !/^[a-z]{2}$/i.test(val)) return null;
        loc = val.toUpperCase();
      }
    }
    if (!loc || loc === 'XX' || loc === 'ZZ' || !isPublicIp(ip)) return null;
    return { ip, loc };
  }

  function maskIp(ip) {
    if (isValidIpv4(ip)) {
      const parts = ip.split('.');
      return `${parts[0]}.${parts[1]}.\u2022\u2022\u2022.\u2022\u2022\u2022`;
    }
    const groups = expandIpv6(ip);
    if (groups) {
      const raw = ip.toLowerCase();
      if (raw.includes('::')) {
        const lead = raw.split('::')[0].split(':').filter(Boolean);
        if (lead.length >= 2) return `${lead[0]}:${lead[1]}:\u2022\u2022\u2022\u2022:\u2022\u2022\u2022\u2022`;
      }
      return `${groups[0]}:${groups[1]}:\u2022\u2022\u2022\u2022:\u2022\u2022\u2022\u2022`;
    }
    return '\u2022\u2022\u2022\u2022';
  }

  function compareTimezone(tz, offsetMin, loc) {
    if (typeof loc !== 'string' || !/^[A-Z]{2}$/.test(loc)) return 'unknown';
    const zoneList = Object.hasOwn(TZ_ZONES, loc) ? TZ_ZONES[loc].split('|') : [];
    const offsets = Object.hasOwn(TZ_OFFSETS, loc) ? TZ_OFFSETS[loc] : [];
    if (!zoneList.length && !offsets.length) return 'unknown';
    const name = typeof tz === 'string' ? tz.trim() : '';
    const isEtc = !name || /^(?:UTC|GMT|Etc\/)/i.test(name);
    if (!isEtc && KNOWN_ZONES.has(name)) {
      return zoneList.includes(name) ? 'match' : 'diff';
    }
    if (Number.isFinite(offsetMin) && offsets.length) {
      const utcOffset = -Math.round(offsetMin);
      return offsets.includes(utcOffset) ? 'match' : 'diff';
    }
    return 'unknown';
  }
  // -- helpers end --

  const i18nNode = document.querySelector('#vc-i18n');
  const startBtn = document.querySelector('#vc-start');
  if (!i18nNode || !startBtn) return;

  let text = {};
  try {
    text = JSON.parse(i18nNode.textContent || '{}');
  } catch {
    return;
  }

  const lang = document.documentElement.lang || 'en';
  const regionNames = (() => {
    try {
      return new Intl.DisplayNames([lang], { type: 'region' });
    } catch {
      return null;
    }
  })();
  const countryLabel = code => {
    try {
      const name = regionNames && regionNames.of(code);
      return name && name !== code ? name : code;
    } catch {
      return code;
    }
  };

  const el = id => document.querySelector('#vc-' + id);
  const statusBox = el('status');
  const lamp = el('lamp');
  const statusText = el('status-text');
  const results = el('results');
  const countryEl = el('country');
  const countryCodeEl = el('country-code');
  const ipEl = el('ip');
  const ipToggle = el('ip-toggle');
  const tzLamp = el('tz-lamp');
  const tzVerdict = el('tz-verdict');
  const tzValue = el('tz-value');
  const rtcLamp = el('rtc-lamp');
  const rtcVerdict = el('rtc-verdict');
  const rtcExtra = el('rtc-extra');
  const rtcIpEl = el('rtc-ip');
  const rtcToggle = el('rtc-toggle');
  const ansYes = el('ans-yes');
  const ansNo = el('ans-no');
  const answerBox = el('answer');
  const answerText = el('answer-text');

  let state = {
    busy: false,
    ip: '',
    ipShown: false,
    rtcIps: [],
    rtcShown: false,
  };

  const setLamp = (node, mode) => {
    node.classList.remove('is-on', 'is-warn');
    if (mode === 'on' || mode === 'warn') node.classList.add('is-' + mode);
  };

  const setStatus = (mode, msg) => {
    statusBox.classList.remove('is-ok', 'is-error');
    if (mode === 'ok') {
      statusBox.classList.add('is-ok');
      setLamp(lamp, 'on');
    } else if (mode === 'error') {
      statusBox.classList.add('is-error');
      setLamp(lamp, 'warn');
    } else {
      setLamp(lamp, '');
    }
    statusText.textContent = msg;
  };

  const renderIp = () => {
    ipEl.textContent = state.ipShown ? state.ip : maskIp(state.ip);
    ipToggle.setAttribute('aria-pressed', String(state.ipShown));
    ipToggle.textContent = state.ipShown ? text.btn_hide_ip : text.btn_show_ip;
  };

  const renderRtcIps = () => {
    rtcIpEl.textContent = state.rtcIps.map(ip => (state.rtcShown ? ip : maskIp(ip))).join(', ');
    rtcToggle.setAttribute('aria-pressed', String(state.rtcShown));
    rtcToggle.textContent = state.rtcShown ? text.btn_hide_ip : text.btn_show_ip;
  };

  const resetAnswer = () => {
    ansYes.setAttribute('aria-pressed', 'false');
    ansNo.setAttribute('aria-pressed', 'false');
    answerBox.hidden = true;
    answerText.textContent = '';
  };

  const extractCandidateIps = candidate => {
    const ips = [];
    if (candidate && typeof candidate.address === 'string') ips.push(candidate.address.trim());
    if (candidate && typeof candidate.relatedAddress === 'string') ips.push(candidate.relatedAddress.trim());
    if (candidate && typeof candidate.candidate === 'string') {
      const parts = candidate.candidate.trim().split(/\s+/);
      if (parts.length >= 5 && isValidIp(parts[4])) ips.push(parts[4]);
      const related = parts.indexOf('raddr', 8);
      if (related >= 0 && isValidIp(parts[related + 1])) ips.push(parts[related + 1]);
    }
    return ips;
  };

  function probeWebRtc(timeoutMs = WEBRTC_TIMEOUT_MS, signal) {
    if (typeof window.RTCPeerConnection !== 'function') {
      return Promise.resolve({ status: 'unavailable', ips: [] });
    }
    return new Promise(resolve => {
      const found = new Set();
      let peer = null;
      let timer = 0;
      let settled = false;
      const done = status => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        if (peer) {
          try { peer.onicecandidate = null; peer.close(); } catch {}
          peer = null;
        }
        resolve({ status, ips: [...found] });
      };
      signal?.addEventListener('abort', () => done('unavailable'), { once: true });
      timer = setTimeout(() => done('unavailable'), timeoutMs);
      try {
        peer = new window.RTCPeerConnection({ iceServers: [{ urls: 'stun:stun.cloudflare.com:3478' }] });
        peer.onicecandidate = event => {
          if (!event.candidate) return done('ok');
          for (const candidateIp of extractCandidateIps(event.candidate)) {
            if (isPublicIp(candidateIp)) found.add(candidateIp);
          }
        };
        peer.createDataChannel('check');
        peer.createOffer()
          .then(offer => peer.setLocalDescription(offer))
          .catch(() => done('unavailable'));
      } catch {
        done('unavailable');
      }
    });
  }

  async function fetchTrace(url = TRACE_URL, signal) {
    const ctrl = new AbortController();
    const stop = () => ctrl.abort();
    const timer = setTimeout(stop, TRACE_TIMEOUT_MS);
    signal?.addEventListener('abort', stop);
    try {
      signal?.throwIfAborted();
      const opts = { cache: 'no-store', credentials: 'omit', redirect: 'error',
        referrerPolicy: 'no-referrer', signal: ctrl.signal };
      const response = await fetch(url, opts);
      if (response.status !== 200) {
        const msg = String(text.err_refused || 'HTTP {n}').replace('{n}', String(response.status));
        throw Object.assign(new Error(msg), { userMessage: msg });
      }
      let remaining = TRACE_MAX_BYTES;
      const limited = response.body.pipeThrough(new TransformStream({
        transform(chunk, controller) {
          remaining -= chunk.byteLength;
          if (remaining < 0) throw Object.assign(new Error('too_large'), { userMessage: text.err_bad_reply });
          controller.enqueue(chunk);
        },
      }));
      const bytes = await new Response(limited).arrayBuffer();
      const parsed = parseTrace(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
      if (!parsed) {
        throw Object.assign(new Error('bad_reply'), { userMessage: text.err_bad_reply });
      }
      return parsed;
    } catch (err) {
      if (err && err.userMessage) throw err;
      if (err && (err.name === 'AbortError' || err.name === 'TimeoutError')) {
        throw Object.assign(err, { userMessage: text.err_timeout });
      }
      throw Object.assign(err || new Error('network'), { userMessage: text.err_network });
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener('abort', stop);
      ctrl.abort();
    }
  }

  const kindOf = ip => (ip.includes(':') && !mappedIpv4(expandIpv6(ip)) ? 6 : 4);
  // Compare whole addresses. All IPv4-mapped addresses share the same IPv6 prefix.
  const lineOf = ip => {
    const groups = expandIpv6(ip);
    if (!groups) return ip;
    return mappedIpv4(groups) || groups.map(part => parseInt(part, 16)).join(':');
  };

  // Most lines have an IPv4 and an IPv6 address. Sites see one of them and WebRTC may name the other: that is no leak.
  // So an address of the other kind is compared with what a site sees over that kind.
  async function seenBySites(ip, others, loc, signal) {
    const seen = new Set([lineOf(ip)]);
    const other = kindOf(ip) === 6 ? 4 : 6;
    if (others.some(item => kindOf(item) === other)) {
      try {
        const trace = await fetchTrace(TRACE_BY_KIND[other], signal);
        if (trace.loc === loc && kindOf(trace.ip) === other) seen.add(lineOf(trace.ip));
      } catch {}
    }
    return seen;
  }

  function formatUtcOffset(offsetMin) {
    const total = -Math.round(offsetMin);
    const sign = total >= 0 ? '+' : '-';
    const abs = Math.abs(total);
    const hh = String(Math.floor(abs / 60)).padStart(2, '0');
    const mm = String(abs % 60).padStart(2, '0');
    return `UTC${sign}${hh}:${mm}`;
  }

  function showResults(trace, rtc, seen) {
    state.ip = trace.ip;
    state.ipShown = false;
    countryEl.textContent = countryLabel(trace.loc);
    countryCodeEl.textContent = trace.loc;
    renderIp();

    const tz = (() => {
      try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch { return ''; }
    })();
    const offsetMin = new Date().getTimezoneOffset();
    const tzState = compareTimezone(tz, offsetMin, trace.loc);
    tzValue.textContent = tz ? `${tz} (${formatUtcOffset(offsetMin)})` : formatUtcOffset(offsetMin);
    if (tzState === 'match') {
      setLamp(tzLamp, 'on');
      tzVerdict.textContent = text.tz_match;
    } else if (tzState === 'diff') {
      setLamp(tzLamp, 'warn');
      tzVerdict.textContent = text.tz_diff;
    } else {
      setLamp(tzLamp, '');
      tzVerdict.textContent = text.tz_unknown;
    }

    state.rtcShown = false;
    const otherIps = rtc.ips.filter(ip => !seen.has(lineOf(ip)));
    state.rtcIps = otherIps;
    if (otherIps.length) {
      setLamp(rtcLamp, 'warn');
      rtcVerdict.textContent = text.rtc_leak;
      renderRtcIps();
      rtcExtra.hidden = false;
    } else if (rtc.status === 'unavailable') {
      setLamp(rtcLamp, '');
      rtcVerdict.textContent = text.rtc_unavailable;
      rtcExtra.hidden = true;
    } else if (rtc.ips.length) {
      setLamp(rtcLamp, 'on');
      rtcVerdict.textContent = text.rtc_same;
      rtcExtra.hidden = true;
    } else {
      setLamp(rtcLamp, 'on');
      rtcVerdict.textContent = text.rtc_none;
      rtcExtra.hidden = true;
    }

    resetAnswer();
    results.hidden = false;
  }

  function clearAddresses() {
    state.ip = '';
    state.rtcIps = [];
    state.ipShown = state.rtcShown = false;
    ipEl.textContent = rtcIpEl.textContent = '';
    ipToggle.setAttribute('aria-pressed', 'false');
    rtcToggle.setAttribute('aria-pressed', 'false');
  }

  let check;
  window.addEventListener?.('pagehide', () => {
    check?.abort();
    results.hidden = true;
    clearAddresses();
    setStatus('', '');
  });

  async function runCheck() {
    if (state.busy) return;
    state.busy = true;
    startBtn.disabled = true;
    startBtn.textContent = text.btn_checking;
    results.hidden = true;
    clearAddresses();
    resetAnswer();
    setStatus('', text.status_loading);
    try {
      check = new AbortController();
      const { signal } = check;
      const [trace, rtc] = await Promise.all([fetchTrace(TRACE_URL, signal), probeWebRtc(WEBRTC_TIMEOUT_MS, signal)]);
      if (signal.aborted) return;
      const seen = await seenBySites(trace.ip, rtc.ips, trace.loc, signal);
      if (signal.aborted) return;
      showResults(trace, rtc, seen);
      setStatus('ok', text.status_done);
    } catch (err) {
      if (!check?.signal.aborted) setStatus('error', (err && err.userMessage) || text.err_network);
    } finally {
      check?.abort();
      check = null;
      state.busy = false;
      startBtn.disabled = false;
      startBtn.textContent = text.btn_again;
    }
  }

  startBtn.addEventListener('click', runCheck);
  ipToggle.addEventListener('click', () => {
    if (!state.ip) return;
    state.ipShown = !state.ipShown;
    renderIp();
  });
  rtcToggle.addEventListener('click', () => {
    if (!state.rtcIps.length) return;
    state.rtcShown = !state.rtcShown;
    renderRtcIps();
  });
  for (const btn of [ansYes, ansNo]) {
    btn.addEventListener('click', () => {
      const isYes = btn.dataset.answer === 'yes';
      ansYes.setAttribute('aria-pressed', String(isYes));
      ansNo.setAttribute('aria-pressed', String(!isYes));
      answerText.textContent = isYes ? text.answer_yes : text.answer_no;
      answerBox.hidden = false;
    });
  }
})();
