{{- define "gestion.image" -}}
{{- $image := required "An image reference pinned by SHA-256 digest is required" . -}}
{{- if not (regexMatch "^[^[:space:]@]+@sha256:[0-9a-f]{64}$" $image) -}}
{{- fail (printf "Expected an image pinned by SHA-256 digest, got %s" $image) -}}
{{- end -}}
{{- $image -}}
{{- end -}}

{{- define "gestion.mysqlHost" -}}
{{- printf "%s-mysql.%s.svc" .Release.Name .Values.mysql.namespace -}}
{{- end -}}

{{- define "gestion.restricted" -}}
allowPrivilegeEscalation: false
capabilities:
  drop: [ALL]
readOnlyRootFilesystem: true
{{- end -}}
