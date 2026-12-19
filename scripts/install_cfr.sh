#!/usr/bin/env bash
set -euo pipefail

CFR_VERSION="0.152"
CFR_SHA256="f686e8f3ded377d7bc87d216a90e9e9512df4156e75b06c655a16648ae8765b2"
TOOLS_DIR=".tools"
CFR_PATH="${TOOLS_DIR}/cfr-${CFR_VERSION}.jar"
CFR_URL="https://github.com/leibnitz27/cfr/releases/download/${CFR_VERSION}/cfr-${CFR_VERSION}.jar"

mkdir -p "${TOOLS_DIR}"
if [[ ! -f "${CFR_PATH}" ]] || [[ "$(sha256sum "${CFR_PATH}" | cut -d' ' -f1)" != "${CFR_SHA256}" ]]; then
  rm -f "${CFR_PATH}" "${CFR_PATH}.tmp"
  curl --fail --location --retry 3 --connect-timeout 15 --max-time 180 \
    "${CFR_URL}" -o "${CFR_PATH}.tmp"
  echo "${CFR_SHA256}  ${CFR_PATH}.tmp" | sha256sum --check -
  mv "${CFR_PATH}.tmp" "${CFR_PATH}"
fi

java -jar "${CFR_PATH}" --version
printf 'CFR_JAR=%s\n' "${CFR_PATH}"
