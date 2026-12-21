# JailLLM 开发与测试

以下命令均在 JailLLM 仓库根目录执行。通过 Hub 安装时，默认目录是 `TrustLLM/JailLLM/`。只使用工作台的读者无需安装测试依赖，参见[快速开始](../README.md#快速开始)。

## Python 测试

先按[安装运行环境](../README.md#安装运行环境)准备模型依赖。若 Hub 已在本机安装本章，可直接复用 `jailllm` 环境。

```bash
conda activate jailllm
python -m pip install -e ".[dev,hub]"
python -m pytest -q -rs tests website/test_server.py website/test_devices.py
```

`dev` 提供 pytest 等开发依赖，`hub` 提供解析章节清单所需的 PyYAML。测试覆盖公开接口、章节配置、网页服务和设备检测等；`-rs` 会列出跳过测试的原因。

## 前端回归测试

安装 Node.js 和 npm 后执行：

```bash
npm install --no-save --package-lock=false jsdom@26
node --test tests/workbench.test.cjs
```

这些测试在模拟的浏览器环境中检查预设回放和实时模型两种模式下的示例翻译、草稿保留，以及刷新设备列表时的选择与提示。测试使用模拟设备列表，不验证本机 GPU 是否可用。

## 代码入口

- [公开 API](../src/jailllm/) · [实验执行流程](../src/textbook_toolkit/lab.py) · [示例脚本](../examples/)
- [网页工作台](../website/) · [Hub 章节清单](../chapter.yaml) · [环境安装脚本](../setup.sh)
