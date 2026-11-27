#!/usr/bin/env bash
set -Eeuo pipefail

if [ "$#" -ne 1 ]; then
    echo "用法: $0 <version>" >&2
    exit 2
fi


SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ARCH=$(uname -m)

case "${ARCH}" in
    amd64|x86_64)
        DOCKERFILE="Dockerfile"
        ;;
    arm64|aarch64)
        DOCKERFILE="Dockerfile.aarch64"
        ;;
    *)
        printf 'Unsupported architecture: %s\n' "${ARCH}" >&2
        exit 1
        ;;
esac

command -v docker >/dev/null 2>&1 || {
    printf 'docker command not found\n' >&2
    exit 1
}

IMAGE=registry-hx.airacloud.net/aira/linuxserver/webtop
TAG="$1"
build_args=()

if [[ -n "${BUILD_ARGS:-}" ]]; then
    read -r -a build_args <<< "${BUILD_ARGS}"
fi

docker_args=(--file "${SCRIPT_DIR}/${DOCKERFILE}" --tag "${IMAGE}:${TAG}")
if [[ "${NO_CACHE:-false}" == "true" || "${NO_CACHE:-false}" == "1" ]]; then
    docker_args+=(--no-cache)
fi
if [[ "${PULL:-false}" == "true" || "${PULL:-false}" == "1" ]]; then
    docker_args+=(--pull)
fi

printf 'Building %s:%s with %s on %s\n' "${IMAGE}" "${TAG}" "${DOCKERFILE}" "${ARCH}"
exec docker build "${docker_args[@]}" "${build_args[@]}" "${SCRIPT_DIR}"
