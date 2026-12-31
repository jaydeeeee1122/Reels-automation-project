import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  getStaticFiles,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {
  AudioMode,
  BRAND_INFO,
  ReelItem,
  SERVICE_IMAGE_MAP,
  THEME_PALETTES,
  ThemeName,
  ThemePalette,
} from './types';

export type ReelTemplateProps = ReelItem & {
  showSafeZoneDebug?: boolean;
};

const FONT_FAMILY =
  "'Inter', 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif";

const SAFE_ZONE = {
  top: 180,
  bottom: 280,
  right: 120,
  left: 72,
} as const;

const HookSection: React.FC<{
  hookText: string;
  hookHighlight: string;
  service: string;
  hookAngle: string;
  turnaroundTag: string;
  sectionFrames: number;
  isPunchy: boolean;
  palette: ThemePalette;
}> = ({
  hookText,
  hookHighlight,
  service,
  hookAngle,
  turnaroundTag,
  sectionFrames,
  isPunchy,
  palette,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const springCfg = isPunchy
    ? { stiffness: 430, damping: 16, mass: 0.5 }
    : { stiffness: 280, damping: 19, mass: 0.65 };

  // Subtle micro-motion settle ONLY — 100% opaque from frame 0 so frame 0 is a complete thumbnail
  const badgePop = spring({
    frame,
    fps,
    config: springCfg,
  });

  const words = hookText.split(' ');
  const wordStagger = isPunchy ? 0.75 : 1.2;

  const highlightPop = spring({
    frame,
    fps,
    config: isPunchy
      ? { stiffness: 390, damping: 16, mass: 0.55 }
      : { stiffness: 250, damping: 18, mass: 0.75 },
  });

  const exitLead = isPunchy ? 6 : 9;
  const exitStart = Math.max(16, sectionFrames - exitLead);
  const exitEnd = Math.max(exitStart + 1, sectionFrames - 1);
  const exitProgress = interpolate(frame, [exitStart, exitEnd], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const containerOpacity = 1 - exitProgress;
  const containerTranslateY = interpolate(exitProgress, [0, 1], [0, -32]);
  const containerScale = interpolate(exitProgress, [0, 1], [1, 0.97]);

  const headlineFontSize =
    words.length > 12 ? 50 : words.length > 9 ? 55 : 60;

  return (
    <div
      style={{
        position: 'absolute',
        top: 12,
        left: 0,
        right: 0,
        height: 590,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        opacity: containerOpacity,
        transform: `translateY(${containerTranslateY}px) scale(${containerScale})`,
      }}
    >
      {/* Service + Angle Pill (immediately visible at frame 0) */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 12,
          marginBottom: 20,
          transform: `translateY(${interpolate(badgePop, [0, 1], [-6, 0])}px) scale(${interpolate(
            badgePop,
            [0, 1],
            [0.97, 1]
          )})`,
          transformOrigin: 'left center',
        }}
      >
        <div
          style={{
            backgroundColor: palette.accent,
            color: palette.onAccent,
            padding: '8px 20px',
            borderRadius: 999,
            fontSize: 21,
            fontWeight: 800,
            letterSpacing: '0.06em',
            textTransform: 'uppercase',
          }}
        >
          {service}
        </div>
        <div
          style={{
            border: `2px solid ${palette.cardBorder}`,
            backgroundColor: palette.cardBg,
            color: palette.mutedText,
            padding: '7px 16px',
            borderRadius: 999,
            fontSize: 19,
            fontWeight: 700,
            letterSpacing: '0.05em',
            textTransform: 'uppercase',
          }}
        >
          {hookAngle.replace(/_/g, ' ')}
        </div>
      </div>

      {/* Hook Headline: 100% visible at frame 0 with crisp kinetic micro-pop */}
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          columnGap: 16,
          rowGap: 6,
          marginBottom: 24,
        }}
      >
        {words.map((word, idx) => {
          const wordSpring = spring({
            frame: Math.max(0, frame - idx * wordStagger),
            fps,
            config: springCfg,
          });

          const translateY = interpolate(
            wordSpring,
            [0, 1],
            [isPunchy ? 10 : 7, 0]
          );
          const scale = interpolate(
            wordSpring,
            [0, 1],
            [isPunchy ? 0.94 : 0.96, 1]
          );

          return (
            <span
              key={`${word}-${idx}`}
              style={{
                display: 'inline-block',
                fontSize: headlineFontSize,
                fontWeight: 900,
                lineHeight: 1.1,
                letterSpacing: '-0.03em',
                color: palette.text,
                opacity: 1,
                transform: `translateY(${translateY}px) scale(${scale})`,
              }}
            >
              {word}
            </span>
          );
        })}
      </div>

      {/* Accent Highlight Bar (immediately visible at frame 0) */}
      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          gap: 12,
          transform: `scale(${interpolate(highlightPop, [0, 1], [0.97, 1])})`,
          transformOrigin: 'left center',
        }}
      >
        <div
          style={{
            alignSelf: 'flex-start',
            backgroundColor: palette.accent,
            color: palette.onAccent,
            padding: '12px 24px',
            borderRadius: 16,
            fontSize: 27,
            fontWeight: 800,
            letterSpacing: '-0.01em',
            boxShadow: '0 12px 28px rgba(0, 0, 0, 0.16)',
          }}
        >
          {hookHighlight}
        </div>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 9,
            fontSize: 22,
            fontWeight: 700,
            color: palette.mutedText,
            letterSpacing: '0.03em',
          }}
        >
          <svg
            width="21"
            height="21"
            viewBox="0 0 24 24"
            fill={palette.accent}
            aria-hidden="true"
          >
            <path d="M13 2L4 14h7l-1 8 9-12h-7l1-8z" />
          </svg>
          <span>{turnaroundTag} • Rose Street, Edinburgh</span>
        </div>
      </div>
    </div>
  );
};

const BodyPointsSection: React.FC<{
  service: string;
  bodyPoints: [string, string, string];
  sectionFrames: number;
  revealDelays: [number, number, number];
  isPunchy: boolean;
  palette: ThemePalette;
}> = ({
  service,
  bodyPoints,
  sectionFrames,
  revealDelays,
  isPunchy,
  palette,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const headerSpring = spring({
    frame,
    fps,
    config: isPunchy
      ? { stiffness: 360, damping: 16, mass: 0.6 }
      : { stiffness: 220, damping: 20 },
  });

  const exitLead = isPunchy ? 9 : 15;
  const exitStart = Math.max(30, sectionFrames - exitLead);
  const exitEnd = Math.max(exitStart + 1, sectionFrames - 1);
  const exitProgress = interpolate(frame, [exitStart, exitEnd], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const cardSpringCfg = isPunchy
    ? { stiffness: 380, damping: 15, mass: 0.6 }
    : { stiffness: 220, damping: 18, mass: 0.85 };

  return (
    <div
      style={{
        position: 'absolute',
        top: 468,
        left: 0,
        right: 0,
        bottom: 0,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        opacity: 1 - exitProgress,
        transform: `translateY(${interpolate(exitProgress, [0, 1], [0, -28])}px)`,
      }}
    >
      {/* Section Kicker */}
      <div
        style={{
          marginBottom: 20,
          opacity: interpolate(headerSpring, [0, 1], [0.4, 1]),
          transform: `translateY(${interpolate(headerSpring, [0, 1], [12, 0])}px)`,
        }}
      >
        <div
          style={{
            fontSize: 21,
            fontWeight: 800,
            letterSpacing: '0.1em',
            textTransform: 'uppercase',
            color: palette.accent,
            marginBottom: 6,
          }}
        >
          {service} • Expert Breakdown
        </div>
        <div
          style={{
            width: 76,
            height: 5,
            borderRadius: 999,
            backgroundColor: palette.accent,
          }}
        />
      </div>

      {/* 3 Staggered Body Cards */}
      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          gap: 18,
        }}
      >
        {bodyPoints.map((point, index) => {
          const delay = revealDelays[index] ?? index * 50;
          const localFrame = frame - delay;
          const isStarted = localFrame >= 0;

          const cardSpring = isStarted
            ? spring({
                frame: localFrame,
                fps,
                config: cardSpringCfg,
              })
            : 0;

          const activePulse = isStarted
            ? interpolate(localFrame, [0, 12, 28], [0, 1, 0], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              })
            : 0;

          return (
            <div
              key={index}
              style={{
                display: 'flex',
                alignItems: 'flex-start',
                gap: 20,
                padding: '22px 26px',
                borderRadius: 22,
                backgroundColor: palette.cardBg,
                border: `2.5px solid ${
                  activePulse > 0.2 ? palette.accent : palette.cardBorder
                }`,
                opacity: cardSpring,
                transform: `translateY(${interpolate(
                  cardSpring,
                  [0, 1],
                  [isPunchy ? 42 : 34, 0]
                )}px) scale(${interpolate(
                  cardSpring,
                  [0, 1],
                  [isPunchy ? 0.93 : 0.96, 1]
                )})`,
                boxShadow:
                  activePulse > 0.05
                    ? '0 14px 30px rgba(0, 0, 0, 0.14)'
                    : '0 4px 14px rgba(0, 0, 0, 0.06)',
              }}
            >
              <div
                style={{
                  minWidth: 54,
                  height: 54,
                  borderRadius: 15,
                  backgroundColor: palette.accent,
                  color: palette.onAccent,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 25,
                  fontWeight: 900,
                  letterSpacing: '-0.02em',
                  flexShrink: 0,
                }}
              >
                0{index + 1}
              </div>
              <div
                style={{
                  fontSize: 31,
                  fontWeight: 700,
                  lineHeight: 1.26,
                  color: palette.text,
                  letterSpacing: '-0.015em',
                  paddingTop: 3,
                }}
              >
                {point}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

const CtaSection: React.FC<{
  ctaText: string;
  service: string;
  turnaroundTag: string;
  isPunchy: boolean;
  palette: ThemePalette;
}> = ({ ctaText, service, turnaroundTag, isPunchy, palette }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const cardSpring = spring({
    frame,
    fps,
    config: isPunchy
      ? { stiffness: 350, damping: 16, mass: 0.65 }
      : { stiffness: 210, damping: 18, mass: 0.85 },
  });

  const detailsSpring = spring({
    frame: Math.max(0, frame - (isPunchy ? 5 : 8)),
    fps,
    config: isPunchy
      ? { stiffness: 340, damping: 17 }
      : { stiffness: 220, damping: 19 },
  });

  const buttonPulse = interpolate(
    Math.sin((frame / fps) * Math.PI * (isPunchy ? 3.4 : 2.5)),
    [-1, 1],
    [0.986, 1.022]
  );

  return (
    <div
      style={{
        position: 'absolute',
        top: 500,
        left: 0,
        right: 0,
        bottom: 12,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'flex-end',
      }}
    >
      <div
        style={{
          padding: '32px 34px',
          borderRadius: 30,
          backgroundColor: palette.cardBg,
          border: `3px solid ${palette.accent}`,
          opacity: cardSpring,
          transform: `translateY(${interpolate(
            cardSpring,
            [0, 1],
            [40, 0]
          )}px) scale(${interpolate(cardSpring, [0, 1], [0.95, 1])})`,
          boxShadow: '0 20px 46px rgba(0, 0, 0, 0.18)',
          display: 'flex',
          flexDirection: 'column',
          gap: 22,
        }}
      >
        {/* Top Tag */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 10,
          }}
        >
          <div
            style={{
              backgroundColor: palette.accent,
              color: palette.onAccent,
              padding: '8px 18px',
              borderRadius: 999,
              fontSize: 20,
              fontWeight: 800,
              letterSpacing: '0.06em',
              textTransform: 'uppercase',
            }}
          >
            {turnaroundTag}
          </div>
          <div
            style={{
              fontSize: 19,
              fontWeight: 700,
              color: palette.mutedText,
              textTransform: 'uppercase',
              letterSpacing: '0.05em',
            }}
          >
            Rose Street • EH2 3JD
          </div>
        </div>

        {/* CTA Headline */}
        <div
          style={{
            fontSize: 42,
            fontWeight: 900,
            lineHeight: 1.14,
            letterSpacing: '-0.025em',
            color: palette.text,
          }}
        >
          {ctaText}
        </div>

        {/* Location Row */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 18,
            padding: '18px 22px',
            borderRadius: 20,
            backgroundColor: palette.bg,
            border: `2px solid ${palette.cardBorder}`,
            opacity: detailsSpring,
            transform: `translateY(${interpolate(detailsSpring, [0, 1], [14, 0])}px)`,
          }}
        >
          <div
            style={{
              width: 52,
              height: 52,
              borderRadius: 14,
              backgroundColor: palette.accent,
              color: palette.onAccent,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
            }}
          >
            <svg
              width="27"
              height="27"
              viewBox="0 0 24 24"
              fill="none"
              stroke={palette.onAccent}
              strokeWidth="2.4"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M12 21s-7-6.3-7-12a7 7 0 1 1 14 0c0 5.7-7 12-7 12z" />
              <circle cx="12" cy="9" r="2.5" />
            </svg>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <span
              style={{
                fontSize: 19,
                fontWeight: 800,
                letterSpacing: '0.08em',
                textTransform: 'uppercase',
                color: palette.mutedText,
              }}
            >
              Visit Us In Central Edinburgh
            </span>
            <span
              style={{
                fontSize: 33,
                fontWeight: 900,
                color: palette.text,
                letterSpacing: '-0.01em',
              }}
            >
              {BRAND_INFO.address}
            </span>
          </div>
        </div>

        {/* Phone / WhatsApp CTA Button */}
        <div
          style={{
            padding: '22px 24px',
            borderRadius: 20,
            backgroundColor: palette.accent,
            color: palette.onAccent,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 14,
            opacity: detailsSpring,
            transform: `scale(${buttonPulse})`,
            boxShadow: '0 12px 26px rgba(0, 0, 0, 0.2)',
          }}
        >
          <span
            style={{
              fontSize: 31,
              fontWeight: 900,
              letterSpacing: '-0.01em',
              textAlign: 'center',
            }}
          >
            {BRAND_INFO.ctaContactLine}
          </span>
        </div>

        {/* Service Footer */}
        <div
          style={{
            fontSize: 20,
            fontWeight: 700,
            color: palette.mutedText,
            textAlign: 'center',
            letterSpacing: '0.03em',
          }}
        >
          Fone Tech Edinburgh • {service}
        </div>
      </div>
    </div>
  );
};

const ServiceImageCard: React.FC<{
  imageFile: string;
  service: string;
  theme: ThemeName;
  hookEndFrame: number;
  ctaStartFrame: number;
  isPunchy: boolean;
  palette: ThemePalette;
}> = ({
  imageFile,
  service,
  theme,
  hookEndFrame,
  ctaStartFrame,
  isPunchy,
  palette,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();

  // 100% opaque from frame 0 with subtle micro-scale settle (0.97 -> 1.0)
  const cardPop = spring({
    frame,
    fps,
    config: isPunchy
      ? { stiffness: 320, damping: 17, mass: 0.65 }
      : { stiffness: 220, damping: 19, mass: 0.8 },
  });

  const glideCfg = isPunchy
    ? { stiffness: 270, damping: 19, mass: 0.7 }
    : { stiffness: 170, damping: 20, mass: 0.9 };

  const hookToBodyProgress = spring({
    frame: Math.max(0, frame - Math.max(10, hookEndFrame - 6)),
    fps,
    config: glideCfg,
  });

  const bodyToCtaProgress = spring({
    frame: Math.max(0, frame - Math.max(30, ctaStartFrame - 6)),
    fps,
    config: glideCfg,
  });

  const baseTop = interpolate(hookToBodyProgress, [0, 1], [632, 16]);
  const cardTop = baseTop + interpolate(bodyToCtaProgress, [0, 1], [0, 2]);

  const baseSize = interpolate(hookToBodyProgress, [0, 1], [610, 428]);
  const cardSize = baseSize + interpolate(bodyToCtaProgress, [0, 1], [0, 40]);

  const kenBurnsScale = interpolate(
    frame,
    [0, durationInFrames - 1],
    [1.0, 1.08],
    {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }
  );

  const kenBurnsPanX = interpolate(
    frame,
    [0, durationInFrames - 1],
    [0, -9],
    {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }
  );

  const kenBurnsPanY = interpolate(
    frame,
    [0, durationInFrames - 1],
    [0, -7],
    {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }
  );

  const borderStyle =
    theme === 'clean-light'
      ? `3px solid rgba(20, 25, 38, 0.16)`
      : `3.5px solid ${palette.accent}`;

  const shadowStyle =
    theme === 'clean-light'
      ? '0 20px 46px rgba(20, 25, 38, 0.16)'
      : '0 22px 52px rgba(0, 0, 0, 0.34)';

  return (
    <div
      style={{
        position: 'absolute',
        top: cardTop,
        left: 0,
        right: 0,
        display: 'flex',
        justifyContent: 'center',
        opacity: 1,
        transform: `scale(${interpolate(cardPop, [0, 1], [0.97, 1])})`,
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          width: cardSize,
          height: cardSize,
          borderRadius: 32,
          overflow: 'hidden',
          backgroundColor: '#FFFFFF',
          border: borderStyle,
          boxShadow: shadowStyle,
          position: 'relative',
        }}
      >
        <Img
          src={staticFile(`assets/${imageFile}`)}
          alt={`Fone Tech Edinburgh — ${service}`}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform: `scale(${kenBurnsScale}) translate(${kenBurnsPanX}px, ${kenBurnsPanY}px)`,
            transformOrigin: 'center center',
          }}
        />
      </div>
    </div>
  );
};

export const ReelTemplate: React.FC<ReelTemplateProps> = ({
  service,
  imageFile,
  audioMode = 'male_vo',
  voiceoverFile,
  hookAngle,
  theme,
  hookText,
  hookHighlight,
  bodyPoints,
  ctaText,
  ctaHeadline,
  turnaroundTag,
  showSafeZoneDebug = false,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const palette = THEME_PALETTES[theme] ?? THEME_PALETTES['bold-dark'];
  const resolvedImageFile =
    imageFile || SERVICE_IMAGE_MAP[service] || 'screen.jpeg';
  const resolvedCtaText = ctaText || ctaHeadline;

  const resolvedAudioMode: AudioMode = audioMode ?? 'male_vo';
  const isMusicOnly = resolvedAudioMode === 'music_only';

  // Dynamic timeline phases chosen so BOTH frame 0 (0.0s) AND frame 60 (2.0s / thumb_offset=2000)
  // land on crisp, fully settled scenes (never mid-crossfade):
  // - 10s (300-frame) music_only Reels: Hook 0..45 (1.5s), Body 45..220 (card 01 settled by frame 60 / 2.0s)
  // - 15s+ (450+ frame) VO Reels: Hook >= 75 frames (>= 2.5s, so frame 60 / 2.0s is rock-solid on Hook + Hero Card)
  const timeScale = durationInFrames / 450;
  const hookEndFrame = isMusicOnly
    ? 45
    : Math.max(75, Math.round(64 * timeScale));
  const ctaStartFrame = isMusicOnly
    ? Math.round(durationInFrames * 0.73)
    : Math.round(330 * timeScale);
  const bodyDurationFrames = ctaStartFrame - hookEndFrame;
  const ctaDurationFrames = durationInFrames - ctaStartFrame;
  const bodyRevealDelays: [number, number, number] = isMusicOnly
    ? [
        0,
        Math.round(bodyDurationFrames * 0.28),
        Math.round(bodyDurationFrames * 0.54),
      ]
    : [
        Math.round(6 * timeScale),
        Math.round(76 * timeScale),
        Math.round(146 * timeScale),
      ];

  // Discover available static audio assets in public/audio/
  const staticAssetNames = React.useMemo(
    () =>
      getStaticFiles().map((f) =>
        f.name.replace(/\\/g, '/').replace(/^\/+/, '')
      ),
    []
  );

  const resolvedVoiceoverPath = React.useMemo(() => {
    if (isMusicOnly || !voiceoverFile) return null;
    const candidate = voiceoverFile
      .replace(/\\/g, '/')
      .replace(/^\/+/, '');
    const normalized = candidate.startsWith('audio/')
      ? candidate
      : `audio/voiceovers/${candidate}`;
    if (
      staticAssetNames.length === 0 ||
      staticAssetNames.includes(normalized)
    ) {
      return normalized;
    }
    return null;
  }, [isMusicOnly, voiceoverFile, staticAssetNames]);

  const musicPath = React.useMemo(() => {
    return (
      staticAssetNames.find(
        (name) =>
          name.startsWith('audio/music/') &&
          /\.(mp3|wav|m4a|aac|ogg)$/i.test(name)
      ) ?? null
    );
  }, [staticAssetNames]);

  const hasWhooshSfx = staticAssetNames.includes('audio/sfx/whoosh.mp3');
  const hasPopSfx = staticAssetNames.includes('audio/sfx/pop.mp3');

  const musicBaseVolume = isMusicOnly ? 0.55 : 0.12;
  const musicFadeFrames = isMusicOnly ? 20 : 30;
  const whooshEntryVolume = isMusicOnly ? 0.46 : 0.24;
  const whooshTransitionVolume = isMusicOnly ? 0.36 : 0.18;
  const popRevealVolume = isMusicOnly ? 0.5 : 0.28;

  const headerPop = spring({
    frame,
    fps,
    config: isMusicOnly
      ? { stiffness: 320, damping: 18 }
      : { stiffness: 230, damping: 20 },
  });

  const progressRatio = interpolate(
    frame,
    [0, durationInFrames - 1],
    [0, 1],
    {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }
  );

  const hookTickPct = ((hookEndFrame / durationInFrames) * 100).toFixed(2);
  const ctaTickPct = ((ctaStartFrame / durationInFrames) * 100).toFixed(2);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: palette.bg,
        fontFamily: FONT_FAMILY,
        overflow: 'hidden',
      }}
    >
      {/* Voiceover Track (only for male_vo and female_vo, volume 1.0 from frame 0) */}
      {!isMusicOnly && resolvedVoiceoverPath && (
        <Sequence from={0} name="Voiceover">
          <Audio src={staticFile(resolvedVoiceoverPath)} volume={1.0} />
        </Sequence>
      )}

      {/* Background Music: 0.55 w/ 20f fade-out for music_only; 0.12 w/ 30f fade-out for VO */}
      {musicPath && (
        <Audio
          src={staticFile(musicPath)}
          loop
          volume={(f) =>
            interpolate(
              f,
              [durationInFrames - musicFadeFrames, durationInFrames - 1],
              [musicBaseVolume, 0],
              {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              }
            )
          }
        />
      )}

      {/* Motion SFX: Whoosh on hook entry & transitions, Pop on staggered body reveals */}
      {hasWhooshSfx && (
        <>
          <Sequence from={0} durationInFrames={24} name="SFX-Hook-Whoosh">
            <Audio
              src={staticFile('audio/sfx/whoosh.mp3')}
              volume={whooshEntryVolume}
            />
          </Sequence>
          <Sequence
            from={Math.max(0, hookEndFrame - 2)}
            durationInFrames={24}
            name="SFX-Body-Transition"
          >
            <Audio
              src={staticFile('audio/sfx/whoosh.mp3')}
              volume={whooshTransitionVolume}
            />
          </Sequence>
          {isMusicOnly && (
            <Sequence
              from={Math.max(0, ctaStartFrame - 2)}
              durationInFrames={24}
              name="SFX-CTA-Transition"
            >
              <Audio
                src={staticFile('audio/sfx/whoosh.mp3')}
                volume={whooshTransitionVolume}
              />
            </Sequence>
          )}
        </>
      )}

      {hasPopSfx &&
        bodyRevealDelays.map((delay, idx) => (
          <Sequence
            key={`sfx-pop-${idx}`}
            from={hookEndFrame + delay}
            durationInFrames={18}
            name={`SFX-Body-Pop-${idx + 1}`}
          >
            <Audio
              src={staticFile('audio/sfx/pop.mp3')}
              volume={popRevealVolume}
            />
          </Sequence>
        ))}

      {/* Subtle Geometric Brand Grid Watermark */}
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(${palette.cardBorder} 1.5px, transparent 1.5px)`,
          backgroundSize: '48px 48px',
          opacity: 0.55,
        }}
      />

      {/* Top Decorative Accent Strip */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          right: 0,
          height: 12,
          backgroundColor: palette.accent,
        }}
      />

      {/* Optional Safe Zone Debug Overlay */}
      {showSafeZoneDebug && (
        <div
          style={{
            position: 'absolute',
            top: SAFE_ZONE.top,
            bottom: SAFE_ZONE.bottom,
            left: SAFE_ZONE.left,
            right: SAFE_ZONE.right,
            border: '2px dashed #00FF88',
            pointerEvents: 'none',
            zIndex: 50,
          }}
        />
      )}

      {/* Safe-Zone Content Wrapper (top 180px, bottom 280px, right 120px, left 72px) */}
      <div
        style={{
          position: 'absolute',
          top: SAFE_ZONE.top,
          bottom: SAFE_ZONE.bottom,
          right: SAFE_ZONE.right,
          left: SAFE_ZONE.left,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
        }}
      >
        {/* Top Logo / Header Bar (100% visible at frame 0) */}
        <header
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: 16,
            opacity: 1,
            transform: `translateY(${interpolate(
              headerPop,
              [0, 1],
              [-5, 0]
            )}px)`,
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 16,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 18 }}>
              <div
                style={{
                  width: 54,
                  height: 54,
                  borderRadius: 15,
                  backgroundColor: palette.accent,
                  color: palette.onAccent,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontWeight: 900,
                  fontSize: 26,
                  letterSpacing: '-0.04em',
                  boxShadow: '0 8px 20px rgba(0, 0, 0, 0.14)',
                }}
              >
                FT
              </div>
              <div style={{ display: 'flex', flexDirection: 'column' }}>
                <span
                  style={{
                    fontSize: 29,
                    fontWeight: 900,
                    letterSpacing: '0.06em',
                    color: palette.text,
                    lineHeight: 1.1,
                  }}
                >
                  {BRAND_INFO.headerTitle}
                </span>
                <span
                  style={{
                    fontSize: 18,
                    fontWeight: 700,
                    letterSpacing: '0.08em',
                    color: palette.mutedText,
                    textTransform: 'uppercase',
                    marginTop: 3,
                  }}
                >
                  138 Rose Street • Repair Specialists
                </span>
              </div>
            </div>
          </div>

          <div
            style={{
              height: 2,
              width: '100%',
              backgroundColor: palette.cardBorder,
            }}
          />
        </header>

        {/* Main Timed Sequences + Service Image Stage */}
        <div
          style={{
            position: 'relative',
            flex: 1,
          }}
        >
          {/* Persistent Ken Burns Service Image Card (100% visible at frame 0) */}
          <ServiceImageCard
            imageFile={resolvedImageFile}
            service={service}
            theme={theme}
            hookEndFrame={hookEndFrame}
            ctaStartFrame={ctaStartFrame}
            isPunchy={isMusicOnly}
            palette={palette}
          />

          {/* Phase 1: Instant Frame-0 Hook Text Above Image */}
          <Sequence from={0} durationInFrames={hookEndFrame} layout="none">
            <HookSection
              hookText={hookText}
              hookHighlight={hookHighlight}
              service={service}
              hookAngle={hookAngle}
              turnaroundTag={turnaroundTag}
              sectionFrames={hookEndFrame}
              isPunchy={isMusicOnly}
              palette={palette}
            />
          </Sequence>

          {/* Phase 2: Staggered Reveal of 3 Short Body Points */}
          <Sequence
            from={hookEndFrame}
            durationInFrames={bodyDurationFrames}
            layout="none"
          >
            <BodyPointsSection
              service={service}
              bodyPoints={bodyPoints}
              sectionFrames={bodyDurationFrames}
              revealDelays={bodyRevealDelays}
              isPunchy={isMusicOnly}
              palette={palette}
            />
          </Sequence>

          {/* Phase 3: End CTA Card at the Bottom */}
          <Sequence
            from={ctaStartFrame}
            durationInFrames={ctaDurationFrames}
            layout="none"
          >
            <CtaSection
              ctaText={resolvedCtaText}
              service={service}
              turnaroundTag={turnaroundTag}
              isPunchy={isMusicOnly}
              palette={palette}
            />
          </Sequence>
        </div>

        {/* Bottom Progress Bar (inside Safe Zone) */}
        <footer
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
            paddingTop: 10,
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: '0.06em',
              textTransform: 'uppercase',
              color: palette.mutedText,
            }}
          >
            <span>{service}</span>
            <span>EH2 3JD • +44 131 531 7293</span>
          </div>

          <div
            style={{
              position: 'relative',
              width: '100%',
              height: 12,
              borderRadius: 999,
              backgroundColor: palette.trackBg,
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                width: `${progressRatio * 100}%`,
                height: '100%',
                borderRadius: 999,
                backgroundColor: palette.accent,
              }}
            />
            <div
              style={{
                position: 'absolute',
                left: `${hookTickPct}%`,
                top: 0,
                bottom: 0,
                width: 3,
                backgroundColor: palette.bg,
                opacity: 0.7,
              }}
            />
            <div
              style={{
                position: 'absolute',
                left: `${ctaTickPct}%`,
                top: 0,
                bottom: 0,
                width: 3,
                backgroundColor: palette.bg,
                opacity: 0.7,
              }}
            />
          </div>
        </footer>
      </div>
    </AbsoluteFill>
  );
};
