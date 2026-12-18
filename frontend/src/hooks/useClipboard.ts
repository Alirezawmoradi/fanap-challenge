import { useCallback, useState } from 'react';

export type ClipboardStatus = 'idle' | 'copied' | 'manual';

/** Approve = copy the edited text; nothing is sent anywhere (spec 07, decisions 15 and 18).
 *  Without the clipboard API (plain-http LAN address) or if it refuses, the text is selected
 *  so Sara can press Ctrl+C. */
export function useClipboard() {
  const [status, setStatus] = useState<ClipboardStatus>('idle');

  const copy = useCallback(async (text: string, target: HTMLTextAreaElement | null) => {
    const clipboard = typeof navigator === 'undefined' ? undefined : navigator.clipboard;
    if (clipboard?.writeText) {
      try {
        await clipboard.writeText(text);
        setStatus('copied');
        return;
      } catch {
        // refused (permissions, insecure context): fall back to selecting the text
      }
    }
    target?.select();
    setStatus('manual');
  }, []);

  const reset = useCallback(() => setStatus('idle'), []);

  return { status, copy, reset };
}
