import React from 'react';
import {Composition, Folder} from 'remotion';
import {discoverEpisodes} from './lib/registry';

const episodes = discoverEpisodes();

export const RemotionRoot: React.FC = () => {
  return (
    <Folder name="Episodes">
      {episodes.map((e) => (
        <Composition key={e.id} id={e.id} component={e.component} durationInFrames={e.durationInFrames} fps={30} width={1920} height={1080} />
      ))}
    </Folder>
  );
};
