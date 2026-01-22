# Remotion Lambda 技术解释文档

## 1. 是否必须使用 AWS Lambda 作为渲染计算环境？

**不是必须的**，但在当前项目架构中选择 AWS Lambda 有明确的技术原因。

### 1.1 Remotion 支持的渲染方式

Remotion 支持多种渲染环境：

| 渲染方式 | 适用场景 | 优势 | 项目中的使用 |
|---------|---------|------|-------------|
| **本地渲染** (`@remotion/renderer`) | 开发测试、小规模渲染 | 简单直接，无需云服务 | `remotion/render.mjs` |
| **AWS Lambda** (`@remotion/lambda`) | 生产环境、大规模并行 | 🚀 **开箱即用，与 AWS 生态无缝集成** | `src/lambdas/remotion-invoker/` |
| **AWS Fargate** | 长时间渲染（>15分钟）、大文件 | 无时间限制，适合超长视频 | `remotion/render.mjs` (Docker 容器) |
| **GCP Cloud Run** | GCP 生态用户 | GCP 原生集成 | 未使用 |

### 1.2 为什么选择 AWS Lambda

从项目代码 `src/lambdas/remotion-invoker/index.js:70-86` 可以看出：

```javascript
const result = await renderMediaOnLambda({
    region: AWS_REGION,
    functionName: REMOTION_FUNCTION_NAME,
    serveUrl: REMOTION_SERVE_URL,
    composition: composition,
    codec: "h264",
    inputProps: { scenes, transition, transitionDuration },
    outName: outputName,
    bucketName: REMOTION_BUCKET,
    timeoutInMilliseconds: 900000,  // 15分钟
});
```

**选择 Remotion Lambda 的优势**：

1. **开箱即用**：官方提供预编译的 Lambda 函数，一条命令即可部署，无需配置 Chrome、FFmpeg 等复杂环境

2. **分布式并行渲染**：视频自动按帧分割成多个 chunk，每个 chunk 由独立的 Lambda 实例并行渲染，极大缩短渲染时间

3. **与 AWS 生态无缝集成**：
   - S3 存储渲染输出
   - CloudWatch 日志监控
   - IAM 权限管理
   - 与项目现有的 API Gateway、DynamoDB 无缝配合

4. **按需付费，成本极低**：只在渲染时产生费用，大多数用户渲染几分钟视频只需几美分

5. **自动伸缩**：无需手动管理计算资源，Lambda 自动根据负载启动/销毁实例

---

## 2. Lambda 函数为什么是无状态的？渲染如何实现？

### 2.1 无状态设计原因

Lambda 函数**必须**是无状态的，因为：

1. **实例生命周期不可控**：Lambda 实例可能随时被创建或销毁
2. **多实例并行执行**：同一渲染任务由多个 Lambda 实例协作完成
3. **冷启动问题**：每次调用可能在全新的实例上执行

### 2.2 状态如何持久化

从 `docs/REMOTION_LAMBDA_TROUBLESHOOTING.md:385-392` 可知：

```
关键 Bucket:
- Remotion Bucket: remotionlambda-useast1-{random} - 存放渲染输出和静态网站
- Application Bucket: chatcut-development-{account} - 存放原始视频
```

**状态存储机制**：

| 状态类型 | 存储位置 | 用途 |
|---------|---------|------|
| 渲染输入 (视频源) | S3 Application Bucket | 原始视频文件 |
| 中间产物 (chunk) | S3 Remotion Bucket | 各 Lambda 渲染的片段 |
| 最终输出 | S3 Remotion Bucket | 合并后的完整视频 |
| 任务状态 | DynamoDB `RenderJobs` 表 | progress, status, output_url |
| Serve URL (React 组件) | S3 静态网站 | 编译后的 Remotion 组件 |

### 2.3 渲染函数核心逻辑

从 `remotion/node_modules/@remotion/serverless/dist/handlers/renderer.js:16-100` 分析：

**核心导入的库**：
```javascript
const { RenderInternals } = require("@remotion/renderer");
const { decompressInputProps, ServerlessRoutines, VERSION } = require("@remotion/serverless-client");
const fs = require("node:fs");
const path = require("node:path");
```

**渲染流程**：

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Remotion Lambda 渲染流程                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  1. 接收参数                                                         │
│     ├── params.frameRange: [0, 100]  // 本实例负责的帧范围            │
│     ├── params.chunk: 0              // 当前 chunk 编号              │
│     └── params.inputProps            // 压缩的场景数据                │
│                                                                     │
│  2. 解压输入属性                                                      │
│     const inputProps = await decompressInputProps({                 │
│       bucketName, serialized: params.inputProps, ...                │
│     });                                                             │
│                                                                     │
│  3. 启动无头浏览器                                                    │
│     const browserInstance = await getBrowserInstance({              │
│       chromiumOptions: params.chromiumOptions                       │
│     });                                                             │
│                                                                     │
│  4. 渲染指定帧范围                                                    │
│     // 渲染 frameRange[0] 到 frameRange[1] 的帧                      │
│     // 输出到临时目录: localchunk-00000000.ts                        │
│                                                                     │
│  5. 上传 chunk 到 S3                                                 │
│     // 上传到: s3://remotionlambda-xxx/renders/{id}/chunk-0.ts      │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

**关键代码片段** (renderer.js:57-79):
```javascript
// 验证必须有 chunk 和 frameRange
if (typeof params.chunk !== 'number') {
    throw new Error('must pass chunk');
}
if (!params.frameRange) {
    throw new Error('must pass framerange');
}

// 日志：本 Lambda 负责渲染的帧范围
Log.verbose(`Rendering frames ${params.frameRange[0]}-${params.frameRange[1]} (chunk ${params.chunk})`);
```

---

## 3. 如何确定 Lambda 实例数量？

### 3.1 Chunk 与 Scenes（高光片段）的区别

> ⚠️ **重要概念区分**：Chunk 和 Scenes 是两个完全不同的概念，没有对应关系。

| 概念 | 层级 | 划分依据 | 用途 |
|-----|------|---------|------|
| **Scenes（高光片段）** | 业务层（你的代码） | 按**时间**划分（start_time, end_time） | 高光分析的结果 |
| **Chunk（渲染分片）** | Remotion Lambda 内部 | 按**帧数**划分（framesPerLambda） | 并行渲染加速 |

```
你的高光分析 JSON:
[
  { "start_time": 10, "end_time": 20 },   ← Scene 1 (10秒)
  { "start_time": 45, "end_time": 60 }    ← Scene 2 (15秒)
]
        ↓
传入 Remotion 组件，生成一个 25秒 的视频 (750帧 @ 30fps)
        ↓
Remotion Lambda 自动按 framesPerLambda=20 划分:
  - Chunk 0:  帧 0-19    → Lambda 实例 1
  - Chunk 1:  帧 20-39   → Lambda 实例 2
  - ...
  - Chunk 37: 帧 740-749 → Lambda 实例 38
        ↓
所有 Chunk 渲染完成后，合并为最终视频
```

**Chunk 是 Remotion Lambda 自动计算的**，与你的业务数据（高光片段）无关。

### 3.2 核心参数：framesPerLambda

从 `src/api/render_highlight_handler.py:444-453`:

```python
def _calculate_frames_per_lambda(duration_seconds: float) -> int:
    """根据视频时长计算最优 framesPerLambda"""
    if duration_seconds <= 60:
        return 20
    elif duration_seconds <= 300:
        return 30
    elif duration_seconds <= 1800:
        return 40
    else:
        return 50
```

### 3.3 实例数量计算公式

```
Lambda 实例数 = ceil(总帧数 / framesPerLambda)
```

**示例**：
- 视频时长：60 秒
- 帧率：30 FPS
- 总帧数：60 × 30 = 1800 帧
- framesPerLambda：20
- **Lambda 实例数**：ceil(1800 / 20) = **90 个实例**

### 3.4 分布式渲染架构

```
┌──────────────────────────────────────────────────────────────────────────┐
│                        Remotion Lambda 分布式渲染                         │
├──────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│   renderMediaOnLambda()                                                  │
│           │                                                              │
│           ▼                                                              │
│   ┌───────────────────┐                                                  │
│   │   主协调 Lambda    │  计算总帧数，确定需要多少个 Worker                 │
│   │   (Orchestrator)  │                                                  │
│   └─────────┬─────────┘                                                  │
│             │                                                            │
│     ┌───────┼───────┬───────┬───────┐                                   │
│     ▼       ▼       ▼       ▼       ▼                                   │
│ ┌───────┐┌───────┐┌───────┐┌───────┐┌───────┐                           │
│ │Worker ││Worker ││Worker ││Worker ││Worker │  并行渲染各自的帧范围       │
│ │ 0-19  ││20-39  ││40-59  ││60-79  ││80-99  │                           │
│ │ 帧    ││ 帧    ││ 帧    ││ 帧    ││ 帧    │                           │
│ └───┬───┘└───┬───┘└───┬───┘└───┬───┘└───┬───┘                           │
│     │        │        │        │        │                                │
│     ▼        ▼        ▼        ▼        ▼                                │
│   chunk-0  chunk-1  chunk-2  chunk-3  chunk-4   上传到 S3                 │
│     │        │        │        │        │                                │
│     └────────┴────────┴────┬───┴────────┘                                │
│                            ▼                                             │
│                  ┌───────────────────┐                                   │
│                  │   合并 Lambda     │  使用 FFmpeg 合并所有 chunk         │
│                  │   (Concatenator)  │                                   │
│                  └─────────┬─────────┘                                   │
│                            ▼                                             │
│                     final-output.mp4                                     │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
```

### 3.5 参数配置建议

| 视频时长 | framesPerLambda | 预计实例数 (30fps) | 适用场景 |
|---------|-----------------|-------------------|---------|
| ≤1 分钟 | 20 | ~90 | 快速响应，高并发 |
| 1-5 分钟 | 30 | ~200-300 | 平衡模式 |
| 5-30 分钟 | 40 | ~200-400 | 降低并发开销 |
| >30 分钟 | 50 | 视时长而定 | 避免超限 |

### 3.6 Lambda 函数命名规范

从 `docs/REMOTION_LAMBDA_TROUBLESHOOTING.md:374-382`:

```
remotion-render-{version}-mem{memory}mb-disk{disk}mb-{timeout}sec

例如：remotion-render-4-0-405-mem3008mb-disk2048mb-900sec
- 版本：4.0.405
- 内存：3008 MB
- 磁盘：2048 MB
- 超时：900 秒（15 分钟）
```

---

## 4. 项目架构总结

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         Chatcut 渲染架构                                 │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  前端 (React)                                                           │
│      │                                                                  │
│      │ POST /api/v1/videos/{id}/render-highlights                       │
│      ▼                                                                  │
│  API Gateway (29s 超时限制)                                              │
│      │                                                                  │
│      ▼                                                                  │
│  render_highlight_handler.py (Python Lambda)                            │
│      │                                                                  │
│      │ 同步调用                                                          │
│      ▼                                                                  │
│  remotion-invoker (Node.js Lambda)  ◄── 中间层，使用 Remotion SDK        │
│      │                                                                  │
│      │ renderMediaOnLambda()                                            │
│      ▼                                                                  │
│  Remotion Lambda (remotion-render-4-0-405-mem3008mb-disk2048mb-900sec)  │
│      │                                                                  │
│      ├── Worker Lambda × N (并行渲染 chunks)                             │
│      └── Concatenator Lambda (合并最终视频)                              │
│                                                                         │
│  S3 Bucket: remotionlambda-useast1-xxx                                  │
│      └── renders/{videoId}/{renderId}/highlight.mp4                     │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 5. Remotion Lambda 部署机制

### 5.1 开箱即用的部署体验

Remotion Lambda 的核心优势是 **开箱即用**：官方提供预编译好的 Lambda 函数包（`remotionlambda-arm64.zip`，约 7.2MB），一条命令即可部署到 AWS。

用户无需关心底层实现：
- 不用配置 Chrome 浏览器
- 不用安装 FFmpeg
- 不用处理字体渲染
- 不用编写 Lambda handler 代码

这正是 **Remotion + AWS Lambda 生态结合** 的优势所在。

### 5.2 Lambda 函数内部已集成的组件

官方预编译的 Lambda 函数已集成以下组件（用户无需额外配置）：

| 组件 | 说明 | 优势 |
|-----|------|------|
| **Chrome 浏览器** | 无头浏览器，含专有编解码器 | 可直接渲染 MP4 视频 |
| **FFmpeg** | 视频编码和合并工具 | 支持 H.264、H.265 等编码 |
| **Node.js 20.x** | 运行时环境 | 高性能 JavaScript 执行 |
| **Noto 字体** | 全球字体支持（含 CJK、Emoji） | 无需额外安装字体 |
| **Remotion 执行器** | 渲染逻辑核心代码 | 自动处理分布式渲染 |

### 5.3 部署流程（两步）

#### 步骤 1: 部署 Lambda 函数 (`deployFunction`)

**本项目方式**：通过 Remotion CLI 手动执行（一次性操作）

```bash
# 在 remotion/ 目录下执行
npx remotion lambda functions deploy
```

部署后自动生成函数名，本项目使用的函数：
```
remotion-render-4-0-405-mem3008mb-disk2048mb-900sec
```

此函数名被配置在 `infrastructure/terraform/variables.tf`:
```hcl
variable "remotion_function_name" {
  default = "remotion-render-4-0-405-mem3008mb-disk2048mb-900sec"
}
```

> **注意**：此步骤只需执行一次，除非升级 Remotion 版本。

#### 步骤 2: 部署 Remotion 项目 (`deploySite`)

**本项目方式**：通过 npm 脚本执行

```bash
# 在 remotion/ 目录下执行
npm run sites:create

# 实际执行的命令（见 remotion/package.json）
remotion lambda sites create --site-name=chatcut
```

这会将 Remotion 组件打包并上传到 S3 bucket 的 `sites/chatcut/` 目录。

**本项目的 Serve URL**（通过 CloudFront + OAC 安全访问）：
```
https://d2xylzf6efisyx.cloudfront.net/sites/chatcut/index.html
```

> **安全架构**：本项目使用 CloudFront + OAC（Origin Access Control）访问私有 S3 bucket，而非直接公开 S3 URL。

### 5.4 渲染工作原理

```
┌─────────────────────────────────────────────────────────────────────┐
│                  Remotion Lambda 工作原理（官方）                     │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  1. Lambda 函数和 S3 Bucket 在 AWS 上创建                            │
│                                                                     │
│  2. Remotion 项目部署到 S3 作为静态网站（Serve URL）                   │
│                                                                     │
│  3. Lambda 函数被调用，打开 Remotion 项目（无头浏览器）                 │
│                                                                     │
│  4. 并行启动多个 Lambda 实例，每个渲染视频的一小部分（chunk）           │
│                                                                     │
│  5. 初始 Lambda 函数下载所有 chunk 并用 FFmpeg 拼接                   │
│                                                                     │
│  6. 最终视频上传到 S3，可供下载                                       │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### 5.5 本项目的部署方式

本项目使用 **Node.js 中间层** 调用 Remotion Lambda：

```
用户项目代码                    Remotion 官方
─────────────                  ─────────────

remotion-invoker (我们编写)     Remotion Lambda (官方预编译)
       │                              │
       │ renderMediaOnLambda()        │
       └──────────────────────────────►
                                      │
                                      ├── start handler
                                      ├── launch handler
                                      ├── renderer handler (渲染 chunk)
                                      ├── progress handler
                                      └── still handler
```

**我们编写的代码**：`src/lambdas/remotion-invoker/index.js`
- 使用 `@remotion/lambda-client` SDK
- 调用 `renderMediaOnLambda()` 和 `getRenderProgress()`

**Remotion 提供的代码**（不可修改）：
- Lambda 函数内部的渲染执行器
- Chrome、FFmpeg、字体等运行时

### 5.6 常见问题

| 问题 | 答案 |
|-----|------|
| 每次渲染都要部署函数吗？ | ❌ 不需要，一个函数可渲染多个视频、多个项目 |
| 需要多个 S3 Bucket 吗？ | ❌ 每个 region 只需一个 |
| 升级 Remotion 版本怎么办？ | 只需重新 `deployFunction`，旧函数可继续使用 |
| 需要自己配置 Chrome/FFmpeg 吗？ | ❌ 不需要，官方函数已集成 |
| 如何自定义渲染行为？ | 通过 API 参数（inputProps、codec、resolution 等）控制 |

---

## 6. 相关文件

- `src/api/render_highlight_handler.py` - 渲染 API 处理器（Python）
- `src/lambdas/remotion-invoker/index.js` - Remotion 中间层 Lambda（Node.js）
- `remotion/src/compositions/Highlight.tsx` - Remotion 高光视频组件
- `remotion/render.mjs` - Fargate 渲染脚本
- `docs/REMOTION_LAMBDA_TROUBLESHOOTING.md` - 问题排查指南

---

*文档更新时间：2026-01-22*
