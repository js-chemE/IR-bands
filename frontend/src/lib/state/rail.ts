/**
 * One flyout at a time on the collapsed rail, keyed by whatever opened it.
 * A rail button says what it is on hover (the title), and a control says
 * what it is and then offers its options underneath. The small delay on
 * closing is what lets the pointer travel from the button into the panel.
 */
import { writable } from 'svelte/store';

export const flyOpen = writable<string | null>(null);
let flyTimer: ReturnType<typeof setTimeout> | null = null;

export function openFly(id: string) {
  if (flyTimer) { clearTimeout(flyTimer); flyTimer = null; }
  flyOpen.set(id);
}

export function closeFly() {
  flyTimer = setTimeout(() => flyOpen.set(null), 180);
}
