# Прокси для выбранных сервисов Compose и контейнеров Kubernetes

[English](workload-proxy.md)

Команда `workload-proxy` создаёт дополнение для Docker Compose, политику Kyverno или отдельный каталог Kustomize. Она запускается только из командной строки (отдельной кнопки в приложении или веб-панели нет); если опустить `--output`, манифест выводится в stdout. Команда работает локально, без обращения к Docker, кластеру и прокси. Она не устанавливает политику, не запускает сервисы и не создаёт слушатели.

## Kyverno для всех новых Pod без изменения шаблонов

При установленном Kyverno с поддержкой `kyverno.io/v1` используйте `k8s --namespace-wide`. Для каждого выбранного пространства имён создайте отдельную политику. Нужна только метка Namespace `proxy-workbench.local/workload-proxy=enabled`. Если метка уже есть, политика начнёт действовать после установки. Не совмещайте несколько политик прокси в одном пространстве.

Из корня проекта подготовьте ClusterPolicy и просмотрите результат на локальных примерах. Все входы здесь в формате JSON. Файл Service описывает существующий внутренний шлюз, генератор его не создаёт.

```sh
sample=examples/workload-proxy
python -m proxy_workbench workload-proxy k8s --namespace-wide \
  --namespace workbench-workloads --gateway-service "$sample/k8s-gateway-service.yaml" \
  --proxy-url http://workbench-gateway.workbench-workloads.svc:8899 \
  --no-proxy db --output namespace-proxy.yaml
python -m proxy_workbench workload-proxy lint --strict --kyverno namespace-proxy.yaml
python -m proxy_workbench workload-proxy evaluate --kyverno namespace-proxy.yaml \
  --namespace-manifest "$sample/k8s-namespace.yaml" --pods "$sample/k8s-namespace-pods.yaml"
```

Ожидается, что `reports/worker` получит три переменные, `reports/metrics` сохранит свой `no_proxy`, а `gateway` попадёт в `gateway_skipped`. При наличии аннотации `proxy-workbench.local/proxy-containers` остаётся ограничение по именам. Явный отказ через метку или аннотацию Pod сохраняется. Обрабатываются только обычные контейнеры при создании Pod, включая Pod контроллеров. Исключаются hostNetwork, контейнеры с envFrom и Pod, совпадающие со всем селектором Service. Состав переменных в образе не виден. При ошибке вебхука действует `failurePolicy: Ignore`, поэтому прокси нельзя считать обязательным средством контроля трафика.

Для своего стенда подставьте актуальный JSON Service, имя пространства и URL разрешённого шлюза. При несовпадении имени, пространства, TCP-порта или отсутствии селектора генерация прервётся. При смене селектора заранее обновите политику. Уточните адреса API и внутренних сервисов для `--no-proxy`. Существующие исключения не расширяются автоматически.

**Установка оператором.** Сверьте контекст кластера, действующие политики, исходную метку Namespace и права на изменение ClusterPolicy. Выполняйте команды по одной. После успешного серверного просмотра создайте новую политику и сохраните её UID. Дождитесь готовности Kyverno, затем добавьте метку только если её не было. При конфликте имён или меток остановитесь.

```sh
kubectl create --dry-run=server -f namespace-proxy.yaml
kubectl create -f namespace-proxy.yaml -o jsonpath='{.metadata.uid}'
kubectl wait --for=condition=Ready -f namespace-proxy.yaml --timeout=90s
kubectl label namespace workbench-workloads proxy-workbench.local/workload-proxy=enabled
```

**Проверка вебхука.** После установки политики и добавления метки в тестовом пространстве имён можно проверить пример без сохранения Pod. Убедитесь, что имена `reports` и `gateway` свободны. Запрос отправляет манифесты API-серверу текущего контекста.

```sh
kubectl create --dry-run=server -f examples/workload-proxy/k8s-namespace-pods.yaml -o yaml
```

Сверьте `env` с результатом `evaluate`. У `worker` должны появиться все три переменные, у `metrics` — `HTTP_PROXY` и `HTTPS_PROXY` после исходной `no_proxy=localhost`. У `gateway` переменных прокси быть не должно. Из-за `failurePolicy: Ignore` успешное создание само по себе не подтверждает мутацию.

**Откат.** Сверьте UID и содержимое с созданной вами политикой. Удалите только её командой `kubectl delete -f namespace-proxy.yaml`. Если метку добавили вы и другие политики её не используют, снимите её командой `kubectl label namespace workbench-workloads proxy-workbench.local/workload-proxy-`. Для уже запущенных Pod потребуется штатное поэтапное пересоздание.

## Отдельный каталог Kustomize

Используйте `workload-proxy kustomize`, если в репозитории есть локальная база Kustomize с вашими приложениями и внутренним шлюзом. Результат можно хранить рядом с базой и выбирать только для нужного развёртывания. Kyverno для этого варианта не требуется.

Пусть каталог `base` содержит `kustomization.yaml` и три исходных файла. Каждый входной файл должен содержать один объект JSON в UTF-8 размером до 256 КиБ. В примере базовый файл имеет следующий вид.

```json
{
  "apiVersion": "kustomize.config.k8s.io/v1beta1",
  "kind": "Kustomization",
  "resources": ["namespace.yaml", "gateway.yaml", "reports.yaml"]
}
```

Для этого примера в файлах должны быть объявлены следующие ресурсы.

1. В `namespace.yaml` — `Namespace` с именем `reports-team` и меткой `proxy-workbench.local/workload-proxy` со значением `enabled`.
2. В `gateway.yaml` — внутренний `Service` с именем `workbench-gateway` в `reports-team`. У него должен быть непустой селектор, тип `ClusterIP` и TCP-порт 8899. Имя и порт сверяются с `--proxy-url`. Внешние имена, внешние IP и службы с `clusterIP: None` отклоняются. Совпадение селектора шлюза с метками выбранного Pod блокирует генерацию.
3. В `reports.yaml` — ваш `Deployment` с именем `report-builder`, явным `metadata.namespace` равным `reports-team` и обычным контейнером `worker`. В `spec.template.metadata` нужны метка согласия и аннотация с точными именами разрешённых контейнеров. Фрагмент этой секции приведён ниже.

```json
{
  "labels": {
    "app": "report-builder",
    "proxy-workbench.local/workload-proxy": "enabled"
  },
  "annotations": {
    "proxy-workbench.local/proxy-containers": "worker"
  }
}
```

Из родительского каталога базы вызовите генератор. Для предварительного просмотра опустите `--output`.

```sh
python -m proxy_workbench workload-proxy kustomize \
  --base base/kustomization.yaml --namespace reports-team \
  --kind Deployment --name report-builder --container worker \
  --proxy-url http://workbench-gateway.reports-team.svc:8899 \
  --output reports-proxy
```

В новом каталоге `reports-proxy` появится `kustomization.yaml`. Он ссылается на `../base`. Встроенные патчи адресуют нагрузку по типу, имени и пространству имён. Kustomize объединяет обычные контейнеры и записи `env` по имени. В патч попадают только отсутствующие переменные. Существующие варианты в нижнем регистре и значения из `valueFrom` сохраняются. Значения исходного окружения в новый файл не копируются. Полный результат внешнего рендеринга Kustomize включает и исходные ресурсы базы, поэтому не публикуйте его без просмотра.

**Границы выбора.** Поддерживаются Pod, Deployment, StatefulSet, DaemonSet, Job и CronJob. За один вызов выбирайте один тип, одно несистемное пространство имён (не `default`) и до 32 разных имён нагрузок повторением `--name`. Параметр `--container` тоже можно повторять; каждый указанный контейнер должен совпасть хотя бы с одним подходящим контейнером в выбранных нагрузках, и должна быть добавлена хотя бы одна переменная. Для Pod используйте его собственные метаданные, для CronJob — метаданные шаблона Pod в `spec.jobTemplate.spec.template`. Генератор не затрагивает контейнеры инициализации, пропускает контейнеры с непустым `envFrom` и отказывает при `hostNetwork: true`, явном отказе или отсутствии подходящих изменений.

База поддерживает только поля `apiVersion`, `kind` и `resources`, всего до 34 ресурсов (включая `Namespace` и `Service`). Используйте простые имена файлов с расширением `.json`, `.yaml` или `.yml` в самой базе. Вложенные каталоги, удалённые базы, генераторы, Secret и дополнительные преобразования не поддерживаются. Для базы и нового соседнего каталога используйте короткие имена из строчных латинских букв, цифр и дефисов. Генератор не заменяет существующий каталог.

**Обновление и отмена.** Согласие и состав окружения учитываются в момент генерации. После изменения базы подготовьте новый overlay и просмотрите изменения заново. Для отключения выберите в процессе развёртывания исходную базу вместо каталога overlay. Само удаление каталога не меняет работающие Pod. При необходимости пересоздайте нагрузку штатными средствами вашего проекта. Генератор не проверяет живой Service, сетевую доступность или импорт внешним Kustomize.

## Проверка на примерах

Запускайте команды из корня проекта. [Примеры](../../examples/workload-proxy) содержат синтетические данные. Адреса иллюстрируют формат и не гарантируют доступность прокси. Для входа используйте локальные файлы UTF-8 размером до 256 КиБ в формате JSON (подмножество YAML 1.2). Обычный YAML с отступами и якорями не поддерживается. Для `--output` выберите новое имя. Без этого аргумента команда печатает манифест.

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

Для своего проекта Compose подставьте свою базу, точные имена сервисов и сетевое имя разрешённого HTTP-шлюза. Выбор самого шлюза по его имени отклоняется. Убедитесь, что алиасы шлюза также не указывают на выбранные сервисы. После просмотра дополнения и слияния в обычной команде развёртывания добавьте второе `-f workload-override.yaml` после базового файла. Для отката повторите развёртывание тех же сервисов с тем же именем проекта без второго файла. Останавливать весь проект и удалять тома не требуется.

## Как ограничена область действия Compose и режима Kyverno с явным выбором через --container

**Compose.** Для генерации, проверки и сравнения обязателен один базовый файл. Имена из `--service` должны существовать в его `services`. Дополнение содержит только `services.<имя>.environment`. Имена `preflight`, `check`, `api`, `gateway` и `workspace` зарезервированы для [Workbench](../../compose.yml). Метка `proxy-workbench.local/workload-proxy` со значением, отличным от `enabled`, исключает сервис.

Сервисы с `env_file`, `label_file`, подстановками в именах переменных или меток и динамической меткой согласия пропускаются (`opaque_service`). Внешние файлы не читаются. Конфигурации с `include` или `extends` отклоняются из-за возможного наследования. Если подходящих сервисов не осталось, генератор не создаёт файл. При изменении базовой конфигурации повторите генерацию и проверку. Линтер не видит другие переданные Compose файлы, окружение образа и значения времени запуска.

**Kyverno.** Только создание Pod в одном явно указанном несистемном пространстве имён (не `default`). И пространство имён, и Pod должны иметь метку `proxy-workbench.local/workload-proxy: "enabled"`. Для локальной оценки нужно передать Namespace отдельно или в том же `List`. Без него совпадений нет. Укажите в аннотации Pod `proxy-workbench.local/proxy-containers` точные имена через запятую без пробелов, например `app,worker`. Учитываются только имена, также перечисленные в `--container`.

Политика исключает Pod с `hostNetwork: true` и любой непустой аннотацией `proxy-workbench.local/workload-proxy`, отличной от `enabled` (например, `disabled` или `false`). В режиме `--namespace-wide` непустая метка Pod с любым значением, отличным от `enabled`, тоже исключает Pod. Патч касается только `spec.containers`. Контейнеры с непустым `envFrom` пропускаются (`env_from_skipped`). Фоновые изменения и генерация правил для контроллеров отключены. Линтер сверяет всю политику с шаблоном генератора. Команда `evaluate` даёт статический прогноз. Она не запускает Kyverno и не проверяет приём в кластере.

## Повторная проверка в Kyverno CLI без кластера

Для обеих областей действия генератор выпускает политики с меткой `proxy-workbench.local/schema: "2"`. JSON Patch добавляет недостающие переменные в конец `env` по индексу контейнера. Он сохраняет порядок контейнеров и уже заданных переменных. Если одновременно есть `HTTP_PROXY` и `http_proxy` с разными значениями, обе записи сохраняются. Выбор значения зависит от приложения.

Политики схемы 1 могли менять порядок контейнеров и принимать имена переменных с `*` за шаблоны. Для неизменённых политик прежнего генератора `lint` и `evaluate` возвращают предупреждение `legacy_policy`. Проверка `lint --strict` завершается с кодом 1. Повторите исходную команду `k8s` с новым путём `--output` и проверьте новую политику до замены старой. Генератор отклоняет занятый путь с кодом 2 и ошибкой `output_exists`. Простая смена метки схемы не обновляет правила.

Проверено локально с Kyverno CLI 1.15.2. Чтобы повторить проверку из корня проекта, укажите абсолютный путь к предварительно проверенному исполняемому файлу Kyverno.

```sh
PROXY_WORKBENCH_TEST_KYVERNO=/path/to/kyverno \
  python -m unittest -v tests.integrations.test_kyverno_live152
```

[Тест](../../tests/integrations/test_kyverno_live152.py) генерирует политики через `workload-proxy k8s`, передаёт метки Namespace через локальный файл Values и дважды запускает `kyverno apply` на примерах Pod. Он сверяет полные объекты с прогнозом `evaluate`, затем проверяет побайтное совпадение результатов первого и второго применения. Без указанного пути тест пропускается. Тест не загружает CLI, не использует kubeconfig и не обращается к реестру образов. На macOS он блокирует сеть через `sandbox-exec`. На других системах запускайте его в окружении с отключённой сетью. Проверка не охватывает установку ClusterPolicy и работу вебхука в кластере.

## Проверка при создании Pod в Kubernetes

Оба режима проверены в изолированном одноразовом Kubernetes 1.33.0 с etcd и контроллером допуска Kyverno 1.15.2. В разных пространствах имён API-сервер принял обе ClusterPolicy, для каждой получено состояние `Ready`. После создания восьми Pod из двух наборов примеров порядок контейнеров и содержимое `env` во всех десяти контейнерах совпали с прогнозом `evaluate`. Проверка включала исключение шлюза, отказ через аннотацию, другое пространство имён, сохранение `valueFrom` и переменных в нижнем регистре. После проверки обе политики удалены.

## Адреса и сохранение переменных

- Генератор не перезаписывает существующие `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` и их варианты в нижнем регистре, включая `valueFrom`. Проверьте уже заданные значения самостоятельно.
- Разрешён HTTP URL с явным портом без пароля, пути, параметров и подстановок. Для Kubernetes требуется адрес `<служба>.<пространство>.svc` или `<служба>.<пространство>.svc.cluster.local` в том же пространстве имён. Для Compose допустимы одноуровневое имя и адреса `127.0.0.1`, `[::1]`. Loopback внутри контейнера указывает на сам контейнер. Проверка синтаксиса не подтверждает принадлежность адреса или разрешение DNS.
- Штатный шлюз Workbench требует аутентификации. Пример `http://gateway:8899` не передаёт токен. Для аутентификации используйте клиентские адаптеры Workbench. Не помещайте секреты в URL.
- При генерации `NO_PROXY` включаются `localhost,127.0.0.1,::1` и адрес прокси. Для Kubernetes добавляются `.svc,.svc.cluster.local,.cluster.local,kubernetes.default.svc`. Дополнительные исключения задаёт повторяемый параметр `--no-proxy`. Символ `*` запрещён.

## Отмена

Пока файлы только сгенерированы, отменять в инфраструктуре нечего. Если оператор отдельно применил изменения на своём стенде, для возврата к исходному состоянию исключите дополнительный файл Compose из набора конфигурации или снимите согласие на уровне конкретного Pod. Отключите только созданную для него политику при выводе её из эксплуатации. Уже работающие контейнеры сохранят окружение до пересоздания выбранной нагрузки.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
