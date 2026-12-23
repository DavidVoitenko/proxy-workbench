# Proxy Workbench · переносная папка с исходным кодом

Бесплатный VPN и бесплатные прокси с открытым кодом. Новые версии, помощь и код:
<https://github.com/DavidVoitenko/proxy-workbench>.

Для запуска нужен Python 3.11 или новее с зависимостями из `requirements.txt`.
Используйте доверенную виртуальную среду вне распакованной папки.
Приложение не устанавливает пакеты автоматически.

1. Распакуйте архив в отдельную папку, доступную для записи только вам.
2. Перейдите в папку `Proxy Workbench`. Если у вас есть контрольная сумма
   манифеста из независимого источника, подставьте её вместо `HASH`.
3. Выполните в терминале следующие команды.

~~~sh
python3 packaging/linux_portable.py --verify-bundle HASH
python3 packaging/linux_portable.py --print-paths
python3 packaging/linux_portable.py
~~~

Проверка манифеста не подтверждает личность издателя. Запускайте только
доверенную копию. После запуска личные настройки и база находятся в
`portable/data`. Закройте приложение перед переносом. Никому не передавайте
свой рабочий экземпляр. Для передачи используйте исходный чистый ZIP.

# Proxy Workbench · portable source folder

Use Python 3.11 or newer with the dependencies in `requirements.txt` installed
in a trusted environment outside this folder. Unpack into a private, writable
folder. From `Proxy Workbench`, run the three commands above, replacing
`HASH` with the manifest SHA-256 from an independent source. The launcher
checks the files and installed package metadata. A manifest is not a
publisher signature. Only run a trusted copy.

After launch, your settings and database live under `portable/data`. Close
the application before moving the folder. To share the program, use the
original clean ZIP. Keep your working copy private.
