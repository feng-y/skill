import { useLayoutEffect, useRef, type KeyboardEvent } from 'react';

export interface TabItem<T extends string> {
  value: T;
  label: string;
}

const KEYS: Record<string, (index: number, length: number) => number> = {
  ArrowRight: (i, n) => (i + 1) % n,
  ArrowLeft: (i, n) => (i + n - 1) % n,
  Home: () => 0,
  End: (_, n) => n - 1,
};

// Roving tabindex tablist: arrows/Home/End select and focus; the underline marks selection, the outline marks focus.
export function ViewTabs<T extends string>({ items, value, onChange, label, idPrefix }: {
  items: readonly TabItem<T>[];
  value: T | null;
  onChange: (value: T) => void;
  label: string;
  idPrefix: string;
}) {
  const list = useRef<HTMLDivElement>(null);
  const focusNext = useRef(false);
  useLayoutEffect(() => {
    const selected = list.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]');
    if (focusNext.current) {
      focusNext.current = false;
      selected?.focus({ preventScroll: true });
    }
    const strip = list.current;
    if (!selected || !strip || strip.scrollWidth <= strip.clientWidth) return;
    // Scroll only the strip; scrollIntoView would also scroll the host page.
    const tab = selected.getBoundingClientRect();
    const box = strip.getBoundingClientRect();
    if (tab.left < box.left) strip.scrollLeft += tab.left - box.left;
    else if (tab.right > box.right) strip.scrollLeft += tab.right - box.right;
  }, [value]);

  function onKeyDown(event: KeyboardEvent, index: number) {
    const move = KEYS[event.key];
    if (!move) return;
    event.preventDefault();
    const next = items[move(index, items.length)]!.value;
    focusNext.current = true;
    if (next === value) list.current?.querySelector<HTMLButtonElement>(`#${idPrefix}-tab-${next}`)?.focus();
    else onChange(next);
  }

  const tabbable = value ?? items[0]?.value;
  return (
    <div className="ct-tabs" role="tablist" aria-label={label} ref={list}>
      {items.map((item, index) => (
        <button key={item.value} type="button" role="tab" id={`${idPrefix}-tab-${item.value}`}
          aria-controls={`${idPrefix}-panel`} aria-selected={item.value === value} tabIndex={item.value === tabbable ? 0 : -1}
          onClick={() => onChange(item.value)} onKeyDown={event => onKeyDown(event, index)}>
          {item.label}
        </button>
      ))}
    </div>
  );
}
