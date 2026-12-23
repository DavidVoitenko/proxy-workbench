# Если система предупредила о загрузке

[English](#if-your-system-warns-about-a-download)

Сборки Proxy Workbench для Windows и Mac пока выходят без подписи издателя, то есть платного удостоверения разработчика. Поэтому система предупредит вас, даже если файл настоящий. Сначала сверьте файл, потом откройте. Не получается сверить? Попросите того, кто разбирается, а до этого файл не открывайте.

| Что вы видите | Что это значит |
| --- | --- |
| **Windows:** «Система Windows защитила ваш компьютер», «Неизвестный издатель» | Обычное предупреждение о файле без подписи. Пройдите три шага ниже. |
| **Mac:** «Файл не был открыт», «Apple не удалось подтвердить, что файл не содержит вредоносного ПО, которое может нанести вред Вашему Mac» | Звучит страшно, но это тоже обычное предупреждение. Оно значит, что Apple не проверяла программу, а не что в ней нашли вирус. Пройдите три шага ниже. |
| **Mac:** «Вредоносное ПО заблокировано», «содержит вредоносное ПО», «повредит ваш компьютер» | **Остановитесь.** Файл не открывайте и защиту не выключайте. Переходите к разделу [«Если что-то не так»](#если-что-то-не-так). |
| **Антивирус** назвал вирус или удалил файл | **Остановитесь.** Сделайте то же самое. |

Файл для Android подписан ключом проекта, но телефон всё равно может предупредить, что приложение не из магазина. Что делать на телефоне, написано в [отдельной инструкции](../start/phone-android.ru.md).

### Шаг 1. Скачайте с нужной страницы

Откройте [страницу загрузки](https://davidvoitenko.github.io/proxy-workbench/download.ru.html) и нажмите на файл для своей системы. Он скачается с `github.com/DavidVoitenko/proxy-workbench`, так и должно быть. Не берите файл с других сайтов и из чатов.

Браузер придержал файл и пишет, что его редко скачивают или не удалось проверить? Откройте список загрузок и в меню рядом с файлом выберите «Сохранить». Браузер называет файл опасным или вирусом? Остановитесь.

### Шаг 2. Сверьте сумму

Контрольная сумма — это строка из 64 букв и цифр, как отпечаток пальца у файла. Ваш компьютер посчитает её сам, а вы найдёте такую же на странице выпуска.

1. Откройте окно для команд. **Windows:** нажмите «Пуск», введите `powershell` и нажмите Enter. **Mac:** нажмите Cmd и пробел, введите `Терминал` и нажмите Enter.
2. Введите команду для своей системы и нажмите Enter. Менять в ней ничего не нужно.

   Windows:

   ```powershell
   Get-FileHash ~\Downloads\*workbench* | Format-List
   ```

   Mac:

   ```sh
   shasum -a 256 ~/Downloads/*workbench*
   ```

   Mac может спросить, пустить ли Терминал в папку «Загрузки». Разрешите. Если Mac не даёт вставить команду, наберите её руками.
3. Появится строка из 64 букв и цифр: в Windows после слова `Hash`, на Mac перед именем файла. Выделите её мышью и скопируйте.
4. Откройте в браузере [страницу выпусков](https://github.com/DavidVoitenko/proxy-workbench/releases) и найдите свою версию. Если список файлов под ней свёрнут, раскройте его целиком.
5. Нажмите Ctrl+F (на Mac Cmd+F) и вставьте строку. Большие и маленькие буквы не важны.

**Браузер нашёл её рядом с именем вашего файла?** Файл такой же, как на странице проекта, по дороге его не подменили. Переходите к шагу 3.

**Не нашёл?** Не открывайте файл. Удалите его и скачайте ещё раз. Если строка снова не нашлась, [напишите нам](#если-что-то-не-так).

Сумма не говорит, кто сделал файл и безопасен ли он. Здесь вы доверяете проекту и его странице на GitHub.

Файл лежит в другой папке? Откройте в ней окно для команд и впишите точное имя файла вместо `FILE`, кавычки оставьте:

- Windows PowerShell · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- Терминал macOS · `shasum -a 256 'FILE'`
- Терминал Linux · `sha256sum 'FILE'`

Те же суммы записаны в файле `SHA256SUMS` на странице выпуска. Чтобы его открыть, щёлкните по нему правой кнопкой, выберите «Открыть с помощью», затем Блокнот или TextEdit.

### Шаг 3. Откройте файл

**Windows**

1. Запустите скачанный файл. Появится синее окно «Система Windows защитила ваш компьютер».
2. Нажмите **Подробнее**. Появятся имя файла и слова «Неизвестный издатель».
3. Нажмите **Выполнить в любом случае**. Откроется установщик, он на английском.
4. Нажимайте **Next**, потом **Install** и **Finish**. Программа откроется как страница в браузере. Дальше её можно найти в меню «Пуск»: Proxy Workbench.

Кнопки нет, а Windows пишет об интеллектуальном управлении приложениями? Эта защита не пускает программы без подписи. Не выключайте её ради нас. Возьмите другой компьютер или [телефон Android](../start/phone-android.ru.md).

**Mac**

1. Откройте скачанный образ и перетащите Proxy Workbench в папку «Программы».
2. Откройте приложение. Mac напишет, что не смог его проверить. Нажмите **Готово**, а не «Переместить в Корзину».
3. Откройте меню Apple → **Системные настройки** → **Конфиденциальность и безопасность** и прокрутите вниз до раздела «Безопасность».
4. Рядом с сообщением о Proxy Workbench нажмите **Все равно открыть** и подтвердите. Эта кнопка видна около часа после шага 2.
5. Mac попросит пароль от компьютера. Его спрашивает сама система, чтобы убедиться, что это вы. Программа пароля не видит. Если пароль от компьютера просит сайт или человек, не давайте.

Приложение откроется как страница в браузере. Больше Mac спрашивать не будет, до следующего обновления. [Так же описывает этот порядок Apple](https://support.apple.com/ru-ru/guide/mac-help/mh40616/mac).

**Linux**

1. Разрешите запуск скачанного AppImage: в свойствах файла или в терминале командой `chmod u+x 'FILE'`.
2. Откройте файл. Программа откроется как страница в браузере.

### Если что-то не так

- **Антивирус нашёл угрозу.** Запишите её название, имя файла и версию. Предупреждение ещё не доказывает, что в файле вирус, и не доказывает обратного. Не добавляйте файл в исключения. Пришлите эти сведения в [обсуждения проекта](https://github.com/DavidVoitenko/proxy-workbench/discussions), без личных данных и ключей. Понадобится бесплатная регистрация на GitHub, писать можно по-русски. Сам файл прикладывать не нужно.
- **Сумма не совпала два раза подряд.** Файл не открывайте. Напишите туда же, откуда вы его скачали.
- **Файл прислали или принесли на флешке.** Сумму всё равно берите со страницы выпусков, а не у того, кто дал файл. GitHub у вас не открывается? Тогда берите файл только у того, кого знаете лично, и попросите его сверить сумму заранее.
- **Файла `SHA256SUMS` на странице нет.** У старых выпусков сумма лежит рядом с файлом: то же имя с окончанием `.sha256`, а для Mac `SHA256SUMS-macos-arm64` или `SHA256SUMS-macos-x86_64`. Нет и их? Возьмите более новый выпуск.
- **Компьютер рабочий.** Спросите того, кто за него отвечает.

### Антивирус удаляет только сетевой компонент

В загрузках для Windows, Mac и Linux лежит отдельная программа других авторов: [Mihomo](../development/vpn-distribution.md#inside-the-desktop-downloads). Приложение запускает её, чтобы подключить вас. Такими программами пользуются и злоумышленники, поэтому некоторые антивирусы убирают любую из них. Само приложение при этом остаётся и предложит поставить компонент ещё раз.

1. Откройте журнал антивируса и посмотрите имя файла. В Windows это **Безопасность Windows → Защита от вирусов и угроз → Журнал защиты**.
2. Имя начинается с `mihomo-`, а файл лежит рядом с Proxy Workbench или в папке `vpn-core` внутри папки данных? Это он. Любое другое имя значит, что нужно [остановиться](#если-что-то-не-так).
3. Нажмите в приложении кнопку подключения. Если компонента рядом с программой больше нет, она скачает его заново, около 20 МБ. Перед каждой установкой она сверяет SHA-256 с выпуском авторов, поэтому подменённый файл не запустится.
4. Файл снова исчез? Верните его из карантина или разрешите в антивирусе только этот один файл, если доверяете Mihomo. Не выключайте антивирус и не добавляйте в исключения целые папки. Рядом с программой лежит `mihomo-SOURCE.txt`: там адрес авторов, точный исходный код и сумма.

Не хотите его разрешать? Списки прокси, проверка и остальное работают и без него. Подключение по ключу и бесплатный VPN — нет.

### Для тех, кто проверяет подробнее

Установщики 4.1.0, 4.0.0, 3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 и 3.1.0 выпущены без подписи издателя. Для 3.2.0 есть [отдельный список из 12 файлов](../checksums-v3.2.0.txt), включая `SHA256SUMS`, и [команда проверки](../development/signing.md#release-320), которая работает без сети. Если у файла есть цифровая подпись, проверьте издателя. Если выпуск содержит подтверждение происхождения, сверьте его с ожидаемым репозиторием и коммитом по [инструкции](../development/signing.md#verify-the-build-origin).

### Проверка выпуска через GitHub

У версий 3.1.0 и 3.2.0 нет аттестации полного комплекта. Для выпусков с аттестациями и общим списком `SHA256SUMS` скачайте его рядом с нужным файлом. Используйте отдельно полученную доверенную версию Proxy Workbench с командой `verify-release` и GitHub CLI (`gh`) с выполненным входом. Замените `vVERSION` точным тегом, а `FILE` путём к загрузке. Для полной проверки укажите вместо `DIR` отдельную папку со всеми вложениями выпуска, включая списки сумм и манифесты. Автоматические архивы GitHub с пометкой «Source code» туда не входят.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

Команда через `gh` получает сведения о теге, вложениях и аттестациях по SHA-256. Содержимое загрузок остаётся на компьютере. Чтобы закрепить независимо проверенный коммит, добавьте `--commit` и все 40 символов его хеша. Успех подтверждает происхождение проверенных байтов из CI проекта. [Подпись издателя проверяется отдельно](../development/signing.md). При ошибке, включая возможную ручную перезагрузку файла, остановитесь. Для 3.1.0 такой проверки происхождения нет.

### Локальная сверка SHA-256

Для [выпуска 3.1.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.1.0) есть [список всех 20 файлов](../checksums-v3.1.0.txt). Список составлен 16 декабря 2026 года по опубликованным байтам и суммам GitHub. Он не подтверждает происхождение сборки. Используйте отдельно полученную доверенную копию проекта.

Чтобы проверить один файл, замените путь в первой команде. Второй вариант требует ровно 20 вложений в отдельной папке. Оставьте сам список за пределами этой папки. Автоматические архивы исходного кода GitHub к вложениям не относятся.

```sh
python3 packaging/check_download.py ./downloads/proxy_workbench-3.1.0-py3-none-any.whl docs/checksums-v3.1.0.txt
python3 packaging/check_download.py --all ./downloads docs/checksums-v3.1.0.txt
```

Команда сверяет имена и содержимое без запуска файлов. Любое несовпадение, отсутствие файла или лишний файл в режиме `--all` останавливает проверку.

Для автоматической сверки используйте отдельно полученную доверенную копию исходного кода и Python 3.11 или новее. Выполняйте команды из корня проекта. Подставьте имя своего файла вместо примера с `VERSION`.

Для одного файла положите рядом одноимённый файл с добавленным окончанием `.sha256`. Вторым аргументом можно указать общий `SHA256SUMS` или список сумм для нужной архитектуры macOS.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

Команда читает файлы локально, ничего не запускает из загрузки и ничего не отправляет. Она требует точного совпадения имени с учётом регистра и одной однозначной записи в списке. Код выхода 0 означает совпадение, 1 означает несовпадение или невозможность проверки, 2 означает ошибку команды.

**Совпадение SHA-256 не доказывает безопасность или авторство.** Если файл и сумму подменили вместе, сверка тоже покажет совпадение. Не считайте её разрешением на запуск.

---

# If your system warns about a download

The Windows and Mac builds of Proxy Workbench have no publisher signature yet, which is a paid proof of who the developer is. So your system warns you even when the file is genuine. Compare the file first, then open it. You cannot manage the comparison? Ask someone who can, and do not open the file until then.

| What you see | What it means |
| --- | --- |
| **Windows:** “Windows protected your PC”, “Unknown publisher” | The usual warning about a file without a signature. Follow the three steps below. |
| **Mac:** “Not Opened”, “Apple could not verify … is free of malware that may harm your Mac” | It sounds frightening, but this is the usual warning too. It means that Apple has not checked the app, not that a virus was found. Follow the three steps below. |
| **Mac:** “Malware Blocked”, “contains malware”, “will damage your computer” | **Stop.** Do not open the file and do not turn your protection off. Go to [If something is wrong](#if-something-is-wrong). |
| **Your antivirus** names a virus or removes the file | **Stop.** Do the same as above. |

The Android file is signed with the project's own key, but the phone may still warn you that the app is not from the store. The [phone guide](../start/phone-android.md) says what to do there.

### Step 1. Download from the right page

Open the [download page](https://davidvoitenko.github.io/proxy-workbench/download.html) and click the file for your system. It comes from `github.com/DavidVoitenko/proxy-workbench`, as it should. Do not take the file from other sites or from chats.

The browser holds the file back and says that it is rarely downloaded or not verified? Open the list of downloads and choose “Keep” in the menu next to the file. The browser calls the file dangerous or a virus? Stop.

### Step 2. Compare the checksum

A checksum is a line of 64 letters and digits, like a fingerprint of the file. Your computer works it out, and you look for the same line on the release page.

1. Open a window for commands. **Windows:** click Start, type `powershell` and press Enter. **Mac:** press Cmd and Space, type `Terminal` and press Enter.
2. Type the command for your system and press Enter. You do not have to change anything in it.

   Windows:

   ```powershell
   Get-FileHash ~\Downloads\*workbench* | Format-List
   ```

   Mac:

   ```sh
   shasum -a 256 ~/Downloads/*workbench*
   ```

   The Mac may ask whether Terminal may look into the Downloads folder. Allow it. If the Mac does not let you paste the command, type it by hand.
3. You see a line of 64 letters and digits: after the word `Hash` on Windows, before the name of the file on a Mac. Select it with the mouse and copy it.
4. In the browser, open the [releases page](https://github.com/DavidVoitenko/proxy-workbench/releases) and find your version. If the list of files under it is shortened, open all of it.
5. Press Ctrl+F (Cmd+F on a Mac) and paste the line. Capital and small letters do not matter.

**The browser found it next to the name of your file?** The file is the same as on the page of the project, and nobody replaced it on the way. Go to step 3.

**Not found?** Do not open the file. Delete it and download it again. If the line is not found again, [tell us](#if-something-is-wrong).

A checksum does not say who made the file or whether it is safe. Here you trust the project and its page on GitHub.

Is the file in another folder? Open the window for commands there and put the exact name of the file instead of `FILE`. Keep the quotes:

- Windows PowerShell · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- macOS Terminal · `shasum -a 256 'FILE'`
- Linux terminal · `sha256sum 'FILE'`

The same checksums are in the file `SHA256SUMS` on the release page. To open it, right-click it, choose “Open with” and then Notepad or TextEdit.

### Step 3. Open the file

**Windows**

1. Start the downloaded file. A blue window says “Windows protected your PC”.
2. Click **More info**. You see the name of the file and the words “Unknown publisher”.
3. Click **Run anyway**. The installer opens.
4. Click **Next**, then **Install** and **Finish**. The app opens as a page in your browser. Later you find it in the Start menu under Proxy Workbench.

There is no such button, and Windows mentions Smart App Control? This protection does not let programs without a signature in. Do not turn it off for us. Use another computer or an [Android phone](../start/phone-android.md).

**Mac**

1. Open the downloaded disk image and drag Proxy Workbench to the Applications folder.
2. Open the app. The Mac says that it could not verify it. Click **Done**, not “Move to Trash”.
3. Open the Apple menu → **System Settings** → **Privacy & Security** and scroll down to “Security”.
4. Next to the message about Proxy Workbench, click **Open Anyway** and confirm. This button stays there for about an hour after step 2.
5. The Mac asks for the password of your computer. The system itself asks, to make sure that it is you. The app does not see the password. If a site or a person asks for it, do not give it.

The app opens as a page in your browser. The Mac does not ask again until the next update. [Apple describes the same steps](https://support.apple.com/guide/mac-help/open-a-mac-app-from-an-unknown-developer-mh40616/mac).

**Linux**

1. Allow the downloaded AppImage to run: in the properties of the file, or in a terminal with `chmod u+x 'FILE'`.
2. Open the file. The app opens as a page in your browser.

### If something is wrong

- **The antivirus found a threat.** Write down its name, the filename and the version. The alert alone does not prove that the file has a virus, and it does not prove the opposite. Do not add an exception for the file. Post these details in the [project discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions) without personal data or keys. You need a free GitHub account. You do not need to attach the file.
- **The checksum differed twice in a row.** Do not open the file. Post in the same place and say where you downloaded it.
- **Somebody sent you the file or brought it on a USB stick.** Still take the checksum from the releases page, not from that person. GitHub does not open for you? Then take the file only from someone you know in person, and ask them to compare the checksum first.
- **There is no `SHA256SUMS` on the page.** Older releases keep the checksum next to the file: the same name with `.sha256` at the end, and for a Mac `SHA256SUMS-macos-arm64` or `SHA256SUMS-macos-x86_64`. None of these either? Take a newer release.
- **It is a work computer.** Ask the person who is responsible for it.

### The antivirus removes only the network component

The Windows, Mac and Linux downloads hold a separate program of other authors: [Mihomo](../development/vpn-distribution.md#inside-the-desktop-downloads). The app starts it to connect you. Attackers use programs of this kind too, so some antivirus products take every one of them away. The app itself stays and offers to install the component again.

1. Open the log of your antivirus and look at the file name. On Windows it is **Windows Security → Virus & threat protection → Protection history**.
2. The name begins with `mihomo-`, and the file lies beside Proxy Workbench or in the folder `vpn-core` of your data folder? Then this is it. Any other name means [stop](#if-something-is-wrong).
3. Press the connect button in the app. If the component is no longer beside the program, the app downloads it again, about 20 MB. Before every installation it compares the SHA-256 with the release of the authors, so a replaced file never starts.
4. The file is gone again? If you trust Mihomo, restore it from quarantine or allow this one file in your antivirus. Do not turn the antivirus off and do not exclude whole folders. `mihomo-SOURCE.txt` beside the program names the authors, the exact source code and the checksum.

You would rather not allow it? Proxy lists, checks and the rest work without it. Connecting with a key and the free VPN do not.

### If you want to check more

The 4.1.0, 4.0.0, 3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 and 3.1.0 installers have no publisher signature. For 3.2.0 there is a [separate list covering all 12 files](../checksums-v3.2.0.txt), including `SHA256SUMS`, and a [verification command](../development/signing.md#release-320) that works offline. For signed files, check the publisher in the digital signature details. If the release provides a build attestation, [verify the build origin](../development/signing.md#verify-the-build-origin) against the expected repository and commit.

### Check a release through GitHub

Releases 3.1.0 and 3.2.0 lack a full set of attestations. For releases with attestations and a common `SHA256SUMS`, download that file alongside the asset. Use a separately trusted installation of Proxy Workbench with `verify-release` and an authenticated GitHub CLI (`gh`). Replace `vVERSION` with the exact tag and `FILE` with your download path. For a full check, use a dedicated directory `DIR` with every attachment, including manifests and checksum lists. Exclude the two automatic GitHub “Source code” links.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

The command uses `gh` to look up tag and asset metadata and attestations by digest. File contents stay local. Add `--commit` followed by all 40 characters of an independently reviewed commit to pin it. Success confirms the checked bytes came from the project's release workflow. [Check the publisher signature separately](../development/signing.md). Stop on any failure, including a possible manual re-upload. Release 3.1.0 has no such proof.

### Offline SHA-256 check

For 3.1.0 use the [complete list](../checksums-v3.1.0.txt) and follow the [single file or complete folder instructions](../development/signing.md#release-310). The list was compiled after the release. It does not provide a publisher signature or a build attestation.

For an automated comparison, use a separately trusted project checkout and Python 3.11 or newer. Run the commands from the project root and replace the example filenames containing `VERSION` with the actual names.

For a single download, place its matching `.sha256` file next to it. Alternatively, supply the common `SHA256SUMS` or the matching macOS architecture's checksum list as the second argument.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

The checker reads local files without running the download or sending data. It requires one exact, case-sensitive filename match. Exit code 0 means the checksum matched, 1 means a mismatch or incomplete check, and 2 means invalid command syntax.

**A matching SHA-256 does not prove safety or authorship.** An attacker who replaced both the file and the checksum could produce a match. The result is never clearance to run the file.

### JSON and checksum format

`--json` returns `ok`, `code`, `message`, `expected_sha256`, `actual_sha256`, `publisher_verified` and `malware_scan_performed`. Both verification flags remain false. Use the stable `code` field for automation. The message follows the terminal language.

The list must be UTF-8, at most 1 MiB, with one 64-digit hexadecimal SHA-256 per line followed by two spaces or a space and `*`, then the bare filename. Paths, duplicate names, malformed lines and unnamed digests are rejected. Only the download explicitly selected on the command line is hashed.

## Сверка готовых отчётов перед выпуском

Сопровождающий выпуска может сопоставить файлы с уже полученными отчётами VirusTotal. Сначала сохраните исходные JSON-ответы от доверенного источника в отдельной папке. Имя каждого файла состоит из SHA-256 строчными буквами и окончания `.json`. В отчёте должны быть идентификатор файла, размер, SHA-256, дата и счётчики последнего анализа. Локальный отчёт не имеет собственной подписи. Используйте копии из доверенного канала.

```sh
python packaging/review_release_reports.py --reports ./reports ./dist/proxy-workbench-cli.exe
```

Команда не запускает сборку и не отправляет её содержимое. Код 0 означает, что во всех сопоставленных отчётах за последние семь дней нет подозрительных или вредоносных отметок и есть хотя бы один результат проверки. Код 1 требует разбора предупреждения, отсутствующего, устаревшего или неинформативного отчёта. Код 2 указывает на ошибку данных или транспорта. При любом предупреждении отложите выпуск, проверьте происхождение и разберите причину со специалистом. Решение об обращении к производителю антивируса остаётся за владельцем. Отсутствие отметок не гарантирует безопасность.

Вместо `--reports ./reports` можно явно разрешить запросы по хешам флагом `--lookup-hashes`. Для этого требуется ключ `PWB_VT_API_KEY` из защищённого окружения. Проверьте [условия использования API](https://docs.virustotal.com/reference/public-vs-premium-api). Сам файл и его имя не отправляются, сервис увидит хеш и IP отправителя. Команда не отправляет образцы и не запрашивает повторный анализ.

В GitHub Actions проверка по умолчанию выключена. Для её включения задайте переменную репозитория `PWB_VT_REVIEW=enabled` и секрет `PWB_VT_API_KEY`. Только шаги запросов получают ключ. Каждая сборка сверяет свои пакеты. Новый файл часто ещё не имеет отчёта. Если хотя бы один отчёт отсутствует, просрочен, содержит предупреждение или не прошёл проверку, этот запуск не прикрепит к выпуску ни одного файла. Ошибка запроса или отсутствие ключа тоже останавливают выпуск.

После успешной проверки исходного архива, wheel, сборок Windows и обеих архитектур macOS общее задание сверяет точный состав, имена и SHA-256 проверенных пакетов, а также аттестации всех вложений для исходного коммита. До этого момента сборки хранятся как артефакты GitHub Actions с обычными правами доступа репозитория. Срок хранения пяти наборов для сверки — один день. Если они недоступны, перезапустите весь процесс. После прикрепления файлов отдельное задание проверяет уже опубликованные вложения и добавляет общий `SHA256SUMS`. Сбой самой загрузки может оставить часть файлов на GitHub. Процесс не отзывает ранее опубликованные файлы.

При выключенной проверке каждое задание по-прежнему прикрепляет свои файлы напрямую. В обоих режимах формирование общего списка сумм, публикация контейнера и разрешённая отдельно публикация в PyPI ждут успешного завершения всех сборок пакетов.

## Review existing reports before a release

Use the offline command above with one to 32 packages. Store trusted, unmodified [file report responses](https://docs.virustotal.com/reference/file-info) as `<lowercase-sha256>.json` in the reports directory. The tool hashes each package locally, checks the file identifier, digest, size, [analysis time and counts](https://docs.virustotal.com/reference/files), and checks for changes before returning. It cannot authenticate a local JSON file. Obtain it from a trusted source.

Exit 0 means no alerts in the matching reports from the last seven days. It does not certify safety. Exit 1 requires human review of alerts, missing reports, stale analysis or inconclusive results. Exit 2 indicates invalid data, missing credentials or transport failure. Keep the release on hold and investigate any alert before contacting an antivirus vendor.

To query existing reports, replace `--reports ./reports` with `--lookup-hashes` and provide `PWB_VT_API_KEY` through a secret manager. Check the [API terms and limits](https://docs.virustotal.com/reference/public-vs-premium-api) for your use first. The tool sends only a digest and authentication header to VirusTotal. A lookup reveals the caller's IP and interest in the file. The tool never uploads samples, requests rescans or contacts vendors.

GitHub Actions review is off by default. To enable it, set the repository variable `PWB_VT_REVIEW=enabled` and secret `PWB_VT_API_KEY`. Only the lookup steps receive the key. Each build checks its packages. New binaries often have no report yet. Any missing, stale, flagged, inconclusive or invalid report blocks **all** attachments from this run. Missing credentials and lookup failures also stop publication.

After the source archive, wheel, Windows builds and both macOS architectures pass, one job checks the exact inventory, compares package names and SHA-256 digests with the accepted sets and verifies every attachment's attestation against the source commit. The five staging sets are GitHub Actions artifacts with normal repository access rules and one-day retention. Rerun the whole workflow if they are unavailable. After attachment, a separate job checks the published files and adds the common `SHA256SUMS`. A failure during upload can still leave a partial release. Previously published files are never recalled.

With review disabled the builds still attach their files directly. In both modes the common checksum job, container publication and any eligible PyPI publication wait for all package jobs to succeed.

### Приватный пакет для разбора предупреждения Windows

Для сопровождающего выпуска. Сохраните полные отчёты VirusTotal v3 с таблицей `last_analysis_results`. Подготовьте закрытую локальную папку `private` вне каталога выпуска и синхронизируемых папок. На Windows проверьте, кому разрешён доступ к этой папке. Замените `vVERSION` тегом выпуска, `COMMIT` полным хешем исходного коммита (40 строчных шестнадцатеричных символов). Сверьте их по независимому источнику. Укажите точное имя сборки.

```sh
python packaging/review_release_reports.py --reports ./reports --review-packet ./private/review.json --tag vVERSION --commit COMMIT --checksums ./dist/SHA256SUMS ./dist/proxy-workbench-VERSION-windows-x64-setup.exe
```

Можно перечислить несколько файлов Windows x64, включая CLI, GUI, установщик и архивы portable или embedded. До публикации общего списка опустите `--checksums ./dist/SHA256SUMS`, если рядом с каждым файлом есть его `.sha256`. Команда сверяет имена и SHA-256 с указанными суммами. Тег, коммит и ссылки описывают заявленное происхождение. Команда не проверяет публикацию, аттестацию или подпись. [Проверьте происхождение отдельно](#проверка-выпуска-через-github).

- При отметках `suspicious` или `malicious` команда сохраняет новый JSON только по отмеченным файлам, выводит `packet_written: true` и возвращает **1**. Выпуск остаётся на паузе. Признак `stale` указывает на анализ старше семи дней.
- Без таких отметок пакет не создаётся. Смотрите код выхода и статус каждого файла, включая `no_report`. Ошибка сумм, неполная таблица движков или попытка перезаписать пакет дают код **2**.
- В JSON входят имена сборок, размеры, хеши, время анализа, счётчики, известные движки и категории. Неизвестное имя или отсутствующая ссылка обозначены `null`. В этом случае сверьтесь с исходным отчётом и [рекомендациями VirusTotal](https://docs.virustotal.com/docs/false-positive). Образцы, пути, ключи и произвольный текст отчёта в пакет не входят. Пакет совместим только с локальным режимом `--reports`.

Уточните причину со специалистом. Только после проверки и решения владельца выберите канал сработавшего производителя. Формы [Microsoft для разработчиков](https://www.microsoft.com/en-us/wdsi/filesubmission), [Avast](https://www.avast.com/report-false-positive), [AVG](https://www.avg.com/en-ww/report-false-positive) и [инструкция ESET](https://support.eset.com/en/kb141-submit-a-virus-website-or-potential-false-positive-sample-to-the-eset-lab) могут требовать отдельных данных. Пакет остаётся у вас. Команда ничего не отправляет.

### Private Windows alert review packet

For release maintainers. Save full VirusTotal v3 file reports with `last_analysis_results`. Use a private local folder called `private` outside release and synced folders. On Windows check who can access that folder. Replace `vVERSION` with the release tag and `COMMIT` with the full source commit (40 lowercase hexadecimal digits). Check both independently. Supply the exact package name.

```sh
python packaging/review_release_reports.py --reports ./reports --review-packet ./private/review.json --tag vVERSION --commit COMMIT --checksums ./dist/SHA256SUMS ./dist/proxy-workbench-VERSION-windows-x64-setup.exe
```

You can list several Windows x64 files, including the CLI, GUI, installer, portable ZIP and embedded ZIP. Before the common index is available, omit `--checksums ./dist/SHA256SUMS` to use each file's adjacent `.sha256`. The command matches names and SHA-256 against those checksums. The tag, commit and links describe the declared origin. Publication, attestations and signatures remain unverified. [Check origin separately](#check-a-release-through-github).

- With any `suspicious` or `malicious` alerts the command creates a new JSON file covering only flagged packages, prints `packet_written: true` and exits **1**. Keep the release on hold. The `stale` flag marks analysis older than seven days.
- Without alerts no packet is written. Check the exit code and each file's status, including `no_report`. Checksum errors, incomplete engine results or attempts to overwrite a packet exit **2**.
- The packet lists release filenames, sizes, digests, analysis timestamps, counts, recognized engines and categories. A `null` engine or link means the name is unrecognized or the channel is unavailable. Consult the original report and [VirusTotal guidance](https://docs.virustotal.com/docs/false-positive). Samples, local paths, keys and free text from reports are excluded. Packets require offline mode (`--reports`).

Investigate with your security team. Only after review and owner approval, choose the channel for the detecting vendor. [Microsoft's software developer form](https://www.microsoft.com/en-us/wdsi/filesubmission), [Avast](https://www.avast.com/report-false-positive), [AVG](https://www.avg.com/en-ww/report-false-positive) and [ESET guidance](https://support.eset.com/en/kb141-submit-a-virus-website-or-potential-false-positive-sample-to-the-eset-lab) have their own requirements. Keep this packet private. The command sends nothing.

### Черновик и повторная сверка

Для одного файла Windows x64 и одного движка из списка выше укажите `Microsoft`, `Avast`, `AVG` или `ESET-NOD32` в точном написании. Используйте исходный полный отчёт из доверенного источника, сохранённый как `./reports/<sha256>.json`. Общий приватный JSON не заменяет этот отчёт. У выбранного движка должна быть отметка `suspicious` или `malicious` за последние семь дней. Подставьте тег, коммит и имя сборки, как при [подготовке приватного пакета](#приватный-пакет-для-разбора-предупреждения-windows).

```sh
python packaging/review_release_reports.py --reports ./reports --vendor Microsoft --vendor-draft ./private/request.txt --tag vVERSION --commit COMMIT --checksums ./dist/SHA256SUMS ./dist/proxy-workbench-VERSION-windows-x64-setup.exe
```

При `draft_written: true` сохраните новый TXT и исходный JSON без изменений. В закрытой части TXT указаны канал производителя и SHA-256 локального отчёта. После строки `----- Request text -----` идёт английский текст запроса на ручной анализ. Он содержит версию, имя, размер и SHA-256 сборки, ожидаемый состав по рецепту сборки, категорию, время анализа в UTC и ссылки на заявленный выпуск и коммит. Команда не распаковывает и не запускает файл. Сверьте происхождение и состав отдельно. После разбора со специалистом и решения владельца для обращения используйте только проверенный текст запроса. Не прикладывайте приватный пакет, TXT, исходный отчёт или образец.

Перед обращением проверьте черновик следующей командой без `--follow-up-reports ./later`. Для сравнения после разбирательства сохраните новый полный отчёт по тому же SHA-256 в `./later` и выполните команду целиком.

```sh
python packaging/review_release_reports.py --reports ./reports --vendor Microsoft --check-draft ./private/request.txt --follow-up-reports ./later --tag vVERSION --commit COMMIT --checksums ./dist/SHA256SUMS ./dist/proxy-workbench-VERSION-windows-x64-setup.exe
```

- Код **1** сохраняет паузу выпуска даже при успешной записи или сверке. `draft_matched: true` означает побайтовое совпадение с заново сформированным черновиком. Для сверки допустим сохранённый исходный отчёт старше семи дней.
- В `follow_up.status` значение `alert_persists` означает повторное срабатывание. `vendor_no_alert` означает `undetected` или `harmless` **только у выбранного движка**. Проверьте общие счётчики `follow_up.counts`. Другие предупреждения могут оставаться.
- `no_report`, `stale_report`, `engine_missing` и `inconclusive` означают соответственно отсутствие повторного отчёта, анализ старше семи дней, отсутствие движка или отсутствие однозначного результата. Код **2** означает ошибку, например изменение черновика, несовпадение сумм или дату повторного анализа не позднее первой.
- Оба действия локальные. Сверка не подтверждает подлинность JSON, решение поставщика или безопасность файла. Запросов, повторного сканирования и отправки нет.

### Vendor draft and follow-up

Select one Windows x64 file and exactly one detecting engine, spelled `Microsoft`, `Avast`, `AVG` or `ESET-NOD32`. Keep the full original trusted report as `./reports/<sha256>.json`. The combined private packet cannot substitute for it. The engine must have reported `suspicious` or `malicious` within the past seven days. Substitute the tag, commit and filename as in the [private packet instructions](#private-windows-alert-review-packet).

```sh
python packaging/review_release_reports.py --reports ./reports --vendor Microsoft --vendor-draft ./private/request.txt --tag vVERSION --commit COMMIT --checksums ./dist/SHA256SUMS ./dist/proxy-workbench-VERSION-windows-x64-setup.exe
```

When `draft_written` is true, preserve both the new TXT and the original JSON unchanged. The private header lists the vendor channel and the local report's SHA-256. The English request for manual review begins after `----- Request text -----`. It includes the version, filename, size, file SHA-256, expected contents from the build recipe, category, UTC analysis time and links to the declared release and commit. The tool never unpacks or runs the file. Check origin and contents separately. Only after investigation and owner approval, use the reviewed request text for any contact. Leave out the private packet, TXT file, original report and sample.

Before contact, check the draft with the following command omitting `--follow-up-reports ./later`. To compare after investigation, save a later full report for the same SHA-256 in `./later` and run the complete command.

```sh
python packaging/review_release_reports.py --reports ./reports --vendor Microsoft --check-draft ./private/request.txt --follow-up-reports ./later --tag vVERSION --commit COMMIT --checksums ./dist/SHA256SUMS ./dist/proxy-workbench-VERSION-windows-x64-setup.exe
```

- Exit **1** keeps the release on hold even when creation or comparison succeeds. `draft_matched: true` means the regenerated draft matches byte for byte. The original report may have aged beyond seven days when checking an existing draft.
- In `follow_up.status`, `alert_persists` means another detection. `vendor_no_alert` means `undetected` or `harmless` **for that engine only**. Check the overall `follow_up.counts` for other alerts.
- `no_report`, `stale_report`, `engine_missing` and `inconclusive` indicate a missing follow-up report, analysis older than seven days, a missing engine or no conclusive result respectively. Exit **2** indicates an error such as an edited draft, a checksum mismatch or a follow-up analysis timestamp no later than the original.
- Both actions are offline. A match cannot establish report authenticity, a vendor decision or file safety. The tool makes no requests, initiates no scans and sends nothing.

### Повторная сверка всего выпуска после ответов производителей

Соберите в отдельной папке `dist` все 22 вложения одной сборки. В них входят 10 пакетов (исходники, wheel, четыре сборки Windows x64, ZIP и DMG для каждой архитектуры macOS), манифесты и списки сумм. Общий `SHA256SUMS` учитывается автоматически, если он уже есть. Дополнительно можно положить Windows x64 embedded ZIP с его `.sha256`. Оставьте за пределами папки заметки к выпуску, каталог обновлений и прочие файлы.

Сохраните полные исходные отчёты VirusTotal v3 по каждому пакету в `reports`, более поздние в `later`. В обеих папках используйте имена `<sha256>.json` в нижнем регистре. Нужны доверенные исходные JSON с таблицей движков. Письма производителей, черновики и сводки для этого не подходят. Подставьте тег и полный хеш коммита. Заранее создайте отдельную закрытую папку `private`.

```sh
python packaging/review_release_reports.py --reports ./reports --follow-up-reports ./later --follow-up-packet ./private/follow-up.json --tag vVERSION --commit COMMIT ./dist
```

Код **1** и `packet_written: true` означают, что новый приватный файл готов. Выпуск остаётся на паузе. В JSON есть SHA-256 вложений и исходных отчётов. Для каждого пакета проверьте статусы `original` и `follow_up`, возраст анализа и список `alerts`. Значение `null` вместо имени движка требует сверки с исходным отчётом.

- `unresolved` считает нерешённые предупреждения, включая повторные `alert_persists` и новые `new_alert`. Число новых также указано в `new_alerts`.
- `no_baseline` означает срабатывание без исходного отчёта. При `no_report`, `engine_missing`, `inconclusive` или `stale: true` (анализ старше семи дней) проверьте недостающие или устаревшие данные. Даже при нулевых счётчиках предупреждений отчёты могут быть неполными.
- `vendor_no_alert` означает, что в свежем повторном отчёте конкретный движок показал `harmless` или `undetected`. Это не подтверждает решение производителя или безопасность файла.

Код **2** означает ошибку, например неполный состав выпуска, несовпадение сумм, противоречивый отчёт, повторный анализ не позднее первого или попытку перезаписи. Команда работает локально, без запросов, сканирования и отправки. Подлинность отчётов, происхождение сборки и подписи проверяйте отдельно.

### Whole-release follow-up after vendor replies

Collect all 22 build attachments in a dedicated `dist` folder. Include the 10 packages (source archive, wheel, four Windows x64 builds, ZIP and DMG for each macOS architecture), manifests and checksum lists. The tool checks the common `SHA256SUMS` automatically when present. You may also include the Windows x64 embedded ZIP with its `.sha256`. Keep release notes, the update catalog and unrelated files outside this folder.

Use the command above with the tag and full commit hash. Prepare a separate private folder for the new file. For each package, place trusted full VirusTotal v3 JSON responses with engine results in `reports` and later responses in `later`, both named `<lowercase-sha256>.json`. Vendor emails, drafts and summaries cannot substitute for those reports.

Exit **1** with `packet_written: true` means the new private packet is ready. Keep the release on hold. The packet records attachment and report SHA-256 values. For each package inspect `original`, `follow_up`, analysis age and `alerts`. A `null` engine name means you need to consult the source report.

- `unresolved` counts outstanding alerts, including repeat detections (`alert_persists`) and new detections (`new_alert`, also counted in `new_alerts`).
- `no_baseline` identifies a detection without an original report. Check missing or outdated evidence for `no_report`, `engine_missing`, `inconclusive` or `stale: true` (analysis older than seven days). Zero alert counts can still accompany incomplete evidence.
- `vendor_no_alert` means that engine returned `harmless` or `undetected` in a fresh follow-up. It cannot confirm a vendor decision or file safety.

Exit **2** indicates an error such as incomplete release contents, a checksum mismatch, inconsistent results, a follow-up analysis no later than the original or an existing output file. The command makes no requests, initiates no scans and sends nothing. Verify report authenticity, build origin and signatures separately.

Something does not work? Ask an AI or [write to the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или [напишите в поддержку проекта](https://github.com/DavidVoitenko/proxy-workbench/discussions).
