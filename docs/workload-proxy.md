# Прокси для выбранных сервисов Compose и контейнеров Kubernetes

Команда `workload-proxy` создаёт два вида файлов. Для Docker Compose это дополнение с переменными среды. Для Kubernetes это политика Kyverno `ClusterPolicy`. Команда работает локально, без обращения к Docker, кластеру и прокси. Она не устанавливает политику, не запускает сервисы и не создаёт слушатели.

## Проверка на примерах

Запускайте команды из корня проекта. [Примеры](../examples/workload-proxy/) содержат синтетические данные. Адреса иллюстрируют формат и не гарантируют доступность прокси. Для входа используйте локальные файлы UTF-8 размером до 256 КиБ в формате JSON (подмножество YAML 1.2). Обычный YAML с отступами и якорями не поддерживается. Для `--output` выберите новое имя. Без этого аргумента команда печатает манифест.

```sh
python -m proxy_workbench workload-proxy compose \
  --base-compose examples/workload-proxy/compose.workloads.yaml \
  --service app-clean --service worker-partial \
  --service app-optout --service app-already-set \
  --proxy-url http://gateway:8899 --output workload-override.yaml

python -m proxy_workbench workload-proxy k8s \
  --namespace workbench-workloads --container app --container worker \
  --proxy-url http://workbench-gateway.workbench-workloads.svc.cluster.local:8899 \
  --output workload-policy.yaml

python -m proxy_workbench workload-proxy lint --strict \
  --kyverno workload-policy.yaml --compose workload-override.yaml \
  --base-compose examples/workload-proxy/compose.workloads.yaml

python -m proxy_workbench workload-proxy evaluate \
  --kyverno workload-policy.yaml \
  --pods examples/workload-proxy/k8s-pods-comparison.yaml \
  --namespace-manifest examples/workload-proxy/k8s-namespace.yaml \
  --compose workload-override.yaml \
  --base-compose examples/workload-proxy/compose.workloads.yaml
```

При наличии Docker Compose можно проверить слияние файлов без запуска контейнеров.

```sh
docker compose -f examples/workload-proxy/compose.workloads.yaml \
  -f workload-override.yaml config --quiet
```

Код выхода `0` означает успех, `1` — отказ линтера (при `--strict` учитываются и предупреждения), `2` — ошибку аргументов, входных данных или файлов. Отчёт `evaluate` показывает добавленные переменные и скрывает значения ранее заданных. Поле `effective_env` относится только к трём переменным прокси.

| Сценарий | Результат |
| --- | --- |
| `app-clean`, `pod-clean/app` | `clean` — добавлены `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` |
| `worker-partial`, `pod-partial-already-set/worker` | `partial_already_set` — добавлены только `HTTPS_PROXY` и `NO_PROXY` |
| `app-already-set`, `pod-already-set/app` | `already_set` — все три переменные сохранены |
| `app-optout`, `pod-opt-out/app`, `pod-unlabeled/app` | `opt_out` — без изменений |
| `pod-clean/metrics`, `pod-other-namespace/app` | `unmatched_container` или `unmatched_namespace` — без изменений |

## Как ограничена область действия

**Compose.** Для генерации, проверки и сравнения обязателен один базовый файл. Имена из `--service` должны существовать в его `services`. Дополнение содержит только `services.<имя>.environment`. Имена `preflight`, `check`, `api`, `gateway` и `workspace` зарезервированы для [Workbench](../compose.yml). Метка `proxy-workbench.local/workload-proxy` со значением, отличным от `enabled`, исключает сервис.

Сервисы с `env_file`, `label_file`, подстановками в именах переменных или меток и динамической меткой согласия пропускаются (`opaque_service`). Внешние файлы не читаются. Конфигурации с `include` или `extends` отклоняются из-за возможного наследования. Если подходящих сервисов не осталось, генератор не создаёт файл. При изменении базовой конфигурации повторите генерацию и проверку. Линтер не видит другие переданные Compose файлы, окружение образа и значения времени запуска.

**Kyverno.** Только создание Pod в одном явно указанном несистемном пространстве имён. И пространство имён, и Pod должны иметь метку `proxy-workbench.local/workload-proxy: "enabled"`. Для локальной оценки нужно передать Namespace отдельно или в том же `List`. Без него совпадений нет. Укажите в аннотации Pod `proxy-workbench.local/proxy-containers` точные имена через запятую без пробелов, например `app,worker`. Учитываются только имена, также перечисленные в `--container`.

Политика исключает Pod с `hostNetwork: true`, аннотацией `proxy-workbench.local/workload-proxy` со значением `disabled` или `false`. Патч касается только `spec.containers`. Контейнеры с непустым `envFrom` пропускаются (`env_from_skipped`). Фоновые изменения и генерация правил для контроллеров отключены. Линтер сверяет всю политику с шаблоном генератора. Оценка статическая, интерпретация настоящим движком Kyverno и приём в кластере не проверены.

## Адреса и сохранение переменных

- Генератор не перезаписывает существующие `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` и их варианты в нижнем регистре, включая `valueFrom`. Проверьте уже заданные значения самостоятельно.
- Разрешён HTTP URL с явным портом без пароля, пути, параметров и подстановок. Для Kubernetes требуется адрес `<служба>.<пространство>.svc` или `<служба>.<пространство>.svc.cluster.local` в том же пространстве имён. Для Compose допустимы одноуровневое имя и адреса `127.0.0.1`, `[::1]`. Loopback внутри контейнера указывает на сам контейнер. Проверка синтаксиса не подтверждает принадлежность адреса или разрешение DNS.
- Штатный шлюз Workbench требует аутентификации. Пример `http://gateway:8899` не передаёт токен. Для аутентификации используйте клиентские адаптеры Workbench. Не помещайте секреты в URL.
- При генерации `NO_PROXY` включаются `localhost,127.0.0.1,::1` и адрес прокси. Для Kubernetes добавляются `.svc,.svc.cluster.local,.cluster.local,kubernetes.default.svc`. Дополнительные исключения задаёт повторяемый параметр `--no-proxy`. Символ `*` запрещён.

## Отмена

Пока файлы только сгенерированы, отменять в инфраструктуре нечего. Если оператор отдельно применил изменения на своём стенде, для возврата к исходному состоянию исключите дополнительный файл Compose из набора конфигурации или снимите согласие на уровне конкретного Pod. Отключите только созданную для него политику при выводе её из эксплуатации. Уже работающие контейнеры сохранят окружение до пересоздания выбранной нагрузки.
