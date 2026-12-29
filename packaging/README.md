# Windows x64 打包

在干净检出目录使用 PowerShell、Windows 10/11 x64、Python 3.13 x64、Node.js 22.12+ 和 Inno Setup 6.7.3。需要 Windows 的 .NET Framework 4.x 编译器和元数据，以及有权再分发的 Visual C++ x64 运行库。脚本从已安装的 wheel 的 RECORD 文件读取清单，验证逐文件散列并排除本地安装元数据。构建目录应在项目外部，且每次构建使用新目录。

先把下列文件放入准备目录，在环境变量 YEXUN_INPUT 中指定该目录。

- [CPython 3.13.17 Windows x64 嵌入式 zip](https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip) 保存为 python.zip。
- [Inno Setup 简体中文翻译](https://raw.githubusercontent.com/jrsoftware/issrc/is-6_7_3/Files/Languages/Unofficial/ChineseSimplified.isl) 保存为 ChineseSimplified.isl。使用原始字节，避免编辑器自动转换换行符。
- 把环境变量 YEXUN_CRT 指向 Visual Studio 的 VC\Redist\MSVC\版本\x64\Microsoft.VC143.CRT 目录。将 ISCC.exe 所在目录加入构建终端的 PATH。

```powershell
$ErrorActionPreference = 'Stop'
$out = Join-Path $env:TEMP ('yexun-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $out | Out-Null
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --only-binary=:all: -r packaging/windows.lock python-docx Pillow
& $py -m pip check
npm --prefix web ci --ignore-scripts
npm --prefix web run build
.\build-ocr.cmd
& $py fetch_model.py
& $py -m unittest test_yexun test_plus test_desktop -v
& $py packaging/icon.py "$out\Yexun.ico"
& $py -B packaging/stage.py --out "$out\app" --python "$env:YEXUN_INPUT\python.zip" --model .\model --crt $env:YEXUN_CRT --language "$env:YEXUN_INPUT\ChineseSimplified.isl"
& $py packaging/smoke.py "$out\app"
ISCC.exe "/DRoot=$out" packaging/Yexun.iss
Get-FileHash "$out\Yexun-Setup-0.3.0-x64.exe"
```

逐步确认命令成功，出现报错不要继续发布。在测试账户安装后，运行 `python packaging/smoke.py "$env:LOCALAPPDATA\Programs\Yexun"`。此检查用临时目录测试首次运行、重复启动、加密、全文与语义检索以及退出。请另行检查安装、升级、卸载和残留文件。不要将用户的数据库、路径、会话 URL、日志、原件或签名凭据上传到仓库。
