# Machine Sow V0.5.1 命令行容器

[GitHub Packages 镜像](https://github.com/Paker1982/Machine-sowing-plan-organizer/pkgs/container/machine-sow)支持 Linux amd64 和 arm64。正式版标签为 `0.5.1`。镜像使用原矩形机播模块，可按行列数、起点和投种口生成九张工作表。它只包含命令行、Excel 处理和相应依赖。需要地图、试验设计或排布比较时，请使用[桌面版](../../../README.md)。

## 先做一次 4 行 × 10 列练习

在已安装 Docker 的 macOS 或 Linux 终端运行。示例创建一个独立的练习目录，运行容器时只把该目录分享给程序。拉取镜像需要联网，生成工作簿时可以断网。

```bash
image=ghcr.io/paker1982/machine-sow:0.5.1
docker pull "$image"
work=$(mktemp -d "$PWD/machine-sow.XXXXXX")
docker run --rm --network=none --user "$(id -u):$(id -g)" \
  -v "$work:/data" "$image" \
  --length 4 --width 10 --port-count 2 --out-prefix 示例
echo "$work"
```

在打印出的目录打开 `示例_机播方案.xlsx`，应有 40 个材料位置和九张工作表。容器内的工作目录是 `/data`。Linux 和 macOS 的示例使用当前用户的 UID 和 GID 写文件。容器默认以 10001 运行。

## 导入材料表

将[40 份材料样表](../../docs/user-guide/示例文件/材料清单_40小区.csv)下载到刚才的练习目录，文件名保持为 `材料清单_40小区.csv`。在同一个终端运行以下命令。输出前缀与上一步不同，方便对照。

```bash
docker run --rm --network=none --user "$(id -u):$(id -g)" \
  -v "$work:/data" "$image" \
  --length 4 --width 10 --port-count 4 \
  --material-file 材料清单_40小区.csv --material-name-col 材料名称 --out-prefix 四口
```

在 `四口_机播方案.xlsx` 的参数说明中核对 40 份已安排、0 份未安排。按田间编号匹配时用 `--material-mode by_field_id` 并用 `--field-id-col` 指定表头。运行 `docker run --rm "$image" --help` 查看其余选项。

## 从源码验证

在仓库根目录运行。构建时使用 Dockerfile 旁的文件清单限定可用源文件。校验脚本生成合成材料表，断网启动非特权容器，检查全部九张表和 40 份材料的对应关系。

```bash
pack=05_开发工程/packaging/container
docker build -f "$pack/Dockerfile" -t machine-sow:local .
sh "$pack/smoke-test.sh" machine-sow:local
```

[发布工作流](../../../.github/workflows/publish-container.yml)仅允许从 main 手动触发。发布标签需匹配 pyproject.toml 的版本，正式版填写 `0.5.1`，预览或候选版可加 `-preview.N` 或 `-rc.N`。两个 Linux 原生任务分别构建、测试、推送并重新拉取镜像。两项校验都通过后，才合并为同时支持 amd64 和 arm64 的版本标签。本文命令固定使用版本标签，无需依赖 `latest`。
