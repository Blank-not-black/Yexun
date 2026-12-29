# 页寻 Yexun

在 Windows 上用关键词或一句话查找本机文档，定位到原始页码，打开扫描件核对原文。

例如，搜索 `拥塞控制` 可以找出出现这个术语的课件。忘了术语时，切换到「语义搜索」，输入「网络很堵时，发送方为什么要慢下来？」。「混合搜索」同时考虑字面匹配和语义相关性。

- **全文检索** 支持关键词、布尔、正则、模糊、繁简变体、文件名与目录筛选。
- **扫描件** 优先读取 PDF 文字层，缺失时调用本机 OCR。支持翻页、位置高亮、页书签、标签和 CSV 导出。
- **离线语义检索** 使用可选的 BGE 中文模型，按段落生成向量。可在 CPU 或支持 DirectML 的显卡上建库。
- **本机数据** 由用户选择索引目录。新建索引使用 SQLCipher，Windows DPAPI 保护数据库密钥和配置。搜索历史默认关闭。

本项目处于早期版本，界面为简体中文。使用 [AGPL-3.0-or-later](LICENSE)。

## 下载安装

从 [GitHub Releases](https://github.com/Blank-not-black/Yexun/releases/latest) 下载 Windows x64 安装包 `Yexun-Setup-0.3.0-x64.exe`。使用 Windows 10 1809 或更高版本，推荐 Windows 11。当前版本未做代码签名，可用 PowerShell 的 `Get-FileHash` 与同页 `SHA256SUMS.txt` 核对。

1. 双击安装包，按提示安装到当前账户。已包含 Python、网页界面、OCR 桥接程序和中文语义模型。扫描件识别仍需要 Windows 安装对应的 OCR 语言组件。
2. 从开始菜单打开「页寻」。点击「浏览」或粘贴一个本机文档目录，选择「添加并开始索引」。第一次建库期间可先用关键词搜索，语义索引会在后台补全。
3. 通过「索引管理」添加更多目录、启用小型文档压缩包或创建加密备份。不会注册全局快捷键，也不会自动扫描整块磁盘。

升级前请在「索引管理」中退出页寻。0.2 加密库会自动沿用，旧明文库请参阅[迁移说明](docs/usage.md)。从 Windows 设置卸载后，文档、索引和备份均保留。索引默认位于 `%LOCALAPPDATA%\Yexun\Data`，仅保留此目录无法保证换电脑后解锁，请保留原件。

需要自行构建安装包时请参阅 [Windows 打包说明](packaging/README.md) 和[组件许可](packaging/COMPONENTS.md)。

## 从源码运行

准备 Windows 10/11 x64、Python 3.13 x64 和 Node.js 22.12+。需要 OCR 时请安装对应的 Windows 语言识别组件。构建脚本使用 Windows 系统的 .NET Framework C# 编译器。下列命令在 PowerShell 中执行。

```powershell
git clone https://github.com/Blank-not-black/Yexun.git
Set-Location Yexun
python -m venv .venv
$py = Join-Path $PWD '.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
npm --prefix web ci --ignore-scripts
npm --prefix web run build
.\build-ocr.cmd
```

**先体验全文搜索。** 仓库附带一份原创示例文档。下列命令使用独立的演示库，避免干扰已安装的页寻。第一次运行需要初始化，后续直接运行最后一行。

```powershell
$demo = Join-Path $env:LOCALAPPDATA 'Yexun\Demo'
& $py app.py --data $demo --init .\examples
& $py app.py --data $demo --scan
& $py app.py --data $demo
```

在搜索框中输入 `拥塞控制`。也可以关闭窗口后在终端执行 `& $py app.py --data $demo --query '拥塞控制'`。

**启用可选的向量模型。** 请先关闭演示窗口。下载脚本获取[固定修订版的 BGE-small-zh-v1.5 ONNX 文件](https://huggingface.co/Xenova/bge-small-zh-v1.5)，校验通过后保存到本机。模型下载约 95 MB，不需要个人文档。已有索引可以在「索引管理」里点击「补全语义索引」，启用后续增量更新。

```powershell
& $py fetch_model.py
& $py app.py --data $demo --vectors
& $py app.py --data $demo --query '发送端如何应对网络过载' --mode semantic
```

**索引自己的文件。** 第一次使用时把下面的目录换成自己的文档目录。默认数据目录为 `%LOCALAPPDATA%\Yexun\Data`。请把它放在索引范围之外，不要把整个用户目录或整块磁盘用作索引根目录。已有索引请直接启动或使用 `--add-root` 增加目录。

```powershell
& $py app.py --init 'D:\资料' 'D:\笔记'
& $py app.py --scan
& $py app.py
```

程序会在 Edge 应用窗口或默认浏览器打开本机页面，服务只监听 127.0.0.1 的随机端口。请勿分享带会话密钥的启动链接。关闭所有窗口且没有索引任务后，服务约三分钟退出。每个数据目录同一时间只运行一个实例。安装模型和依赖时需要网络访问，普通检索可离线完成。

## 支持范围与限制

| 内容 | 当前支持 |
| --- | --- |
| 文档和笔记 | PDF、常见 Office 格式、Markdown、文本、LaTeX、RTF、HTML、CSV、TSV |
| 电子书和图表 | EPUB、部分 AZW3、OFD、Visio、XMind、FreeMind 等。部分无保护电子书需要另装 Calibre |
| 小型压缩包 | 可选，最大 128 MiB。按成员类型、展开量与路径过滤。RAR 支持取决于系统的 bsdtar |
| 密码保护的文件 | 部分 PDF 和 Office 文件支持输入正常打开密码。解锁后提取的正文会进入本机索引 |

OCR 对手写、公式和低分辨率页面可能有误，建议对照原件。语义搜索按相似度返回候选段落，不保证每项都相关。模型和第三方依赖按各自许可提供。详见 [使用手册](docs/usage.md)、[安全与隐私](SECURITY.md) 和 [依赖说明](THIRD_PARTY_NOTICES.txt)。

## 开发和测试

```powershell
& $py -m pip install python-docx
& $py -m unittest test_yexun test_plus test_desktop -v
```

测试使用临时样本。完整覆盖需要原生 OCR、语言组件、向量模型和可用的 Windows 用户配置。检查输出中的跳过项。修改网页后重新执行 `npm --prefix web run build`。修改 OCR 桥接代码后重新执行 `.\build-ocr.cmd`。

欢迎用原创最小样本报告问题和提交改进。请勿在公开 Issue 中附带实际文档、数据库、备份、账号信息或未脱敏的截图。
