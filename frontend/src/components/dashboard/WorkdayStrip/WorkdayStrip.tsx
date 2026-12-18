import TrackMarker from '../../ui/TrackMarker';
import { fa } from '../../../constants/fa';
import { useNow } from '../../../hooks/useNow';
import { formatTehranClock, formatTehranWeekdayDate } from '../../../utils/date';
import { workdayPosition } from '../../../utils/workday';
import styles from './WorkdayStrip.module.css';

/** Business hours with a now marker; never says open or closed (spec 07, 28l). */
export default function WorkdayStrip() {
  const now = useNow();
  return (
    <div className={styles.strip} role="group" aria-label={fa.workday.label}>
      <div className={styles.line}>
        <span>
          <b>{formatTehranWeekdayDate(now)}</b> · {fa.workday.hours}
        </span>
        <span>
          {fa.workday.now} <b className={styles.num}>{formatTehranClock(now)}</b>
        </span>
      </div>
      <TrackMarker position={workdayPosition(now)} />
      <div className={styles.rule}>{fa.workday.rule}</div>
    </div>
  );
}
