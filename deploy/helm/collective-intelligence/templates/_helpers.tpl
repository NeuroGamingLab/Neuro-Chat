{{- define "collective-intelligence.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "collective-intelligence.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{- define "collective-intelligence.ollama.fullname" -}}
{{- printf "%s-ollama" (include "collective-intelligence.fullname" .) }}
{{- end }}

{{- define "collective-intelligence.neurochat.fullname" -}}
{{- printf "%s-neurochat" (include "collective-intelligence.fullname" .) }}
{{- end }}

{{- define "collective-intelligence.labels" -}}
helm.sh/chart: {{ include "collective-intelligence.name" . }}-{{ .Chart.Version | replace "+" "_" }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "collective-intelligence.ollamaHost" -}}
http://{{ include "collective-intelligence.ollama.fullname" . }}:{{ .Values.ollama.service.port }}
{{- end }}
