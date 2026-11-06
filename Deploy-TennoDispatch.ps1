[CmdletBinding()]
param(
    [string]$Server = "cjwen@cjwen-server",
    [string]$ZipPath = (Join-Path $PSScriptRoot "astrbot-plugin-tenno-dispatch-0.1.0.zip"),
    [string]$Container = "astrbot",
    [switch]$NoRestart
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $ZipPath -PathType Leaf)) {
    throw "找不到插件包：$ZipPath"
}

$deployScript = Join-Path $PSScriptRoot "deploy_tenno_dispatch.sh"
$remoteDir = "~/astrbot-tenno-dispatch-deploy"
$remoteZip = "$remoteDir/astrbot-plugin-tenno-dispatch-0.1.0.zip"
$remoteScript = "$remoteDir/deploy_tenno_dispatch.sh"

Write-Host "准备上传插件包和部署脚本到 $Server ..."
ssh $Server "mkdir -p $remoteDir"
scp $ZipPath "$Server`:$remoteZip"
scp $deployScript "$Server`:$remoteScript"

$restartArg = if ($NoRestart) { "--no-restart" } else { "" }
$remoteCommand = "ASTRBOT_CONTAINER='$Container' bash '$remoteScript' '$remoteZip' $restartArg"
ssh $Server $remoteCommand

Write-Host "部署完成。"
