import {
  Component,
  useId,
  useLayoutEffect,
  useRef,
  type ButtonHTMLAttributes,
  type ReactNode,
} from 'react'
import { AlertTriangle, LoaderCircle, RefreshCw, X, type LucideIcon } from 'lucide-react'
import { message } from './api'
import { watchOverflow } from './scroll'

export function IconButton({
  icon: Icon,
  label,
  className = '',
  ...props
}: { icon: LucideIcon; label: string } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      className={'icon-button ' + className}
      title={label}
      aria-label={label}
      {...props}
    >
      <Icon size={18} aria-hidden="true" />
    </button>
  )
}

export function Loading({ children = 'Calculating…' }: { children?: ReactNode }) {
  return (
    <span className="loading" role="status">
      <LoaderCircle className="spin" size={17} aria-hidden="true" />
      {children}
    </span>
  )
}
export function Warning({
  error,
  action,
  actionLabel = 'Retry',
}: {
  error: unknown
  action?: () => void
  actionLabel?: string
}) {
  return (
    <div className="warning" role="alert">
      <AlertTriangle size={17} aria-hidden="true" />
      <div>
        {typeof error === 'string' ? error : message(error)}
        {action && (
          <button className="link" onClick={action}>
            <RefreshCw size={15} />
            {actionLabel}
          </button>
        )}
      </div>
    </div>
  )
}

export function Modal({
  title,
  children,
  close,
  wide = false,
}: {
  title: string
  children: ReactNode
  close: () => void
  wide?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  // Close before React detaches the dialog so the browser can refocus its opener.
  useLayoutEffect(() => {
    const el = ref.current!
    el.showModal()
    const stopWatching = watchOverflow(el)
    return () => {
      stopWatching()
      el.close()
    }
  }, [])
  return (
    <dialog
      className={wide ? 'wide' : ''}
      ref={ref}
      aria-labelledby={titleId}
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close()
      }}
    >
      <div className="dialog-body">
        <header>
          <h2 id={titleId}>{title}</h2>
          <IconButton label="Close" icon={X} onClick={close} />
        </header>
        {children}
      </div>
    </dialog>
  )
}

export class ErrorBoundary extends Component<
  { children: ReactNode; fallback?: ReactNode },
  { failed: boolean }
> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    if (this.state.failed)
      return (
        this.props.fallback ?? (
          <div className="fatal">
            <Warning
              error="This scene could not be displayed. Reload to restore the demonstration."
              action={() => location.assign('/')}
              actionLabel="Reload demo"
            />
          </div>
        )
      )
    return this.props.children
  }
}
