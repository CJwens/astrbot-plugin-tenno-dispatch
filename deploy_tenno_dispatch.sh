#!/usr/bin/env bash
set -Eeuo pipefail

container="${ASTRBOT_CONTAINER:-astrbot}"
plugin_name="astrbot_plugin_tenno_dispatch"
plugin_version="0.9.4"
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
zip_path="${1:-${script_dir}/astrbot-plugin-tenno-dispatch-${plugin_version}.zip}"
restart="yes"
docker_cmd=()

if [[ "${2:-}" == "--no-restart" ]]; then
    restart="no"
fi

if [[ -z "$zip_path" || ! -f "$zip_path" ]]; then
    echo "用法: ASTRBOT_CONTAINER=astrbot $0 [path/to/astrbot-plugin-tenno-dispatch-${plugin_version}.zip] [--no-restart]" >&2
    exit 2
fi

if docker inspect "$container" >/dev/null 2>&1; then
    docker_cmd=(docker)
elif sudo docker inspect "$container" >/dev/null 2>&1; then
    docker_cmd=(sudo docker)
else
    echo "找不到可用的 Docker 或容器: $container" >&2
    exit 1
fi

remote_zip="/tmp/${plugin_name}-deploy-$$.zip"
cleanup() {
    "${docker_cmd[@]}" exec "$container" rm -f "$remote_zip" >/dev/null 2>&1 || true
}
trap cleanup EXIT

"${docker_cmd[@]}" cp "$zip_path" "${container}:${remote_zip}"
"${docker_cmd[@]}" exec -i \
    -e "TENNO_DISPATCH_ZIP=${remote_zip}" \
    -e "TENNO_DISPATCH_PLUGIN=${plugin_name}" \
    "$container" \
    python - <<'PY'
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

zip_path = Path(os.environ["TENNO_DISPATCH_ZIP"])
plugin_name = os.environ["TENNO_DISPATCH_PLUGIN"]
plugin_root = Path("/AstrBot/data/plugins")
target = plugin_root / plugin_name
staging = plugin_root / f".{plugin_name}.staging-{uuid.uuid4().hex}"
backup_root = plugin_root / ".tenno_dispatch_backups"
required_files = {"main.py", "metadata.yaml", "README.md"}

try:
    with ZipFile(zip_path) as archive:
        all_names = archive.namelist()
        names = [name for name in all_names if not name.endswith("/")]
        prefix = f"{plugin_name}/"
        unsafe = any(
            not name
            or name.startswith("/")
            or "\\" in name
            or "\x00" in name
            or any(part in {"", ".", ".."} for part in name.rstrip("/").split("/"))
            or ":" in name.split("/", 1)[0]
            for name in all_names
        )
        if not names or unsafe:
            raise SystemExit("ZIP 路径不安全或不是预期插件包")

        wrapped_required = {f"{prefix}{name}" for name in required_files}
        wrapped = (
            all(name.startswith(prefix) for name in names)
            and wrapped_required.issubset(names)
        )
        flat = (
            required_files.issubset(names)
            and not any(name.startswith(prefix) for name in names)
        )
        if not wrapped and not flat:
            raise SystemExit(
                "ZIP 结构不匹配：需要根目录包含 main.py、metadata.yaml、README.md，"
                f"或全部文件位于 {plugin_name}/ 目录下"
            )

        plugin_root.mkdir(parents=True, exist_ok=True)
        staged_target = staging / plugin_name
        if wrapped:
            archive.extractall(staging)
        else:
            staged_target.mkdir(parents=True, exist_ok=True)
            archive.extractall(staged_target)
        if not (staged_target / "main.py").is_file():
            raise SystemExit("解压后的插件目录缺少 main.py")

    backup = None
    if target.exists():
        backup_root.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup = backup_root / f"{plugin_name}-{timestamp}"
        shutil.move(str(target), str(backup))

    try:
        shutil.move(str(staging / plugin_name), str(target))
    except Exception:
        if backup is not None and not target.exists():
            shutil.move(str(backup), str(target))
        raise

    print(f"部署完成: {target}")
    if backup is not None:
        print(f"旧版本备份: {backup}")
finally:
    shutil.rmtree(staging, ignore_errors=True)
PY

if [[ "$restart" == "yes" ]]; then
    "${docker_cmd[@]}" restart "$container" >/dev/null
    echo "AstrBot 已重启: $container"
else
    echo "未重启 AstrBot；请手动重载或重启容器: $container"
fi

"${docker_cmd[@]}" exec "$container" sh -lc \
    "grep -m1 '^version:' /AstrBot/data/plugins/${plugin_name}/metadata.yaml"
