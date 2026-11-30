# Тесты правил: conftest verify --policy policy
package main

good := {
	"kind": "Deployment",
	"metadata": {"name": "telemetry", "labels": labels},
	"spec": {"replicas": 3, "template": {
		"metadata": {"labels": labels},
		"spec": {
			"securityContext": {"runAsNonRoot": true},
			"containers": [{
				"name": "telemetry",
				"image": "ghcr.io/psyhokiller86/telemetry:0123456789abcdef0123456789abcdef01234567",
				"readinessProbe": {"httpGet": {"path": "/health/ready", "port": 8106}},
				"resources": {"requests": {"cpu": "100m", "memory": "96Mi"}, "limits": {"cpu": "500m", "memory": "256Mi"}},
				"securityContext": {"allowPrivilegeEscalation": false},
			}],
		},
	}},
}

labels := {"org.bstu.course": "RSIOT", "org.bstu.variant": "26", "org.bstu.slug": "230246-v26"}

test_good_manifest_passes if count(deny) == 0 with input as good

test_latest_tag_is_denied if {
	bad := json.patch(good, [{"op": "replace", "path": "/spec/template/spec/containers/0/image", "value": "ghcr.io/psyhokiller86/telemetry:latest"}])
	count(deny) == 1 with input as bad
}

test_missing_limits_are_denied if {
	bad := json.patch(good, [{"op": "remove", "path": "/spec/template/spec/containers/0/resources/limits"}])
	count(deny) == 2 with input as bad
}

test_wrong_replicas_are_denied if {
	bad := json.patch(good, [{"op": "replace", "path": "/spec/replicas", "value": 1}])
	count(deny) == 1 with input as bad
}

test_missing_slug_label_is_denied if {
	bad := json.patch(good, [{"op": "remove", "path": "/metadata/labels/org.bstu.slug"}])
	count(deny) == 1 with input as bad
}
