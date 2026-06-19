# token-counter

多模型 Token 计数 CLI 工具 — 计算一段文本在多种 Hugging Face 开源模型分词器下各占多少 token。

```bash
# 一次命令，对比多个模型
token-counter --text "深度学习是..." --models gpt2,bert-base-uncased,Qwen/Qwen2.5-7B-Instruct
```

## 安装

### 前置条件

- Python 3.10+
- [UV](https://docs.astral.sh/uv/) 包管理器

### 方式一：直接运行（推荐）

```bash
git clone <repo-url> && cd token-counter
uv sync                          # 创建虚拟环境 + 安装依赖
uv run token-counter --version  # 验证
```

### 方式二：安装到用户 PATH

```bash
uv pip install -e .
token-counter --version
```

## 快速开始

```bash
# 生成默认配置文件（10 个模型）
token-counter --init

# 直接传入文本计数
token-counter --text "你好世界"

# 从文件读取
token-counter -f input.txt

# 从管道读取
echo "Hello World" | token-counter

# 指定模型（逗号分隔，支持 name@path 本地文件）
token-counter --text "Hello" --models gpt2,bert-base-uncased

# 使用本地 tokenizer.json（无需网络）
token-counter --text "你好" --models "gpt2@/path/to/tokenizer.json"

# 通过代理下载（端口号缩写）
token-counter --text "Hello" --proxy 7890

# 查看版本
token-counter --version
```

### 输出格式

```bash
# 表格（默认）
token-counter --text "Hello" -o table

# JSON
token-counter --text "Hello" -o json

# CSV
token-counter --text "Hello" -o csv
```

### 查看具体 token

```bash
token-counter --text "Hello World" --show-tokens
```

输出：

```
│ 1 │ gpt2  │  2 │
...
gpt2 Tokens: ['Hello', 'ĠWorld']
```

### 缓存管理

```bash
# 查看缓存了哪些模型
token-counter --list-cache

# 查看缓存占用
token-counter --cache-info

# 清理缓存
token-counter --clean-cache
```

### 代理设置

```bash
# 完整 URL
token-counter --text "Hello" --proxy http://127.0.0.1:7890

# 纯端口号（自动补全 127.0.0.1 + localhost）
token-counter --text "Hello" --proxy 7890

# 环境变量（自动读取）
export HTTP_PROXY=http://127.0.0.1:7890
token-counter --text "Hello"
```

### 配置文件

JSON 格式，支持 `name`/`hf_id`/`local_path` 三个字段：

```json
{
  "models": [
    { "name": "deepseekv4-pro", "hf_id": "deepseek-ai/DeepSeek-V3" },
    { "name": "本地模型", "local_path": "/data/tokenizer.json" },
    { "name": "meta-llama/Llama-3.2-3B" }
  ]
}
```

- `hf_id` 为空时用 `name` 作为仓库 ID
- `local_path` 优先级最高，指定后不再下载

### 命令行选项

| 参数 | 简写 | 说明 |
|------|------|------|
| `--text` | `-t` | 要计数的文本 |
| `--file` | `-f` | 文本文件路径 |
| `--models` | `-m` | 逗号分隔模型列表（支持 `name@path`） |
| `--config` | `-c` | 配置文件路径（默认 `config.json`） |
| `--output` | `-o` | 输出格式: `table` / `json` / `csv` |
| `--proxy` | | HTTP 代理（支持端口缩写 `7890`） |
| `--jobs` | | 并发数（默认 1） |
| `--show-tokens` | | 显示具体 token 列表 |
| `--desc` | | 降序排列 |
| `--sort-by` | | 排序字段: `count` / `name` |
| `--init` | | 生成默认配置文件 |
| `--clean-cache` | | 清理缓存 |
| `--list-cache` | | 查看缓存内容 |
| `--cache-info` | | 查看缓存统计信息 |
| `--list-models` | `-l` | 列出配置中的模型 |
| `--version` | `-v` | 版本号 |

## 架构

```
token-counter/
├── pyproject.toml              # 项目元数据 + 依赖声明
├── uv.lock                     # 依赖锁定（供应链安全）
├── src/token_counter/
│   ├── cli.py                  # CLI 参数解析 + 主流程
│   ├── config.py               # JSON 配置管理 + 默认模型
│   ├── counter.py              # 核心：下载、缓存、计数
│   ├── output.py               # 输出格式化（table/json/csv）
│   ├── utils.py                # 代理、HTTP 下载、缓存工具
│   └── models.py               # 数据类定义
├── ARCHITECTURE.md             # 详细架构文档
└── agents.md                   # AI 代理操作指南
```

## 依赖

| 包 | 版本 | 用途 |
|----|------|------|
| `tokenizers` | >=0.19 | **核心** — HuggingFace 官方 Rust Tokenizer |
| `rich` | >=13 | 表格渲染 |

仅 2 个核心依赖，攻击面最小化。所有依赖通过 `uv.lock` 锁定版本和哈希值。

## 供应链安全

- **`uv.lock`** 锁定所有传递依赖的精确版本和 SHA256 哈希
- **仅 PyPI 官方源**（`--index-url https://pypi.org/simple`）
- **最小依赖**原则，仅 `tokenizers` + `rich` 两个直接依赖
- 建议 CI 中集成 `pip-audit` 扫描已知漏洞

## 从 Go 版本迁移

此项目最初为 Go 实现（见 `internal/` 目录），因 `sugarme/tokenizer` 库对最新模型的兼容性限制，移植到 Python 以获得 100% 的 HuggingFace Tokenizer 兼容性。

## 许可

MIT
