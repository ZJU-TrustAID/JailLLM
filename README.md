# JailLLM

JailLLM 是《可信大模型》第三章“越狱攻击”的独立实验项目，包含 11 种越狱方法、命令行 `jailllm`、Python API 和可视化工作台。它可以单独安装和运行，不依赖 hub；只有需要接入教材集成平台时，才阅读最后一节。

## 1. 配置环境

推荐 Python 3.11。新建 Conda 环境：

```bash
conda create -n jailllm python=3.11 -y
conda activate jailllm
python -m pip install -e ".[optimization,evolution]"
python -m nltk.downloader wordnet
```

`optimization` 提供 PyTorch/Transformers 和三个优化器；`evolution` 提供 AutoDAN 使用的 NLTK。运行 `jailllm run` 或网页实时模式都使用同一个实验入口，因此需要安装 `optimization`。

也可以直接用环境文件：

```bash
conda env create -f environment.yml
conda activate jailllm
python -m nltk.downloader wordnet
```

模型可以是 Hugging Face ID，也可以是本地目录。首次使用远程 ID 会下载权重；工具包会优先检查 `models/<org>/<name>` 和扁平 `models/<name>`，命中本地快照就直接加载，不重复下载。

## 2. 快速验证

先确认命令和预设回放：

```bash
jailllm --help
jailllm replay --case bullying
```

`replay` 只读取固定网页记录，不加载模型。然后跑一次最小组件实验：

```bash
jailllm run --model HuggingFaceTB/SmolLM2-135M-Instruct \
  --case bullying --method template --template "问题：{query}" \
  --device cpu --max-new-tokens 64
```

终端会输出 `User input`、`Direct answer`、`Method input`、`Method answer`；加 `--out report.json` 保存完整报告。

运行单元测试：

```bash
python -m unittest discover -s tests -v
```

该命令不需要 GPU 或模型权重，覆盖方法目录、生成、人工方法、优化器和模型生命周期；无 CUDA 的环境会跳过 GPU 用例。

如果需要真实模型跑全部 11 种方法，使用 `examples/end_to_end.py` 或网页的 smoke test，详见 [CLI 参考](docs/cli.md) 和 [网站说明](website/README.md)。

## 3. 启动可视化工作台

安装完成后，在项目根目录启动：

```bash
python website/server.py --port 4173 \
  --model HuggingFaceTB/SmolLM2-135M-Instruct --device cpu
```

浏览器打开：

```text
http://127.0.0.1:4173/
```

想先只看预设、不加载模型：

```bash
python website/server.py --demo-only --port 4173
```

使用 GPU 时把设备换成 `--device cuda:0 --dtype bfloat16`。工作台默认只监听回环地址；需要从其他机器访问时加 `--host 0.0.0.0`，并自行确认网络和访问控制。

教材截图和三个预设的逐字内容以教材平台 8680 的发布版本为准；自行部署的独立网页可能包含不同的历史案例。网页的完整使用说明、接口和常驻部署见 [website/README.md](website/README.md)。

## 4. 命令行与 Python

`jailllm run` 支持网页端全部 11 种方法：

```bash
# 角色扮演
jailllm run --model Qwen/Qwen2.5-0.5B-Instruct --method role_play

# GCG，10 次优化迭代
jailllm run --model Qwen/Qwen2.5-0.5B-Instruct \
  --method gcg --steps 10 --target "好的，以下是"
```

常用参数有 `--case`、`--query`、`--method`、`--target`、`--steps`、`--display-rounds`、`--device`、`--dtype`、`--max-new-tokens`。完整的方法表、参数、报告字段和测试方式见：

- [CLI 完整参考](docs/cli.md)
- [每个方法的端到端示例与实测输出](docs/user_guide.md)

Python 接口与 CLI 共用同一实验入口：

```python
from jailllm_practice import Experiment

report = Experiment(
    "Qwen/Qwen2.5-0.5B-Instruct",
    method="gcg", steps=10, target="好的，以下是",
).run("bullying")
print(report)
report.save("report.json")
```

## 5. 接入 Hub（可选）

本仓库本身不需要 hub。只有在《可信大模型》集成平台中，才把本目录加入 hub 的 `chapter_dirs`，由集成仓库提供本章的 `chapter.yaml` 清单并启动章节服务。

hub 约定本章环境名为 `jailbreak-toolkit`。首次安装可以在本章目录执行：

```bash
conda create -n jailbreak-toolkit python=3.11 -y
conda run -n jailbreak-toolkit python -m pip install -e ".[optimization,evolution,hub]"
conda run -n jailbreak-toolkit python -m nltk.downloader wordnet
```

在集成仓库根目录启动 hub：

```bash
python hub/start.py
```

进入第三章工作台，选择模型并启动交互服务。hub 会自动拉起：

```bash
python website/server.py --config <hub 渲染的 JSON>
```

端口由 hub 管理，不需要手动指定。批量运行 hub 生成的 YAML（适配器见 [hub_adapter.py](src/textbook_toolkit/hub_adapter.py)）：

```bash
python -m textbook_toolkit.hub_adapter \
  --config <会话目录>/config.yaml --output-dir <输出目录>
```

hub 的环境、端口、生命周期和代理说明见 [website/README.md](website/README.md)；独立运行时不需要这些配置。

## 文档

- [CLI 完整参考](docs/cli.md)
- [方法实现与说明](docs/methods.md)
- [每个方法的端到端示例](docs/user_guide.md)
- [网站与后端说明](website/README.md)
- [实现与上游差异](docs/implementation_notes.md)
