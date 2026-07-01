#!/usr/bin/env sh
set -eu

IMAGE_PREFIX="${IMAGE_PREFIX:-use-runit}"

docker build -t "${IMAGE_PREFIX}:runit" -f docker/runit/Dockerfile .
docker build -t "${IMAGE_PREFIX}:supervisord" -f docker/supervisord/Dockerfile .

