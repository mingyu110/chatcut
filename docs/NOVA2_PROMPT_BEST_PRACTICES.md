# Amazon Nova 2 VLM 提示词最佳实践

> 本文档总结了 ChatCut 项目在使用 Amazon Nova 2 Lite VLM 进行视频高光分析时的提示词工程最佳实践。

## 1. 模型配置

| 配置项 | 设置值示范 | 参考依据 |
|--------|--------|----------|
| Model ID | `us.amazon.nova-2-lite-v1:0` | 使用 inference profile |
| Temperature | `0.0` | 视频时间戳提取推荐 |
| Top P | `0.9` | 默认值 |
| Max Tokens | `65535` | 最大输出 |
| 推理模式 | 禁用 | 对于视频高光理解效果较好 |

```python
'inferenceConfig': {
    'maxTokens': 65535,
    'temperature': 0.0,
    'topP': 0.9
}
```

## 2. 提示词结构

### 2.1 System Prompt（人设 + 响应风格）

遵循最佳实践 5.2，System Prompt 仅包含：
- **人设定义**：专业角色设定
- **响应风格**：输出格式要求

```python
def _build_system_prompt(self) -> str:
    return """You are a professional soccer video analyst. You identify highlight moments with precise timestamps.

##Response Style##
- Output ONLY valid JSON array, no preamble or explanation
- Be accurate and conservative - when uncertain, use "Climax" not "Goal"
- Describe only what you actually see in the video"""
```

### 2.2 User Prompt（任务 + 指令 + 格式）

遵循最佳实践 9.1，User Prompt 包含完整的任务定义：

```
##Task##           - 任务定义
##User Request##   - 用户原始请求
##Context##        - 上下文信息
##Classification Rules## - 分类规则（Step-by-Step）
##Instructions##   - 具体指令
##Output Format##  - 输出格式
##Examples##       - Few-shot 示例
##Output##         - 输出触发
```

### 2.3 章节分隔符

遵循最佳实践 4.2，使用 `##Section##` 格式分隔章节：

```
##Task##
Identify highlight moments in this soccer video segment.

##Instructions##
- ONE highlight per shot attempt
- Read timestamps from on-screen overlay
```

## 3. 强制 JSON 输出

### 3.1 Assistant 预填充

遵循最佳实践 7.5，在非推理模式下使用预填充强制 JSON 输出：

```python
'messages': [
    {'role': 'user', 'content': [...]},
    # 预填充 Assistant 响应，强制 JSON 数组输出
    {
        'role': 'assistant',
        'content': [{'text': '['}]
    }
]
```

### 3.2 响应处理

由于预填充了 `[`，需要在解析时补全：

```python
if response_text and not response_text.strip().startswith('['):
    response_text = '[' + response_text
```

## 4. Few-shot 示例设计

遵循最佳实践 6.3，示例格式为 Input → Output → Reasoning：

```xml
##Examples##
<example_correct>
Input: Ball goes into goal
Output: {"start_time": "00:56", "end_time": "01:08", "type": "Goal", "desc": "team1 player shoots, ball enters goal"}
</example_correct>

<example_correct>
Input: Shot is saved/blocked/missed
Output: {"start_time": "00:14", "end_time": "00:25", "type": "Climax", "desc": "team2 player shoots, defended successfully"}
</example_correct>

<example_wrong>
Wrong: {"type": "Action", ...}
Note: Do NOT use "Action" type. Only use "Goal" or "Climax".
</example_wrong>
```

## 5. 后处理验证

### 5.1 类型验证与修正

兜底修正机制，确保输出符合预期：

```python
def _validate_and_fix_types(self, highlights):
    """
    验证并修正高光类型
    - Action 类型全部转换为 Climax
    - 多场景描述只保留第一个
    """
    for h in highlights:
        if h.scene_type.lower() == 'action':
            h.scene_type = 'Climax'  # 自动修正
        if ';' in h.description:
            h.description = h.description.split(';')[0].strip()
```

### 5.2 时间戳验证

```python
def _parse_timestamp(self, timestamp):
    """
    解析 MM:SS 格式时间戳
    - 处理无效格式（--:--）返回 0.0
    - 支持 MM:SS 和 HH:MM:SS
    """
    if '--' in timestamp:
        return 0.0  # 无效时间戳
    # ... 解析逻辑
```

## 6. 多模态内容顺序

遵循 Nova 2 多模态最佳实践，视频内容在前，文本提示词在后：

```python
'content': [
    # 1. 视频内容在前
    {
        'video': {
            'format': 'mp4',
            'source': {'s3Location': {'uri': video_s3_uri}}
        }
    },
    # 2. 文本提示词在后
    {'text': prompt}
]
```

## 7. 完整 API 调用示例

```python
api_params = {
    'modelId': 'us.amazon.nova-2-lite-v1:0',
    'messages': [
        {
            'role': 'user',
            'content': [
                {'video': {'format': 'mp4', 'source': {'s3Location': {'uri': video_uri}}}},
                {'text': user_prompt}
            ]
        },
        {'role': 'assistant', 'content': [{'text': '['}]}  # 预填充
    ],
    'system': [{'text': system_prompt}],
    'inferenceConfig': {
        'maxTokens': 65535,
        'temperature': 0.0,
        'topP': 0.9
    }
}

response = bedrock_client.converse(**api_params)
```

## 8. 关键文件

| 文件 | 说明 |
|------|------|
| `src/services/highlight_analyzer.py` | 高光分析核心实现 |
| `_build_system_prompt()` | System Prompt 构建 |
| `_build_segment_prompt()` | User Prompt 构建 |
| `_call_nova_vlm()` | Nova API 调用 |
| `_validate_and_fix_types()` | 后处理验证 |

## 9. 最佳实践参考来源

- **4.2** 章节标记：使用 `##Section##` 格式
- **5.2** 系统提示词模板：人设 + 响应风格
- **6.3** 示例格式：Input → Output → Reasoning
- **7.5** 非推理模式强制 JSON：预填充 `[`
- **9.1** 多模态任务：视频在前，文本在后
- **9.3.4** 视频时间戳提取：Temperature = 0.0

---

*文档更新时间：2026-01-19*
