# Remotion Render Docker Image
# 用于 Fargate 渲染，不依赖 S3 存储 bundle

FROM public.ecr.aws/docker/library/node:20-slim

# 安装 Chromium 依赖和 ffmpeg
RUN apt-get update && apt-get install -y \
    chromium \
    ffmpeg \
    fonts-noto-cjk \
    fonts-noto-color-emoji \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 设置 Chromium 环境变量
ENV PUPPETEER_SKIP_CHROMIUM_DOWNLOAD=true
ENV PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
ENV REMOTION_CHROME_EXECUTABLE_PATH=/usr/bin/chromium

WORKDIR /app

# 复制 package 文件并安装依赖
COPY package*.json ./
RUN npm ci

# 复制源代码
COPY . .

# 构建 Remotion bundle
RUN npm run build

# 复制渲染脚本
COPY render.mjs ./

# 设置工作目录用于输出
RUN mkdir -p /output

# 入口点
ENTRYPOINT ["node", "render.mjs"]
