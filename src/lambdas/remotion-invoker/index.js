/**
 * Remotion Invoker Lambda
 *
 * 中间层 Lambda，使用 Remotion SDK 调用 Remotion Lambda 进行视频渲染。
 * Python 后端通过调用此 Lambda 来触发渲染，避免直接调用 Remotion Lambda 的复杂性。
 */

const { renderMediaOnLambda, getRenderProgress } = require("@remotion/lambda-client");

const REMOTION_FUNCTION_NAME = process.env.REMOTION_FUNCTION_NAME || "remotion-render-4-0-405-mem3008mb-disk2048mb-900sec";
const REMOTION_SERVE_URL = process.env.REMOTION_SERVE_URL || "https://remotionlambda-useast1-ut56s6bsgo.s3.us-east-1.amazonaws.com/sites/chatcut/index.html";
const REMOTION_BUCKET = process.env.REMOTION_BUCKET || "remotionlambda-useast1-ut56s6bsgo";
const AWS_REGION = process.env.AWS_REGION || "us-east-1";

exports.handler = async (event) => {
  console.log("Remotion Invoker received event:", JSON.stringify(event));

  try {
    const { action, ...params } = event;

    if (action === "render") {
      return await handleRender(params);
    } else if (action === "progress") {
      return await handleProgress(params);
    } else {
      return {
        statusCode: 400,
        body: JSON.stringify({ error: `Unknown action: ${action}` })
      };
    }
  } catch (error) {
    console.error("Error:", error);
    return {
      statusCode: 500,
      body: JSON.stringify({
        error: error.message,
        stack: error.stack
      })
    };
  }
};

/**
 * 启动渲染任务
 */
async function handleRender(params) {
  const {
    videoId,
    renderId,
    scenes,
    transition = "crossfade",
    transitionDuration = 15,
    resolution = "1080p",
    outName
  } = params;

  // 根据分辨率选择 composition
  const compositionMap = {
    "720p": "Highlight720p",
    "1080p": "Highlight",
    "4k": "Highlight4K"
  };
  const composition = compositionMap[resolution] || "Highlight";

  // 构建输出文件名
  const outputName = outName || `renders/${videoId}/${renderId}/highlight.mp4`;

  console.log(`Starting render: composition=${composition}, scenes=${scenes.length}, output=${outputName}`);

  const result = await renderMediaOnLambda({
    region: AWS_REGION,
    functionName: REMOTION_FUNCTION_NAME,
    serveUrl: REMOTION_SERVE_URL,
    composition: composition,
    codec: "h264",
    inputProps: {
      scenes: scenes,
      transition: transition,
      transitionDuration: transitionDuration
    },
    outName: outputName,
    bucketName: REMOTION_BUCKET,
    privacy: "private",
    timeoutInMilliseconds: 900000,
    logLevel: "info"
  });

  console.log("Render started:", result);

  return {
    statusCode: 200,
    body: JSON.stringify({
      success: true,
      renderId: result.renderId,
      bucketName: result.bucketName,
      folderInS3Console: result.folderInS3Console
    })
  };
}

/**
 * 查询渲染进度
 */
async function handleProgress(params) {
  const { remotionRenderId } = params;

  if (!remotionRenderId) {
    return {
      statusCode: 400,
      body: JSON.stringify({ error: "Missing remotionRenderId" })
    };
  }

  const progress = await getRenderProgress({
    renderId: remotionRenderId,
    bucketName: REMOTION_BUCKET,
    region: AWS_REGION,
    functionName: REMOTION_FUNCTION_NAME
  });

  console.log("Render progress:", progress);

  // 计算进度百分比
  let progressPercent = 0;
  if (progress.done) {
    progressPercent = 100;
  } else if (progress.overallProgress) {
    progressPercent = Math.round(progress.overallProgress * 100);
  }

  // 获取输出 URL
  let outputUrl = null;
  if (progress.done && progress.outputFile) {
    outputUrl = progress.outputFile;
  }

  // 检查错误
  let errorMessage = null;
  if (progress.fatalErrorEncountered) {
    const errors = progress.errors || [];
    errorMessage = errors.length > 0 ? errors[0].message : "Unknown error";
  }

  return {
    statusCode: 200,
    body: JSON.stringify({
      success: true,
      done: progress.done || false,
      progress: progressPercent,
      framesRendered: progress.framesRendered || 0,
      outputUrl: outputUrl,
      error: errorMessage
    })
  };
}
