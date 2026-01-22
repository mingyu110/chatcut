/**
 * Remotion Fargate 渲染脚本
 *
 * 环境变量:
 * - RENDER_PARAMS: JSON 格式的渲染参数
 * - OUTPUT_BUCKET: S3 输出 bucket
 * - OUTPUT_KEY: S3 输出路径
 * - AWS_REGION: AWS 区域
 *
 * 或命令行参数:
 * node render.mjs --params='{"scenes":[...]}' --output=/output/video.mp4
 */

import { bundle } from '@remotion/bundler';
import { renderMedia, selectComposition } from '@remotion/renderer';
import { S3Client, PutObjectCommand } from '@aws-sdk/client-s3';
import { DynamoDBClient, UpdateItemCommand } from '@aws-sdk/client-dynamodb';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// 解析参数
function parseArgs() {
  const args = process.argv.slice(2);
  const params = {};

  // 从环境变量读取
  if (process.env.RENDER_PARAMS) {
    try {
      Object.assign(params, JSON.parse(process.env.RENDER_PARAMS));
    } catch (e) {
      console.error('Failed to parse RENDER_PARAMS:', e);
    }
  }

  // 从命令行参数读取
  args.forEach(arg => {
    if (arg.startsWith('--params=')) {
      try {
        Object.assign(params, JSON.parse(arg.slice(9)));
      } catch (e) {
        console.error('Failed to parse --params:', e);
      }
    } else if (arg.startsWith('--output=')) {
      params.outputPath = arg.slice(9);
    } else if (arg.startsWith('--job-id=')) {
      params.jobId = arg.slice(9);
    }
  });

  // 环境变量覆盖
  params.outputBucket = process.env.OUTPUT_BUCKET || params.outputBucket;
  params.outputKey = process.env.OUTPUT_KEY || params.outputKey;
  params.region = process.env.AWS_REGION || params.region || 'us-east-1';
  params.jobId = process.env.JOB_ID || params.jobId;
  params.videoId = process.env.VIDEO_ID || params.videoId;
  params.renderJobsTable = process.env.RENDER_JOBS_TABLE || params.renderJobsTable || 'RenderJobs';

  return params;
}

// 更新渲染进度到 DynamoDB
async function updateProgress(dynamodb, jobId, tableName, progress, status = 'rendering') {
  if (!jobId || !tableName) return;

  try {
    await dynamodb.send(new UpdateItemCommand({
      TableName: tableName,
      Key: { job_id: { S: jobId } },
      UpdateExpression: 'SET progress = :progress, #status = :status, updated_at = :updated',
      ExpressionAttributeNames: { '#status': 'status' },
      ExpressionAttributeValues: {
        ':progress': { N: String(Math.round(progress)) },
        ':status': { S: status },
        ':updated': { S: new Date().toISOString() }
      }
    }));
  } catch (e) {
    console.error('Failed to update progress:', e);
  }
}

// 上传到 S3
async function uploadToS3(s3, bucket, key, filePath) {
  const fileStream = fs.createReadStream(filePath);
  const fileStats = fs.statSync(filePath);

  await s3.send(new PutObjectCommand({
    Bucket: bucket,
    Key: key,
    Body: fileStream,
    ContentLength: fileStats.size,
    ContentType: 'video/mp4'
  }));

  return `s3://${bucket}/${key}`;
}

async function main() {
  const params = parseArgs();

  console.log('Render params:', JSON.stringify(params, null, 2));

  // 验证必要参数
  if (!params.scenes || params.scenes.length === 0) {
    throw new Error('scenes is required');
  }

  const s3 = new S3Client({ region: params.region });
  const dynamodb = new DynamoDBClient({ region: params.region });

  // 选择 composition
  const compositionId = params.resolution === '720p' ? 'Highlight720p'
    : params.resolution === '4k' ? 'Highlight4K'
    : 'Highlight';

  const inputProps = {
    scenes: params.scenes,
    transition: params.transition || 'crossfade',
    transitionDuration: params.transitionDuration || 15
  };

  console.log(`Using composition: ${compositionId}`);
  console.log('Input props:', JSON.stringify(inputProps, null, 2));

  // 使用已打包的 bundle (Docker 镜像内)
  const bundlePath = path.join(__dirname, 'build', 'bundle.js');
  const bundleExists = fs.existsSync(bundlePath);

  let bundleLocation;
  if (bundleExists) {
    // 使用预打包的 bundle
    bundleLocation = path.join(__dirname, 'build');
    console.log('Using pre-built bundle:', bundleLocation);
  } else {
    // 动态打包 (开发模式)
    console.log('Bundling Remotion project...');
    bundleLocation = await bundle({
      entryPoint: path.join(__dirname, 'src', 'index.ts'),
      webpackOverride: (config) => config,
    });
    console.log('Bundle created at:', bundleLocation);
  }

  // 选择 composition
  const composition = await selectComposition({
    serveUrl: bundleLocation,
    id: compositionId,
    inputProps,
  });

  console.log('Composition selected:', composition.id);
  console.log('Duration:', composition.durationInFrames, 'frames');

  // 本地输出路径
  const outputPath = params.outputPath || '/output/output.mp4';
  const outputDir = path.dirname(outputPath);
  if (!fs.existsSync(outputDir)) {
    fs.mkdirSync(outputDir, { recursive: true });
  }

  // 渲染视频
  console.log('Starting render...');
  await updateProgress(dynamodb, params.jobId, params.renderJobsTable, 0, 'rendering');

  await renderMedia({
    composition,
    serveUrl: bundleLocation,
    codec: 'h264',
    outputLocation: outputPath,
    inputProps,
    onProgress: async ({ progress }) => {
      const percent = Math.round(progress * 100);
      console.log(`Render progress: ${percent}%`);
      await updateProgress(dynamodb, params.jobId, params.renderJobsTable, percent, 'rendering');
    },
    chromiumOptions: {
      enableMultiProcessOnLinux: true,
    },
  });

  console.log('Render completed:', outputPath);

  // 上传到 S3
  if (params.outputBucket && params.outputKey) {
    console.log(`Uploading to s3://${params.outputBucket}/${params.outputKey}`);
    const s3Url = await uploadToS3(s3, params.outputBucket, params.outputKey, outputPath);
    console.log('Uploaded:', s3Url);

    // 更新完成状态
    if (params.jobId) {
      await dynamodb.send(new UpdateItemCommand({
        TableName: params.renderJobsTable,
        Key: { job_id: { S: params.jobId } },
        UpdateExpression: 'SET progress = :progress, #status = :status, output_s3_key = :s3key, updated_at = :updated',
        ExpressionAttributeNames: { '#status': 'status' },
        ExpressionAttributeValues: {
          ':progress': { N: '100' },
          ':status': { S: 'completed' },
          ':s3key': { S: params.outputKey },
          ':updated': { S: new Date().toISOString() }
        }
      }));
    }
  }

  console.log('Done!');
}

main().catch(err => {
  console.error('Render failed:', err);

  // 更新失败状态
  const params = parseArgs();
  if (params.jobId && params.renderJobsTable) {
    const dynamodb = new DynamoDBClient({ region: params.region || 'us-east-1' });
    dynamodb.send(new UpdateItemCommand({
      TableName: params.renderJobsTable,
      Key: { job_id: { S: params.jobId } },
      UpdateExpression: 'SET #status = :status, error_message = :error, updated_at = :updated',
      ExpressionAttributeNames: { '#status': 'status' },
      ExpressionAttributeValues: {
        ':status': { S: 'failed' },
        ':error': { S: err.message },
        ':updated': { S: new Date().toISOString() }
      }
    })).catch(console.error);
  }

  process.exit(1);
});
