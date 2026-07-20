# MiMo Usage Agent

自动抓取[小米 MiMo 平台](https://platform.xiaomimimo.com) Token Plan 用量数据并定时推送到指定服务的常驻 agent。

首次启动时通过 noVNC 网页手动登录小米账号，登录成功后自动切换为无头模式持续抓取数据。登录态持久化到本地 profile，后续重启无需再次登录（除非会话过期）。

## 工作原理

```
容器启动
  ├─ noVNC + Xvfb + x11vnc 常驻（提供虚拟桌面 + 网页 VNC）
  └─ 智能流程：
       1. 以可见（headed）浏览器访问 MiMo 平台
       2. 若本地已有有效 cookie  → 跳过登录，直接进入第 4 步
       3. 若无 cookie / 会话过期 → 保持浏览器开启，在 noVNC 等待用户手动登录
            （检测到 URL 跳转至 /console 即视为登录成功，等待 cookie 落盘）
       4. 关闭可见浏览器，以无头（headless）模式重新启动（读同一份 profile）
       5. 进入循环：每隔 N 秒抓取一次用量数据并推送，定期检查会话存活
```

可见浏览器与无头浏览器共享同一个持久化 profile（`./profile`），因此手动登录写入的 cookie 可被无头模式直接复用。

## 拉取镜像

镜像支持 `linux/amd64` 与 `linux/arm64` 双架构，托管在 GitHub Container Registry：

```bash
# 最新版（跟随最新 tag）
docker pull ghcr.io/flintylemming/mimo-usage-agent:latest

# 指定版本
docker pull ghcr.io/flintylemming/mimo-usage-agent:1.0.0
```

> 首次使用前请确认 GHCR 上的包可见性。若设为 private，拉取前需先登录：
> ```bash
> echo $GITHUB_TOKEN | docker login ghcr.io -u FlintyLemming --password-stdin
> ```

## 使用方式

### 方式一：Docker Compose（推荐）

创建 `compose.yaml`：

```yaml
services:
  mimo-agent:
    image: ghcr.io/flintylemming/mimo-usage-agent:latest
    # 若需自行构建：build: .
    ports:
      - "6080:6080"
    volumes:
      - ./profile:/app/profile      # 持久化登录态，务必挂载
    shm_size: '2gb'
    environment:
      - PUSH_TARGET_URL=http://ai-plan-insight:8000   # ai-plan-insight 服务地址（不含路径）
      - PUSH_INSTANCE_ID=mimo                          # config.v2.json 中注册的实例 id
      - PUSH_AUTH_SECRET=your-secret-token             # 与 config.v2.json 的 push_auth_secret 一致
      - FETCH_INTERVAL=30          # 抓取间隔（秒）
      - SESSION_REFRESH_INTERVAL=10800  # 会话检查间隔（秒）
      - LOG_LEVEL=INFO
    restart: unless-stopped
```

启动：

```bash
docker compose up -d
```

### 方式二：docker run

```bash
docker run -d \
  --name mimo-agent \
  -p 6080:6080 \
  -v "$PWD/profile:/app/profile" \
  --shm-size 2gb \
  -e PUSH_TARGET_URL=http://your-server:8000 \
  -e PUSH_INSTANCE_ID=mimo \
  -e PUSH_AUTH_SECRET=your-secret-token \
  -e FETCH_INTERVAL=30 \
  --restart unless-stopped \
  ghcr.io/flintylemming/mimo-usage-agent:latest
```

## 首次登录

容器启动后，agent 会以可见浏览器打开 MiMo 平台。首次使用（无登录态）时需要手动登录：

1. **打开 noVNC 网页**：

   ```
   http://localhost:6080/vnc.html
   ```

2. 在虚拟桌面里的浏览器上**手动登录小米账号**。

3. 登录成功后（页面跳转到 `/console`），agent 会：
   - 自动检测到登录
   - 等待 cookie 写入 profile
   - 关闭可见浏览器
   - 切换为无头模式，开始抓取并推送数据

之后查看日志确认运行状态：

```bash
docker compose logs -f mimo-agent
```

看到如下输出即表示已进入正常抓取循环：

```
Login detected (url=https://platform.xiaomimimo.com/console/...)
Session cookies detected: ['api-platform_serviceToken', ...]
Browser stopped
Agent started — fetch every 30s, session refresh every 10800s
Captured usage data
Captured detail data
```

> 之后的容器重启会复用 `./profile` 中的 cookie，无需再次登录。若会话过期，agent 会自动检测并重新进入等待登录状态。

## 配置项

通过环境变量配置（见 `config.py`）。数据通过 **ai-plan-insight v2 推送接口** 上报：`POST {PUSH_TARGET_URL}/api/push/v2/{PUSH_INSTANCE_ID}`，并在请求头携带 `Authorization: Bearer {PUSH_AUTH_SECRET}`。

> **前置条件**：目标 ai-plan-insight 服务需启用 v2，并在其 `config.v2.json` 中注册一个 `type=mimo_token_plan`、`mode=push` 的实例，实例 id 与 `PUSH_INSTANCE_ID` 一致，`push_auth_secret` 与 `PUSH_AUTH_SECRET` 一致。示例：
>
> ```json
> {
>   "providers": {
>     "mimo": { "type": "mimo_token_plan", "mode": "push", "label": "主账号", "order": 30 }
>   },
>   "push_auth_secret": "your-secret-token",
>   "enforce_push_auth": true
> }
> ```

| 环境变量 | 默认值 | 说明 |
|---------|--------|------|
| `PUSH_TARGET_URL` | `http://ai-plan-insight:8000` | ai-plan-insight 服务地址（scheme+host+port，**不含路径**） |
| `PUSH_INSTANCE_ID` | `mimo` | v2 实例 id，需与 `config.v2.json` 中注册的 `mimo_token_plan` push 实例一致 |
| `PUSH_AUTH_SECRET` | _(空)_ | v2 推送鉴权 token，需与 `config.v2.json` 的 `push_auth_secret` 一致（启用 `enforce_push_auth` 时必填） |
| `FETCH_INTERVAL` | `30` | 抓取数据的间隔（秒） |
| `SESSION_REFRESH_INTERVAL` | `10800` | 检查会话存活的间隔（秒，默认 3 小时） |
| `LOG_LEVEL` | `INFO` | 日志级别（`DEBUG`/`INFO`/`WARNING`/`ERROR`） |

## CLI 参数

容器默认运行智能模式（自动判断登录态）。如需强制重新登录，可手动指定：

```bash
# 智能模式（默认）：有 cookie 则直接运行，无则等待登录
docker compose exec mimo-agent python -m mimo_agent

# 强制重新登录（登录后退出）
docker compose exec mimo-agent python -m mimo_agent --setup
```

## 发布新版本（维护者）

镜像通过打 tag 触发构建。流程：

1. 更新代码，提交并推送到 `main`。
2. 打版本 tag 并推送：

   ```bash
   git tag v1.0.0
   git push origin v1.0.0
   ```

3. GitHub Actions 自动构建 `amd64` + `arm64` 镜像并推送到 GHCR，同时生成以下镜像 tag：
   - `1.0.0`（完整版本号）
   - `1.0`（主次版本号）
   - `1`（主版本号）
   - `latest`

## 开发

```bash
# 安装依赖
pip install -e .

# 运行测试（需先安装 pytest、pytest-asyncio）
pip install pytest pytest-asyncio
pytest

# 本地构建镜像
docker build -t mimo-agent .
```

## License

MIT
