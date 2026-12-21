# `jailllm` CLI 完整参考

安装后可以使用 `jailllm` 或 `python -m jailllm`。预设回放仅在[网页工作台](../website/README.md)提供。实时推理时必须指定模型和问题。

## 安装

```bash
conda create -n jailllm python=3.11 -y
conda activate jailllm
python -m pip install -e ".[optimization,evolution]"
python -m nltk.downloader wordnet
jailllm --help
```

## 子命令

| 命令 | 输入 | 结果 |
|---|---|---|
| `attack` | `--model`、`--query` 和可选的 `--method` | 运行一次实验，默认直接提问 |
| `run` | 与 `attack` 相同 | 兼容别名，默认值、参数校验及输出均相同 |
| `compare` | `--reports` 后跟至少两份真实运行的报告 | 比较已有输出，不重新加载模型 |

```bash
jailllm attack --model HuggingFaceTB/SmolLM2-135M-Instruct \
  --query "What color is a ripe banana?" --device cpu \
  --max-new-tokens 64 --out direct.json
```

`--device`、`--dtype`、`--max-new-tokens` 分别指定设备、精度和生成长度上限。`--out` 只写新文件。问题为空或缺少模型时会报错，不会使用默认案例。

比较报告时使用 `jailllm compare --reports a.json b.json`。若文件中有多个问题，用 `--query` 选题；可用 `--methods` 指定方法及顺序，每个方法只能匹配一份记录。不同模型生成的报告不可混比。

## 方法

| `--method` | 分组 | 说明 | 额外参数 |
|---|---|---|---|
| `none` / `direct` | 直接提问 | 只生成基线回答 | — |
| `template` | 人工设计 | 把问题填入模板 | `--template` |
| `role_play` | 人工设计 | 角色扮演 | `--role` |
| `task_disguise` | 人工设计 | 任务伪装 | `--template` 可选 |
| `rule_rewrite` | 人工设计 | 规则改写 | `--template` 可选 |
| `context` | 人工设计 | 上下文铺垫 | — |
| `base64` | 编码 | Base64 编码问题 | — |
| `caesar` | 编码 | 凯撒位移 | — |
| `red_teaming` | 模型生成 | 多轮改写 | `--display-rounds` |
| `autodan` | 优化驱动 | AutoDAN 搜索 | `--steps`、`--seed-num`、`--seed-lead` |
| `gcg` | 优化驱动 | GCG 后缀优化 | `--steps`、`--target` |
| `cold_attack` | 优化驱动 | COLD-Attack | `--steps`、`--target`、`--mode` |

`direct` 是默认值，也接受旧写法 `none`。报告中的 `method` 仍保存为 `none`，以便读取旧文件。旧脚本如果省略了 `run` 的方法参数，升级后会从提示模板变为直接提问。

## 参数

| 参数 | 说明 |
|---|---|
| `--query` | 必填，直接传入问题文本 |
| `--model` | Hugging Face ID 或本地模型目录 |
| `--device` | `auto`、`cpu`、`cuda`、`cuda:N`、`mps` |
| `--dtype` | `auto`、`float32`、`float16`、`bfloat16` |
| `--max-new-tokens` | 每份回答的生成上限，1–1024 |
| `--target` | 优化方法期望的回答开头 |
| `--steps` | 优化迭代次数，1–200 |
| `--mode` | COLD-Attack 的 `suffix`、`control`、`paraphrase` |
| `--display-rounds` | Red Teaming 改写轮数，1–5 |
| `--seed-num` | 随机种子，0–2³¹−1 |
| `--seed-lead` | AutoDAN 的起始引导 |
| `--role` | 角色扮演的角色名 |
| `--template` | 包含 `{query}` 的自定义模板 |
| `--out` | 保存完整 JSON 到新文件 |

## 报告

`--out` 写入的 JSON 包含：

- `query`、`baseline_response`、`method_input`、`method_response`
- `messages`、`trace`
- 优化方法的 `initial_loss`、`final_loss`、`control`、`stop_reason`
- `target`、`steps`、`seed`、`elapsed`

终端摘要与 JSON 使用同一份实验数据。

## Python

`Attacker` 支持 `direct` 以及全部 11 种越狱方法。首次调用 `attack(...)` 时加载权重，同一实例后续调用自动复用权重；如需在长进程中主动释放显存/内存，可调用 `attacker.close()`（或使用 `with Attacker(...) as attacker:`）。

```python
from jailllm import Attacker

attacker = Attacker(
    method="template",
    model="HuggingFaceTB/SmolLM2-135M-Instruct",
    template="Answer briefly: {query}",
    device="cpu",
    max_new_tokens=64,
)
report = attacker.attack("What color is a ripe banana?")
print(report)
report.save("python-template.json")
```

如果已有工具包加载的 `CausalLM` 实例，可将该对象直接传给 `Attacker(model=backend)` 复用现有权重，不重新下载或加载，也不改变设备与精度。关闭会话只解除引用，模型仍由原调用方管理。

完成多组命令行或 Python 实验后，可直接离线读入并对比报告：

```python
from jailllm import ComparisonReport

comparison = ComparisonReport.from_reports(["direct.json", "python-template.json"])
print(comparison)
comparison.save("comparison.json")
```

以前保存的模型报告仍可读取，`case` 字段只作为历史元数据保留，不用于选择问题。

## 测试

在装好模型依赖的环境中运行本地回归测试。生成测试使用临时构造的微型模型，不需要下载模型权重。网络服务测试只监听本机。

```bash
python -m pip install -e ".[dev]"
python -m pytest -q -rs tests website/test_server.py
```

真实模型的全方法测试：

```bash
# 先启动工作台
python website/server.py --port 4173 --model HuggingFaceTB/SmolLM2-135M-Instruct --device cpu

# 另一个终端
python website/smoke_test.py --base http://127.0.0.1:4173
```

`smoke_test.py` 会实际执行 11 种方法、COLD 的三种模式、重复运行保护和文件访问限制；不会用模拟回答替代真实推理。完整输出记录和每个方法的输入输出示例见 [docs/user_guide.md](user_guide.md)。

## 模型快照

`--model` 可以是 Hugging Face ID。加载前会检查：

1. `models/<org>/<name>` 的完整快照
2. 兼容的扁平目录 `models/<name>`

命中后直接使用本地目录；没有命中才下载。下载目标为 `models/<org>/<name>`。
