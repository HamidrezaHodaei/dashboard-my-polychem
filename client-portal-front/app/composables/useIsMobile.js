// True below Tailwind's `md` breakpoint (768px) -- the same line the `max-md:` utilities and mobile.css use.
// Everything mobile-only (bottom nav, URL <-> tab sync) is switched with this, so the desktop never sees it.
export const MOBILE_QUERY = 'not all and (min-width: 768px)'

export const useIsMobile = () => {
  const isMobile = ref(false)
  if (import.meta.client) {
    const mq = window.matchMedia(MOBILE_QUERY)
    isMobile.value = mq.matches
    const onChange = (e) => { isMobile.value = e.matches }
    mq.addEventListener('change', onChange)
    onScopeDispose(() => mq.removeEventListener('change', onChange))
  }
  return isMobile
}
