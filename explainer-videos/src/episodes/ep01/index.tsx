import {Episode, episodeDuration} from '../../lib/Episode';
import type {EpisodeEntry} from '../../lib/registry';
import type {Script} from '../../lib/timeline';
import script from '../../../episodes/ep01/script.json';
import timing from './timing.json';
import {ep01Scenes} from './scenes';

const s = script as Script;

export const episode: EpisodeEntry = {
  id: 'EP01-BigPicture',
  component: () => <Episode script={s} timing={timing} scenes={ep01Scenes} />,
  durationInFrames: episodeDuration(s, timing),
};
