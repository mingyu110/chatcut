import { renderMediaOnLambda } from "@remotion/lambda-client";

async function test() {
  try {
    console.log("Starting render...");
    const result = await renderMediaOnLambda({
      region: "us-east-1",
      functionName: "remotion-render-4-0-405-mem3008mb-disk2048mb-900sec",
      serveUrl: "https://remotionlambda-useast1-ut56s6bsgo.s3.us-east-1.amazonaws.com/sites/chatcut/index.html",
      composition: "Highlight",
      codec: "h264",
      inputProps: {
        scenes: [],
        transition: "none",
        transitionDuration: 0
      },
      outName: "test-sdk-output.mp4",
      bucketName: "remotionlambda-useast1-ut56s6bsgo",
      privacy: "public",
      timeoutInMilliseconds: 900000,
      logLevel: "verbose"
    });
    console.log("Render started:", result);
  } catch (error) {
    console.error("Error:", error.message);
    console.error("Stack:", error.stack);
  }
}

test();
