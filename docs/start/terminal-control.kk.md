---
layout: guide
lang: kk
title: "Proxy Workbench бағдарламасын терминалдан басқару"
description: "Бағдарлама терезесін ашпай қосылыңыз, күйі мен сайттарды тексеріңіз және ажыратыңыз."
entrance: expert
order: 35
---

# Proxy Workbench бағдарламасын терминалдан басқару

[English](terminal-control.md)

Терезені ашпай терминалдан қосылғыңыз, сайттың ашылатынын тексергіңіз және ажыратқыңыз келеді немесе істеп тұрған қосылымды басқарғыңыз келеді.

Python пакетімен команда `proxy-workbench` деп аталады. Windows орнатқышымен `proxy-workbench-cli` қолданылады.

1. Қосылым компоненті жоқ болса, оны бір рет орнатыңыз: `proxy-workbench unblock install`. Жүктеу бұғатталса, сақталған Mihomo мұрағатын не `.pwopen` файлын `--file FILE` арқылы беріңіз.
2. Қаласаңыз, өз кілтіңізді не проксиіңізді сақтаңыз: `proxy-workbench unblock add` (жолды қойып, Ctrl+D басыңыз) немесе `proxy-workbench unblock add --file FILE`. Автоматты режим үшін бұл қадамды өткізіп жіберіңіз.
3. Қосылыңыз және осы терминалды ашық қалдырыңыз:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Жалпыға ортақ серверлерді сұрамай рұқсат ету үшін `--agree` қосыңыз, ал тек өз кілттеріңіз үшін `--own` қолданыңыз. Тек жергілікті `127.0.0.1:PORT` проксиін (HTTP және SOCKS5) алу үшін `--system-proxy` параметрін алып тастаңыз. Бес минуттан кейін өзі ажыратылуы үшін `--try-minutes 5` қосыңыз.
4. Екінші терминалда күйі мен сайттарды тексеріңіз:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Сайт атауынсыз `check` нейрожелі қызметтерін тексереді.
5. Бірінші терминалда `Ctrl+C` басып ажыратыңыз немесе басқа терминалдан `proxy-workbench unblock down` командасын орындаңыз.
6. Скриптер үшін `up`, `status`, `check` не `down` командаларына `--json` қосыңыз.

## Істемесе

- **Компонент жоқ (`core_missing`).** Алдымен `proxy-workbench unblock install` командасын орындаңыз немесе `up` командасына `--archive FILE` қосыңыз.
- **Сақталған кілттер жоқ.** `proxy-workbench unblock add` командасын орындаңыз немесе `up` командасына `--auto --agree` беріңіз.
- **Басқа терминал қосылымды көрмейді.** Екі командаға да бірдей `--data FOLDER` параметрін беріңіз.
- **Ақаудан кейін желі баптаулары өзгерген күйде қалды.** `proxy-workbench unblock recover` командасын орындаңыз.
- **Қосымша мүмкіндіктер.** [Қосылым туралы барлық мәлімет](../vpn/connection-control.md) және [Экраны жоқ Linux сервері](../vpn/linux-server.md) беттерін қараңыз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
