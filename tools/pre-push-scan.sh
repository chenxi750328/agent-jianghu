#!/bin/bash
# TSK-EXE-20261229162719-850 范围③：推送前私有路径扫描（agent-jianghu）
# 用法：在仓根目录执行 bash tools/pre-push-scan.sh
# 判据：rc=0 干净；rc=1 发现私有路径（输出逐条列出）。
# 扫描两层：① 全部本地 ref 的已提交树 ② 工作区文件系统（含被 .gitignore 忽略的文件——负控要求拦住 touch）
# 白名单：agentfuture/shared_rag/private/README.md、agentfuture/shared_rag/private/examples/**
set -uo pipefail
cd "$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "not a git repo"; exit 2; }

PREFIX='agentfuture/shared_rag/private/'
ALLOW_RE='^agentfuture/shared_rag/private/(README\.md|examples/)'
declare -a VIOL=()

# 层1：已提交树（所有本地 ref 的树）
while IFS= read -r r; do
  while IFS= read -r f; do
    [[ "$f" =~ ^agentfuture/shared_rag/private/ ]] && ! [[ "$f" =~ $ALLOW_RE ]] && VIOL+=("commit:$f")
  done < <(git -c core.quotePath=false ls-tree -r --name-only "$r" 2>/dev/null | grep "^$PREFIX" || true)
done < <(git for-each-ref --format='%(refname)')

# 层2：工作区文件系统（含 ignored——负控必须拦住）
if [ -d agentfuture/shared_rag/private ]; then
  while IFS= read -r f; do
    [[ "$f" =~ $ALLOW_RE ]] || VIOL+=("worktree:$f")
  done < <(find agentfuture/shared_rag/private -type f 2>/dev/null)
fi

if [ "${#VIOL[@]}" -gt 0 ]; then
  echo "PRE-PUSH SCAN: FAIL — 发现 ${#VIOL[@]} 个私有路径（$PREFIX 非白名单）:"
  printf '%s\n' "${VIOL[@]}" | sort -u
  echo "处置：移出私有路径或加入白名单（范例放 examples/）后再推。"
  exit 1
fi
echo "PRE-PUSH SCAN: OK — $PREFIX 无私有路径（白名单: README.md/examples/）"
exit 0
