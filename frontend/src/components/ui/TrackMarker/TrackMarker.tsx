import { cx } from '../../../utils/cx';
import styles from './TrackMarker.module.css';

export interface TrackMarkerProps {
  /** 0 = inline start, 1 = inline end (clamped). */
  position: number;
  className?: string;
}

/** A horizontal track filled up to a marker; decorative (the caller gives the value as text). */
export default function TrackMarker({ position, className }: TrackMarkerProps) {
  const pct = `${Math.min(1, Math.max(0, Number.isFinite(position) ? position : 0)) * 100}%`;
  return (
    <span className={cx(styles.track, className)} aria-hidden="true">
      <span className={styles.used} style={{ inlineSize: pct }} />
      <span className={styles.marker} style={{ insetInlineStart: pct }} />
    </span>
  );
}
