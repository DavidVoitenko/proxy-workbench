Изменения: нативные проверки теперь разбирают числовой вывод iproute2, удаляют только свои правила, чистят файлы временного SSH-профиля до удаления профиля Windows и используют пользовательское хранилище сертификата, если macOS запрещает менять authorizationdb.
Changes: native checks now parse numeric iproute2 output, remove only their own rules, clean temporary SSH-profile files before deleting the Windows profile, and use the user certificate keychain when macOS refuses authorizationdb changes.

Функция: восстановление нативных настроек, где найти packaging/native_checks/split_tun.py, packaging/native_checks/windows_login.py, proxy_workbench/unblock/connection/elevated_linux.py.
Feature: native setting restoration, find it in packaging/native_checks/split_tun.py, packaging/native_checks/windows_login.py, proxy_workbench/unblock/connection/elevated_linux.py.

Идеи карты: native46 закрыта частично, Ubuntu восстановление правил и Windows SSH-профиль исправлены, macOS требует подтверждения полным запуском Native checks.
Roadmap ideas: native46 is partly closed, Ubuntu rule restoration and the Windows SSH profile are fixed, macOS still needs confirmation from a complete Native checks run.

Новые ключи текста: нет.
