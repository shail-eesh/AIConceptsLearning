import type React from 'react';

// Every src/episodes/epNN/index.tsx exports `episode: EpisodeEntry`.
// Root.tsx discovers them automatically, so parallel work on different episodes
// never touches a shared file (no merge conflicts on registration).
export type EpisodeEntry = {
  id: string; // e.g. "EP02-Hexagonal" — also the render target name
  component: React.FC;
  durationInFrames: number;
};

declare const require: {
  context: (dir: string, deep: boolean, re: RegExp) => {keys: () => string[]; (k: string): {episode?: EpisodeEntry}};
};

export const discoverEpisodes = (): EpisodeEntry[] => {
  const ctx = require.context('../episodes', true, /^\.\/ep\d+\/index\.tsx$/);
  return ctx
    .keys()
    .sort()
    .map((k) => ctx(k).episode)
    .filter((e): e is EpisodeEntry => Boolean(e));
};
