# Если система предупредила о загрузке

[English](#if-your-system-warns-about-a-download)

**Остановитесь и не запускайте файл.** Оставьте защиту включённой. Если система уже изолировала или удалила файл, оставьте решение в силе. Сохраните название предупреждения, имя файла, версию и ссылку на выпуск. Предупреждение само по себе не доказывает ошибку антивируса.

1. Сверьте адрес [страницы выпусков проекта](https://github.com/DavidVoitenko/proxy-workbench/releases), версию, платформу и архитектуру. Проверьте издателя в сведениях о цифровой подписи. Если выпуск содержит подтверждение происхождения, сверьте его с ожидаемым репозиторием и коммитом по [инструкции](signing.md#verify-the-build-origin).
2. Если загрузка осталась доступной, сравните её с контрольной суммой из доверенного источника. Используйте отдельно полученную доверенную копию исходного кода и Python 3.11 или новее. Выполняйте команды из корня проекта. Подставьте имя своего файла вместо примера с `VERSION`.
3. Если сумма отличается, происхождение не удалось подтвердить или предупреждение осталось, не продолжайте установку. Передайте специалисту по безопасности текст предупреждения и сведения о выпуске без самого файла, личных данных и ключей.

### Локальная сверка SHA-256

Для одного файла положите рядом одноимённый файл с добавленным окончанием `.sha256`. Для macOS укажите список сумм для той же архитектуры вторым аргументом.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

Команда читает файлы локально, ничего не запускает из загрузки и ничего не отправляет. Она требует точного совпадения имени с учётом регистра и одной однозначной записи в списке. Код выхода 0 означает совпадение, 1 означает несовпадение или невозможность проверки, 2 означает ошибку команды.

**Совпадение SHA-256 не доказывает безопасность или авторство.** Если файл и сумму подменили вместе, сверка тоже покажет совпадение. Не считайте её разрешением на запуск.

---

# If your system warns about a download

**Stop and leave the file unopened.** Keep security protections enabled. If the system quarantined or removed the file, leave that decision in place. Record the alert name, filename, version and release link. A warning alone does not establish a false positive.

1. Check the [project releases page](https://github.com/DavidVoitenko/proxy-workbench/releases), version, platform and architecture. Check the publisher in the digital signature details. If the release provides a build attestation, [verify the build origin](signing.md#verify-the-build-origin) against the expected repository and commit.
2. If the file is still accessible, compare it with a checksum from a trusted source. Use a separately trusted project checkout and Python 3.11 or newer. Run the commands from the project root and replace the example filenames containing `VERSION` with the actual names.
3. If the digest differs, the origin is uncertain or the warning persists, stop the installation. Share the warning text and release details with your security team. Keep the file, personal details and keys private.

### Offline SHA-256 check

For a single download, place its matching `.sha256` file next to it. For macOS, supply the matching architecture's checksum list as the second argument.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

The checker reads local files without running the download or sending data. It requires one exact, case-sensitive filename match. Exit code 0 means the checksum matched, 1 means a mismatch or incomplete check, and 2 means invalid command syntax.

**A matching SHA-256 does not prove safety or authorship.** An attacker who replaced both the file and the checksum could produce a match. The result is never clearance to run the file.

### JSON and checksum format

`--json` returns `ok`, `code`, `message`, `expected_sha256`, `actual_sha256`, `publisher_verified` and `malware_scan_performed`. Both verification flags remain false. Use the stable `code` field for automation. The message follows the terminal language.

The list must be UTF-8, at most 1 MiB, with one 64-digit hexadecimal SHA-256 per line followed by two spaces or a space and `*`, then the bare filename. Paths, duplicate names, malformed lines and unnamed digests are rejected. Only the download explicitly selected on the command line is hashed.
