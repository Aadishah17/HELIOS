// The contents may grow after opening, for example when switching to all 24 hours.
export function watchOverflow(el: HTMLElement) {
  const update = () =>
    el.toggleAttribute('data-more', el.scrollHeight - el.scrollTop - el.clientHeight > 1)
  update()
  const resize = typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(update)
  resize?.observe(el)
  if (el.firstElementChild) resize?.observe(el.firstElementChild)
  el.addEventListener('scroll', update, { passive: true })
  return () => {
    resize?.disconnect()
    el.removeEventListener('scroll', update)
  }
}
