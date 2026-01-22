# Data Models

This directory contains the data models for the Video Pre-Analysis System.

## Overview

The data models are organized into four main modules:

1. **video.py** - Video metadata and status tracking
2. **scene.py** - Scene data and multi-dimensional features
3. **query.py** - Query conditions and results
4. **pre_analysis.py** - Pre-analysis results and progress tracking

## Models

### Video Models (`video.py`)

#### `Video`
Represents a video file with metadata and pre-analysis status.

**Key Fields:**
- `video_id`: Unique identifier
- `status`: Processing status (uploaded/pre_analyzing/indexed/pre_analysis_failed)
- `duration`: Video duration in seconds
- `scene_count`: Number of scenes detected
- `cost_usd`: Pre-analysis cost

**Methods:**
- `start_pre_analysis()`: Mark video as starting pre-analysis
- `complete_pre_analysis()`: Mark pre-analysis as complete
- `fail_pre_analysis()`: Mark pre-analysis as failed
- `to_dynamodb_item()`: Convert to DynamoDB format
- `from_dynamodb_item()`: Create from DynamoDB item

**Example:**
```python
from src.models import Video, VideoStatus

video = Video(
    video_id="vid_123",
    filename="my_video.mp4",
    s3_bucket="my-bucket",
    s3_key="videos/my_video.mp4",
    file_size=104857600,
    duration=300.5,
    resolution="1920x1080",
    format="mp4"
)

# Start pre-analysis
video.start_pre_analysis()

# Complete pre-analysis
video.complete_pre_analysis(
    scene_count=50,
    total_frames_sampled=300,
    sampling_rate_fps=1.0,
    token_count=10000,
    cost_usd=0.50
)
```

### Scene Models (`scene.py`)

#### `VisualFeatures`
Visual characteristics of a scene.

**Fields:**
- `action_intensity` (0.0-1.0): Level of movement
- `camera_movement`: Type (static/pan/zoom/tracking/handheld)
- `color_palette`: Dominant colors (warm/cool/neutral/vibrant/muted)
- `composition_quality` (0.0-1.0): Visual composition quality

#### `EmotionalFeatures`
Emotional characteristics of a scene.

**Fields:**
- `emotion_type`: Primary emotion (joy/excitement/sadness/anger/fear/surprise/neutral)
- `emotion_intensity` (0.0-1.0): Strength of emotion
- `facial_expressions`: List of expressions
- `audience_reaction`: Observable reaction (applause/laughter/silence/cheering)

#### `NarrativeFeatures`
Narrative characteristics of a scene.

**Fields:**
- `story_importance` (0.0-1.0): Significance to story
- `is_climax`: Whether this is a climactic moment
- `is_turning_point`: Whether this is a turning point
- `narrative_role`: Role in story (setup/conflict/climax/resolution)

#### `AudioFeatures`
Audio characteristics of a scene.

**Fields:**
- `music_intensity` (0.0-1.0): Strength of music
- `has_speech`: Presence of dialogue
- `sound_effects`: List of sound effects
- `audio_quality` (0.0-1.0): Audio clarity

#### `SceneFeatures`
Complete feature set aggregating all dimensions.

#### `Scene`
Represents a single scene with temporal boundaries and features.

**Key Fields:**
- `scene_id`: Unique identifier
- `video_id`: Parent video ID
- `start_time`, `end_time`, `duration`: Temporal boundaries
- `features`: Complete SceneFeatures
- `tags`: Descriptive tags
- `description`: Scene description

**Methods:**
- `to_dynamodb_item()`: Convert to DynamoDB format
- `from_dynamodb_item()`: Create from DynamoDB item
- `matches_tag()`: Check if scene has a tag
- `has_high_action()`: Check if action intensity is high
- `is_important()`: Check if narratively important

**Example:**
```python
from src.models import Scene, SceneFeatures, VisualFeatures, EmotionalFeatures, NarrativeFeatures, AudioFeatures

features = SceneFeatures(
    visual=VisualFeatures(
        action_intensity=0.85,
        camera_movement="tracking",
        color_palette="warm",
        composition_quality=0.9
    ),
    emotional=EmotionalFeatures(
        emotion_type="excitement",
        emotion_intensity=0.9
    ),
    narrative=NarrativeFeatures(
        story_importance=0.95,
        is_climax=True,
        is_turning_point=False,
        is_resolution=False,
        narrative_role="climax"
    ),
    audio=AudioFeatures(
        music_intensity=0.8,
        has_speech=True
    )
)

scene = Scene(
    scene_id="scene_001",
    video_id="vid_123",
    start_time=10.5,
    end_time=15.8,
    duration=5.3,
    features=features,
    tags=["action", "goal"],
    description="Player scores a goal"
)
```

### Query Models (`query.py`)

#### `RangeCondition`
Represents a range condition for numeric fields.

**Fields:**
- `operator`: Comparison operator (=, !=, >, >=, <, <=, in, contains)
- `value`: Value to compare against

**Methods:**
- `matches()`: Check if a value matches the condition

#### `QueryConditions`
Query conditions for scene search.

**Supports filtering by:**
- Visual features (action_intensity, camera_movement, etc.)
- Emotional features (emotion_type, emotion_intensity, etc.)
- Narrative features (story_importance, is_climax, etc.)
- Audio features (music_intensity, has_speech, etc.)
- Metadata (tags, objects, duration)
- Temporal ranges

**Example:**
```python
from src.models import QueryConditions, RangeCondition, ComparisonOperator

conditions = QueryConditions(
    action_intensity=RangeCondition(
        operator=ComparisonOperator.GREATER_THAN,
        value=0.7
    ),
    emotion_type="excitement",
    tags=["goal", "celebration"]
)
```

#### `ScoredScene`
Scene with match score from query.

#### `OptimizedScene`
Scene after optimization (deduplication, merging, filtering).

#### `QueryResult`
Complete query result with matched scenes and metadata.

**Fields:**
- `scenes`: List of OptimizedScene
- `total_matches`: Total number of matches
- `query_time_ms`: Query execution time
- `video_ids`: Videos searched

### Pre-Analysis Models (`pre_analysis.py`)

#### `NovaModelUsage`
Nova API usage statistics.

**Fields:**
- `model_name`: Model used (nova-lite-v2)
- `total_frames_analyzed`: Frames processed
- `sampling_rate_fps`: Sampling rate
- `total_tokens`: Tokens consumed
- `cost_usd`: Total cost

#### `SceneStatistics`
Aggregate statistics about detected scenes.

**Fields:**
- `total_scenes`: Number of scenes
- `avg_scene_duration`: Average duration
- `high_action_scenes`: Count of high-action scenes
- `climax_scenes`: Count of climax scenes
- `top_tags`: Most common tags

#### `PreAnalysisProgress`
Progress tracking for pre-analysis.

**Fields:**
- `status`: Current status
- `progress_percentage`: Progress (0-100)
- `current_stage`: Current processing stage
- `scenes_processed`: Scenes completed

#### `PreAnalysisResult`
Complete pre-analysis result.

**Fields:**
- `video_id`: Video identifier
- `scene_ids`: List of scene IDs
- `scene_statistics`: Aggregate statistics
- `nova_usage`: Model usage stats
- `start_time`, `end_time`: Timing information
- `status`: Completion status

**Methods:**
- `get_cost_per_minute()`: Calculate cost per minute
- `get_processing_speed_ratio()`: Calculate speed ratio
- `is_successful()`: Check if completed successfully

**Example:**
```python
from src.models import PreAnalysisResult, SceneStatistics, NovaModelUsage, PreAnalysisStatus

stats = SceneStatistics(
    total_scenes=50,
    avg_scene_duration=6.0,
    min_scene_duration=2.0,
    max_scene_duration=15.0
)

usage = NovaModelUsage(
    model_name="nova-lite",
    total_frames_analyzed=300,
    sampling_rate_fps=1.0,
    total_tokens=10000,
    api_calls=5,
    total_duration_seconds=30.5,
    cost_usd=0.50
)

result = PreAnalysisResult(
    video_id="vid_123",
    scene_ids=[f"scene_{i:03d}" for i in range(50)],
    scene_statistics=stats,
    nova_usage=usage,
    start_time="2024-12-17T10:00:00Z",
    end_time="2024-12-17T10:30:00Z",
    total_duration_seconds=1800.0,
    video_duration=300.0
)
```

## Validation

All models include validation in their `__post_init__` methods:

- Range validation (0.0-1.0 for scores)
- Enum validation (valid options for categorical fields)
- Temporal consistency (start_time < end_time)
- Data consistency (calculated vs provided values)

## DynamoDB Integration

Models that map to DynamoDB tables include:

- `to_dynamodb_item()`: Convert to DynamoDB format
- `from_dynamodb_item()`: Create from DynamoDB item

These methods handle:
- Type conversions (enum to string, etc.)
- Optional field handling
- Nested object serialization

## Testing

Run tests with:
```bash
pytest tests/test_models.py -v
```

All models have comprehensive test coverage including:
- Creation and validation
- DynamoDB serialization/deserialization
- Method functionality
- Edge cases and error conditions
