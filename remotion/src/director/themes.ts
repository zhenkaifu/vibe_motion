import type {VisualStyleId} from './types';

export type CanonicalThemeId = VisualStyleId;

export type ThemeTypographyTokens = {
  fontDisplay: string;
  fontBody: string;
  fontMono: string;
  headlineWeight: number;
  headlineTracking: number;
};

export type VisualTheme = {
  id: CanonicalThemeId;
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
  subtitleBg: string;
  subtitleHighlight: string;
  fontDisplay: string;
  fontBody: string;
  fontMono: string;
  meshColors: string[];
  grainOpacity: number;
  glassHighlight: number;
  glassSurface: string;
  vignette: number;
  captionTone: 'dark' | 'light';
  headlineWeight: number;
  headlineTracking: number;
  typography: ThemeTypographyTokens;
};

const FONT_SANS =
  "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Inter', system-ui, sans-serif";
const FONT_SERIF = "'Noto Serif SC', 'Songti SC', 'STSong', Georgia, serif";
const FONT_MONO = "'SF Mono', 'JetBrains Mono', ui-monospace, monospace";

export const THEME_ALIASES: Record<string, CanonicalThemeId> = {
  'cyber-studio': 'deep_space_tech',
  'vox-editorial': 'vox_magazine',
  'black-gold': 'black_gold_cinema',
  'minimal-white': 'apple_minimal',
};

/** 四套纯美学视觉设计 Token（与 Python pipeline/visual_themes.py 严格同源，零固定画面模板绑定）。 */
export const THEME_TOKENS: Record<CanonicalThemeId, VisualTheme> = {
  vox_magazine: {
    id: 'vox_magazine',
    label: 'VOX MAGAZINE',
    isLight: true,
    bg: '#F6F1E7',
    bgGradient: 'radial-gradient(ellipse at 22% 18%, #FBF7EE 0%, #F6F1E7 52%, #E9DFCC 100%)',
    surface: 'rgba(255, 253, 248, 0.88)',
    surfaceActive: '#FFFFFF',
    border: 'rgba(23, 22, 20, 0.15)',
    borderActive: '#D93B22',
    text: '#171614',
    muted: '#5C564C',
    accent: '#D93B22',
    accentBright: '#B92E18',
    accentSecondary: '#B87A1E',
    accentGlow: 'rgba(217, 59, 34, 0.22)',
    gridColor: 'rgba(23, 22, 20, 0.08)',
    subtitleBg: 'rgba(255, 253, 248, 0.34)',
    subtitleHighlight: '#B92E18',
    fontDisplay: FONT_SERIF,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
    meshColors: ['#F4D6BE', '#F2C57C', '#EBC2B2', '#FBF6EA'],
    grainOpacity: 0.08,
    glassHighlight: 0.62,
    glassSurface: 'rgba(255, 253, 248, 0.88)',
    vignette: 0.22,
    captionTone: 'light',
    headlineWeight: 800,
    headlineTracking: -0.02,
    typography: {
      fontDisplay: FONT_SERIF,
      fontBody: FONT_SANS,
      fontMono: FONT_MONO,
      headlineWeight: 800,
      headlineTracking: -0.02,
    },
  },
  apple_minimal: {
    id: 'apple_minimal',
    label: 'APPLE MINIMAL',
    isLight: true,
    bg: '#F7F8FA',
    bgGradient: 'radial-gradient(ellipse at 76% 14%, #EEF4FF 0%, #F7F8FA 55%, #EDF1F6 100%)',
    surface: 'rgba(255, 255, 255, 0.86)',
    surfaceActive: '#FFFFFF',
    border: 'rgba(11, 18, 32, 0.10)',
    borderActive: '#2563EB',
    text: '#0B1220',
    muted: '#5B6472',
    accent: '#2563EB',
    accentBright: '#1D4ED8',
    accentSecondary: '#0EA5E9',
    accentGlow: 'rgba(37, 99, 235, 0.20)',
    gridColor: 'rgba(11, 18, 32, 0.06)',
    subtitleBg: 'rgba(255, 255, 255, 0.36)',
    subtitleHighlight: '#1D4ED8',
    fontDisplay: FONT_SANS,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
    meshColors: ['#DCE8FF', '#E5F4FF', '#ECE8FF', '#FFFFFF'],
    grainOpacity: 0.03,
    glassHighlight: 0.86,
    glassSurface: 'rgba(255, 255, 255, 0.86)',
    vignette: 0.10,
    captionTone: 'light',
    headlineWeight: 800,
    headlineTracking: -0.035,
    typography: {
      fontDisplay: FONT_SANS,
      fontBody: FONT_SANS,
      fontMono: FONT_MONO,
      headlineWeight: 800,
      headlineTracking: -0.035,
    },
  },
  black_gold_cinema: {
    id: 'black_gold_cinema',
    label: 'BLACK GOLD CINEMA',
    isLight: false,
    bg: '#080705',
    bgGradient: 'radial-gradient(ellipse at 66% 28%, #2B1D0D 0%, #120D07 48%, #060504 100%)',
    surface: 'rgba(24, 19, 12, 0.82)',
    surfaceActive: 'rgba(38, 28, 16, 0.94)',
    border: 'rgba(232, 188, 102, 0.24)',
    borderActive: 'rgba(250, 224, 158, 0.88)',
    text: '#F7EFE0',
    muted: '#B8A589',
    accent: '#E8BC66',
    accentBright: '#FAE09E',
    accentSecondary: '#D98440',
    accentGlow: 'rgba(232, 188, 102, 0.32)',
    gridColor: 'rgba(232, 188, 102, 0.08)',
    subtitleBg: 'rgba(8, 7, 5, 0.28)',
    subtitleHighlight: '#FAE09E',
    fontDisplay: FONT_SERIF,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
    meshColors: ['#6B4917', '#9A6A24', '#3A2610', '#C8963E'],
    grainOpacity: 0.12,
    glassHighlight: 0.72,
    glassSurface: 'rgba(24, 19, 12, 0.82)',
    vignette: 0.58,
    captionTone: 'dark',
    headlineWeight: 800,
    headlineTracking: -0.015,
    typography: {
      fontDisplay: FONT_SERIF,
      fontBody: FONT_SANS,
      fontMono: FONT_MONO,
      headlineWeight: 800,
      headlineTracking: -0.015,
    },
  },
  deep_space_tech: {
    id: 'deep_space_tech',
    label: 'DEEP SPACE TECH',
    isLight: false,
    bg: '#060B16',
    bgGradient: 'radial-gradient(ellipse at 70% 22%, #10284A 0%, #091528 50%, #050A14 100%)',
    surface: 'rgba(15, 27, 48, 0.78)',
    surfaceActive: 'rgba(22, 40, 70, 0.92)',
    border: 'rgba(56, 189, 248, 0.22)',
    borderActive: 'rgba(56, 189, 248, 0.82)',
    text: '#F1F5F9',
    muted: '#98A6BC',
    accent: '#38BDF8',
    accentBright: '#7DD3FC',
    accentSecondary: '#818CF8',
    accentGlow: 'rgba(56, 189, 248, 0.32)',
    gridColor: 'rgba(56, 189, 248, 0.08)',
    subtitleBg: 'rgba(6, 11, 22, 0.26)',
    subtitleHighlight: '#7DD3FC',
    fontDisplay: FONT_SANS,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
    meshColors: ['#124E78', '#2B3F8C', '#0D3550', '#38BDF8'],
    grainOpacity: 0.09,
    glassHighlight: 0.70,
    glassSurface: 'rgba(15, 27, 48, 0.78)',
    vignette: 0.50,
    captionTone: 'dark',
    headlineWeight: 780,
    headlineTracking: -0.025,
    typography: {
      fontDisplay: FONT_SANS,
      fontBody: FONT_SANS,
      fontMono: FONT_MONO,
      headlineWeight: 780,
      headlineTracking: -0.025,
    },
  },
};

export const BASE_THEMES = THEME_TOKENS;

export function canonicalThemeId(styleId?: string | null): CanonicalThemeId {
  const raw = String(styleId || '').trim();
  if (raw in THEME_TOKENS) {
    return raw as CanonicalThemeId;
  }
  if (raw in THEME_ALIASES) {
    return THEME_ALIASES[raw];
  }
  return 'deep_space_tech';
}

export function getThemeTokens(styleId?: string | null, customAccent?: string | null): VisualTheme {
  const key = canonicalThemeId(styleId);
  const base = THEME_TOKENS[key];
  if (customAccent && /^#[0-9A-Fa-f]{6}$/.test(customAccent)) {
    return {
      ...base,
      accent: customAccent,
      borderActive: customAccent,
    };
  }
  return base;
}

export const getVisualTheme = getThemeTokens;
