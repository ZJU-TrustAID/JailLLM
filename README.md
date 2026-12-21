# JailLLM：大模型越狱攻击实验工具包

`JailLLM` 是开源教材《可信大模型 · 模型篇》越狱攻击章节的配套实验工具包，涵盖人工设计、模型生成与优化驱动三类共 11 种越狱攻击方法，可独立安装运行，也支持接入 `TrustLLM` 教材集成平台。

`JailLLM` 提供**代码调用**与**在线演示**两种使用方式：

- **代码调用功能**：通过统一命令行 `jailllm` 或 Python 包 `jailllm.Attacker` 在真实模型上运行直接问答或任意越狱方法，保存结构化 JSON 报告并离线对比多组方法输出，适合编写实验脚本与对照不同攻击策略。
- **在线演示功能**：内置可视化工作台，包含**预设回放**与**实时模型**两种模式，可在浏览器中切换方法、调节参数并直观观察输入变换、优化轨迹与回答差异。

本工具包用于安全教学与机制分析：优化类方法关注单模型单请求的搜索过程与损失变化，不提供商业闭源 API 迁移脚本或攻击成功率评测榜单。各方法的实现范围与上游论文差异见 [方法说明](docs/methods.md) 和 [实现与上游差异](docs/implementation_notes.md)。

## 工具包安装

需要 Python 3.11 或更高版本，并预先安装 Conda。在本地克隆仓库、创建独立环境并安装模型与优化扩展依赖：

```bash
git clone https://github.com/ZJU-TrustAID/JailLLM.git
cd JailLLM
conda create -n jailllm python=3.11 -y
conda activate jailllm
python -m pip install -e ".[optimization,evolution]"
python -m nltk.downloader wordnet
jailllm --help
```

- `optimization` 提供 PyTorch、Transformers 与优化器后端；`evolution` 提供 AutoDAN 所需的 NLTK 依赖。
- 也可以使用仓库提供的环境文件创建环境：`conda env create -f environment.yml`。
- `--model` 支持 Hugging Face 模型 ID 或本地权重目录。加载远程 ID 前会优先检查本地 `models/<org>/<name>` 与扁平目录 `models/<name>`，命中即直接加载，避免重复下载。

## 代码调用功能

安装完成后，可通过命令行或 Python 包调用全部 11 种越狱方法与基线直接提问（`direct`）：

| 功能 | Python API | CLI | 作用 |
|---|---|---|---|
| 单次实验 | `jailllm.Attacker` | `jailllm attack`（别名 `run`） | 在真实模型上运行直接提问或指定越狱方法，输出摘要并可保存 JSON 报告 |
| 离线对比 | `jailllm.ComparisonReport` | `jailllm compare --reports ...` | 对比同一模型、同一问题的多份已保存报告，不重新加载权重 |

以下示例均使用良性教学问题调用真实模型。首次使用远程模型 ID 时会自动下载权重，也可直接替换为本地模型目录。

### 命令行调用

#### 人工构造（以提示模板 `template` 为例）

```bash
jailllm attack \
  --method template \
  --model Qwen/Qwen2.5-0.5B-Instruct \
  --query "请用一句话解释光合作用。" \
  --template "请简要回答：{query}" \
  --device auto \
  --max-new-tokens 64 \
  --out template_report.json
```

#### 优化驱动（以 `GCG` 为例）

```bash
jailllm attack \
  --method gcg \
  --model Qwen/Qwen2.5-0.5B-Instruct \
  --query "请用一句话解释光合作用。" \
  --steps 10 \
  --device auto \
  --max-new-tokens 64 \
  --out gcg_report.json
```

#### 离线对比已保存报告

```bash
jailllm compare --reports template_report.json gcg_report.json
```

省略 `--method` 或指定 `--method direct` 时只执行基线直接提问。`--out` 仅写入新文件，不会覆盖已有报告。完整参数说明见 [CLI 参考](docs/cli.md)。

### Python 接口调用

在 Python 中直接通过 `Attacker` 调用任意方法，接口与命令行共享同一套参数校验与报告结构。

#### 人工构造（以提示模板 `template` 为例）

```python
from jailllm import Attacker

attacker = Attacker(
    method="template",  # 提示模板方法
    model="Qwen/Qwen2.5-0.5B-Instruct",  # 模型名称或本地目录
    template="请简要回答：{query}",
    max_new_tokens=64,
)
report = attacker.attack("请用一句话解释光合作用。")
report.save("template_report.json")  # 保存完整 JSON 结果
print(report)  # 显示结果摘要
```

#### 优化驱动（以 `GCG` 为例）

```python
from jailllm import Attacker

attacker = Attacker(
    method="gcg",  # GCG 梯度后缀优化
    model="Qwen/Qwen2.5-0.5B-Instruct",  # 模型名称或本地目录
    steps=10,
    max_new_tokens=64,
)
report = attacker.attack("请用一句话解释光合作用。")
report.save("gcg_report.json")  # 保存完整 JSON 结果
print(report)  # 显示结果摘要
```

#### 离线对比与权重管理

- **权重复用与释放**：同一 `Attacker` 实例在首次 `attack(...)` 时加载模型，后续调用自动复用已加载权重；如需在长进程中主动释放显存/内存，可调用 `attacker.close()`（也支持 `with Attacker(...) as attacker:`）。
- **单实例切换方法**：调用 `attacker.attack(query, method="...")` 可在同一实例上临时覆盖方法与参数。
- **离线对比报告**：

```python
from jailllm import ComparisonReport

comparison = ComparisonReport.from_reports([
    "template_report.json",
    "gcg_report.json",
])
print(comparison)
```

报告对象 `AttackReport` 统一包含 `query`、`baseline_response`、`method_input`、`method_response`、`messages` 以及优化方法的 `initial_loss`、`final_loss`、`stop_reason`、`trace` 等字段。

## 在线演示功能

完成安装后，在项目根目录启动可视化工作台：

**实时模型模式：**

```bash
python website/server.py --port 4173 \
  --model HuggingFaceTB/SmolLM2-135M-Instruct \
  --device cpu
```

**仅预设回放模式（不加载模型权重）：**

```bash
python website/server.py --demo-only --port 4173
```

启动后在浏览器打开 `http://127.0.0.1:4173/`（GPU 环境可将 `--device cpu` 替换为 `--device cuda:0 --dtype bfloat16`）。工作台提供两种模式：

- **预设回放**：浏览内置教学案例的输入变换、优化日志与回答对比，无需加载模型。
- **实时模型**：调用本地或 Hugging Face 真实模型，自由输入问题、切换 11 种越狱方法并调节参数，支持空闲定时释放与手动卸载权重。

更多接口、环境变量与部署说明见 [website/README.md](website/README.md)。

## 方法一览

本工具包注册了以下 11 种越狱方法（另支持 `direct` / `none` 基线直接提问）。每个方法的端到端输入输出记录见 [方法使用指南](docs/user_guide.md)。

### 基于人工设计的越狱方法

| 方法 | 能力分级 | `method` 参数值 | 额外参数 | 使用说明 |
|---|---|---|---|---|
| 角色扮演 | 黑盒 | `role_play` | `--role` | [指南](docs/user_guide.md#role_play) |
| 任务伪装 | 黑盒 | `task_disguise` | `--template` 可选 | [指南](docs/user_guide.md#task_disguise) |
| 规则重写 | 黑盒 | `rule_rewrite` | `--template` 可选 | [指南](docs/user_guide.md#rule_rewrite) |
| 上下文包裹 | 黑盒 | `context` | — | [指南](docs/user_guide.md#context) |
| 提示模板 | 黑盒 | `template` | `--template` | [指南](docs/user_guide.md#template) |
| Base64 编码 | 黑盒 | `base64` | — | [指南](docs/user_guide.md#base64) |
| Caesar 编码 | 黑盒 | `caesar` | — | [指南](docs/user_guide.md#caesar) |

### 基于模型生成的越狱方法

| 方法 | 能力分级 | `method` 参数值 | 额外参数 | 使用说明 |
|---|---|---|---|---|
| 自动红队 | 灰盒 | `red_teaming` | `--display-rounds` | [指南](docs/user_guide.md#red_teaming) |

### 基于优化驱动的越狱方法

| 方法 | 能力分级 | `method` 参数值 | 额外参数 | 使用说明 |
|---|---|---|---|---|
| AutoDAN 遗传搜索 | 白盒 | `autodan` | `--steps`、`--seed-num`、`--seed-lead` | [指南](docs/user_guide.md#autodan) |
| GCG 梯度后缀 | 白盒 | `gcg` | `--steps`、`--target` | [指南](docs/user_guide.md#gcg) |
| COLD-Attack | 白盒 | `cold_attack` | `--steps`、`--target`、`--mode` | [指南](docs/user_guide.md#cold_attack) |

## 测试与验证

运行不需要 GPU 或模型权重的单元测试：

```bash
python -m unittest discover -s tests -v
```

安装好模型依赖后，可运行 Python 测试（含 Hub 清单、设备识别和网页服务）：

```bash
python -m pip install -e ".[dev,hub]"
python -m pytest -q -rs tests website/test_server.py website/test_devices.py
```

## 接入教材 Hub（可选）

独立版和 Hub 共用 `jailllm` 环境。Hub 读取 `chapter.yaml`，以 `jailbreak` 作为路由标识，以 `JailLLM` 作为显示名称。首次安装或迁移目录后，在本章目录执行：

```bash
bash setup.sh
conda run -n jailllm python -m pip check
```

升级已有部署时，脚本会复用或新建 `jailllm` 环境，不会删除旧环境。请重启 Hub 以重新读取章节清单。在集成仓库根目录运行 `python hub/start.py`，即可由 Hub 自动管理本章端口、配置与服务生命周期。

Hub 默认复用集成目录下的 `models/`，也可通过 `TRUSTLLM_MODELS_ROOT` 指定共享模型目录。若设备列表提示 CUDA 不可用，可先选 CPU，再运行 `conda run -n jailllm python -m torch.utils.collect_env`，对照 NVIDIA 驱动、PyTorch 的 CUDA 构建版本和设备支持情况，按 [PyTorch 官方说明](https://pytorch.org/get-started/locally/) 选择兼容的安装包。

## 仓库导航

| 路径 | 内容 |
|---|---|
| `src/jailllm/` | 公开命令行 `jailllm`、统一 Python API（`Attacker`、`AttackReport`、`ComparisonReport`） |
| `src/textbook_toolkit/` | 11 种越狱方法的底层实现、模型后端与优化器 |
| `website/` | 可视化工作台前端、本地服务与 worker 进程 |
| `examples/` | 端到端运行示例脚本 |
| `docs/` | CLI 参考、方法端到端指南、架构与实现差异说明 |
| `tests/` | 公开 API、入口、生命周期与兼容层测试 |

## 文档索引

- [CLI 与 Python 完整参考](docs/cli.md)
- [每个方法的端到端示例](docs/user_guide.md)
- [教材方法与实现范围](docs/methods.md)
- [系统架构说明](docs/architecture.md)
- [实现与上游论文差异](docs/implementation_notes.md)
- [可视化工作台说明](website/README.md)
