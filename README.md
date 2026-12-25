# Weidianbao AI Agent

基于 FastAPI 和 OpenAI Python SDK 的轻量级 DeepSeek 对话服务。当前支持单轮文本对话。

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

已有的进程环境变量优先于 `.env` 中的同名设置。应用从环境变量读取 Key。

```powershell
uvicorn app.main:app --reload
```

打开 http://127.0.0.1:8000/docs 查看交互式接口文档。

## API

### GET /health

返回 `{"status":"ok"}`，表示 FastAPI 进程可响应。该接口不调用模型。

### POST /api/chat

请求体包含 `message`，长度为 1 至 8000 个字符。成功时返回 `reply`。

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat `
  -ContentType "application/json" -Body '{"message":"你好，请介绍一下你自己。"}'
```

模型请求使用 30 秒网络超时，SDK 自动重试已关闭。超时适用于网络操作阶段，整个请求的耗时可能超过 30 秒。

## 常见错误

| HTTP 状态 | 含义与排查 |
| --- | --- |
| 422 | 检查请求体和消息长度。 |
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
tests/            自动化测试
requirements.txt  Python 依赖
```
