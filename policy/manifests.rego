# Правила для манифестов, которые Argo CD применяет в кластере.
# Проверка выполняется conftest в конвейере; нарушение любого правила останавливает выпуск.
package main

workload_kinds := {"Deployment", "Rollout"}

required_labels := {"org.bstu.course", "org.bstu.variant", "org.bstu.slug"}

# Число реплик варианта.
variant_replicas := 3

is_workload if workload_kinds[input.kind]

containers contains c if {
	is_workload
	some c in input.spec.template.spec.containers
}

# Образ неизменяем: только свой реестр и тег, равный SHA коммита (40 шестнадцатеричных знаков).
deny contains msg if {
	some c in containers
	not regex.match(`^ghcr\.io/psyhokiller86/[a-z0-9._-]+:[0-9a-f]{40}$`, c.image)
	msg := sprintf("%s/%s: образ %q должен быть из ghcr.io/psyhokiller86 с тегом SHA коммита", [input.kind, input.metadata.name, c.image])
}

deny contains msg if {
	some label in required_labels
	not input.metadata.labels[label]
	msg := sprintf("%s/%s: нет метки %s", [input.kind, input.metadata.name, label])
}

deny contains msg if {
	is_workload
	some label in required_labels
	not input.spec.template.metadata.labels[label]
	msg := sprintf("%s/%s: в шаблоне пода нет метки %s", [input.kind, input.metadata.name, label])
}

deny contains msg if {
	some c in containers
	some section in ["requests", "limits"]
	some resource in ["cpu", "memory"]
	not c.resources[section][resource]
	msg := sprintf("%s/%s: контейнер %s без resources.%s.%s", [input.kind, input.metadata.name, c.name, section, resource])
}

deny contains msg if {
	some c in containers
	not c.readinessProbe
	msg := sprintf("%s/%s: контейнер %s без readinessProbe", [input.kind, input.metadata.name, c.name])
}

deny contains msg if {
	is_workload
	not input.spec.template.spec.securityContext.runAsNonRoot == true
	msg := sprintf("%s/%s: требуется securityContext.runAsNonRoot=true", [input.kind, input.metadata.name])
}

deny contains msg if {
	some c in containers
	not c.securityContext.allowPrivilegeEscalation == false
	msg := sprintf("%s/%s: контейнер %s допускает повышение привилегий", [input.kind, input.metadata.name, c.name])
}

deny contains msg if {
	is_workload
	input.spec.replicas != variant_replicas
	msg := sprintf("%s/%s: replicas=%v, по варианту требуется %d", [input.kind, input.metadata.name, input.spec.replicas, variant_replicas])
}
