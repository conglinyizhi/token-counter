# token-counter — AI Agents 操作指南（Python 版）

> 面向 AI 编码助手，说明操作本项目时的上下文、约束和常用操作流程。

---

## 一、项目速览

```
token-counter  ——  Python CLI  ——  输入文本 → 输出多模型 token 计数
```

| 层 | 文件 | 职责 |
|----|------|------|
| CLI 入口 | `src/token_counter/cli.py` | 参数解析 + 主流程 |
| 配置管理 | `src/token_counter/config.py` | JSON 加载/保存 + 默认模型 |
| 核心引擎 | `src/token_counter/counter.py` | 下载、缓存、计数 |
| 输出渲染 | `src/token_counter/output.py` | 表格/JSON/CSV |
| 工具函数 | `src/token_counter/utils.py` | 代理、HTTP、缓存路径 |
| 数据类 | `src/token_counter/models.py` | ModelEntry, Result, Stats |

## 二、Agent 可用工具

| 工具 | 用途 | 注意 |
|------|------|------|
| `be-read` | 按行号读取文件 | 返回 `viewed_code_id`，后续替换需传入校验 |
| `be-replace` | 替换指定行范围 | `old` 参数必须与原内容完全一致 |
| `be-insert` | 在指定行后插入 | 需指定 `after_line` |
| `be-write` | 创建或覆写文件 | 新文件优先用此工具 |
| `bash` | 执行 shell 命令 | 编译、测试、运行等 |
| `grep` / `find` | 搜索 | — |

## 三、项目约束与规则

### 3.1 架构约束

1. **纯 Python CLI** — 核心逻辑在 `src/token_counter/` 下
2. **依赖最少** — 仅 `tokenizers` + `rich` 两个直接依赖
3. **配置格式** — JSON（与 Go 版兼容）
4. **模型配置三层级**：`local_path` > `hf_id` > `name`
5. **代理语法糖**：纯数字端口 → `["http://127.0.0.1:{port}", "http://localhost:{port}"]`
6. **UV 管理** — 所有依赖操作通过 `uv sync` / `uv add` / `uv lock` 完成

### 3.2 编码规范

- **Python 版本**：3.10+（推荐 3.12+）
- **缩进**：4 空格（PEP 8）
- **类型注解**：所有函数签名使用 `from __future__ import annotations`
- **导入顺序**：标准库 → 第三方包 → 内部包
- **命名**：`snake_case`（函数/变量） / `PascalCase`（类）
- **异常处理**：`count_token()` 内部捕获所有异常，返回带 `error` 字段的 `Result`

### 3.3 CLI 参数规范

所有 flag 在 `build_parser()` 中定义，分四组：

```
输入相关:    --text(-t), --file(-f), --models(-m)
控制相关:    --config(-c), --output(-o), --proxy, --jobs, --cache
动作相关:    --init, --clean-cache, --list-cache, --cache-info, --list-models(-l), --version(-v)
输出控制:    --desc, --sort-by, --show-tokens
```

### 3.4 UV 操作

```bash
uv sync              # 安装/同步依赖（等同于 pip install -r requirements.txt）
uv add <包名>        # 添加新依赖
uv lock              # 刷新锁定文件
uv run <命令>        # 在虚拟环境中运行命令
uv pip install -e .  # 可编辑模式安装
```

## 四、常见操作流程

### 4.1 添加新功能

```
1. 修改对应模块
2. uv run token-counter --help  # 验证 CLI
3. 用本地 tokenizer.json 测试功能
4. 提交代码
```

### 4.2 修复 Bug

```
1. 定位问题
   ├─ 计数不准 → counter.py count_token()
   ├─ 下载失败 → utils.py download_file_with_retry()
   ├─ 配置错误 → config.py load()
   └─ 输出异常 → output.py print_xxx()
2. 修改 → 用本地 tokenizer 测试
3. uv run token-counter ...
```

### 4.3 更新默认模型列表

修改 `config.py` 中的 `DEFAULT_MODELS` 列表和 `save_default()` 函数。

### 4.4 添加依赖

```bash
uv add <包名>          # 安装并更新 pyproject.toml + uv.lock
uv lock                # 刷新锁定文件（含哈希值）
```

## 五、测试注意事项

### 5.1 使用本地 tokenizer 测试

系统中有缓存的历史 tokenizer：

```bash
find ~/.cache/huggingface -name "tokenizer.json" 2>/dev/null | head -5
```

快速测试：

```bash
uv run token-counter --text "Hello" \
  --models "gpt2@/path/to/tokenizer.json"
```

### 5.2 网络相关测试

```bash
# 测试代理语法糖
uv run python3 -c "from token_counter.utils import resolve_proxy_candidates; print(resolve_proxy_candidates('7890'))"

# 测试镜像站
HF_ENDPOINT=https://hf-mirror.com uv run token-counter --text "Hello" --models gpt2
```

### 5.3 供应链安全检查

```bash
# 检查依赖哈希
uv lock --check

# 安装 pip-audit 扫描漏洞
uv pip install pip-audit
uv run pip-audit
```

## 六、关键文件索引

| 文件 | 核心函数/类 | 职责 |
|------|------------|------|
| `cli.py` | `main()`, `build_parser()`, `_get_input()` | CLI 入口和主流程 |
| `config.py` | `load()`, `save_default()`, `default_models()` | 配置管理 |
| `counter.py` | `TokenCounter`, `count_token()`, `count_all()` | 核心引擎 |
| `output.py` | `print_table()`, `print_json()`, `print_csv()` | 输出格式化 |
| `utils.py` | `resolve_proxy_candidates()`, `download_file_with_retry()` | 工具函数 |
| `models.py` | `ModelEntry`, `Result`, `Stats` | 数据类 |

## 七、响应风格指南

1. **先读相关文件** — 用 `be-read` 获取代码上下文
2. **说明改动范围** — 列出涉及的文件和改动点
3. **精确编辑** — 使用 `be-replace`（需传 `viewed_code_id` 和精确 `old` 内容）
4. **运行验证** — 每次改动后执行 `uv run token-counter --help` 确保不报错
5. **功能测试** — 用本地 tokenizer 文件验证核心逻辑
6. **更新文档** — 如果改动影响用户可见行为，同步更新 README / ARCHITECTURE
