# Weidianbao AI Agent

基于 FastAPI 和 OpenAI Python SDK 的轻量级 DeepSeek 对话服务。支持 SQLite 持久化的多轮文本会话和模型工具调用。

## 本地启动

使用 Python 3.11 或更新版本。在项目根目录创建并激活虚拟环境，然后安装依赖。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

macOS 和 Linux 可使用 `source .venv/bin/activate` 激活环境。

将 `.env.example` 复制为本地 `.env`，填写以下配置。也可以直接通过进程环境变量提供配置。

| 变量 | 说明 |
| --- | --- |
| `AI_API_KEY` | 在本地配置 DeepSeek API Key |
| `AI_BASE_URL` | 默认值为 `https://api.deepseek.com` |
| `AI_MODEL` | 默认值为 `deepseek-flash` |
| `WEIDIANBAO_DB_PATH` | 可选的 SQLite 文件路径，默认使用项目下的 `data/weidianbao.sqlite3` |
| `WEIDIANBAO_ENABLED_TOOLS` | 发送给模型的工具描述，使用逗号分隔工具名，默认 `get_current_time,calculator,unit_converter` |

已有的进程环境变量优先于 `.env` 中的同名设置。应用从环境变量读取 Key。

```powershell
uvicorn app.main:app --reload
```

打开 http://127.0.0.1:8000/docs 查看交互式接口文档。

## API

### GET /health

返回 `{"status":"ok"}`，表示 FastAPI 进程可响应。该接口不调用模型。

### POST /api/chat

请求体包含 `message`，长度为 1 至 8000 个字符。可选的 `session_id` 为 UUID。省略它会创建新会话，成功时返回 `reply` 和 `session_id`。原来只有 `message` 的请求仍可使用。

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat `
  -ContentType "application/json" -Body '{"message":"你好，请介绍一下你自己。"}'
```

后续请求传入上一次返回的 `session_id`。例如在 PowerShell 中保存第一次的返回值并继续对话。

```powershell
$first = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat `
  -ContentType "application/json" -Body '{"message":"我叫小明。"}'
$body = @{ message = "我叫什么？"; session_id = $first.session_id } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat `
  -ContentType "application/json" -Body $body
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/sessions/$($first.session_id)/messages"
```

### GET /api/sessions/{session_id}/messages

返回 `session_id` 和按保存顺序排列的 `messages`。每条消息包含 `session_id`、`role`、`content` 和带时区的 `created_at`。角色为 `user` 或 `assistant`。

每次请求仅加载指定会话的历史并传给模型。成功完成的用户消息和模型回复会一起保存；失败的轮次不会写入。多个请求同时更新同一会话时，如果历史已变化，后完成的请求返回 409，可重新发送。

会话按 UUID 区分。目前接口没有用户身份与会话归属机制，持有会话 ID 的调用方可以查询该会话。

模型请求使用 30 秒网络超时，SDK 自动重试已关闭。超时适用于网络操作阶段，整个请求的耗时可能超过 30 秒。

### 工具调用

聊天接口会将已注册工具的名称、描述和参数 Schema 发送给模型。模型可直接回答，也可请求工具。服务校验参数、执行工具，并将结果交回模型生成最终回复。调用方仍使用 `POST /api/chat`，无需单独调用工具接口。

| 工具 | 参数 | 功能 |
| --- | --- | --- |
| `get_current_time` | `{}` | 返回带时区的 UTC 时间 |
| `calculator` | `{"expression":"(2 + 3) * 4"}` | 计算加、减、乘、除、取余和括号表达式 |
| `unit_converter` | `{"value":1,"from_unit":"mi","to_unit":"km"}` | 换算长度、重量和温度 |

例如向聊天接口发送 `{"message":"请计算 (2 + 3) * 4"}`。模型自行决定是否调用工具。

单位换算支持长度 `mm、cm、m、km、in、ft、mi`，重量 `mg、g、kg、oz、lb`，温度 `C、F、K`。例如发送 `{"message":"把 1 英里换算成公里"}`。仅支持同类别换算，温度不可低于绝对零度，输入数值须为绝对值不超过 10¹² 的有限数。

可通过 `WEIDIANBAO_ENABLED_TOOLS` 选择模型请求中附带的工具描述。例如设为 `calculator` 时只附带计算器描述。设为空值时不附带工具描述。未注册的名称会被忽略。此配置只影响模型请求中的工具描述，现有工具执行逻辑保持不变。

工具在 `app/tools.py` 注册。参数由 Pydantic 校验，计算器只处理限定的算术表达式。执行日志使用 `app.tools` 的 INFO 级别，记录工具名、结果状态和耗时。工具错误会作为结构化结果交给模型。

每轮最多处理 8 个工具调用，一次聊天最多执行 4 轮工具调用。工具调用和中间结果仅用于当前请求；SQLite 会话历史仍保存用户消息与最终回复。

## 常见错误

| HTTP 状态 | 含义与排查 |
| --- | --- |
| 422 | 检查请求体和消息长度。 |
| 404 | 会话不存在，检查返回的 `session_id`。 |
| 409 | 会话被并发更新，获取最新历史后重试。 |
| 500 | 检查 SQLite 文件路径及服务进程的读写条件。 |
| 503 | 检查服务进程是否已配置 `AI_API_KEY`。 |
| 504 | 模型请求超时，检查网络及服务状态后重试。 |
| 502 | 模型调用失败或没有返回完整文本。查看服务端日志中的异常类型、上游状态码和请求 ID。上游 402 表示余额不足，401 表示认证失败，429 表示请求速率受限。 |

## 测试

```powershell
python -m pytest -q
```

测试使用模拟模型调用，无需真实 API Key，也不会请求 DeepSeek。

## 项目结构

```text
app/main.py       FastAPI 路由和响应处理
app/agent.py      DeepSeek 模型调用
app/tools.py      工具注册、参数校验和执行
app/sessions.py   SQLite 会话和消息存储
tests/            自动化测试
requirements.txt  Python 依赖
```
