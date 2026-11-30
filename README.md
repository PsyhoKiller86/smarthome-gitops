# smarthome-gitops

Сервис телеметрии платформы «СмартДом» (вариант 26) и конвейер его доставки в Kubernetes по схеме GitOps.

| Каталог | Содержимое |
| --- | --- |
| `app/` | код сервиса, тесты и `Dockerfile` |
| `infra/` | Deployment и Service стенда `gitops26`, за которыми следит Application `telemetry` |
| `canary/` | Rollout, Service и Ingress стенда `gitops26-canary` (Argo Rollouts) |
| `policy/` | правила conftest (policy as code) и тесты правил |
| `.github/workflows/` | `ci.yml` — выпуск версии, `policy.yml` — проверка манифестов |

## Путь коммита

1. Изменение в `app/` отправляется в ветку `main`.
2. Конвейер выполняет тесты и проверку манифестов, собирает образ и публикует его в
   `ghcr.io/psyhokiller86/telemetry:<SHA коммита>`.
3. Бот записывает новый тег в `infra/deployment.yaml` и `canary/rollout.yaml`.
4. Argo CD обнаруживает изменение в git и синхронизирует кластер. Конвейер не имеет доступа к кластеру.
5. Конвейер открывает pull request в репозитории
   [smarthome-gitops-infra](https://github.com/PsyhoKiller86/smarthome-gitops-infra);
   выпуск на стенд `gitops26-prod` происходит после его слияния.

Откат выпуска выполняется командой `git revert` коммита, изменившего манифест.

## Локальная проверка

```powershell
Set-Location app
pip install -r requirements-dev.txt
python -m pytest -v
Set-Location ..
conftest verify --policy policy
conftest test infra canary --policy policy
```
