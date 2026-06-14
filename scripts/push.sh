#!/usr/bin/env bash
# 多架构构建并推送到 Docker Hub。前置：docker login。
# 用法：./scripts/push.sh <dockerhub用户名> [版本]
set -euo pipefail

USER="${1:?用法: ./scripts/push.sh <dockerhub用户名> [版本]}"
VERSION="${2:-0.2.0}"
IMAGE="$USER/datacraft"

# 准备 buildx builder（已存在则复用）
docker buildx create --use --name datacraft-builder 2>/dev/null \
  || docker buildx use datacraft-builder

docker buildx build \
  --platform linux/amd64,linux/arm64 \
  -t "$IMAGE:$VERSION" \
  -t "$IMAGE:latest" \
  --push \
  .

echo "已推送 $IMAGE:$VERSION 与 $IMAGE:latest"
