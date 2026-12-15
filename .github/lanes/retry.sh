#!/bin/sh
# Run a command that reaches a package archive, again if it fails, a bounded number of times.
#
#     sh .github/lanes/retry.sh ATTEMPTS COMMAND [ARGUMENT...]
#
# A runner's package mirror is now and then out of step or out of reach for a minute, and an
# install that fails for that passes when it is asked again. Each failure and the wait before
# the next attempt is written to the log, so a slow step says why. After ATTEMPTS failures the
# last exit code is the script's own: a command that cannot pass still fails the job.
attempts="$1"
shift
attempt=1
while :; do
  "$@" && exit 0
  code=$?
  if [ "$attempt" -ge "$attempts" ]; then
    echo "retry: attempt $attempt of $attempts failed with exit code $code; no attempt is left: $*" >&2
    exit "$code"
  fi
  wait=$((attempt * ${RETRY_WAIT_SECONDS:-15}))
  echo "retry: attempt $attempt of $attempts failed with exit code $code; waiting $wait seconds, then again: $*" >&2
  sleep "$wait"
  attempt=$((attempt + 1))
done
