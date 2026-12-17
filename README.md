# A-Share Quant Monitor（A 股多指标实时监控与分级推送系统）

轻量级、高可用的 A 股与 ETF 实时监控 Web 应用（Python 3.11 + FastAPI + SQLite + APScheduler + React + Tailwind CSS），专为远程海外云服务器（Oracle Cloud Ubuntu ARM64/AMD64）与 Cloudflare Tunnels 单入口暴露设计。

## 核心功能

1. **ETF 实时溢价率监控**：
   - 严格使用盘中实时参考净值（IOPV），绝不误用滞后 T-1/T-2 历史清算净值。
   - 多级防封锁容灾链路：`集思录 QDII/ETF` → `东方财富板块接口(b:MK0827/b:MK0105)` → `新浪 *_iopv & 腾讯 [78] 实时 IOPV` → `人工兜底 IOPV（自动回退并推送异常提醒）`。
2. **A 股/ETF 价格监控**：
   - 输入 6 位代码自动识别 `sh`/`sz`/`bj` 前缀与证券名称，智能推断涨破/跌破方向。
   - 触发锁定/冷却后仍持续刷新最新价与涨跌幅，方便作为实时看盘面板。
3. **股票 RSI(6) 监控**：
   - 支持日线 `1d`、60 分钟 `60m`、15 分钟 `15m`。
   - 严格对齐同花顺/通达信 Wilder 平滑法 (`alpha=1/6`)，盘中自动将最新成交价动态对齐拼接至当前未收盘 K 线。
4. **MagicPush 三通道独立推送**：
   - 支持在系统设置中为 ETF 溢价、A 股价格、RSI(6) 分别配置独立 Token、开关与测试推送按钮。
   - 自动清洗 4 字节 Emoji 表情字符，杜绝服务端 MySQL utf8mb3 报错 `HTTP 400`。

---

## 甲骨文云（Oracle Cloud Ubuntu ARM64/AMD64）+ Cloudflare Tunnels 部署指南

### 1. 准备环境与配置文件

```bash
# 1) 克隆或上传项目至服务器目录，例如 /opt/a-share-quant-monitor
cd /opt/a-share-quant-monitor

# 2) 生成生产环境变量并修改强密码与随机密钥
cp .env.example .env
nano .env
```

务必在 `.env` 中修改：
- `ADMIN_PASSWORD`：网页登录管理密码
- `JWT_SECRET`：随机长字符串（可使用 `openssl rand -hex 32` 生成）
- `CUSTOM_PROXY`：默认留空即可，程序会自动清空系统残留代理环境变量以防 `ProxyError`

### 2. Docker Compose 一键构建与开机自启

```bash
# 创建持久化数据目录
mkdir -p ./data

# 构建并后台启动（自动兼容 ARM64 与 AMD64）
docker compose up -d --build

# 查看运行状态与日志
docker compose ps
docker compose logs -f --tail=100
```

> `docker-compose.yml` 已配置 `restart: unless-stopped`，确保 Docker 服务开机自启即可在服务器重启后自动恢复容器：
```bash
sudo systemctl enable docker
```

验证本机服务健康检查：
```bash
curl -fsS http://127.0.0.1:8000/health
```

### 3. 配置 Cloudflare Tunnels（cloudflared）暴露公网

**方式 A：Zero Trust 控制台（推荐，无需开放服务器入站端口）**
1. 在宿主机安装 `cloudflared`（Ubuntu ARM64/AMD64 通用步骤）：
   ```bash
   curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg | sudo tee /usr/share/keyrings/cloudflare-main.gpg >/dev/null
   echo "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/cloudflared.list
   sudo apt-get update && sudo apt-get install -y cloudflared
   ```
2. 登录 Cloudflare Zero Trust 控制台 → **Networks** → **Tunnels** → **Create a tunnel** → 选择 `Cloudflared`。
3. 复制控制台生成的安装服务命令并在甲骨文服务器执行（自动注册 systemd 开机自启）：
   ```bash
   sudo cloudflared service install <YOUR_TUNNEL_TOKEN>
   sudo systemctl enable --now cloudflared
   ```
4. 在 Tunnel 的 **Public Hostname** 添加路由：
   - Subdomain / Domain：例如 `quant.yourdomain.com`
   - Service Type：`HTTP`
   - URL：`127.0.0.1:8000`
5. 保存后即可通过 `https://quant.yourdomain.com` 安全访问，且无需在 Oracle Cloud 安全列表或防火墙开放 `8000` 端口。

---

## 本地测试与开发

```bash
# 后端单元测试（离线确定性测试）
cd backend
pytest -m "not live"

# 含实盘外部数据源连通性测试
pytest
```
