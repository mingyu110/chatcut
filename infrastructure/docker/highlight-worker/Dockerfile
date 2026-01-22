# Highlight Worker Dockerfile
# 用于在 AWS Fargate 上运行视频高光分析服务

FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 安装系统依赖（包括 ffmpeg 用于视频转码）
RUN apt-get update && apt-get install -y --no-install-recommends \
    procps \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY requirements.txt .

# 安装 Python 依赖
RUN pip install --no-cache-dir -r requirements.txt

# 复制源代码
COPY src/ ./src/

# 设置 Python 路径
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# 健康检查 - 检查进程是否存活
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD pgrep -f "highlight_worker" || exit 1

# 运行 worker
CMD ["python", "-m", "src.workers.highlight_worker"]
