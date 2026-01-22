import React from "react";
import {
  AbsoluteFill,
  Sequence,
  Video,
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  Easing,
  OffthreadVideo,
} from "remotion";

export interface Scene {
  src: string; // S3 URL or video source
  startTime: number; // Start time in the original video (seconds)
  endTime: number; // End time in the original video (seconds)
  sceneId?: string; // Optional scene identifier
}

export interface HighlightProps {
  scenes: Scene[];
  transition: "none" | "fade" | "crossfade" | "wipe";
  transitionDuration?: number; // Frames for transition (default 15 = 0.5s at 30fps)
}

const FadeTransition: React.FC<{
  progress: number;
  direction: "in" | "out";
}> = ({ progress, direction, children }) => {
  const opacity = direction === "in" ? progress : 1 - progress;
  return <div style={{ opacity }}>{children}</div>;
};

const CrossfadeTransition: React.FC<{
  progress: number;
  currentVideo: React.ReactNode;
  nextVideo: React.ReactNode;
}> = ({ progress, currentVideo, nextVideo }) => {
  return (
    <AbsoluteFill>
      <div style={{ opacity: 1 - progress }}>{currentVideo}</div>
      <div style={{ opacity: progress }}>{nextVideo}</div>
    </AbsoluteFill>
  );
};

const WipeTransition: React.FC<{
  progress: number;
  currentVideo: React.ReactNode;
  nextVideo: React.ReactNode;
}> = ({ progress, currentVideo, nextVideo }) => {
  return (
    <AbsoluteFill>
      <div
        style={{
          clipPath: `inset(0 ${(1 - progress) * 100}% 0 0)`,
          position: "absolute",
          width: "100%",
          height: "100%",
        }}
      >
        {nextVideo}
      </div>
      <div
        style={{
          clipPath: `inset(0 0 0 ${progress * 100}%)`,
          position: "absolute",
          width: "100%",
          height: "100%",
        }}
      >
        {currentVideo}
      </div>
    </AbsoluteFill>
  );
};

const SceneVideo: React.FC<{
  src: string;
  startTime: number;
  endTime: number;
}> = ({ src, startTime }) => {
  // Use OffthreadVideo for better performance with S3 sources
  return (
    <AbsoluteFill>
      <OffthreadVideo
        src={src}
        startFrom={Math.floor(startTime * 30)} // Convert seconds to frames
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
        }}
      />
    </AbsoluteFill>
  );
};

export const Highlight: React.FC<HighlightProps> = ({
  scenes,
  transition,
  transitionDuration = 15,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  if (scenes.length === 0) {
    return (
      <AbsoluteFill
        style={{
          backgroundColor: "#1a1a2e",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          color: "white",
          fontSize: 48,
        }}
      >
        No scenes to render
      </AbsoluteFill>
    );
  }

  // Calculate frame positions for each scene
  const sceneFrames: { startFrame: number; endFrame: number; scene: Scene }[] = [];
  let currentFrame = 0;

  scenes.forEach((scene, index) => {
    const sceneDuration = scene.endTime - scene.startTime;
    const sceneFrameCount = Math.ceil(sceneDuration * fps);

    sceneFrames.push({
      startFrame: currentFrame,
      endFrame: currentFrame + sceneFrameCount,
      scene,
    });

    currentFrame += sceneFrameCount;

    // Add transition frames (except for last scene)
    if (index < scenes.length - 1 && transition !== "none") {
      currentFrame += transitionDuration;
    }
  });

  // Render scenes with transitions
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {sceneFrames.map((sceneFrame, index) => {
        const { startFrame, endFrame, scene } = sceneFrame;
        const nextSceneFrame = sceneFrames[index + 1];

        // Calculate if we're in a transition
        const isInTransition =
          transition !== "none" &&
          nextSceneFrame &&
          frame >= endFrame &&
          frame < endFrame + transitionDuration;

        const transitionProgress = isInTransition
          ? interpolate(
              frame,
              [endFrame, endFrame + transitionDuration],
              [0, 1],
              { easing: Easing.inOut(Easing.ease) }
            )
          : 0;

        // Skip if we're past this scene and its transition
        if (
          frame >= endFrame + (nextSceneFrame && transition !== "none" ? transitionDuration : 0) &&
          index < sceneFrames.length - 1
        ) {
          return null;
        }

        // Skip if we haven't reached this scene yet
        if (frame < startFrame && index > 0) {
          return null;
        }

        const currentVideo = (
          <SceneVideo
            src={scene.src}
            startTime={scene.startTime}
            endTime={scene.endTime}
          />
        );

        const nextVideo = nextSceneFrame ? (
          <SceneVideo
            src={nextSceneFrame.scene.src}
            startTime={nextSceneFrame.scene.startTime}
            endTime={nextSceneFrame.scene.endTime}
          />
        ) : null;

        return (
          <Sequence
            key={scene.sceneId || index}
            from={startFrame}
            durationInFrames={
              endFrame -
              startFrame +
              (nextSceneFrame && transition !== "none" ? transitionDuration : 0)
            }
          >
            {isInTransition && nextVideo ? (
              transition === "crossfade" ? (
                <CrossfadeTransition
                  progress={transitionProgress}
                  currentVideo={currentVideo}
                  nextVideo={nextVideo}
                />
              ) : transition === "wipe" ? (
                <WipeTransition
                  progress={transitionProgress}
                  currentVideo={currentVideo}
                  nextVideo={nextVideo}
                />
              ) : (
                <FadeTransition progress={transitionProgress} direction="out">
                  {currentVideo}
                </FadeTransition>
              )
            ) : (
              currentVideo
            )}
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
