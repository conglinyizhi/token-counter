# token-counter 架构文档（Python 版）

> 面向维护者，说明整体架构、模块职责及核心设计决策。

---

## 一、项目定位

CLI 工具，输入一段文本，输出它在多种 Hugging Face 模型分词器下分别占多少 token。支持自动下载、代理、并发、缓存管理。

## 二、目录结构

```
token-counter/
├── pyproject.toml                  # 项目元数据 + 依赖声明
├── uv.lock                         # 依赖锁定（UV 生成）
├── src/
│   └── token_counter/
│       ├── __init__.py             # 版本号
│       ├── __main__.py             # python -m token_counter 入口
│       ├── cli.py                  # CLI 参数解析 + 主流程编排
│       ├── config.py               # 配置管理（JSON）
│       ├── counter.py              # 核心引擎（下载、缓存、计数）
│       ├── output.py               # 输出格式化（表格/JSON/CSV）
│       ├── utils.py                # 工具函数（代理、HTTP、缓存）
│       └── models.py               # 数据类
├── internal/                       # （历史遗留）Go 版源码，仅作参考
├── config.json                     # 用户配置文件
├── go.mod / go.sum                 # （历史遗留）Go 依赖
├── ARCHITECTURE.md                 # 本文档
├── agents.md                       # AI 代理操作指南
└── README.md                       # 用户文档
```

## 三、模块职责

### 3.1 `cli.py` — CLI 层

**职责**：所有用户交互。

| 函数 | 职责 |
|------|------|
| `build_parser()` | 构建 argparse 参数树（分组清晰） |
| `main()` | 主流程：参数分发 → 输入获取 → 模型解析 → 计数 → 输出 |
| `_get_input()` | 三源输入：`--text` > `--file` > stdin 管道 |

**执行流程**：

```
用户输入
  │
  ▼
build_parser() → argparse 解析
  │
  ├── --version       → 打印版本并退出
  ├── --init          → 生成 config.json 并退出
  ├── --clean-cache   → 清理缓存并退出
  ├── --list-cache    → 列出缓存内容并退出
  ├── --cache-info    → 显示缓存统计并退出
  ├── --list-models   → 列出配置模型并退出
  │
  └── 正常计数
       │
       ├─ 获取输入文本 (text / file / stdin)
       ├─ 解析模型列表 (--models > config.json > 内置默认)
       ├─ 创建 TokenCounter → 设置代理/并发
       ├─ count_all() → 遍历/并发计数
       ├─ sort_results() → 排序
       └─ print_table/json/csv() → 输出
```

### 3.2 `config.py` — 配置层

| 函数 | 说明 |
|------|------|
| `load(path)` | 加载 JSON 配置，返回 `(models, error)` 元组 |
| `save_default(path)` | 生成含 10 个默认模型的配置 |
| `default_models()` | 返回内置的 10 个模型列表 |

**模型配置三层级**：`local_path`（最高） > `hf_id` > `name`

### 3.3 `counter.py` — 核心引擎

**类**：`TokenCounter`

| 方法 | 职责 |
|------|------|
| `resolve_tokenizer_path(entry)` | 返回 tokenizer.json 本地路径（本地 > 缓存 > 下载） |
| `count_token(entry, text)` | 单个模型计数（捕获所有异常） |
| `count_all(models, text)` | 多模型计数（支持并发） |
| `clean_cache()` | 清理缓存目录 |
| `list_cache()` | 列出缓存模型及大小 |
| `cache_info()` | 缓存统计信息 |

**数据流**：

```
count_all()
  │
  ├─ 去重模型列表
  ├─ 并发/串行执行 count_token()
  │    │
  │    ├─ resolve_tokenizer_path()
  │    │   ├─ local_path → 直接返回
  │    │   ├─ 缓存命中 → 返回缓存路径
  │    │   └─ 缓存未命中 → download_file_with_retry() → 下载并缓存
  │    │
  │    └─ Tokenizer.from_file() → enc.encode() → Result
  │
  └─ 收集所有 Result
```

**并发**：通过 `ThreadPoolExecutor` 实现，`--jobs` 参数控制并发数。

### 3.4 `output.py` — 输出格式化

| 函数 | 说明 |
|------|------|
| `print_table()` | Rich 表格（排名、统计、差异百分比、错误详情） |
| `print_json()` | JSON 输出 |
| `print_csv()` | CSV 输出 |

### 3.5 `utils.py` — 工具函数

| 函数 | 说明 |
|------|------|
| `resolve_proxy_candidates()` | 代理语法糖：纯数字端口 → 127.0.0.1 + localhost |
| `download_file()` | 单代理 HTTP 下载（30 秒超时，不验证 SSL） |
| `download_file_with_retry()` | 多代理按顺序重试 |
| `get_cache_dir()` / `tokenizer_cache_path()` | 缓存路径计算 |
| `get_endpoint()` | 镜像站支持（HF_ENDPOINT） |

### 3.6 `models.py` — 数据类

| 类 | 字段 |
|----|------|
| `ModelEntry` | `name`, `hf_id`, `local_path` |
| `Result` | `model_name`, `token_count`, `tokens`, `error` |
| `Stats` | `min_count`, `max_count`, `avg_count`, `total_models`, `error_count` |

## 四、核心设计决策

### 4.1 为什么从 Go 移植到 Python

| 原因 | 说明 |
|------|------|
| **Tokenizer 兼容性** | Go 版 `sugarme/tokenizer` 不支持 `(?!` 等 Perl 语法正则，新模型（DeepSeek-V3、Gemma-2）无法使用 |
| **生态优势** | Python 的 `tokenizers` 是 HuggingFace 官方 Rust 实现，100% 兼容所有 HF 模型 |
| **维护成本** | 双后端（Go + Python fallback）增加了复杂度，单一 Python 后端更简洁 |

### 4.2 为什么用 UV 而不是 pip/poetry

- **PEP 668 兼容**：UV 自动处理系统 Python 保护机制
- **速度快**：Rust 实现，比 pip 快 10-100 倍
- **锁定文件**：`uv.lock` 自动生成，包含精确版本和哈希值
- **简单**：无需额外配置，`uv sync` 一站式完成

### 4.3 供应链安全策略

| 措施 | 说明 |
|------|------|
| **最小依赖** | 仅 `tokenizers` + `rich` 两个直接依赖 |
| **uv.lock 锁定** | 所有传递依赖的版本和 SHA256 哈希锁定 |
| **官方源** | 仅从 `https://pypi.org/simple` 安装 |
| **可选审计** | CI 中可集成 `pip-audit` 扫描已知漏洞 |

### 4.4 代理语法糖

用户输入 `--proxy 7890` 时：
1. `resolve_proxy_candidates("7890")` → `["http://127.0.0.1:7890", "http://localhost:7890"]`
2. `download_file_with_retry()` 按顺序尝试
3. 全部失败时抛出聚合错误

### 4.5 缓存策略

- 缓存位置：`~/.cache/token-counter/models--{author}--{name}/tokenizer.json`
- 首次下载后永久缓存，除非 `--clean-cache`
- 支持查看缓存内容（`--list-cache`）和统计（`--cache-info`）

## 五、扩展指南

### 添加新模型

编辑 `config.json`：

```json
{ "name": "my-model", "hf_id": "author/model-name" }
```

或使用 `--models` 参数临时指定。

### 添加新的输出格式

1. 在 `output.py` 中添加 `print_xxx()` 函数
2. 在 `cli.py` 的 `build_parser()` 中的 `--output` choices 中添加格式名
3. 在 `main()` 的 `switch` 中添加调用分支

### 更换默认模型列表

修改 `config.py` 中的 `DEFAULT_MODELS` 常量和 `save_default()` 函数。

## 六、与 Go 版对比

| 维度 | Go 版 | Python 版 |
|------|-------|-----------|
| 核心依赖 | `sugarme/tokenizer` | `tokenizers`（HF 官方） |
| 兼容性 | 仅经典模型 | 所有 HF 模型 |
| 依赖数 | 6 个 Go 包 | 2 个 Python 包 |
| 并发 | 串行 | `--jobs` 多线程 |
| 缓存管理 | `--clean-cache` | + `--list-cache` + `--cache-info` |
| 供应链安全 | go.sum | uv.lock（哈希锁定） |
| 安装 | 编译二进制 | `uv sync` |

## 七、已知限制

| 限制 | 说明 |
|------|------|
| 需要 Python 3.10+ | 系统可能自带旧版本 Python |
| 首次运行时需 `uv sync` | 安装依赖（约 30 秒） |
| 大模型 tokenizer.json 较大 | 部分模型文件 > 10MB，有缓存机制 |
| 部分模型需 HF 登录（401） | 建议使用 `local_path` 绕过 |
