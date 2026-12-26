"""Offline help for Windows RAS errors. Keep the same advice in the repair card."""
CODES = {
    '628': (
        'Сервер прервал подключение. Откройте «Параметры» → «Сеть и Интернет» → VPN. Выберите подключение, сверьте адрес и тип VPN с данными службы и повторите попытку.',
        'The server ended the connection. Open Settings → Network & internet → VPN. Select the connection, check the address and VPN type with your provider and try again.'),
    '691': (
        'Сервер отклонил вход. В разделе VPN выберите подключение → «Дополнительные параметры» → «Очистить данные для входа». Введите их заново. Если ошибка осталась, уточните права доступа.',
        'Sign-in was rejected. In VPN, select the connection → Advanced options → Clear sign-in info. Enter your details again. If it persists, check access with your administrator.'),
    '720': (
        'Не удалось согласовать сетевой протокол. Нажмите Win+R, введите ncpa.cpl и откройте свойства VPN → «Сеть». Проверьте, включён ли нужный службе протокол IPv4 или IPv6.',
        'Network protocol negotiation failed. Press Win+R, enter ncpa.cpl and open VPN properties → Networking. Check that the IPv4 or IPv6 protocol required by your provider is enabled.'),
    '789': (
        'Не прошла проверка защиты L2TP/IPsec. Откройте свойства VPN → «Безопасность» → «Дополнительные параметры». Сверьте способ проверки, сертификат или общий ключ с администратором.',
        'L2TP/IPsec security negotiation failed. Open VPN properties → Security → Advanced settings. Verify the authentication method, certificate or shared key with your administrator.'),
    '806': (
        'Связь с сервером есть, но туннель не открылся. Для PPTP попросите администратора проверить пропуск GRE (протокол 47). В параметрах VPN выберите другой тип, если служба его поддерживает.',
        'The server responded but the tunnel failed. For PPTP ask the administrator to check GRE (protocol 47). In VPN settings choose another type if your provider supports it.'),
    '809': (
        'Сервер не ответил вовремя. Откройте VPN → «Дополнительные параметры» → «Изменить» и сверьте адрес. Для IPsec попросите администратора проверить UDP 500 и 4500.',
        'The VPN server did not respond in time. Open VPN → Advanced options → Edit and check the address. For IPsec ask the administrator to check UDP ports 500 and 4500.'),
    '868': (
        'DNS не нашёл адрес сервера. Откройте VPN → «Дополнительные параметры» → «Изменить» и сверьте имя сервера. Если оно верное, нажмите «Осмотреть» и проверьте DNS.',
        'DNS could not resolve the server name. Open VPN → Advanced options → Edit and check the name. If correct, press Inspect in the repair card and check DNS.'),
}
