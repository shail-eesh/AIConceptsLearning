import {loadFont as loadInter} from '@remotion/google-fonts/Inter';
import {loadFont as loadMono} from '@remotion/google-fonts/JetBrainsMono';

const inter = loadInter('normal', {weights: ['400', '500', '600', '700', '800'], subsets: ['latin']});
const mono = loadMono('normal', {weights: ['400', '600'], subsets: ['latin']});

export const FONT = inter.fontFamily;
export const MONO = mono.fontFamily;

// One palette for the whole series. Colour carries meaning, consistently:
// amber = the LLM (probabilistic), green = deterministic code, purple = retrieval/RAG,
// blue = infrastructure/flow, teal = async/events, red = danger/rejected.
export const C = {
  bg: '#0A0F1E',
  bg2: '#0F1730',
  panel: '#131C33',
  panel2: '#1A2542',
  border: '#2A3656',
  text: '#E8ECF5',
  muted: '#8C97B2',
  dim: '#55607C',
  blue: '#5B8CFF',
  green: '#2FD08A',
  amber: '#FFB547',
  purple: '#A78BFA',
  teal: '#2DD4BF',
  red: '#FF5C6C',
  pink: '#F472B6',
};

export const FPS = 30;
export const W = 1920;
export const H = 1080;
