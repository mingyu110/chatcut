import React from "react";
import { Composition } from "remotion";
import { Highlight, HighlightProps } from "./compositions/Highlight";

export const Root: React.FC = () => {
  return (
    <>
      <Composition
        id="Highlight"
        component={Highlight}
        durationInFrames={300}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          scenes: [],
          transition: "fade",
          transitionDuration: 15,
        } as HighlightProps}
        calculateMetadata={({ props }) => {
          // Calculate total duration based on scenes
          const totalDuration = props.scenes.reduce(
            (sum, scene) => sum + (scene.endTime - scene.startTime),
            0
          );
          const transitionCount = Math.max(0, props.scenes.length - 1);
          const transitionFrames = transitionCount * (props.transitionDuration || 15);
          const totalFrames = Math.ceil(totalDuration * 30) + transitionFrames;

          return {
            durationInFrames: totalFrames || 300,
            fps: 30,
            width: 1920,
            height: 1080,
          };
        }}
      />

      <Composition
        id="Highlight720p"
        component={Highlight}
        durationInFrames={300}
        fps={30}
        width={1280}
        height={720}
        defaultProps={{
          scenes: [],
          transition: "fade",
          transitionDuration: 15,
        } as HighlightProps}
        calculateMetadata={({ props }) => {
          const totalDuration = props.scenes.reduce(
            (sum, scene) => sum + (scene.endTime - scene.startTime),
            0
          );
          const transitionCount = Math.max(0, props.scenes.length - 1);
          const transitionFrames = transitionCount * (props.transitionDuration || 15);
          const totalFrames = Math.ceil(totalDuration * 30) + transitionFrames;

          return {
            durationInFrames: totalFrames || 300,
            fps: 30,
            width: 1280,
            height: 720,
          };
        }}
      />

      <Composition
        id="Highlight4K"
        component={Highlight}
        durationInFrames={300}
        fps={30}
        width={3840}
        height={2160}
        defaultProps={{
          scenes: [],
          transition: "fade",
          transitionDuration: 15,
        } as HighlightProps}
        calculateMetadata={({ props }) => {
          const totalDuration = props.scenes.reduce(
            (sum, scene) => sum + (scene.endTime - scene.startTime),
            0
          );
          const transitionCount = Math.max(0, props.scenes.length - 1);
          const transitionFrames = transitionCount * (props.transitionDuration || 15);
          const totalFrames = Math.ceil(totalDuration * 30) + transitionFrames;

          return {
            durationInFrames: totalFrames || 300,
            fps: 30,
            width: 3840,
            height: 2160,
          };
        }}
      />
    </>
  );
};
