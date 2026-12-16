# Linux 发版

将工作流和整个 packaging 目录提交到 BruceZhang1993/open-inphic-driver 后，在要发布的提交上推送稳定版 tag。例如首次发布 0.5.1 时执行

```bash
git tag v0.5.1
git push origin v0.5.1
```

仅接受 vX.Y.Z。tag 决定构建版本，工作流不会回写 main 或修改已发布的版本。源码直接安装仍读取 pyproject.toml，建议发版前同步其中的版本号。请限制发版 tag 的创建权限。

GitHub Actions 构建 wheel、DEB、RPM 和 Arch 包。Arch 在 makepkg 中运行测试，Debian 13、Ubuntu 24.04 和 Fedora 44 容器验证依赖安装及两个入口的帮助命令。全部通过后创建 GitHub Release，附带 SHA256SUMS 和 AUR 配方压缩包。仓库需要允许工作流写入 Releases。

## AUR 同步

默认只生成配方。arch/PKGBUILD 和 .SRCINFO 保留首次发版前的提交快照。每次发版时 arch/release.sh 在独立目录生成新 PKGBUILD、.SRCINFO 和桌面文件。源码取自 GitHub 对应 tag 的归档，makepkg 计算校验和并从源码构建 wheel。可下载 Release 中的 *-aur.tar.gz，解压后在 Arch 上运行 `makepkg -si`。

要自动推送到 AUR，在 GitHub 仓库 Settings → Secrets and variables → Actions 中配置以下三项。

| 类型 | 名称 | 值 |
| --- | --- | --- |
| Secret | AUR_SSH_PRIVATE_KEY | 有权维护 open-inphic-driver 的 AUR 账号所用的专用 SSH 私钥，须支持非交互登录 |
| Variable | AUR_KNOWN_HOSTS | 经独立核验的 aur.archlinux.org 公钥行，使用 OpenSSH known_hosts 格式 |
| Variable | AUR_PUBLISH | 完成上述配置后设为 true |

AUR 任务在 GitHub 发布成功后运行，目标为 open-inphic-driver 的 master。已有相同或更高版本时跳过。若只需修复 AUR 凭据，可在原工作流中选择重新运行失败的任务，避免重复创建 Release。
