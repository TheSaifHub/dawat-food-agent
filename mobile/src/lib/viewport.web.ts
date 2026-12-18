import { useEffect } from 'react';

// Browser build only. On iPhone Safari (and the installed web app) the keyboard covers the page instead of resizing it, and
// the browser may also scroll the page up when an input gets focus. This sets a CSS variable, --app-height, to the visual
// viewport's height (public/index.html makes #root that tall), and puts the page back at the top, so the layout always fits
// the visible area and the chat box stays above the keyboard. Without visualViewport support the CSS falls back to 100dvh.
export function useWebViewportFit(): void {
  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv) return;
    const root = document.documentElement;
    const fit = () => {
      root.style.setProperty('--app-height', `${Math.round(vv.height)}px`);
      if (window.scrollY !== 0 || window.scrollX !== 0) window.scrollTo(0, 0);
    };
    fit();
    vv.addEventListener('resize', fit);
    vv.addEventListener('scroll', fit);
    return () => {
      vv.removeEventListener('resize', fit);
      vv.removeEventListener('scroll', fit);
      root.style.removeProperty('--app-height');
    };
  }, []);
}
