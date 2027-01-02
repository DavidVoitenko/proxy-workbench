# Proxy for selected Compose services and Kubernetes containers

[Русский](workload-proxy.ru.md)

The `workload-proxy` command generates a Docker Compose override, a Kyverno policy, or a standalone Kustomize directory. It is a command-line tool with no desktop or web button; omit `--output` to print the generated manifest to stdout. It runs locally without contacting Docker, a cluster, or a proxy. It does not install policies, start services, or create listeners.

## Kyverno for all new Pods without editing templates

When Kyverno with `kyverno.io/v1` support is installed, use `k8s --namespace-wide`. Create a separate policy for each selected namespace. Only the Namespace label `proxy-workbench.local/workload-proxy=enabled` is required. If the label is already present, the policy takes effect once installed. Do not combine multiple proxy policies in the same namespace.

From the project root, generate the ClusterPolicy and inspect the result against the local examples. All inputs here are in JSON format. The Service file describes an existing internal gateway; the generator does not create it.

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

Expected result: `reports/worker` receives all three variables, `reports/metrics` keeps its existing `no_proxy`, and `gateway` appears under `gateway_skipped`. If the `proxy-workbench.local/proxy-containers` annotation is present, the container name restriction still applies. Explicit opt-out via a Pod label or annotation is preserved. Only regular containers are mutated at Pod creation time, including Pods created by controllers. Pods with `hostNetwork`, containers with `envFrom`, and Pods matching the entire Service selector are excluded. Environment variables baked into the image are not visible. On webhook failure `failurePolicy: Ignore` applies, so the proxy must not be treated as a mandatory traffic control.

For your own environment, substitute the actual Service JSON, namespace name, and allowed gateway URL. Generation aborts if the name, namespace, or TCP port does not match, or if the selector is missing. Update the policy before changing the selector. Review API and internal service addresses for `--no-proxy`. Existing exclusions are not expanded automatically.

**Operator installation.** Check the cluster context, active policies, existing Namespace label, and permissions to modify ClusterPolicy. Run the commands one at a time. After a successful server-side dry run, create the new policy and record its UID. Wait for Kyverno to become ready, then add the label only if it was not already set. Stop if there is a name or label conflict.

```sh
kubectl create --dry-run=server -f namespace-proxy.yaml
kubectl create -f namespace-proxy.yaml -o jsonpath='{.metadata.uid}'
kubectl wait --for=condition=Ready -f namespace-proxy.yaml --timeout=90s
kubectl label namespace workbench-workloads proxy-workbench.local/workload-proxy=enabled
```

**Webhook verification.** After installing the policy and adding the label in a test namespace, you can verify the example without persisting the Pods. Make sure the names `reports` and `gateway` are unused. This command sends the manifests to the API server in the current context.

```sh
kubectl create --dry-run=server -f examples/workload-proxy/k8s-namespace-pods.yaml -o yaml
```

Compare `env` with the `evaluate` output. `worker` should have all three variables; `metrics` should have `HTTP_PROXY` and `HTTPS_PROXY` after its existing `no_proxy=localhost`; `gateway` should have no proxy variables. Because of `failurePolicy: Ignore`, successful creation alone does not confirm mutation.

**Rollback.** Verify the UID and contents against the policy you created. Delete only that policy with `kubectl delete -f namespace-proxy.yaml`. If you added the label and no other policy uses it, remove it with `kubectl label namespace workbench-workloads proxy-workbench.local/workload-proxy-`. Already running Pods require a normal rolling restart/recreation.

## Standalone Kustomize directory

Use `workload-proxy kustomize` when your repository has a local Kustomize base with your applications and an internal gateway. You can store the result next to the base and select it only for the target deployment. Kyverno is not required for this option.

Suppose the `base` directory contains `kustomization.yaml` and three source files. Each input file must contain a single UTF-8 JSON object up to 256 KiB. In the example, the base file looks like this:

```json
{
  "apiVersion": "kustomize.config.k8s.io/v1beta1",
  "kind": "Kustomization",
  "resources": ["namespace.yaml", "gateway.yaml", "reports.yaml"]
}
```

For this example, the files must declare the following resources:

1. In `namespace.yaml` — a `Namespace` named `reports-team` with the label `proxy-workbench.local/workload-proxy` set to `enabled`.
2. In `gateway.yaml` — an internal `Service` named `workbench-gateway` in `reports-team`. It must have a non-empty selector, type `ClusterIP`, and TCP port 8899. The name and port are checked against `--proxy-url`. External names, external IPs, and services with `clusterIP: None` are rejected. A gateway selector matching the labels of a selected Pod blocks generation.
3. In `reports.yaml` — your `Deployment` named `report-builder`, explicit `metadata.namespace` set to `reports-team`, and regular container `worker`. `spec.template.metadata` needs the opt-in label and an annotation listing the exact allowed container names. A snippet of that section is shown below:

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

Run the generator from the parent directory of the base. Omit `--output` to preview.

```sh
python -m proxy_workbench workload-proxy kustomize \
  --base base/kustomization.yaml --namespace reports-team \
  --kind Deployment --name report-builder --container worker \
  --proxy-url http://workbench-gateway.reports-team.svc:8899 \
  --output reports-proxy
```

The new `reports-proxy` directory contains `kustomization.yaml`, referencing `../base`. Inline patches target the workload by kind, name, and namespace. Kustomize merges regular containers and `env` entries by name. Only missing variables are added to the patch. Existing lowercase variants and `valueFrom` entries are preserved. Original environment values are not copied into the new file. Full external Kustomize rendering also includes the original base resources, so do not publish it without review.

**Selection limits.** Supported kinds are Pod, Deployment, StatefulSet, DaemonSet, Job, and CronJob. Per invocation, choose one kind, one non-system namespace (not `default`), and up to 32 distinct workload names by repeating `--name`. `--container` can also be repeated; every listed container must match at least one eligible container in the selected workloads, and at least one variable must be added. For a Pod, use its own metadata; for a CronJob, use the Pod template metadata under `spec.jobTemplate.spec.template`. The generator does not touch init containers, skips containers with non-empty `envFrom`, and refuses `hostNetwork: true`, explicit opt-out, or cases with no applicable changes.

The base supports only `apiVersion`, `kind`, and `resources`, up to 34 resources in total (including `Namespace` and `Service`). Use simple filenames ending in `.json`, `.yaml`, or `.yml` inside the base directory itself. Nested directories, remote bases, generators, Secret resources, and extra transformers are not supported. Use short names made of lowercase Latin letters, digits, and hyphens for the base and new sibling directory. The generator does not overwrite an existing directory.

**Updates and rollback.** Opt-in state and existing environment entries are captured at generation time. After changing the base, generate a new overlay and review the diff again. To disable it, deploy the original base instead of the overlay directory. Deleting the directory alone does not change running Pods; recreate the workload using your project's normal process if needed. The generator does not verify a live Service, network reachability, or external Kustomize import.

## Checking against the examples

Run the commands from the project root. [Examples](../../examples/workload-proxy) contain synthetic data. Addresses illustrate the format and do not guarantee proxy availability. Use local UTF-8 files up to 256 KiB in JSON format (a subset of YAML 1.2). Indented YAML and anchors are not supported. Pick a new path for `--output`; without it, the command prints the manifest.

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

If Docker Compose is installed, you can verify file merging without starting containers:

```sh
docker compose -f examples/workload-proxy/compose.workloads.yaml \
  -f workload-override.yaml config --quiet
```

Exit code `0` means success, `1` means linter failure (with `--strict`, warnings count too), and `2` means an argument, input, or file error. The `evaluate` report lists added variables and hides values of previously set ones. The `effective_env` field covers only the three proxy variables.

| Scenario | Result |
| --- | --- |
| `app-clean`, `pod-clean/app` | `clean` — added `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` |
| `worker-partial`, `pod-partial-already-set/worker` | `partial_already_set` — added only `HTTPS_PROXY` and `NO_PROXY` |
| `app-already-set`, `pod-already-set/app` | `already_set` — all three variables preserved |
| `app-optout`, `pod-opt-out/app`, `pod-unlabeled/app` | `opt_out` — unchanged |
| `pod-clean/metrics`, `pod-other-namespace/app` | `unmatched_container` or `unmatched_namespace` — unchanged |

For your own Compose project, substitute your base file, exact service names, and the network hostname of the allowed HTTP gateway. Selecting the gateway by its own name is rejected. Make sure gateway aliases do not point to the selected services either. After reviewing the override and merged output, append `-f workload-override.yaml` after the base file in your usual deployment command. To roll back, redeploy the same services under the same project name without the second file. Stopping the whole project or deleting volumes is not required.

## Scope limits for Compose and explicit `--container` Kyverno mode

**Compose.** Generation, linting, and evaluation require a single base file. Names passed to `--service` must exist under its `services`. The override contains only `services.<name>.environment`. The names `preflight`, `check`, `api`, `gateway`, and `workspace` are reserved for [Workbench](../../compose.yml). A `proxy-workbench.local/workload-proxy` label set to any value other than `enabled` excludes the service.

Services with `env_file`, `label_file`, substitutions in variable or label names, or a dynamic opt-in label are skipped (`opaque_service`). External files are not read. Configurations using `include` or `extends` are rejected due to possible inheritance. If no eligible services remain, the generator writes no file. Regenerate and re-check after modifying the base config. The linter does not see other passed Compose files, image environment variables, or runtime values.

**Kyverno.** Applies only at Pod creation time in one explicitly specified non-system namespace (not `default`). Both the namespace and Pod must carry `proxy-workbench.local/workload-proxy: "enabled"`. For local evaluation, pass the Namespace separately or in the same `List`; without it, nothing matches. List exact comma-separated container names without spaces (for example `app,worker`) in the Pod annotation `proxy-workbench.local/proxy-containers`. Only names also listed in `--container` are included.

The policy excludes Pods with `hostNetwork: true` or a non-empty `proxy-workbench.local/workload-proxy` annotation set to anything other than `enabled` (such as `disabled` or `false`). In `--namespace-wide` mode, a non-empty Pod label with any value other than `enabled` also excludes the Pod. The patch targets only `spec.containers`. Containers with non-empty `envFrom` are skipped (`env_from_skipped`). Background mutation and controller rule generation are disabled. The linter compares the entire policy against the generator template. `evaluate` produces a static forecast; it does not run Kyverno or verify cluster admission.

## Re-checking in Kyverno CLI without a cluster

For both scopes, the generator emits policies labeled `proxy-workbench.local/schema: "2"`. The JSON Patch appends missing variables to the end of `env` by container index, preserving container order and existing variables. If both `HTTP_PROXY` and `http_proxy` are present with different values, both entries are kept; which one takes effect depends on the application.

Schema 1 policies could reorder containers and treat variable names containing `*` as wildcards. For unmodified policies from the older generator, `lint` and `evaluate` emit the `legacy_policy` warning, and `lint --strict` exits with code 1. Rerun the original `k8s` command with a new `--output` path and verify the new policy before replacing the old one. The generator rejects an existing output path with exit code 2 and `output_exists`. Changing the schema label alone does not update the rules.

Verified locally with Kyverno CLI 1.15.2. To repeat the check from the project root, provide the absolute path to a pre-verified Kyverno executable:

```sh
PROXY_WORKBENCH_TEST_KYVERNO=/path/to/kyverno \
  python -m unittest -v tests.integrations.test_kyverno_live152
```

The [test](../../tests/integrations/test_kyverno_live152.py) generates policies via `workload-proxy k8s`, passes Namespace labels via a local Values file, and runs `kyverno apply` twice on the example Pods. It compares full objects against `evaluate`, then verifies byte-for-byte equality between the first and second apply. If the path is not set, the test is skipped. It does not download the CLI, use kubeconfig, or contact an image registry. On macOS it blocks network access via `sandbox-exec`; on other systems run it in a network-disabled environment. This check does not cover ClusterPolicy installation or live webhook behavior.

## Verification during Pod creation in Kubernetes

Both modes were verified in an isolated disposable Kubernetes 1.33.0 cluster with etcd and the Kyverno 1.15.2 admission controller. In separate namespaces, the API server accepted both ClusterPolicies and both reached `Ready`. After creating eight Pods from the two example sets, container order and `env` contents in all ten containers matched `evaluate`. Checks covered gateway exclusion, annotation opt-out, a different namespace, and preservation of `valueFrom` and lowercase variables. Both policies were deleted afterwards.

## Addresses and variable preservation

- The generator never overwrites existing `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY`, or their lowercase variants, including `valueFrom`. Review pre-existing values yourself.
- Only HTTP URLs with an explicit port and no password, path, query parameters, or substitutions are allowed. For Kubernetes, use `<service>.<namespace>.svc` or `<service>.<namespace>.svc.cluster.local` in the same namespace. For Compose, single-label hostnames, `127.0.0.1`, and `[::1]` are allowed. Loopback inside a container points to the container itself. Syntax checks do not verify ownership or DNS resolution.
- The default Workbench gateway requires authentication. The example `http://gateway:8899` does not pass a token. Use the Workbench client adapters for authentication, and never embed secrets in URLs.
- Generated `NO_PROXY` values include `localhost,127.0.0.1,::1` and the proxy host. For Kubernetes, `.svc,.svc.cluster.local,.cluster.local,kubernetes.default.svc` are added. Add extra exclusions with repeatable `--no-proxy`. `*` is forbidden.

## Rollback

While the files are only generated locally, there is nothing to roll back in infrastructure. If an operator separately applied changes to an environment, remove the Compose override file from the deployment command or remove the opt-in label/annotation on the affected Pod. Disable only the policy created for it when decommissioning. Already running containers keep their environment until the selected workload is recreated.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
