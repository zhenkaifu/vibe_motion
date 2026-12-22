export type ThemeId =
  | 'cyber-studio'
  | 'vox-editorial'
  | 'black-gold'
  | 'neon-pulse'
  | 'minimal-white';

export type VisualTheme = {
  id: ThemeId;
  label: string;
  isLight: boolean;
  bg: string;
  bgGradient: string;
  surface: string;
  surfaceActive: string;
  border: string;
  borderActive: string;
  text: string;
  muted: string;
  accent: string;
  accentBright: string;
  accentSecondary: string;
  accentGlow: string;
  gridColor: string;
  pattern: 'grid' | 'dots' | 'rings' | 'scan' | 'clean';
  subtitleBg: string;
  subtitleBorder: string;
  subtitleHighlight: string;
  fontDisplay: string;
  fontBody: string;
  fontMono: string;
};

const FONT_SANS = "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Inter', system-ui, sans-serif";
const FONT_SERIF = "'Noto Serif SC', 'Songti SC', 'STSong', Georgia, serif";
const FONT_MONO = "'SF Mono', 'JetBrains Mono', ui-monospace, monospace";

const BASE_THEMES: Record<ThemeId, VisualTheme> = {
  'cyber-studio': {
    id: 'cyber-studio',
    label: 'CYBER STUDIO',
    isLight: false,
    bg: '#060A14',
    bgGradient: 'radial-gradient(ellipse at 72% 24%, #112240 0%, #091021 48%, #050811 100%)',
    surface: 'rgba(15, 23, 42, 0.78)',
    surfaceActive: 'rgba(20, 36, 66, 0.92)',
    border: 'rgba(56, 189, 248, 0.22)',
    borderActive: 'rgba(56, 189, 248, 0.82)',
    text: '#F1F5F9',
    muted: '#94A3B8',
    accent: '#38BDF8',
    accentBright: '#7DD3FC',
    accentSecondary: '#818CF8',
    accentGlow: 'rgba(56, 189, 248, 0.35)',
    gridColor: 'rgba(56, 189, 248, 0.08)',
    pattern: 'grid',
    subtitleBg: 'rgba(6, 10, 20, 0.88)',
    subtitleBorder: 'rgba(56, 189, 248, 0.28)',
    subtitleHighlight: '#7DD3FC',
    fontDisplay: FONT_SANS,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
  },
  'vox-editorial': {
    id: 'vox-editorial',
    label: 'VOX EDITORIAL',
    isLight: true,
    bg: '#F4EFE4',
    bgGradient: 'radial-gradient(ellipse at 20% 15%, #FBF8F1 0%, #F3EDE0 55%, #E8DFCE 100%)',
    surface: 'rgba(255, 253, 248, 0.88)',
    surfaceActive: '#FFFFFF',
    border: 'rgba(22, 21, 19, 0.16)',
    borderActive: '#D94626',
    text: '#161513',
    muted: '#615B51',
    accent: '#D94626',
    accentBright: '#B93114',
    accentSecondary: '#C5832B',
    accentGlow: 'rgba(217, 70, 38, 0.22)',
    gridColor: 'rgba(22, 21, 19, 0.09)',
    pattern: 'dots',
    subtitleBg: 'rgba(22, 21, 19, 0.92)',
    subtitleBorder: 'rgba(217, 70, 38, 0.55)',
    subtitleHighlight: '#FF8A65',
    fontDisplay: FONT_SERIF,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
  },
  'black-gold': {
    id: 'black-gold',
    label: 'BLACK GOLD CINEMA',
    isLight: false,
    bg: '#080705',
    bgGradient: 'radial-gradient(ellipse at 66% 30%, #26190B 0%, #100B06 46%, #060504 100%)',
    surface: 'rgba(22, 17, 11, 0.82)',
    surfaceActive: 'rgba(38, 28, 16, 0.94)',
    border: 'rgba(232, 188, 102, 0.24)',
    borderActive: 'rgba(244, 212, 134, 0.88)',
    text: '#F7EFE0',
    muted: '#B5A184',
    accent: '#E8BC66',
    accentBright: '#FAE09E',
    accentSecondary: '#D98440',
    accentGlow: 'rgba(232, 188, 102, 0.34)',
    gridColor: 'rgba(232, 188, 102, 0.08)',
    pattern: 'rings',
    subtitleBg: 'rgba(10, 8, 5, 0.90)',
    subtitleBorder: 'rgba(232, 188, 102, 0.35)',
    subtitleHighlight: '#FAE09E',
    fontDisplay: FONT_SERIF,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
  },
  'neon-pulse': {
    id: 'neon-pulse',
    label: 'NEON PULSE',
    isLight: false,
    bg: '#07050F',
    bgGradient: 'radial-gradient(ellipse at 74% 22%, #24103B 0%, #100820 48%, #06040D 100%)',
    surface: 'rgba(20, 14, 38, 0.80)',
    surfaceActive: 'rgba(36, 20, 66, 0.92)',
    border: 'rgba(255, 77, 141, 0.25)',
    borderActive: 'rgba(0, 229, 255, 0.86)',
    text: '#F8FAFC',
    muted: '#A5A0C4',
    accent: '#FF4D8D',
    accentBright: '#00E5FF',
    accentSecondary: '#A855F7',
    accentGlow: 'rgba(255, 77, 141, 0.36)',
    gridColor: 'rgba(0, 229, 255, 0.08)',
    pattern: 'scan',
    subtitleBg: 'rgba(9, 6, 19, 0.90)',
    subtitleBorder: 'rgba(0, 229, 255, 0.35)',
    subtitleHighlight: '#00E5FF',
    fontDisplay: FONT_SANS,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
  },
  'minimal-white': {
    id: 'minimal-white',
    label: 'MINIMAL STUDIO',
    isLight: true,
    bg: '#F8FAFC',
    bgGradient: 'radial-gradient(ellipse at 78% 14%, #EFF6FF 0%, #F8FAFC 52%, #EEF2F7 100%)',
    surface: 'rgba(255, 255, 255, 0.90)',
    surfaceActive: '#FFFFFF',
    border: 'rgba(15, 23, 42, 0.11)',
    borderActive: '#2563EB',
    text: '#0F172A',
    muted: '#64748B',
    accent: '#2563EB',
    accentBright: '#1D4ED8',
    accentSecondary: '#0EA5E9',
    accentGlow: 'rgba(37, 99, 235, 0.22)',
    gridColor: 'rgba(15, 23, 42, 0.06)',
    pattern: 'clean',
    subtitleBg: 'rgba(15, 23, 42, 0.92)',
    subtitleBorder: 'rgba(37, 99, 235, 0.45)',
    subtitleHighlight: '#60A5FA',
    fontDisplay: FONT_SANS,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
  },
};

export function getVisualTheme(styleId?: string, customAccent?: string | null): VisualTheme {
  const key = (styleId && styleId in BASE_THEMES ? styleId : 'cyber-studio') as ThemeId;
  const base = BASE_THEMES[key];
  if (customAccent && /^#[0-9A-Fa-f]{6}$/.test(customAccent)) {
    return {
      ...base,
      accent: customAccent,
      borderActive: customAccent,
    };
  }
  return base;
}
