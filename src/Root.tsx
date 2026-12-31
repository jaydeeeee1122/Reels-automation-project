import React from 'react';
import { Composition, Folder } from 'remotion';
import { ReelTemplate, ReelTemplateProps } from './ReelTemplate';
import reelsBatch from '../data/reels_batch_1.json';
import { ReelItem } from './types';

const DEFAULT_DURATION_IN_FRAMES = 450;
const MUSIC_ONLY_DURATION_IN_FRAMES = 300;
const typedReels = reelsBatch as ReelItem[];

const fallbackProps: ReelTemplateProps = typedReels[0] ?? {
  id: 'reel_01',
  service: 'Screen Replacement',
  imageFile: 'screen.jpeg',
  audioMode: 'male_vo',
  voice: 'en-GB-RyanNeural',
  voiceGender: 'male',
  voiceoverFile: null,
  durationInFrames: DEFAULT_DURATION_IN_FRAMES,
  hookAngle: 'warning',
  contentCategory: 'helpful',
  theme: 'clean-light',
  hookText: 'Stop ignoring that tiny crack in your screen corner.',
  hookHighlight: 'Ghost touches can lock your passcode',
  bodyPoints: [
    'Hairline cracks press random digits inside your pocket.',
    'Too many wrong entries lock your phone completely.',
    'Back up your photos before the display blacks out.',
  ],
  ctaText: 'Share this with a friend with a cracked screen',
  ctaHeadline: 'Share this with a friend with a cracked screen',
  turnaroundTag: 'Phone Care Tip',
  caption:
    'Stop ignoring that tiny crack in your screen corner. Pop into Fone Tech Edinburgh at 138 Rose Street, EH2 3JD.',
};

const toSafeCompositionId = (item: ReelItem): string => {
  const cleanNum = item.id.replace(/[^a-zA-Z0-9-]/g, '-');
  const cleanMode = (item.audioMode ?? 'vo').replace(/[^a-zA-Z0-9]+/g, '-');
  const cleanService = item.service
    .replace(/[^a-zA-Z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
  return `${cleanNum}-${cleanMode}-${cleanService}`;
};

const resolveDuration = (props: Record<string, unknown>): number => {
  const raw = props?.durationInFrames;
  if (typeof raw === 'number' && Number.isFinite(raw) && raw >= 90) {
    return Math.round(raw);
  }
  if (props?.audioMode === 'music_only') {
    return MUSIC_ONLY_DURATION_IN_FRAMES;
  }
  return DEFAULT_DURATION_IN_FRAMES;
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* Primary programmable composition targeted by batch-render.mjs */}
      <Composition
        id="ReelTemplate"
        component={ReelTemplate as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={resolveDuration(
          fallbackProps as unknown as Record<string, unknown>
        )}
        calculateMetadata={({ props }) => ({
          durationInFrames: resolveDuration(props),
        })}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={fallbackProps as unknown as Record<string, unknown>}
      />

      {/* Full Batch 1 catalog browsable directly inside Remotion Studio */}
      <Folder name="Batch-1-Reels">
        {typedReels.map((item) => (
          <Composition
            key={item.id}
            id={toSafeCompositionId(item)}
            component={
              ReelTemplate as unknown as React.FC<Record<string, unknown>>
            }
            durationInFrames={resolveDuration(
              item as unknown as Record<string, unknown>
            )}
            calculateMetadata={({ props }) => ({
              durationInFrames: resolveDuration(props),
            })}
            fps={30}
            width={1080}
            height={1920}
            defaultProps={item as unknown as Record<string, unknown>}
          />
        ))}
      </Folder>
    </>
  );
};
