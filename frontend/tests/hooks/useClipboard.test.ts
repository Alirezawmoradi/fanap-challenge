// Spec 07, decisions 15 and 18: approve copies the edited text; if the clipboard API is missing or
// refuses, the text is selected for Ctrl+C. Nothing is sent anywhere.
import { act, renderHook } from '@testing-library/react';
import { useClipboard } from '../../src/hooks/useClipboard';

const original = Object.getOwnPropertyDescriptor(navigator, 'clipboard');

function setClipboard(value: unknown) {
  Object.defineProperty(navigator, 'clipboard', { value, configurable: true });
}

afterEach(() => {
  if (original) Object.defineProperty(navigator, 'clipboard', original);
  else delete (navigator as { clipboard?: unknown }).clipboard;
});

function textarea(text: string) {
  const el = document.createElement('textarea');
  el.value = text;
  el.select = vi.fn();
  return el;
}

describe('useClipboard', () => {
  it('starts idle', () => {
    const { result } = renderHook(() => useClipboard());
    expect(result.current.status).toBe('idle');
  });

  it('copies the exact text and reports copied', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard({ writeText });
    const { result } = renderHook(() => useClipboard());
    const el = textarea('Edited by Sara');
    await act(async () => {
      await result.current.copy('Edited by Sara', el);
    });
    expect(writeText).toHaveBeenCalledWith('Edited by Sara');
    expect(result.current.status).toBe('copied');
    expect(el.select).not.toHaveBeenCalled();
  });

  it('no clipboard API (plain-http LAN address) → selects the text, reports manual', async () => {
    setClipboard(undefined);
    const { result } = renderHook(() => useClipboard());
    const el = textarea('x');
    await act(async () => {
      await result.current.copy('x', el);
    });
    expect(el.select).toHaveBeenCalled();
    expect(result.current.status).toBe('manual');
  });

  it('the clipboard refuses → selects the text, reports manual', async () => {
    setClipboard({ writeText: vi.fn().mockRejectedValue(new DOMException('denied', 'NotAllowedError')) });
    const { result } = renderHook(() => useClipboard());
    const el = textarea('x');
    await act(async () => {
      await result.current.copy('x', el);
    });
    expect(el.select).toHaveBeenCalled();
    expect(result.current.status).toBe('manual');
  });

  it('reset() goes back to idle (e.g. after Sara edits again)', async () => {
    setClipboard({ writeText: vi.fn().mockResolvedValue(undefined) });
    const { result } = renderHook(() => useClipboard());
    await act(async () => {
      await result.current.copy('x', null);
    });
    expect(result.current.status).toBe('copied');
    act(() => result.current.reset());
    expect(result.current.status).toBe('idle');
  });
});
