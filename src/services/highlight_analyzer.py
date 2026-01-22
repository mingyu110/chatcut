"""
Highlight Analyzer Service

使用 Amazon Bedrock Nova Lite v2.0 VLM 分析视频并识别高光时刻。
根据用户提示词直接分析整个视频，返回高光片段列表。

注意：Nova 2 Lite 不支持 AV1 编解码器，需要先转码为 H.264。
"""

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timezone

import boto3
from botocore.config import Config

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Nova 2 Lite 推理配置 ID (必须使用 inference profile，不能直接使用模型 ID)
NOVA_MODEL_ID = "us.amazon.nova-2-lite-v1:0"

# Nova 2 Lite 不支持的编解码器（需要转码）
UNSUPPORTED_CODECS = ['av1']

# 视频切片配置
SEGMENT_DURATION = 30  # 每个片段 30 秒
MAX_PARALLEL_WORKERS = 5  # 最大并行分析数


@dataclass
class HighlightSegment:
    """高光片段数据结构"""
    start_time: float
    end_time: float
    description: str
    scene_type: str  # Action, Transition, Climax

    def to_dict(self) -> Dict[str, Any]:
        return {
            'start_time': self.start_time,
            'end_time': self.end_time,
            'description': self.description,
            'scene_type': self.scene_type,
            'duration': self.end_time - self.start_time
        }


@dataclass
class HighlightAnalysisResult:
    """高光分析结果"""
    video_id: str
    summary: str
    highlights: List[HighlightSegment]
    total_highlight_duration: float
    analysis_time_seconds: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            'video_id': self.video_id,
            'summary': self.summary,
            'highlights': [h.to_dict() for h in self.highlights],
            'highlight_count': len(self.highlights),
            'total_highlight_duration': self.total_highlight_duration,
            'analysis_time_seconds': self.analysis_time_seconds
        }


class HighlightAnalyzer:
    """
    高光分析器

    使用 Nova Lite v2.0 VLM 分析视频并识别高光时刻。
    """

    def __init__(
        self,
        bedrock_client=None,
        s3_client=None,
        region_name: str = None
    ):
        """
        初始化高光分析器

        Args:
            bedrock_client: Boto3 Bedrock Runtime client
            s3_client: Boto3 S3 client
            region_name: AWS region
        """
        self.region_name = region_name or os.environ.get('AWS_REGION', 'us-east-1')

        # 配置较长的超时时间，视频分析可能需要较长时间
        # 参考 AWS 官方建议：Amazon Nova 模型推荐 read_timeout >= 3600 秒
        bedrock_config = Config(
            read_timeout=3600,    # 1 小时读取超时（视频分析耗时长）
            connect_timeout=600,  # 10 分钟连接超时
            retries={'max_attempts': 1}  # 减少重试，避免重复超时等待
        )

        self.bedrock_client = bedrock_client or boto3.client(
            'bedrock-runtime',
            region_name=self.region_name,
            config=bedrock_config
        )
        self.s3_client = s3_client or boto3.client('s3', region_name=self.region_name)

        logger.info(
            "HighlightAnalyzer initialized",
            extra={"region": self.region_name, "model": NOVA_MODEL_ID}
        )

    def _get_video_codec(self, video_path: str) -> str:
        """使用 ffprobe 检测视频编解码器"""
        try:
            result = subprocess.run(
                [
                    'ffprobe', '-v', 'error',
                    '-select_streams', 'v:0',
                    '-show_entries', 'stream=codec_name',
                    '-of', 'default=noprint_wrappers=1:nokey=1',
                    video_path
                ],
                capture_output=True,
                text=True,
                timeout=30
            )
            codec = result.stdout.strip().lower()
            logger.info(f"Detected video codec: {codec}")
            return codec
        except Exception as e:
            logger.warning(f"Failed to detect codec: {e}, assuming h264")
            return 'h264'

    def _transcode_video(self, input_path: str, output_path: str) -> bool:
        """将视频转码为 H.264 编码"""
        try:
            logger.info(f"Transcoding video from {input_path} to H.264")
            result = subprocess.run(
                [
                    'ffmpeg', '-y',
                    '-i', input_path,
                    '-c:v', 'libx264',
                    '-preset', 'fast',
                    '-crf', '23',
                    '-c:a', 'aac',
                    '-b:a', '128k',
                    output_path
                ],
                capture_output=True,
                text=True,
                timeout=1800  # 30 分钟超时
            )
            if result.returncode == 0:
                logger.info("Video transcoding completed successfully")
                return True
            else:
                logger.error(f"Transcoding failed: {result.stderr}")
                return False
        except subprocess.TimeoutExpired:
            logger.error("Transcoding timed out")
            return False
        except Exception as e:
            logger.error(f"Transcoding error: {e}")
            return False

    def _get_video_duration(self, video_path: str) -> float:
        """获取视频时长（秒）"""
        try:
            result = subprocess.run(
                [
                    'ffprobe', '-v', 'error',
                    '-show_entries', 'format=duration',
                    '-of', 'default=noprint_wrappers=1:nokey=1',
                    video_path
                ],
                capture_output=True,
                text=True,
                timeout=30
            )
            duration = float(result.stdout.strip())
            logger.info(f"Video duration: {duration:.2f} seconds")
            return duration
        except Exception as e:
            logger.warning(f"Failed to get video duration: {e}")
            return 0.0

    def _slice_video(
        self,
        video_path: str,
        output_dir: str,
        segment_duration: int = SEGMENT_DURATION
    ) -> List[Tuple[str, float, float]]:
        """
        将视频切分为多个片段

        Args:
            video_path: 输入视频路径
            output_dir: 输出目录
            segment_duration: 每个片段的时长（秒）

        Returns:
            List of (segment_path, start_time, end_time) tuples
        """
        # 获取视频总时长
        total_duration = self._get_video_duration(video_path)
        if total_duration <= 0:
            raise HighlightAnalysisError("Cannot determine video duration")

        segments = []
        segment_index = 0
        current_time = 0.0

        while current_time < total_duration:
            segment_start = current_time
            segment_end = min(current_time + segment_duration, total_duration)
            segment_path = os.path.join(output_dir, f"segment_{segment_index:03d}.mp4")

            try:
                # 使用 -c copy 进行快速切片（不重新编码）
                result = subprocess.run(
                    [
                        'ffmpeg', '-y',
                        '-ss', str(segment_start),
                        '-i', video_path,
                        '-t', str(segment_end - segment_start),
                        '-c', 'copy',
                        '-avoid_negative_ts', 'make_zero',
                        segment_path
                    ],
                    capture_output=True,
                    text=True,
                    timeout=120
                )

                if result.returncode == 0 and os.path.exists(segment_path):
                    segments.append((segment_path, segment_start, segment_end))
                    logger.info(
                        f"Created segment {segment_index}: {segment_start:.2f}s - {segment_end:.2f}s"
                    )
                else:
                    logger.error(f"Failed to create segment {segment_index}: {result.stderr}")

            except subprocess.TimeoutExpired:
                logger.error(f"Segment {segment_index} creation timed out")
            except Exception as e:
                logger.error(f"Error creating segment {segment_index}: {e}")

            segment_index += 1
            current_time += segment_duration

        logger.info(f"Total segments created: {len(segments)}")
        return segments

    def _upload_segment_to_s3(
        self,
        segment_path: str,
        s3_bucket: str,
        base_key: str,
        segment_index: int
    ) -> str:
        """上传片段到 S3 并返回 S3 URI"""
        segment_key = f"{base_key}_segments/segment_{segment_index:03d}.mp4"
        self.s3_client.upload_file(segment_path, s3_bucket, segment_key)
        return f"s3://{s3_bucket}/{segment_key}"

    def _analyze_segment(
        self,
        segment_s3_uri: str,
        segment_start: float,
        segment_end: float,
        prompt: str,
        segment_index: int
    ) -> List[HighlightSegment]:
        """
        分析单个视频片段（遵循 Nova 2 多模态最佳实践）

        Args:
            segment_s3_uri: 片段的 S3 URI
            segment_start: 片段在原视频中的起始时间
            segment_end: 片段在原视频中的结束时间
            prompt: 用户提示词
            segment_index: 片段索引

        Returns:
            映射到原视频时间轴的高光片段列表
        """
        segment_duration = segment_end - segment_start

        # 构建 System Prompt（人设和响应风格）和 User Prompt（任务定义和指令）
        system_prompt = self._build_system_prompt()
        user_prompt = self._build_segment_prompt(prompt, segment_duration)

        try:
            logger.info(f"Analyzing segment {segment_index}: {segment_start:.2f}s - {segment_end:.2f}s")
            response_text = self._call_nova_vlm(segment_s3_uri, user_prompt, system_prompt)

            # 由于使用了 Assistant 预填充 '['，需要补全 JSON 数组格式
            if response_text and not response_text.strip().startswith('['):
                response_text = '[' + response_text

            # 解析响应
            _, highlights = self._parse_response(response_text, segment_duration)

            # 将时间戳映射到原视频时间轴
            mapped_highlights = []
            for h in highlights:
                mapped_highlight = HighlightSegment(
                    start_time=h.start_time + segment_start,
                    end_time=h.end_time + segment_start,
                    description=h.description,
                    scene_type=h.scene_type
                )
                mapped_highlights.append(mapped_highlight)
                logger.info(
                    f"Segment {segment_index} highlight: {mapped_highlight.start_time:.2f}s - "
                    f"{mapped_highlight.end_time:.2f}s: {mapped_highlight.description[:50]}"
                )

            return mapped_highlights

        except Exception as e:
            logger.error(f"Failed to analyze segment {segment_index}: {e}")
            return []

    def _analyze_segments_parallel(
        self,
        segments: List[Tuple[str, float, float]],
        s3_bucket: str,
        base_key: str,
        prompt: str
    ) -> List[HighlightSegment]:
        """
        并行分析所有视频片段

        Args:
            segments: [(segment_path, start_time, end_time), ...]
            s3_bucket: S3 存储桶
            base_key: 基础 S3 key
            prompt: 用户提示词

        Returns:
            合并后的高光片段列表
        """
        all_highlights = []

        with ThreadPoolExecutor(max_workers=MAX_PARALLEL_WORKERS) as executor:
            # 提交所有分析任务
            future_to_segment = {}
            for idx, (segment_path, start_time, end_time) in enumerate(segments):
                # 上传片段到 S3
                segment_uri = self._upload_segment_to_s3(
                    segment_path, s3_bucket, base_key, idx
                )

                # 提交分析任务
                future = executor.submit(
                    self._analyze_segment,
                    segment_uri,
                    start_time,
                    end_time,
                    prompt,
                    idx
                )
                future_to_segment[future] = idx

            # 收集结果
            for future in as_completed(future_to_segment):
                segment_idx = future_to_segment[future]
                try:
                    highlights = future.result()
                    all_highlights.extend(highlights)
                    logger.info(f"Segment {segment_idx} analysis completed with {len(highlights)} highlights")
                except Exception as e:
                    logger.error(f"Segment {segment_idx} analysis failed: {e}")

        return all_highlights

    def _merge_highlights(
        self,
        highlights: List[HighlightSegment],
        overlap_threshold: float = 2.0,
        max_merged_duration: float = 20.0
    ) -> List[HighlightSegment]:
        """
        合并重叠的高光片段

        Args:
            highlights: 所有高光片段
            overlap_threshold: 重叠阈值（秒），时间差小于此值的片段会被合并
            max_merged_duration: 合并后的最大时长（秒），超过此值不再合并

        Returns:
            去重合并后的高光片段列表
        """
        if not highlights:
            return []

        # 按起始时间排序
        sorted_highlights = sorted(highlights, key=lambda h: h.start_time)

        merged = [sorted_highlights[0]]

        for current in sorted_highlights[1:]:
            last = merged[-1]

            # 计算合并后的时长
            potential_end = max(last.end_time, current.end_time)
            potential_duration = potential_end - last.start_time

            # 检查是否重叠或接近，且合并后不超过最大时长
            if (current.start_time <= last.end_time + overlap_threshold and
                potential_duration <= max_merged_duration):
                # 合并片段：扩展时间范围，合并描述
                merged_description = last.description
                if current.description not in last.description:
                    merged_description = f"{last.description}; {current.description}"

                # 选择更重要的场景类型（Goal > Climax > Action > Transition）
                scene_priority = {'Goal': 4, 'Climax': 3, 'Action': 2, 'Transition': 1}
                merged_scene_type = last.scene_type if scene_priority.get(last.scene_type, 0) >= scene_priority.get(current.scene_type, 0) else current.scene_type

                merged[-1] = HighlightSegment(
                    start_time=last.start_time,
                    end_time=potential_end,
                    description=merged_description,
                    scene_type=merged_scene_type
                )
            else:
                # 不重叠或合并后太长，添加新片段
                merged.append(current)

        logger.info(f"Merged {len(highlights)} highlights into {len(merged)} unique highlights")
        return merged

    def _validate_and_fix_types(
        self,
        highlights: List[HighlightSegment]
    ) -> List[HighlightSegment]:
        """
        验证并修正高光类型

        规则：
        1. Action 类型全部转换为 Climax（不使用 Action）
        2. 如果描述包含分号（多个场景），只保留第一个场景的描述

        Args:
            highlights: 高光片段列表

        Returns:
            修正后的高光片段列表
        """
        if not highlights:
            return []

        validated = []
        for h in highlights:
            scene_type = h.scene_type
            description = h.description

            # 检查是否包含分号（多场景），如果有只保留第一个
            if ';' in description:
                first_part = description.split(';')[0].strip()
                logger.warning(
                    f"Removing semicolon-combined scenes: '{description[:50]}...' -> '{first_part}'"
                )
                description = first_part

            # Action 类型转换为 Climax（不使用 Action 类型）
            if scene_type and scene_type.lower() == 'action':
                logger.warning(
                    f"Auto-fixing type: Action -> Climax: "
                    f"{h.start_time:.2f}s - {h.end_time:.2f}s: {description[:50]}"
                )
                scene_type = 'Climax'

            validated.append(HighlightSegment(
                start_time=h.start_time,
                end_time=h.end_time,
                description=description,
                scene_type=scene_type
            ))

        return validated

    def _extend_short_highlights(
        self,
        highlights: List[HighlightSegment],
        min_duration: float = 5.0,
        extend_amount: float = 3.0,
        video_duration: Optional[float] = None
    ) -> List[HighlightSegment]:
        """
        扩展过短的高光片段，确保每个片段至少有 min_duration 秒
        对于 Goal 类型，会更多地向后扩展以包含进球时刻和庆祝

        Args:
            highlights: 高光片段列表
            min_duration: 最小时长（秒）
            extend_amount: 向前/向后扩展的秒数
            video_duration: 视频总时长，用于边界检查

        Returns:
            扩展后的高光片段列表
        """
        if not highlights:
            return []

        extended = []
        for h in highlights:
            duration = h.end_time - h.start_time

            # Goal 类型使用更长的最小时长和更多向后扩展
            is_goal = h.scene_type and h.scene_type.lower() == 'goal'
            actual_min_duration = 12.0 if is_goal else min_duration

            if duration < actual_min_duration:
                # 计算需要扩展的总秒数
                needed = actual_min_duration - duration

                if is_goal:
                    # Goal: 更多向后扩展（包含进球和庆祝），少量向前扩展
                    extend_before = min(3.0, needed * 0.3)
                    extend_after = min(8.0, needed * 0.7 + 2)
                else:
                    # 其他类型：平均分配
                    extend_before = min(extend_amount, needed / 2 + 1)
                    extend_after = min(extend_amount, needed / 2 + 1)

                new_start = max(0, h.start_time - extend_before)
                new_end = h.end_time + extend_after

                # 如果有视频时长限制，确保不超过边界
                if video_duration:
                    new_end = min(new_end, video_duration)

                logger.info(
                    f"Extended {'Goal' if is_goal else 'highlight'}: {h.start_time:.2f}s-{h.end_time:.2f}s "
                    f"({duration:.1f}s) -> {new_start:.2f}s-{new_end:.2f}s "
                    f"({new_end - new_start:.1f}s)"
                )

                extended.append(HighlightSegment(
                    start_time=new_start,
                    end_time=new_end,
                    description=h.description,
                    scene_type=h.scene_type
                ))
            else:
                extended.append(h)

        return extended

    def _build_system_prompt(self) -> str:
        """构建 System Prompt - 仅包含人设和响应风格（遵循 Nova 2 多模态最佳实践）"""
        return """You are a professional soccer video analyst. You identify highlight moments with precise timestamps.

##Response Style##
- Output ONLY valid JSON array, no preamble or explanation
- Be accurate and conservative - when uncertain, use "Climax" not "Goal"
- Describe only what you actually see in the video"""

    def _build_segment_prompt(self, user_prompt: str, segment_duration: float) -> str:
        """构建 User Prompt - 包含任务定义、指令和格式（遵循 Nova 2 多模态最佳实践）"""
        max_time = f"{int(segment_duration // 60)}:{int(segment_duration % 60):02d}"

        return f"""##Task##
Identify highlight moments in this soccer video segment. Extract timestamps and classify each highlight.

##User Request##
{user_prompt}

##Context##
- Video duration: 00:00 to {max_time}
- On-screen timestamp overlay shows current time
- Two teams playing: call them "team1" and "team2" based on jersey color

##Classification Rules##
Step 1: Watch what happens to the ball after the shot
- Ball goes INTO the goal net → "Goal"
- Ball is stopped/saved/missed → "Climax"

Step 2: Verify
- "Goal": Ball MUST enter the goal
- "Climax": Ball did NOT enter goal

**ONLY output "Goal" or "Climax". Do NOT use any other type.**

##Instructions##
- ONE highlight per shot attempt
- Read timestamps from on-screen overlay
- Each highlight: 8-15 seconds duration
- **Description format**:
  - Goal: "team1 player shoots, ball enters goal"
  - Climax: "team1 player shoots, defended successfully"
- Identify team by jersey color (team1 or team2)
- Do NOT mention scores

##Output Format##
JSON array:
[{{"start_time": "MM:SS", "end_time": "MM:SS", "type": "Goal|Climax", "desc": "description"}}]

##Examples##
<example_correct>
Input: Ball goes into goal
Output: {{"start_time": "00:56", "end_time": "01:08", "type": "Goal", "desc": "team1 player shoots, ball enters goal"}}
</example_correct>

<example_correct>
Input: Shot is saved/blocked/missed
Output: {{"start_time": "00:14", "end_time": "00:25", "type": "Climax", "desc": "team2 player shoots, defended successfully"}}
</example_correct>

<example_wrong>
Wrong: {{"type": "Action", ...}}
Note: Do NOT use "Action" type. Only use "Goal" or "Climax".
</example_wrong>

##Output##
Return JSON array only. Empty array [] if no highlights found."""

    def _prepare_video_for_analysis(
        self,
        s3_bucket: str,
        s3_key: str
    ) -> Tuple[str, str, Optional[str]]:
        """
        准备视频用于分析，如果需要则进行转码

        Returns:
            (bucket, key, temp_dir) - 转码后的 S3 路径
        """
        # 创建临时目录（在函数结束前保持有效）
        tmp_dir = tempfile.mkdtemp()

        try:
            local_path = os.path.join(tmp_dir, 'original_video.mp4')

            logger.info(f"Downloading video from s3://{s3_bucket}/{s3_key}")
            self.s3_client.download_file(s3_bucket, s3_key, local_path)

            # 检测编解码器
            codec = self._get_video_codec(local_path)

            if codec not in UNSUPPORTED_CODECS:
                logger.info(f"Video codec {codec} is supported, no transcoding needed")
                return s3_bucket, s3_key, None

            # 需要转码
            logger.info(f"Video codec {codec} is not supported, transcoding to H.264")
            transcoded_path = os.path.join(tmp_dir, 'transcoded_video.mp4')

            if not self._transcode_video(local_path, transcoded_path):
                raise HighlightAnalysisError("Video transcoding failed")

            # 上传转码后的视频到 S3
            transcoded_key = s3_key.rsplit('.', 1)[0] + '_h264.mp4'
            logger.info(f"Uploading transcoded video to s3://{s3_bucket}/{transcoded_key}")
            self.s3_client.upload_file(transcoded_path, s3_bucket, transcoded_key)

            return s3_bucket, transcoded_key, None

        finally:
            # 清理临时目录
            try:
                shutil.rmtree(tmp_dir)
            except Exception as e:
                logger.warning(f"Failed to cleanup temp dir: {e}")

    def analyze_video(
        self,
        video_id: str,
        s3_bucket: str,
        s3_key: str,
        prompt: str,
        video_duration: Optional[float] = None
    ) -> HighlightAnalysisResult:
        """
        分析视频并识别高光时刻（使用切片策略提高准确性）

        Args:
            video_id: 视频 ID
            s3_bucket: S3 存储桶名称
            s3_key: S3 对象键
            prompt: 用户提示词
            video_duration: 视频时长（秒）

        Returns:
            HighlightAnalysisResult 包含高光片段列表
        """
        analysis_start_time = datetime.now(timezone.utc)

        logger.info(
            "Starting highlight analysis with slicing strategy",
            extra={
                "video_id": video_id,
                "s3_bucket": s3_bucket,
                "s3_key": s3_key,
                "prompt_length": len(prompt)
            }
        )

        # 创建临时目录用于视频处理
        tmp_dir = tempfile.mkdtemp()

        try:
            # 下载视频到本地
            local_video_path = os.path.join(tmp_dir, 'source_video.mp4')
            logger.info(f"Downloading video from s3://{s3_bucket}/{s3_key}")
            self.s3_client.download_file(s3_bucket, s3_key, local_video_path)

            # 检查并转码（如果需要）
            codec = self._get_video_codec(local_video_path)
            if codec in UNSUPPORTED_CODECS:
                logger.info(f"Video codec {codec} not supported, transcoding to H.264")
                transcoded_path = os.path.join(tmp_dir, 'transcoded_video.mp4')
                if not self._transcode_video(local_video_path, transcoded_path):
                    raise HighlightAnalysisError("Video transcoding failed")
                local_video_path = transcoded_path

            # 获取视频实际时长
            actual_duration = self._get_video_duration(local_video_path)
            if video_duration is None:
                video_duration = actual_duration

            # 切分视频为多个片段
            segments_dir = os.path.join(tmp_dir, 'segments')
            os.makedirs(segments_dir, exist_ok=True)

            logger.info(f"Slicing video into {SEGMENT_DURATION}s segments")
            segments = self._slice_video(local_video_path, segments_dir, SEGMENT_DURATION)

            if not segments:
                raise HighlightAnalysisError("Failed to create video segments")

            logger.info(f"Created {len(segments)} segments, starting parallel analysis")

            # 并行分析所有片段
            base_key = s3_key.rsplit('.', 1)[0]  # 移除文件扩展名
            all_highlights = self._analyze_segments_parallel(
                segments, s3_bucket, base_key, prompt
            )

            # 合并和去重高光片段
            merged_highlights = self._merge_highlights(all_highlights)

            # 验证并修正类型（确保描述与类型一致）
            validated_types = self._validate_and_fix_types(merged_highlights)
            logger.info(f"Validated and fixed types for {len(validated_types)} highlights")

            # 扩展过短的高光片段（确保 Remotion 渲染时有足够素材）
            # extend_amount=7.0 向后多延 7 秒，确保捕获完整进球瞬间和庆祝
            extended_highlights = self._extend_short_highlights(
                validated_types,
                min_duration=6.0,
                extend_amount=7.0,  # 向后延 7 秒，确保捕获完整进球瞬间
                video_duration=video_duration
            )

            logger.info(f"Extended highlights: {len(merged_highlights)} -> checked for short clips")

            # 验证时间范围，过滤无效高光
            validated_highlights = []
            for h in extended_highlights:
                # 过滤掉无效时间戳（start_time=0 且 end_time 较小的，通常是 --:-- 解析失败）
                if h.start_time == 0 and h.end_time < 20:
                    logger.warning(
                        f"Filtering invalid highlight (likely --:-- timestamp): "
                        f"{h.start_time:.2f}s - {h.end_time:.2f}s: {h.description[:50]}"
                    )
                    continue

                if h.start_time >= 0 and h.end_time <= video_duration:
                    validated_highlights.append(h)
                else:
                    logger.warning(
                        f"Highlight outside video bounds: {h.start_time:.2f}s - {h.end_time:.2f}s "
                        f"(video duration: {video_duration:.2f}s)"
                    )

            # 计算分析时间
            analysis_end_time = datetime.now(timezone.utc)
            analysis_time = (analysis_end_time - analysis_start_time).total_seconds()

            # 计算总高光时长
            total_highlight_duration = sum(h.end_time - h.start_time for h in validated_highlights)

            result = HighlightAnalysisResult(
                video_id=video_id,
                summary=f"视频切片分析完成，共分析 {len(segments)} 个片段",
                highlights=validated_highlights,
                total_highlight_duration=total_highlight_duration,
                analysis_time_seconds=analysis_time
            )

            logger.info(
                "Highlight analysis completed",
                extra={
                    "video_id": video_id,
                    "segments_analyzed": len(segments),
                    "raw_highlights": len(all_highlights),
                    "merged_highlights": len(validated_highlights),
                    "total_highlight_duration": total_highlight_duration,
                    "analysis_time": analysis_time
                }
            )

            return result

        finally:
            # 清理临时目录
            try:
                shutil.rmtree(tmp_dir)
                logger.info("Cleaned up temporary files")
            except Exception as e:
                logger.warning(f"Failed to cleanup temp dir: {e}")

    def _call_nova_vlm(self, video_s3_uri: str, prompt: str, system_prompt: str = None) -> str:
        """
        调用 Nova VLM 分析视频（遵循 Nova 2 多模态最佳实践）

        Args:
            video_s3_uri: 视频的 S3 URI
            prompt: 用户提示词（任务定义、指令、格式）
            system_prompt: 系统提示词（人设、响应风格）

        Returns:
            模型响应文本
        """
        logger.info(
            "Calling Nova VLM",
            extra={
                "model": NOVA_MODEL_ID,
                "video_uri": video_s3_uri
            }
        )

        # 构建 API 请求参数（遵循 Nova 2 最佳实践 9.3.4 视频时间戳提取）
        api_params = {
            'modelId': NOVA_MODEL_ID,
            # 消息顺序：视频内容在前，文本提示词在后（多模态最佳实践）
            'messages': [
                {
                    'role': 'user',
                    'content': [
                        {
                            'video': {
                                'format': 'mp4',
                                'source': {
                                    's3Location': {
                                        'uri': video_s3_uri
                                    }
                                }
                            }
                        },
                        {
                            'text': prompt
                        }
                    ]
                },
                # 预填充 Assistant 响应，强制 JSON 数组输出（非推理模式最佳实践 7.5）
                {
                    'role': 'assistant',
                    'content': [
                        {
                            'text': '['
                        }
                    ]
                }
            ],
            # 视频时间戳提取推荐 temperature=0（最佳实践 9.3.4）
            'inferenceConfig': {
                'maxTokens': 65535,
                'temperature': 0.0,
                'topP': 0.9
            }
            # 暂不启用推理模式，先测试非推理模式 + 预填充的效果
        }

        # 添加 System Prompt（如果提供）
        if system_prompt:
            api_params['system'] = [{'text': system_prompt}]

        # 使用 Converse API 调用 Nova 模型
        response = self.bedrock_client.converse(**api_params)

        # 提取响应文本
        logger.info(f"Nova VLM response keys: {response.keys()}")

        if 'output' in response and 'message' in response['output']:
            content = response['output']['message'].get('content', [])
            logger.info(f"Response content count: {len(content)}")

            # 遍历所有内容块，找到 text 类型的响应
            for item in content:
                if 'text' in item:
                    return item['text']

            # 如果没找到 text，记录内容类型
            content_types = [list(item.keys()) for item in content]
            logger.warning(f"No text found in content. Content types: {content_types}")

        logger.error(f"Unexpected response structure: {response}")
        raise ValueError("Unexpected response format from Nova VLM")

    def _parse_timestamp(self, timestamp: Any) -> float:
        """将 MM:SS 格式或数字转换为秒数"""
        if isinstance(timestamp, (int, float)):
            return float(timestamp)
        if isinstance(timestamp, str):
            # 跳过无效的时间戳格式 (如 --:--, N/A 等)
            if '--' in timestamp or not timestamp or timestamp.lower() in ('n/a', 'null', 'none'):
                logger.warning(f"Invalid timestamp format: {timestamp}, returning 0.0")
                return 0.0

            try:
                # 尝试解析 MM:SS 或 HH:MM:SS 格式
                parts = timestamp.split(':')
                if len(parts) == 2:
                    # MM:SS
                    minutes, seconds = parts
                    return int(minutes) * 60 + float(seconds)
                elif len(parts) == 3:
                    # HH:MM:SS
                    hours, minutes, seconds = parts
                    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
                else:
                    # 尝试直接转为浮点数
                    return float(timestamp)
            except (ValueError, TypeError) as e:
                logger.warning(f"Failed to parse timestamp '{timestamp}': {e}")
                return 0.0
        return 0.0

    def _parse_response(
        self,
        response_text: str,
        video_duration: Optional[float] = None
    ) -> tuple[str, List[HighlightSegment]]:
        """
        解析 VLM 响应文本

        Args:
            response_text: VLM 响应文本
            video_duration: 视频时长用于验证

        Returns:
            (summary, highlights) 元组
        """
        # 尝试提取 JSON 块
        json_match = re.search(r'```json\s*([\s\S]*?)\s*```', response_text)
        if json_match:
            json_str = json_match.group(1)
        else:
            # 尝试直接解析数组或对象
            json_match = re.search(r'(\[[\s\S]*\]|\{[\s\S]*\})', response_text)
            if json_match:
                json_str = json_match.group(0)
            else:
                raise ValueError("No JSON found in response")

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON: {str(e)}")

        # 支持数组格式和对象格式
        if isinstance(data, list):
            summary = '视频高光分析完成'
            highlights_data = data
        else:
            summary = data.get('summary', '视频高光分析完成')
            highlights_data = data.get('highlights', [])

        highlights = []
        for h in highlights_data:
            # 支持新旧两种字段名格式
            start = self._parse_timestamp(h.get('start') or h.get('start_time', '00:00'))
            end = self._parse_timestamp(h.get('end') or h.get('end_time', '00:05'))
            description = h.get('desc') or h.get('description', '')
            scene_type = h.get('type') or h.get('scene_type', 'Action')

            # 验证时间范围
            if video_duration:
                start = max(0, min(start, video_duration))
                end = max(start + 1, min(end, video_duration))

            # 确保有效的时间段
            if end > start:
                highlights.append(HighlightSegment(
                    start_time=start,
                    end_time=end,
                    description=description,
                    scene_type=scene_type
                ))

        # 按时间排序
        highlights.sort(key=lambda h: h.start_time)

        return summary, highlights


class HighlightAnalysisError(Exception):
    """高光分析错误"""
    pass
