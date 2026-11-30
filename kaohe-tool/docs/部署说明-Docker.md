# Docker 部署说明 · 物控计划平台 2.1.2

目标：把网页版放到内网服务器上，同事用 `http://<服务器IP>:8082/` 访问。

镜像内跑的是 `python app/main.py --host 0.0.0.0 --port 8760`，
宿主机把端口映射到容器 8760（默认 8082，可用 `KAOHE_PORT` 改）；
源表与产物通过 `./data` 挂载持久化。

---

## 1. 目标机要求

| 项 | 要求 |
|---|---|
| 系统 | Linux x86_64（amd64） |
| Docker | 20.10+，推荐装 Compose v2（命令是 `docker compose`） |
| 资源 | 1 核 2GB 足够；MES 文件约 24MB，单次生成峰值内存 < 500MB |
| 网络 | 内网；宿主机防火墙放行实际映射的端口 |
| Excel | **不需要**（容器里没有 Excel，公式缓存为空，用 Excel 打开自动重算） |
| 镜像基础 | Debian + Python 3 + openpyxl（apt 安装） |

> 如果目标机是 ARM（鲲鹏等），不要用这里导出的 amd64 镜像，需在 ARM 机器上重新 `docker build`。

## 2. 在线构建（目标机能访问 PyPI）

```bash
cd 源码
docker compose up -d --build

docker compose ps           # STATUS 应为 Up (healthy)
docker compose logs -f      # 看到“监听地址：0.0.0.0:8760”即可
```

访问：

```
http://<服务器IP>:8082/
```

- 端口不想改文件就用环境变量：`KAOHE_PORT=8084 docker compose up -d --build`，
  然后访问 `http://<服务器IP>:8084/`。
- **目标机上已有别的同名栈**（例如现网项目名 `kaohe`）时，加 `-p` 用独立项目名，
  避免再起一个容器、抢同一个端口：

  ```bash
  KAOHE_PORT=8084 docker compose -p kaohe up -d --build
  ```

- 首次启动会自动创建 `./data/inbox`、`./data/output`、`./data/state`。

## 3. 数据与备份

```
源码/data/inbox/     源表
源码/data/output/    产物（月计划/欠料等分子目录）
源码/data/state/     跨天状态目录（当前无页面写入，保留给后续引擎）
源码/data/runs.jsonl 运行记录（最多 500 条）
源码/data/config.json 上次选的目录
```

`./data` 挂到容器 `/app/data`，重建/升级容器不会丢数据。

备份：

```bash
tar czf kaohe-data-$(date +%F).tar.gz data
```

恢复：`docker compose down` → 解开覆盖 `data/` → `docker compose up -d`。

> 用 PowerShell 打的 zip 条目分隔符是反斜杠，Linux `unzip` 可能解成扁平文件名；
> 跨系统备份建议用 `tar`。

## 4. 更新版本

保留 `data/`，替换代码后重建：

```bash
docker compose up -d --build
```

或者只更新镜像：

```bash
docker build -t kaohe-tool:2.1.2 .
KAOHE_PORT=8084 docker compose -p kaohe up -d
```

升级后先看健康检查，版本号必须是新版本：

```bash
curl -s http://127.0.0.1:8084/api/health
# {"ok":true,"name":"物控计划平台","version":"2.1.2",...}
```

### 4.1 2.1.1 的离线增量构建（GZINFO 现网，2026-11-30）

现网机没有外网，`FROM debian:latest` 拉不到基础镜像，所以 2.1.1 是用现网 2.1.0 镜像作基座、
只覆盖 `app/` 构建的（`Dockerfile.2.1.0-base`）：

```bash
docker build --provenance=false --sbom=false -f Dockerfile.2.1.0-base -t kaohe-tool:2.1.1 ./源码
# 再 docker compose up -d --force-recreate（compose.yaml 的 image 已改为 kaohe-tool:2.1.1）
curl -s http://127.0.0.1:8084/api/health      # 期望 version=2.1.1
```

- **回滚**：`image:` 改回 `kaohe-tool:2.1.0` → `docker compose up -d --force-recreate`；
  `data/` 格式兼容，不需要恢复数据。2.1.0 镜像保留即可。
- **正式交付**（能联网的构建机）仍按 §5 用官方 `Dockerfile`（`FROM debian`）重建；
  两条路径的产物要用同一份 `tests/` 与同一份真实四源各跑一遍再对账。

### 4.2 2.1.2 的离线增量构建（GZINFO 现网，2026-11-30 12:38）

同一天第二次增量：以现网 2.1.1 镜像作基座、只覆盖 `app/`（回传包带 `Dockerfile.2.1.1-base`）：

```bash
docker build --provenance=false --sbom=false -f Dockerfile.2.1.1-base -t kaohe-tool:2.1.2 ./源码
# compose.yaml 的 image 已改为 kaohe-tool:2.1.2
docker compose up -d --force-recreate
curl -s http://127.0.0.1:8084/api/health      # 期望 version=2.1.2
curl -s 'http://127.0.0.1:8084/api/uploads?limit=5'   # 上传审计可用
```

- **回滚**：`image:` 改回 `kaohe-tool:2.1.1` → `docker compose up -d --force-recreate`；
  `data/` 格式兼容（新增的 `uploads.jsonl` 只是多一个文件），不需要恢复数据。
- 切 2.1.2 前建议先 `zip`/`tar` 一份 `data/`（现网即 `backup\deploy_20261130\data.before-2.1.2.zip`）。

## 5. 离线部署（内网常用）

在一台能联网、架构一致（linux/amd64）的机器上：

```bash
docker build -t kaohe-tool:2.1.2 .
docker save kaohe-tool:2.1.2 -o kaohe-tool-2.1.2.tar
sha256sum kaohe-tool-2.1.2.tar > kaohe-tool-2.1.2.tar.sha256   # 只写哈希，别拼中文文件名
gzip -9 kaohe-tool-2.1.2.tar          # 可选，体积大约减半
```

> 校验文件只放「哈希」或「哈希 + 纯 ASCII 文件名」：早期版本把中文 tar 名写进
> `.sha256`，跨系统编码丢失后变成 `??????-2.0.0.tar`，`sha256sum -c` 必然失败。
> 目标机上用 `sha256sum kaohe-tool-2.1.2.tar` 与文件内容人工比对即可。

把 `kaohe-tool-2.1.2.tar.gz` 拷到目标机：

```bash
gunzip kaohe-tool-2.1.2.tar.gz
docker load -i kaohe-tool-2.1.2.tar

mkdir -p /opt/kaohe/data
docker run -d --name kaohe-tool --restart unless-stopped \
  -p 8084:8760 \
  -v /opt/kaohe/data:/app/data \
  -e TZ=Asia/Shanghai \
  --log-driver json-file --log-opt max-size=50m --log-opt max-file=5 \
  kaohe-tool:2.1.2
```

访问 `http://<服务器IP>:8084/`。

用 Compose 的话，把 `compose.offline.yaml` 和 `data/` 放到同一目录：

```bash
KAOHE_PORT=8084 docker compose -p kaohe -f compose.offline.yaml up -d
```

## 6. 日志

2.0.1 起每条请求一行访问日志（INFO，带客户端 IP；只记路径不记查询串），
4xx=WARNING、5xx=ERROR。日志量比 2.0.0 大，必须配轮转：

```bash
docker compose logs --timestamps --since 24h
docker inspect --format '{{.HostConfig.LogConfig}}' kaohe-kaohe-1
```

`compose.yaml` / `compose.offline.yaml` 已内置：

```yaml
logging:
  driver: json-file
  options:
    max-size: "50m"
    max-file: "5"
```

宿主机自己维护的 compose（不是本仓库这份）也要补上同样的两行，否则 json-file 无上限。
旧容器被 `--force-recreate` 删掉后 stdout 日志不可追溯，需要留存就把日志同时发到
外部收集器，或加一层 Nginx 记 access log。

## 7. 放在 Nginx 后面（可选）

如果已经有 Nginx 做统一入口，反代到 `127.0.0.1:8082`。三个参数必须给足：

```nginx
location /kaohe/ {
    proxy_pass http://127.0.0.1:8082/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;

    client_max_body_size 512m;      # MES 约 24MB，留余量
    proxy_read_timeout 1800s;       # 生成要 1–3 分钟，默认 60s 会断
    proxy_send_timeout 1800s;
}
```

> 生成是同步请求：Nginx 默认 `proxy_read_timeout 60s` 会在生成完成前断开，
> 页面会显示网络错误；把超时调到 1800s。直连端口没有这个问题。

## 8. 安全边界

- **没有登录**，这是有意的（内网工具）。不要把端口映射到公网。
- 只想本机访问：`ports: "127.0.0.1:8082:8760"`，再在前面放 Nginx/网关。
- 需要限制来源 IP 时，用云安全组或 firewalld，不要改应用代码。

## 9. 排障

| 现象 | 处理 |
|---|---|
| `port is already allocated` | 用 `KAOHE_PORT=8083` 换端口，或 `ss -lntp` 看谁占了 |
| 容器一直 unhealthy | `docker logs kaohe-tool`；确认 8760 未被改 |
| 上传报 permission denied | 容器以 root 写 `./data`，宿主机确认目录可写；必要时 `chmod -R 777 data`（内网临时） |
| 页面 404 | 确认镜像构建上下文包含 `app/web`；不要只拷 `app/*.py` |
| 生成到一半报网络错误 | 前面有 Nginx 且超时太短，见第 7 节 |
| 时间差 8 小时 | 容器 `TZ=Asia/Shanghai`；镜像已装 tzdata |
| 生成的表打开后公式空白 | 容器无 Excel，属正常；用 Excel 打开会自动重算，或在 Windows 本机运行并勾选重算 |
| 中文文件名 | 接口与 zip 都是 UTF-8；终端显示乱码不影响文件 |
| 页面一直显示「服务未连接」 | 2.0.1 会按 5/10/20/40/60 秒自动重连；仍失败就看 `docker logs` 是否在重启 |

## 10. 运行时目录

```
/app/
  app/                 代码（只读）
  data/                挂载点
    inbox/             源表
    output/            产物
    state/             跨天状态（当前无页面写入）
    runs.jsonl         运行记录
    config.json        上次目录
```

容器内没有 `启动.bat`、`tests/`、`docs/`，这些不参与运行。

## 日欠料看板与 Node.js（2.1.0）

镜像已安装 `nodejs`，供看板同步引擎离线执行看板自带的 `xlsx.js` + `parseWorkbook`。

如果自己改 Dockerfile 删掉了 nodejs：看板页会明确报「服务器未安装 Node.js」，
不会静默出旧看板；此时仍可在看板页里用看板自带的「导入」按钮，选欠料表在浏览器内解析
（不需要 Node，但数据只在本机浏览器里，不落产物 HTML）。
