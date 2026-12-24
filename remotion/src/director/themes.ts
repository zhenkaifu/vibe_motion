export type CanonicalThemeId =
  | 'vox_magazine'
  | 'apple_minimal'
  | 'black_gold_cinema'
  | 'deep_space_tech'
  | 'neon-pulse';

export type LegacyThemeId =
  | 'cyber-studio'
  | 'vox-editorial'
  | 'black-gold'
  | 'minimal-white';

export type ThemeId = CanonicalThemeId | LegacyThemeId;

export type ThemeTypographyTokens = {
  fontDisplay: string;
  fontBody: string;
  fontMono: string;
  headlineWeight: number;
  headlineTracking: number;
};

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
  /** 流体 Mesh Gradient 色团（供 motion/Atmosphere 或原型背景层使用） */
  meshColors: string[];
  /** 胶片颗粒强度 0~1（直接映射 Atmosphere grainIntensity） */
  grainOpacity: number;
  /** 玻璃 1px 镜面高光强度 0~1 */
  glassHighlight: number;
  /** 玻璃拟态表面背景 */
  glassSurface: string;
  /** 电影暗角强度 0~1 */
  vignette: number;
  /** 字幕明暗基调（无黑盒电影字幕使用） */
  captionTone: 'dark' | 'light';
  headlineWeight: number;
  headlineTracking: number;
  typography: ThemeTypographyTokens;
};

const FONT_SANS = "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Inter', system-ui, sans-serif";
const FONT_SERIF = "'Noto Serif SC', 'Songti SC', 'STSong', Georgia, serif";
const FONT_MONO = "'SF Mono', 'JetBrains Mono', ui-monospace, monospace";

export const THEME_ALIASES: Record<LegacyThemeId, CanonicalThemeId> = {
  'cyber-studio': 'deep_space_tech',
  'vox-editorial': 'vox_magazine',
  'black-gold': 'black_gold_cinema',
  'minimal-white': 'apple_minimal',
};

/** Python visual_themes.py 与 TS themes.ts 严格同源的 5 套色板与质感 Token。 */
export const BASE_THEMES: Record<CanonicalThemeId, VisualTheme> = {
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
    pattern: 'grid',
    subtitleBg: 'rgba(6, 11, 22, 0.26)',
    subtitleBorder: 'rgba(56, 189, 248, 0.0)',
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
    pattern: 'dots',
    subtitleBg: 'rgba(255, 253, 248, 0.34)',
    subtitleBorder: 'rgba(217, 59, 34, 0.0)',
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
    pattern: 'rings',
    subtitleBg: 'rgba(8, 7, 5, 0.28)',
    subtitleBorder: 'rgba(232, 188, 102, 0.0)',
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
    pattern: 'clean',
    subtitleBg: 'rgba(255, 255, 255, 0.36)',
    subtitleBorder: 'rgba(37, 99, 235, 0.0)',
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
  'neon-pulse': {
    id: 'neon-pulse',
    label: 'NEON PULSE',
    isLight: false,
    bg: '#07050F',
    bgGradient: 'radial-gradient(ellipse at 74% 22%, #24103B 0%, #100820 48%, #06040D 100%)',
    surface: 'rgba(20, 16, 38, 0.80)',
    surfaceActive: 'rgba(36, 20, 66, 0.92)',
    border: 'rgba(255, 77, 141, 0.25)',
    borderActive: 'rgba(0, 229, 255, 0.86)',
    text: '#F8FAFC',
    muted: '#A5A0C4',
    accent: '#FF4D8D',
    accentBright: '#00E5FF',
    accentSecondary: '#00E5FF',
    accentGlow: 'rgba(255, 77, 141, 0.34)',
    gridColor: 'rgba(0, 229, 255, 0.08)',
    pattern: 'scan',
    subtitleBg: 'rgba(7, 5, 15, 0.26)',
    subtitleBorder: 'rgba(255, 77, 141, 0.0)',
    subtitleHighlight: '#00E5FF',
    fontDisplay: FONT_SANS,
    fontBody: FONT_SANS,
    fontMono: FONT_MONO,
    meshColors: ['#4A1658', '#0E5C6B', '#2B1248', '#FF4D8D'],
    grainOpacity: 0.10,
    glassHighlight: 0.68,
    glassSurface: 'rgba(20, 16, 38, 0.80)',
    vignette: 0.52,
    captionTone: 'dark',
    headlineWeight: 820,
    headlineTracking: -0.02,
    typography: {
      fontDisplay: FONT_SANS,
      fontBody: FONT_SANS,
      fontMono: FONT_MONO,
      headlineWeight: 820,
      headlineTracking: -0.02,
    },
  },
};

export function canonicalThemeId(styleId?: string | null): CanonicalThemeId {
  const raw = String(styleId || '').trim();
  if (raw in BASE_THEMES) return raw as CanonicalThemeId;
  if (raw in THEME_ALIASES) return THEME_ALIASES[raw as LegacyThemeId];
  return 'deep_space_tech';
}

export function getVisualTheme(styleId?: string, customAccent?: string | null): VisualTheme {
  const key = canonicalThemeId(styleId);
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
