# 页寻 Windows 版第三方组件

[页寻 0.3.0 源码与构建脚本](https://github.com/Blank-not-black/Yexun/tree/v0.3.0)按 AGPL-3.0-or-later 提供，见安装目录中的 LICENSE。第三方组件按各自许可提供。界面依赖见 THIRD_PARTY_NOTICES.txt，Python 包及对应版本源文件入口见 DEPENDENCIES.txt。发行包保留了所用 wheel 内的许可和版权文件。

- [CPython 3.13.17](https://www.python.org/downloads/release/python-31317/) 使用官方 Windows x64 嵌入版，调整了模块路径文件。许可见 runtime/LICENSE.txt。
- [PyMuPDF 1.28.2](https://pypi.org/project/PyMuPDF/1.28.2/#files) 和 [MuPDF](https://mupdf.com/releases/) 使用 AGPL 开源版本。PyMuPDF 源码包的构建配置指定所用 MuPDF 源码版本。
- [SQLCipher](https://github.com/sqlcipher/sqlcipher) 由 [sqlcipher3](https://pypi.org/project/sqlcipher3/0.7.0/#files) 提供。Windows 加密和 OCR 使用操作系统接口。
- [BAAI BGE-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5) 使用 MIT 许可，见 BGE-LICENSE.txt。采用 [Xenova 转换的 ONNX 文件](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)，按 semantic.py 中的散列值核验。
- [Hugging Face Tokenizers](https://github.com/huggingface/tokenizers/tree/v0.22.2) 使用 Apache-2.0，见 TOKENIZERS-LICENSE.txt。
- Microsoft Visual C++ 运行库与 DirectML 二进制组件分别遵循 Microsoft 的再分发条款和组件许可。构建者需有适用的再分发权利。安装包由 [Inno Setup](https://jrsoftware.org/) 生成。
