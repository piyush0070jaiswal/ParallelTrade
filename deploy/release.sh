#!/bin/bash
# Upgrade an existing, provisioned namespace. Record the exact previous images.
set -euo pipefail
: "${PT_NAMESPACE:?set target namespace}"
cluster() { kubectl --namespace "$PT_NAMESPACE" "$@"; }
web=deployment/paralleltrade
feed=deployment/paralleltrade-updater
job=cronjob/paralleltrade-backup
old_web=$(cluster get "$web" -o 'jsonpath={.spec.template.spec.containers[0].image}')
old_feed=$(cluster get "$feed" -o 'jsonpath={.spec.template.spec.containers[0].image}')
old_job=$(cluster get "$job" -o 'jsonpath={.spec.jobTemplate.spec.template.spec.containers[0].image}')
[[ -n $old_feed && -n $old_web && -n $old_job && ${1:-} =~ ^[a-z0-9./:_-]+@sha256:[a-f0-9]{64}$ ]] || exit 2
printf 'Previous web image %s\nPrevious backup image %s\n' "$old_web" "$old_job"
cluster set image "$web" "web=$1"
if cluster rollout status "$web" --timeout=330s &&
    cluster set image "$feed" "updater=$1" && cluster rollout status "$feed" --timeout=330s &&
    cluster set image "$job" "backup=$1"; then
    echo "Release ready"
else
    echo "Release failed. Restoring previous images." >&2
    cluster set image "$web" "web=$old_web"
    cluster set image "$feed" "updater=$old_feed"
    cluster set image "$job" "backup=$old_job"
    cluster rollout status "$web" --timeout=330s
    exit 1
fi
