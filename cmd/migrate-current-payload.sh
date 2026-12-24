#!/bin/bash
# 也可在旧 FPK 运行期间预迁移。
set -euo pipefail
source "$(dirname "$0")/runtime_env.sh"
dsh_setup_node
dsh_payload migrate
