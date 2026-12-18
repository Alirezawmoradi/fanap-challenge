import { fa } from '../../../constants/fa';
import UploadForm from '../UploadForm';
import WorkdayStrip from '../WorkdayStrip';
import styles from './TopBar.module.css';

interface Props {
  onAnalyze: (file: File) => void;
  loading: boolean;
}

export default function TopBar({ onAnalyze, loading }: Props) {
  return (
    <header className={styles.bar}>
      <div className={styles.inner}>
        <div className={styles.brand}>
          <span className={styles.disc} aria-hidden="true">
            <i />
          </span>
          <div>
            <b className={styles.name}>{fa.app.brand}</b>
            <span className={styles.tagline}>{fa.app.tagline}</span>
          </div>
        </div>
        <WorkdayStrip />
        <UploadForm onSubmit={onAnalyze} loading={loading} />
      </div>
    </header>
  );
}
