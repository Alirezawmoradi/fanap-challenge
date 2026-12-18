import { useState, type FormEvent } from 'react';
import Button from '../../ui/Button';
import { fa } from '../../../constants/fa';
import styles from './UploadForm.module.css';

interface Props {
  onSubmit: (file: File) => void;
  loading: boolean;
}

/** Upload controls in the top bar. The dashboard always uses the browser's clock: there is no
 *  "now" field (spec 07, decision 5). */
export default function UploadForm({ onSubmit, loading }: Props) {
  const [file, setFile] = useState<File | null>(null);

  function submit(e: FormEvent) {
    e.preventDefault();
    if (file) onSubmit(file);
  }

  return (
    <form className={styles.form} onSubmit={submit}>
      <label className={styles.choose}>
        <input
          data-testid="upload-input"
          className={styles.input}
          type="file"
          accept=".csv,text/csv"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        {fa.upload.choose}
      </label>
      <span className={styles.fileName}>
        <bdi>{file ? file.name : fa.upload.noFile}</bdi>
      </span>
      <Button type="submit" variant="onBrand" data-testid="analyze-button" disabled={!file || loading}>
        {loading ? fa.upload.analyzing : fa.upload.analyze}
      </Button>
    </form>
  );
}
