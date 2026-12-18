import { fa } from '../../../constants/fa';
import { breachLevel, describeMinutesLeft } from '../../../utils/duration';
import styles from './AttentionList.module.css';

/** Decision 9's text plus a state word, so state is never colour alone (28g). Overdue rows get no
 *  second line: their sentence already says it («…از مهلت گذشته», «مهلت همین حالا تمام شد»).
 *  Not a live region (28c). */
export default function Countdown({ minutesLeft }: { minutesLeft: number }) {
  const level = breachLevel(minutesLeft);
  return (
    <div className={styles.time} data-level={level}>
      <b>{describeMinutesLeft(minutesLeft)}</b>
      {level !== 'overdue' && <span>{fa.row.state[level]}</span>}
    </div>
  );
}
