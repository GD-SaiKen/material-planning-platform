# 物控计划平台 · 网页版镜像
#
#   docker build -t kaohe-tool:2.1.0 .
#   docker compose up -d
#
# 基础镜像用 Debian（apt 提供 Python 3 + openpyxl），
# 这样在只装了 Docker、无法访问 Docker Hub Python 镜像的环境里也能构建。
# 容器内只跑 Python 服务；源表与产物通过 /app/data 挂载到宿主机。
# nodejs 只给「日欠料看板」的离线同步引擎用（xlsx.js + parseWorkbook）。

FROM debian:latest

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Shanghai

# python3 / python3-openpyxl / tzdata：运行与时间显示所需
# nodejs：日欠料看板同步（vendor/parse_offline.js）
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 \
        python3-openpyxl \
        nodejs \
        tzdata \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime \
    && echo $TZ > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY app ./app

# 挂载点；没有挂载时容器内也能落盘（重启即丢，不推荐）
RUN mkdir -p /app/data/inbox /app/data/output

EXPOSE 8760

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8760/api/health', timeout=3)"

CMD ["python3", "app/main.py", "--host", "0.0.0.0", "--port", "8760", "--no-browser"]
