# 天诺通讯部署参考

这套脚本沿用了缓存诊断插件的部署方式：Windows 端通过 SSH 上传 ZIP 和远端脚本，远端脚本在 AstrBot Docker 容器内校验并替换插件。

## Windows 上传部署

把 `astrbot-plugin-tenno-dispatch-0.9.4.zip` 放到本目录，然后在 PowerShell 执行：

```powershell
.\Deploy-TennoDispatch.ps1
```

自定义服务器、容器名，或只替换文件不重启：

```powershell
.\Deploy-TennoDispatch.ps1 `
  -Server "cjwen@192.168.31.50" `
  -Container "astrbot" `
  -NoRestart
```

要求：

- Windows 已安装并能使用 `ssh`、`scp`。
- 服务器已安装 Docker，且能访问名为 `astrbot` 的容器。
- 远程容器内 AstrBot 数据目录是 `/AstrBot/data`。

## Linux 服务器手动部署

把 ZIP 和 `deploy_tenno_dispatch.sh` 上传到服务器后执行：

```bash
chmod +x deploy_tenno_dispatch.sh
ASTRBOT_CONTAINER=astrbot ./deploy_tenno_dispatch.sh \
  ./astrbot-plugin-tenno-dispatch-0.9.4.zip
```

只替换插件、不重启容器：

```bash
./deploy_tenno_dispatch.sh \
  ./astrbot-plugin-tenno-dispatch-0.9.4.zip \
  --no-restart
```

脚本会：

- 校验 ZIP 路径和必要文件。
- 拒绝路径穿越形式的 ZIP 条目。
- 先解压到临时目录，再替换 `/AstrBot/data/plugins/astrbot_plugin_tenno_dispatch`。
- 将旧版本备份到 `/AstrBot/data/plugins/.tenno_dispatch_backups/`。
- 替换失败时尝试恢复旧版本。
- 默认重启 AstrBot 容器。

部署后打开 AstrBot WebUI 的「天诺通讯 → 订阅管理」。在「数据源状态」下测试裂隙，再到已有会话点「测试推送」，到对应 QQ 群确认收到消息。「最近诊断记录」会分别显示两次操作的结果。
