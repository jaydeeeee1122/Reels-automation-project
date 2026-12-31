export type ThemeName = 'clean-light' | 'bold-dark' | 'high-alert-red';

export type AudioMode = 'male_vo' | 'female_vo' | 'music_only';

export type HookAngle =
  | 'warning'
  | 'myth_busting'
  | 'local_edinburgh'
  | 'quick_check'
  | 'direct_fix';

export type ContentCategory = 'helpful' | 'direct_local';

export type ServiceName =
  | 'Screen Replacement'
  | 'Battery Replacement'
  | 'Charging Port Repair'
  | 'Liquid Damage'
  | 'Ear Speaker Replacement'
  | 'iPad Repairs'
  | 'Laptop Repairs';

export interface ReelItem {
  id: string;
  service: ServiceName;
  imageFile: string;
  audioMode: AudioMode;
  voice?: string | null;
  voiceGender?: 'male' | 'female' | null;
  voiceoverFile?: string | null;
  voiceoverDurationSec?: number | null;
  durationInFrames?: number;
  hookAngle: HookAngle;
  contentCategory: ContentCategory;
  theme: ThemeName;
  hookText: string;
  hookHighlight: string;
  bodyPoints: [string, string, string];
  ctaText: string;
  ctaHeadline: string;
  turnaroundTag: string;
  caption: string;
}

export const SERVICE_IMAGE_MAP: Record<ServiceName, string> = {
  'Screen Replacement': 'screen.jpeg',
  'Battery Replacement': 'battery.jpeg',
  'Charging Port Repair': 'charging-port.jpeg',
  'Liquid Damage': 'liquid-damage.jpeg',
  'Ear Speaker Replacement': 'ear-speaker.jpeg',
  'iPad Repairs': 'ipad.jpeg',
  'Laptop Repairs': 'laptop.jpeg',
};

export interface ThemePalette {
  bg: string;
  accent: string;
  text: string;
  onAccent: string;
  cardBg: string;
  cardBorder: string;
  mutedText: string;
  trackBg: string;
}

export const BRAND_INFO = {
  name: 'Fone Tech Edinburgh',
  headerTitle: 'FONE TECH EDINBURGH',
  address: '138 Rose Street, EH2 3JD',
  phone: '+44 131 531 7293',
  ctaContactLine: 'WhatsApp / Call: +44 131 531 7293',
} as const;

export const THEME_PALETTES: Record<ThemeName, ThemePalette> = {
  'clean-light': {
    bg: '#FFFFFF',
    accent: '#E61E2A',
    text: '#141926',
    onAccent: '#FFFFFF',
    cardBg: 'rgba(20, 25, 38, 0.045)',
    cardBorder: 'rgba(20, 25, 38, 0.14)',
    mutedText: 'rgba(20, 25, 38, 0.68)',
    trackBg: 'rgba(20, 25, 38, 0.14)',
  },
  'bold-dark': {
    bg: '#141926',
    accent: '#E61E2A',
    text: '#FFFFFF',
    onAccent: '#FFFFFF',
    cardBg: 'rgba(255, 255, 255, 0.065)',
    cardBorder: 'rgba(255, 255, 255, 0.16)',
    mutedText: 'rgba(255, 255, 255, 0.72)',
    trackBg: 'rgba(255, 255, 255, 0.18)',
  },
  'high-alert-red': {
    bg: '#E61E2A',
    accent: '#FFFFFF',
    text: '#FFFFFF',
    onAccent: '#E61E2A',
    cardBg: 'rgba(20, 25, 38, 0.18)',
    cardBorder: 'rgba(255, 255, 255, 0.28)',
    mutedText: 'rgba(255, 255, 255, 0.86)',
    trackBg: 'rgba(255, 255, 255, 0.28)',
  },
};
