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

#
## 离线部署（网络受限环境）

如果当前机器无法访问 `huggingface.co`，可以通过以下方式手动部署模型。

### 方法一：配置 `local_path` 引用本地文件（推荐）

在另一台可联网的机器上下载 `tokenizer.json`，然后通过 SCP/U 盘等方式传输到目标机器。

对于标准格式模型（如 DeepSeek、Qwen、Mistral 等），只需下载一个文件：

```bash
# 在可联网机器上下载
wget https://huggingface.co/deepseek-ai/DeepSeek-V3/resolve/main/tokenizer.json

# 传到目标机器后，通过 local_path 指定
token-counter --text "你好" --models "deepseek-v3@/data/tokenizer.json"
```

或写入配置文件：

```json
{
  "models": [
    { "name": "deepseek-v3", "local_path": "/data/tokenizer.json" }
  ]
}
```

对于 TikToken 格式模型（如 Kimi 系列），需要下载两个文件：

```bash
# 下载 tiktoken.model + tokenizer_config.json
wget https://huggingface.co/moonshotai/Kimi-K2.5/resolve/main/tiktoken.model
wget https://huggingface.co/moonshotai/Kimi-K2.5/resolve/main/tokenizer_config.json

# 放在同一目录下，然后引用
token-counter --text "你好" --models "kimi2.5@/data/kimi/tiktoken.model"
```

### 方法二：放入缓存目录

工具会自动检测缓存目录中的文件，避免重复下载。缓存路径为：

```
~/.cache/token-counter/models--{safe_id}/tokenizer.json
```

其中 `safe_id` 是模型 ID 将 `/` 替换为 `--`。

手动放置文件示例：

```bash
# 1. 创建缓存目录
mkdir -p ~/.cache/token-counter/models--deepseek-ai--DeepSeek-V3

# 2. 下载 tokenizer.json 并放入
wget -O ~/.cache/token-counter/models--deepseek-ai--DeepSeek-V3/tokenizer.json \
  https://huggingface.co/deepseek-ai/DeepSeek-V3/resolve/main/tokenizer.json

# 3. 直接运行（自动命中缓存）
token-counter --text "Hello"
```

TikToken 模型缓存目录结构：

```
~/.cache/token-counter/models--moonshotai--Kimi-K2.5/
├── tiktoken.model           # 需要手动下载
└── tokenizer_config.json    # 需要手动下载
```

### 方法三：使用镜像站

如果只是网络不通但能访问镜像站，设置环境变量即可：

```bash
export HF_ENDPOINT=https://hf-mirror.com
token-counter --text "你好"
```

### 方法四：组合使用代理

```bash
# 通过代理转发请求
token-counter --text "Hello" --proxy http://your-proxy:7890
```

## 配置文件

## 配置文件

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
| `--files` | | 逗号分隔多个文件路径（对比模型在不同文件间的 token 差异） |
| `--file-ub` | | 文件路径（UB 模式：不校验文件类型，允许任何文件） |
| `--files-ub` | | 逗号分隔多个文件路径（UB 模式：不校验文件类型） |
| `--models` | `-m` | 逗号分隔模型列表（支持 `name@path`） |
| `--extra-models` | `-e` | 额外追加的模型（显示 `Ex:` 前缀，不替换默认列表） |
| `--config` | `-c` | 配置文件路径（默认 `config.json`） |
| `--output` | `-o` | 输出格式: `table` / `json` / `csv` |
| `--server-json` | | 服务端 JSON 输出（压缩、含 error 字段、全局错误捕获） |
| `--proxy` | | HTTP 代理（支持端口缩写 `7890`） |
| `--jobs` | | 并发数（默认 1） |
| `--no-color` | | 禁用彩色输出（纯文本表格） |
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


## 国际化（i18n）

提示信息支持中文和英文，通过环境变量自动识别用户语言：

| 环境变量 | 优先级 | 示例值 |
|---------|--------|--------|
| `LANGUAGE` | 最高 | `zh_CN:en` |
| `LC_ALL` | 中 | `zh_CN.UTF-8` |
| `LANG` | 最低 | `en_US.UTF-8` |

识别规则：以 `zh` 开头 → 中文，其他 → 英文。

### 翻译文件

```
src/token_counter/i18n/
├── __init__.py       # 翻译引擎
├── zh_CN.toml        # 简体中文
└── en.toml           # 英文
```

如需添加新语言，在 `i18n/` 下创建 `<locale>.toml` 文件即可，无需修改代码。

### 强制指定语言

```bash
LANG=en_US.UTF-8 token-counter --text "Hello"
```

## 供应链安全
## 供应链安全

- **`uv.lock`** 锁定所有传递依赖的精确版本和 SHA256 哈希
- **仅 PyPI 官方源**（`--index-url https://pypi.org/simple`）
- **最小依赖**原则，仅 `tokenizers` + `rich` 两个直接依赖
- 建议 CI 中集成 `pip-audit` 扫描已知漏洞

## 从 Go 版本迁移

此项目最初为 Go 实现（见 `internal/` 目录），因 `sugarme/tokenizer` 库对最新模型的兼容性限制，移植到 Python 以获得 100% 的 HuggingFace Tokenizer 兼容性。

## 许可

MIT
