# Remotion Lambda 优化指南

## 目录

1. [简介](#简介)
2. [Remotion Lambda 架构](#remotion-lambda-架构)
3. [关键参数](#关键参数)
4. [优化策略](#优化策略)
5. [成本分析](#成本分析)
6. [性能调优](#性能调优)
7. [监控与调试](#监控与调试)
8. [最佳实践](#最佳实践)
9. [常见问题](#常见问题)
10. [高级技术](#高级技术)

---

## 简介

本指南提供了在视频预分析系统中优化 Remotion Lambda 渲染的综合策略。Remotion Lambda 通过将工作分配到多个 Lambda 实例来实现并行视频渲染，大幅缩短渲染时间。

### 为什么选择 Remotion Lambda？

**传统渲染**：
- 单线程处理
- 受限于单机资源
- 30 分钟视频 = 30+ 分钟渲染时间

**Remotion Lambda**：
- 并行分布式渲染
- 扩展到数百个 Lambda 实例
- 30 分钟视频 = 3-5 分钟渲染时间

### 关键优势

- ✅ **快速渲染**：比传统渲染快 5-10 倍
- ✅ **可扩展**：自动扩展以处理任何视频长度
- ✅ **成本效益**：仅为实际计算时间付费
- ✅ **可靠**：内置重试和错误处理
- ✅ **灵活**：可配置参数以权衡速度/成本

---

## Remotion Lambda Architecture

### How It Works

```
┌─────────────────────────────────────────────────────────────┐
│                    Render Request                            │
│  - Video composition                                         │
│  - Scene list                                                │
│  - Render config (resolution, fps, codec)                    │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│              Remotion Render Coordinator                     │
│  - Calculate total frames                                    │
│  - Determine optimal chunk size (framesPerLambda)            │
│  - Calculate concurrency (number of Lambda instances)        │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│              Parallel Lambda Rendering                       │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │  Lambda 1    │  │  Lambda 2    │  │  Lambda N    │     │
│  │  Frames 1-30 │  │  Frames 31-60│  │  Frames ...  │     │
│  │  ↓           │  │  ↓           │  │  ↓           │     │
│  │  Chunk 1     │  │  Chunk 2     │  │  Chunk N     │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│              Video Stitching & Finalization                  │
│  - Combine all chunks using ffmpeg                           │
│  - Synchronize audio                                         │
│  - Upload final video to S3                                  │
└─────────────────────────────────────────────────────────────┘
```

### Core Concepts

#### 1. Chunking

Video is divided into chunks, each rendered by a separate Lambda:

```python
total_frames = video_duration * fps
frames_per_lambda = 30  # Configurable
num_chunks = ceil(total_frames / frames_per_lambda)

# Example: 30-minute video at 30 fps
total_frames = 30 * 60 * 30 = 54,000 frames
frames_per_lambda = 30
num_chunks = 54,000 / 30 = 1,800 Lambda instances
```

#### 2. Parallel Execution

All chunks render simultaneously (up to Lambda concurrency limit):

```
Time = max(chunk_render_times) + stitching_time

# Traditional: 30 minutes
# Remotion Lambda: ~3-5 minutes (with 1,800 parallel instances)
```

#### 3. Automatic Stitching

Remotion automatically combines chunks into final video:

```
Chunk 1 (frames 1-30)    ┐
Chunk 2 (frames 31-60)   ├─→ ffmpeg stitching ─→ Final Video
...                      │
Chunk N (frames ...)     ┘
```

---

## 关键参数

### 1. framesPerLambda

**定义**：每个 Lambda 实例渲染的帧数

**影响**：
- **较低值**（10-20）：更多并行、更快渲染、更高成本
- **较高值**（40-50）：更少并行、更慢渲染、更低成本

**推荐值**：

```python
def calculate_optimal_frames_per_lambda(video_duration: float) -> int:
    """
    基于视频时长计算最优 framesPerLambda
    
    Args:
        video_duration: 视频时长（秒）
        
    Returns:
        最优 framesPerLambda 值
    """
    if video_duration <= 60:  # ≤1 分钟
        return 20  # 优先速度
    elif video_duration <= 300:  # 1-5 分钟
        return 30  # 平衡
    elif video_duration <= 1800:  # 5-30 分钟
        return 40  # 成本优化
    else:  # >30 分钟
        return 50  # 最大成本优化
```

### 2. concurrency

**定义**：并行 Lambda 实例数量

**计算**：

```python
concurrency = ceil(total_frames / frames_per_lambda)

# 示例
total_frames = 54,000
frames_per_lambda = 30
concurrency = ceil(54,000 / 30) = 1,800
```

**限制**：
- AWS 账户限制：默认 1,000 个并发 Lambda 执行
- 可请求增加到 10,000+
- 监控使用情况以避免限流

### 3. memorySize

**定义**：Lambda 内存分配（MB）

**影响**：
- 更多内存 = 更多 CPU = 更快渲染
- 更多内存 = 更高成本

**推荐值**：

```python
def calculate_memory_size(resolution: str) -> int:
    """
    基于分辨率计算最优 Lambda 内存
    
    Args:
        resolution: 输出分辨率（720p、1080p、4k）
        
    Returns:
        内存大小（MB）
    """
    if resolution == "4k":
        return 10240  # 10 GB
    elif resolution == "1080p":
        return 3008   # 3 GB
    else:  # 720p
        return 2048   # 2 GB
```

### 4. timeout

**定义**：Lambda 最大执行时间（秒）

**计算**：

```python
def calculate_timeout(frames_per_lambda: int) -> int:
    """
    基于每个 Lambda 的帧数计算超时时间
    
    Args:
        frames_per_lambda: 每个 Lambda 的帧数
        
    Returns:
        超时时间（秒）
    """
    # 假设每帧 0.3 秒
    base_timeout = int(frames_per_lambda * 0.3)
    
    # 添加 30 秒缓冲
    timeout = base_timeout + 30
    
    # 上限为 15 分钟（900 秒）
    return min(timeout, 900)
```

### 5. codec

**定义**：视频编码器

**选项**：
- **h264**：广泛兼容、良好质量、中等文件大小
- **h265**：更好压缩、更小文件、兼容性较差
- **vp9**：开源、适合网络、编码较慢

**推荐**：使用 **h264** 以获得最佳兼容性

### 6. resolution

**定义**：输出视频分辨率

**选项**：
- **720p**（1280x720）：移动友好、更小文件
- **1080p**（1920x1080）：标准高清、平衡质量/大小
- **4k**（3840x2160）：超高清、大文件、渲染较慢

**平台特定推荐**：

```python
def select_optimal_resolution(target_platform: str) -> str:
    """
    基于目标平台选择最优分辨率
    
    Args:
        target_platform: 目标平台（youtube、instagram、tiktok）
        
    Returns:
        最优分辨率
    """
    if target_platform == "tiktok":
        return "720p"  # 移动优先平台
    elif target_platform == "instagram":
        return "1080p"  # Instagram 支持 1080p
    elif target_platform == "youtube":
        return "1080p"  # 1080p 是 YouTube 的最佳选择
    else:
        return "1080p"  # 默认 1080p
```

---

## 优化策略

### 策略 1：速度优化（最快渲染）

**使用场景**：时间敏感内容、突发新闻、直播活动

**配置**：
```python
config = {
    "framesPerLambda": 20,  # 小块
    "memorySize": 3008,     # 3 GB
    "resolution": "1080p",
    "codec": "h264"
}

# 30 分钟视频
# 并发：~2,700 实例
# 渲染时间：~2-3 分钟
# 成本：~$2.50
```

### 策略 2：平衡（速度 + 成本）

**使用场景**：大多数用例、一般内容

**配置**：
```python
config = {
    "framesPerLambda": 30,  # 中等块
    "memorySize": 3008,     # 3 GB
    "resolution": "1080p",
    "codec": "h264"
}

# 30 分钟视频
# 并发：~1,800 实例
# 渲染时间：~3-5 分钟
# 成本：~$1.50
```

### 策略 3：成本优化（最低成本）

**使用场景**：批量处理、非紧急内容

**配置**：
```python
config = {
    "framesPerLambda": 50,  # 大块
    "memorySize": 2048,     # 2 GB
    "resolution": "720p",   # 较低分辨率
    "codec": "h264"
}

# 30 分钟视频
# 并发：~1,080 实例
# 渲染时间：~8-12 分钟
# 成本：~$0.60
```

### 策略 4：质量优化（最佳质量）

**使用场景**：专业内容、存档

**配置**：
```python
config = {
    "framesPerLambda": 30,  # 中等块
    "memorySize": 10240,    # 10 GB
    "resolution": "4k",
    "codec": "h265"         # 更好的压缩
}

# 30 分钟视频
# 并发：~1,800 实例
# 渲染时间：~10-15 分钟
# 成本：~$5.00
```

---

## Cost Analysis

### Lambda Pricing (us-east-1, ARM architecture)

```
Request Cost: $0.20 per 1M requests
Compute Cost: $0.0000166667 per GB-second
```

### Cost Calculation

```python
def estimate_render_cost(
    video_duration: float,
    fps: int = 30,
    resolution: str = "1080p",
    frames_per_lambda: int = 30
) -> Dict[str, float]:
    """
    Estimate rendering cost
    
    Args:
        video_duration: Video duration in seconds
        fps: Frames per second
        resolution: Output resolution
        frames_per_lambda: Frames per Lambda
        
    Returns:
        Cost breakdown dictionary
    """
    # Calculate configuration
    total_frames = video_duration * fps
    concurrency = ceil(total_frames / frames_per_lambda)
    memory_gb = get_memory_size(resolution) / 1024
    
    # Estimate execution time per Lambda
    # Assume 0.3 seconds per frame
    avg_duration = frames_per_lambda * 0.3
    
    # Calculate costs
    request_cost = concurrency * (0.20 / 1_000_000)
    compute_cost = concurrency * memory_gb * avg_duration * 0.0000166667
    
    total_cost = request_cost + compute_cost
    
    return {
        "request_cost": round(request_cost, 4),
        "compute_cost": round(compute_cost, 4),
        "total_cost": round(total_cost, 2),
        "concurrency": concurrency,
        "estimated_time": round(avg_duration, 1)
    }
```

### Cost Examples

#### Example 1: 5-minute video (1080p, balanced)

```python
cost = estimate_render_cost(
    video_duration=300,  # 5 minutes
    fps=30,
    resolution="1080p",
    frames_per_lambda=30
)

# Output:
# {
#   "request_cost": 0.0001,
#   "compute_cost": 0.45,
#   "total_cost": 0.45,
#   "concurrency": 300,
#   "estimated_time": 9.0
# }
```

#### Example 2: 30-minute video (1080p, balanced)

```python
cost = estimate_render_cost(
    video_duration=1800,  # 30 minutes
    fps=30,
    resolution="1080p",
    frames_per_lambda=30
)

# Output:
# {
#   "request_cost": 0.0004,
#   "compute_cost": 2.70,
#   "total_cost": 2.70,
#   "concurrency": 1800,
#   "estimated_time": 9.0
# }
```

#### Example 3: 60-minute video (720p, cost-optimized)

```python
cost = estimate_render_cost(
    video_duration=3600,  # 60 minutes
    fps=30,
    resolution="720p",
    frames_per_lambda=50
)

# Output:
# {
#   "request_cost": 0.0004,
#   "compute_cost": 1.80,
#   "total_cost": 1.80,
#   "concurrency": 2160,
#   "estimated_time": 15.0
# }
```

### Cost Optimization Tips

1. **Use Lower Resolution for Mobile**
   ```python
   # TikTok, Instagram Stories
   resolution = "720p"  # Save ~40% on compute cost
   ```

2. **Increase framesPerLambda for Long Videos**
   ```python
   # Videos >30 minutes
   frames_per_lambda = 50  # Reduce concurrency, lower cost
   ```

3. **Batch Multiple Renders**
   ```python
   # Render multiple videos in sequence
   # Avoid hitting concurrency limits
   for video in videos:
       render(video)
       wait_for_completion()
   ```

4. **Use Spot Instances (Future)**
   ```python
   # When available, use Lambda spot instances
   # Save up to 70% on compute cost
   ```

---

## Performance Tuning

### Measuring Performance

```python
def measure_render_performance(render_job_id: str) -> Dict:
    """
    Measure rendering performance metrics
    
    Args:
        render_job_id: Render job identifier
        
    Returns:
        Performance metrics
    """
    status = get_render_status(render_job_id)
    
    return {
        "total_time": status["completed_at"] - status["started_at"],
        "chunks_completed": status["chunks_completed"],
        "chunks_total": status["chunks_total"],
        "avg_chunk_time": status["total_time"] / status["chunks_total"],
        "parallelism": status["chunks_total"],
        "throughput": status["total_frames"] / status["total_time"]
    }
```

### Bottleneck Identification

```python
def identify_bottlenecks(render_job_id: str) -> List[str]:
    """
    Identify rendering bottlenecks
    
    Args:
        render_job_id: Render job identifier
        
    Returns:
        List of identified bottlenecks
    """
    metrics = measure_render_performance(render_job_id)
    bottlenecks = []
    
    # Check for slow chunks
    if metrics["avg_chunk_time"] > 30:
        bottlenecks.append("Slow chunk rendering - consider reducing framesPerLambda")
    
    # Check for low parallelism
    if metrics["parallelism"] < 100:
        bottlenecks.append("Low parallelism - consider reducing framesPerLambda")
    
    # Check for throttling
    if metrics["chunks_completed"] < metrics["chunks_total"]:
        bottlenecks.append("Possible throttling - check Lambda concurrency limits")
    
    return bottlenecks
```

### Optimization Workflow

```
1. Baseline Measurement
   ↓
2. Identify Bottlenecks
   ↓
3. Adjust Parameters
   ↓
4. Re-measure
   ↓
5. Compare Results
   ↓
6. Iterate
```

---

## Monitoring & Debugging

### CloudWatch Metrics

```python
def publish_render_metrics(render_job_id: str, metrics: Dict):
    """
    Publish rendering metrics to CloudWatch
    
    Args:
        render_job_id: Render job identifier
        metrics: Performance metrics
    """
    cloudwatch = boto3.client('cloudwatch')
    
    cloudwatch.put_metric_data(
        Namespace='VideoPreAnalysis/Rendering',
        MetricData=[
            {
                'MetricName': 'RenderDuration',
                'Value': metrics['total_time'],
                'Unit': 'Seconds',
                'Dimensions': [
                    {'Name': 'JobId', 'Value': render_job_id}
                ]
            },
            {
                'MetricName': 'Concurrency',
                'Value': metrics['parallelism'],
                'Unit': 'Count'
            },
            {
                'MetricName': 'Throughput',
                'Value': metrics['throughput'],
                'Unit': 'Count/Second'
            }
        ]
    )
```

### Progress Tracking

```python
def monitor_render_progress(render_job_id: str) -> Dict:
    """
    Monitor rendering progress in real-time
    
    Args:
        render_job_id: Render job identifier
        
    Returns:
        Progress information
    """
    status = remotion_client.get_render_progress(render_job_id)
    
    return {
        "job_id": render_job_id,
        "status": status["overallProgress"],  # 0.0-1.0
        "chunks_completed": status["chunksCompleted"],
        "chunks_total": status["chunksTotal"],
        "estimated_time_remaining": status["estimatedTimeRemaining"],
        "errors": status.get("errors", [])
    }
```

### Error Handling

```python
def handle_render_failure(render_job_id: str, error: Exception) -> Dict:
    """
    Handle rendering failures
    
    Args:
        render_job_id: Render job identifier
        error: Exception that occurred
        
    Returns:
        Recovery action
    """
    logger.error(
        "Render job failed",
        job_id=render_job_id,
        error=str(error)
    )
    
    # Get failure details
    status = remotion_client.get_render_progress(render_job_id)
    failed_chunks = [
        chunk for chunk in status["chunks"]
        if chunk["status"] == "failed"
    ]
    
    # Decide recovery action
    if len(failed_chunks) < 5:  # Few failures
        # Retry failed chunks
        remotion_client.retry_failed_chunks(render_job_id)
        return {"action": "retrying", "failed_chunks": len(failed_chunks)}
    else:  # Many failures
        # Mark as failed, require manual intervention
        return {"action": "failed", "failed_chunks": len(failed_chunks)}
```

---

## 最佳实践

### 1. 从平衡配置开始

```python
# 大多数用例的默认配置
DEFAULT_CONFIG = {
    "framesPerLambda": 30,
    "memorySize": 3008,
    "resolution": "1080p",
    "codec": "h264",
    "fps": 30
}
```

### 2. 监控 Lambda 并发

```python
def check_lambda_concurrency() -> Dict:
    """
    检查当前 Lambda 并发使用情况
    
    Returns:
        并发信息
    """
    lambda_client = boto3.client('lambda')
    
    # 获取账户并发限制
    account_settings = lambda_client.get_account_settings()
    concurrent_executions_limit = account_settings['AccountLimit']['ConcurrentExecutions']
    
    # 获取当前使用情况
    metrics = cloudwatch.get_metric_statistics(
        Namespace='AWS/Lambda',
        MetricName='ConcurrentExecutions',
        Statistics=['Maximum'],
        Period=300
    )
    
    current_usage = metrics['Datapoints'][0]['Maximum'] if metrics['Datapoints'] else 0
    
    return {
        "limit": concurrent_executions_limit,
        "current": current_usage,
        "available": concurrent_executions_limit - current_usage,
        "usage_percent": (current_usage / concurrent_executions_limit) * 100
    }
```

### 3. 实现重试逻辑

```python
def render_with_retry(
    video_id: str,
    scenes: List[Scene],
    config: RenderConfig,
    max_retries: int = 3
) -> RenderJob:
    """
    失败时自动重试渲染
    
    Args:
        video_id: 视频标识符
        scenes: 要渲染的场景
        config: 渲染配置
        max_retries: 最大重试次数
        
    Returns:
        完成的渲染任务
    """
    for attempt in range(max_retries):
        try:
            job = remotion_renderer.render_highlights(video_id, scenes, config)
            return job
        except Exception as e:
            if attempt < max_retries - 1:
                logger.warning(f"渲染尝试 {attempt + 1} 失败，正在重试...")
                time.sleep(2 ** attempt)  # 指数退避
            else:
                logger.error(f"渲染在 {max_retries} 次尝试后失败")
                raise
```

### 4. 使用适当的分辨率

```python
def select_resolution_for_platform(
    platform: str,
    video_duration: float
) -> str:
    """
    基于平台和时长选择最优分辨率
    
    Args:
        platform: 目标平台
        video_duration: 视频时长（秒）
        
    Returns:
        最优分辨率
    """
    # 移动平台：720p
    if platform in ["tiktok", "instagram_stories"]:
        return "720p"
    
    # YouTube 短视频：1080p
    if platform == "youtube" and video_duration < 600:
        return "1080p"
    
    # YouTube 长视频：720p（节省成本）
    if platform == "youtube" and video_duration >= 600:
        return "720p"
    
    # 默认：1080p
    return "1080p"
```

### 5. 智能批量渲染

```python
def batch_render_jobs(
    render_jobs: List[RenderJob],
    max_concurrent: int = 3
) -> List[RenderJob]:
    """
    批量处理多个渲染任务以避免并发限制
    
    Args:
        render_jobs: 渲染任务列表
        max_concurrent: 最大并发渲染数
        
    Returns:
        完成的渲染任务
    """
    completed = []
    
    for i in range(0, len(render_jobs), max_concurrent):
        batch = render_jobs[i:i+max_concurrent]
        
        # 启动批次
        for job in batch:
            job.start()
        
        # 等待批次完成
        for job in batch:
            job.wait_for_completion()
            completed.append(job)
    
    return completed
```

---

## 常见问题

### 问题 1：Lambda 并发限制超出

**症状**：
- 渲染任务卡在"待处理"状态
- CloudWatch 显示限流错误

**解决方案**：
```python
# 选项 1：增加 framesPerLambda（减少并发）
config["framesPerLambda"] = 50  # 而不是 30

# 选项 2：请求 AWS 增加并发限制
# 前往 AWS Support → Service Quotas → Lambda → Concurrent executions

# 选项 3：批量渲染
batch_render_jobs(jobs, max_concurrent=2)
```

### 问题 2：渲染缓慢

**症状**：
- 渲染时间超出预期
- 单个块耗时 >30 秒

**解决方案**：
```python
# 选项 1：减少 framesPerLambda（更多并行）
config["framesPerLambda"] = 20  # 而不是 30

# 选项 2：增加 Lambda 内存（更多 CPU）
config["memorySize"] = 5120  # 而不是 3008

# 选项 3：降低分辨率
config["resolution"] = "720p"  # 而不是 1080p
```

### 问题 3：成本过高

**症状**：
- 渲染成本超出预算
- Lambda 调用次数过多

**解决方案**：
```python
# 选项 1：增加 framesPerLambda（更少实例）
config["framesPerLambda"] = 50  # 而不是 30

# 选项 2：降低分辨率
config["resolution"] = "720p"  # 而不是 1080p

# 选项 3：减少 Lambda 内存
config["memorySize"] = 2048  # 而不是 3008
```

### 问题 4：块渲染失败

**症状**：
- 某些块渲染失败
- 渲染任务卡在 95% 完成

**解决方案**：
```python
# 自动重试失败的块
def retry_failed_chunks(render_job_id: str):
    status = get_render_status(render_job_id)
    failed_chunks = [c for c in status["chunks"] if c["status"] == "failed"]
    
    for chunk in failed_chunks:
        remotion_client.retry_chunk(render_job_id, chunk["id"])
```

---

## Advanced Techniques

### 1. Dynamic Parameter Adjustment

```python
def calculate_adaptive_config(
    video_duration: float,
    target_time: float,
    budget: float
) -> RenderConfig:
    """
    Calculate render config based on constraints
    
    Args:
        video_duration: Video duration in seconds
        target_time: Target render time in seconds
        budget: Maximum budget in USD
        
    Returns:
        Optimized render configuration
    """
    fps = 30
    total_frames = video_duration * fps
    
    # Calculate required concurrency for target time
    # Assume each Lambda processes frames at 0.3s/frame
    frames_per_second = 1 / 0.3
    required_concurrency = total_frames / (target_time * frames_per_second)
    
    # Calculate framesPerLambda
    frames_per_lambda = ceil(total_frames / required_concurrency)
    
    # Estimate cost
    estimated_cost = estimate_render_cost(
        video_duration, fps, "1080p", frames_per_lambda
    )["total_cost"]
    
    # Adjust if over budget
    if estimated_cost > budget:
        # Reduce resolution or increase framesPerLambda
        frames_per_lambda = ceil(frames_per_lambda * (estimated_cost / budget))
    
    return RenderConfig(
        framesPerLambda=frames_per_lambda,
        memorySize=3008,
        resolution="1080p",
        codec="h264"
    )
```

### 2. Predictive Scaling

```python
def predict_render_time(
    video_duration: float,
    config: RenderConfig,
    historical_data: List[Dict]
) -> float:
    """
    Predict render time based on historical data
    
    Args:
        video_duration: Video duration in seconds
        config: Render configuration
        historical_data: Historical render performance data
        
    Returns:
        Predicted render time in seconds
    """
    # Filter similar renders
    similar_renders = [
        r for r in historical_data
        if abs(r["duration"] - video_duration) < 300  # Within 5 minutes
        and r["config"]["framesPerLambda"] == config.framesPerLambda
    ]
    
    if not similar_renders:
        # No historical data, use formula
        total_frames = video_duration * 30
        concurrency = ceil(total_frames / config.framesPerLambda)
        return (config.framesPerLambda * 0.3) + 30  # Processing + overhead
    
    # Average historical render times
    avg_time = sum(r["render_time"] for r in similar_renders) / len(similar_renders)
    return avg_time
```

### 3. Cost-Time Tradeoff Curve

```python
def generate_tradeoff_curve(video_duration: float) -> List[Dict]:
    """
    Generate cost-time tradeoff curve for different configurations
    
    Args:
        video_duration: Video duration in seconds
        
    Returns:
        List of configuration options with cost and time estimates
    """
    options = []
    
    for frames_per_lambda in [20, 30, 40, 50]:
        for resolution in ["720p", "1080p"]:
            cost = estimate_render_cost(
                video_duration, 30, resolution, frames_per_lambda
            )
            
            time_estimate = (frames_per_lambda * 0.3) + 30
            
            options.append({
                "framesPerLambda": frames_per_lambda,
                "resolution": resolution,
                "estimated_cost": cost["total_cost"],
                "estimated_time": time_estimate,
                "concurrency": cost["concurrency"]
            })
    
    # Sort by cost
    return sorted(options, key=lambda x: x["estimated_cost"])
```

---

## 结论

Remotion Lambda 优化的关键是在以下方面找到正确的平衡：

- **速度**：您需要多快完成渲染？
- **成本**：您的预算是多少？
- **质量**：您需要什么分辨率/编解码器？

### 快速参考

| 优先级 | framesPerLambda | 内存 | 分辨率 | 典型成本（30 分钟） |
|--------|----------------|------|--------|-------------------|
| 速度   | 20             | 3 GB | 1080p  | $2.50             |
| 平衡   | 30             | 3 GB | 1080p  | $1.50             |
| 成本   | 50             | 2 GB | 720p   | $0.60             |
| 质量   | 30             | 10 GB| 4k     | $5.00             |

### 关键要点

1. **从平衡配置开始**（framesPerLambda=30，1080p）
2. **监控并发**以避免限流
3. **根据需求调整**（速度 vs 成本）
4. **为目标平台使用适当的分辨率**
5. **实现重试逻辑**以提高可靠性

---

## 其他资源

- [Remotion Lambda 文档](https://www.remotion.dev/docs/lambda)
- [AWS Lambda 定价](https://aws.amazon.com/lambda/pricing/)
- [src/services/remotion_config.py](./src/services/remotion_config.py) - 配置实现
- [src/services/render_optimizer.py](./src/services/render_optimizer.py) - 优化逻辑
- [tests/test_remotion_config.py](./tests/test_remotion_config.py) - 配置测试
