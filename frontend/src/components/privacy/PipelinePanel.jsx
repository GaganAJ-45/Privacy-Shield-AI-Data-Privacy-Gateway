import {
  useCallback,
  useEffect,
  useId,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react'
import { Workflow, X, Pin } from 'lucide-react'
import { motion } from 'framer-motion'
import { useMotionAllowed } from '../../utils/motion'
import { collectPipelineRequests } from '../../utils/pipelineSelection'
import ProcessingPipeline from './ProcessingPipeline'
import '../../styles/pipelinePanel.css'

const mobileMedia = window.matchMedia('(max-width: 760px), (pointer: coarse)')
const subscribe = (callback) => {
  mobileMedia.addEventListener('change', callback)
  return () => mobileMedia.removeEventListener('change', callback)
}

export default function PipelinePanel({ ref, messages }) {
  const mobile = useSyncExternalStore(subscribe, () => mobileMedia.matches)
  const animate = useMotionAllowed()
  const id = useId()
  const root = useRef(null),
    trigger = useRef(null),
    panel = useRef(null),
    closeButton = useRef(null)
  const timer = useRef(null),
    handledFocus = useRef(0)
  const [pinned, setPinned] = useState(false)
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const [focusTicket, setFocusTicket] = useState(0)
  const [selectedId, setSelectedId] = useState(null)
  const [history, setHistory] = useState(() => ({
    source: messages,
    requests: collectPipelineRequests([], messages),
  }))
  if (history.source !== messages) {
    setHistory({ source: messages, requests: collectPipelineRequests(history.requests, messages) })
  }
  const selected = selectedId
    ? history.requests.find((request) => request.id === selectedId)
    : history.requests.at(-1)
  const open = pinned || hovered || focused
  const historical =
    selected &&
    messages.find((message) => message.id === selected.messageId)?.attempt?.id !== selected.id

  function cancelClose() {
    clearTimeout(timer.current)
  }
  function leave() {
    cancelClose()
    timer.current = setTimeout(() => setHovered(false), 240)
  }
  function enter(event) {
    if (mobile || event.pointerType !== 'mouse' || !window.matchMedia('(hover: hover)').matches)
      return
    cancelClose()
    setHovered(true)
  }
  const dismiss = useCallback((restore = true) => {
    clearTimeout(timer.current)
    setPinned(false)
    setHovered(false)
    setFocused(false)
    if (restore) trigger.current?.focus({ preventScroll: true })
  }, [])
  function pin() {
    cancelClose()
    setPinned(true)
    setFocusTicket((ticket) => ticket + 1)
  }
  useImperativeHandle(ref, () => ({
    selectMessage(messageId) {
      const message = messages.find((item) => item.id === messageId)
      if (!message?.attempt?.id) return
      setSelectedId(message.attempt.id)
      pin()
    },
  }))
  useEffect(() => () => clearTimeout(timer.current), [])
  useEffect(() => {
    if (!open) return
    function escape(event) {
      if (
        event.key !== 'Escape' ||
        event.defaultPrevented ||
        document.querySelector('dialog[open]')
      )
        return
      event.preventDefault()
      dismiss()
    }
    window.addEventListener('keydown', escape)
    return () => window.removeEventListener('keydown', escape)
  }, [open, dismiss])
  useLayoutEffect(() => {
    if (open && focusTicket !== handledFocus.current) {
      handledFocus.current = focusTicket
      closeButton.current?.focus({ preventScroll: true })
    }
  }, [open, focusTicket])
  useLayoutEffect(() => {
    if (!open || !mobile) return
    const background = []
    let current = root.current
    const frame = current.closest('.workspace-frame')
    while (current && current !== frame) {
      for (const sibling of current.parentElement.children) {
        if (sibling !== current) {
          background.push([sibling, sibling.inert])
          sibling.inert = true
        }
      }
      current = current.parentElement
    }
    const scrollNodes = [document.body, ...frame.querySelectorAll('.work-main, .message-scroll')]
    const scrollStyles = scrollNodes.map((node) => [node, node.style.overflow])
    scrollNodes.forEach((node) => {
      node.style.overflow = 'hidden'
    })
    return () => {
      background.forEach(([node, previous]) => {
        node.inert = previous
      })
      scrollStyles.forEach(([node, previous]) => {
        node.style.overflow = previous
      })
    }
  }, [open, mobile])
  function trapFocus(event) {
    if (!mobile || event.key !== 'Tab') return
    const controls = [
      ...panel.current.querySelectorAll('button:not(:disabled), summary, [href], [tabindex="0"]'),
    ]
    const first = controls[0],
      last = controls.at(-1)
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }
  return (
    <div className="pipeline-overlay" ref={root}>
      <button
        ref={trigger}
        type="button"
        className="pipeline-trigger"
        aria-controls={id}
        aria-expanded={open}
        aria-pressed={pinned}
        title={pinned ? 'Close pipeline' : 'Open and pin pipeline'}
        onPointerEnter={enter}
        onPointerLeave={leave}
        onClick={() => (pinned ? dismiss() : pin())}
      >
        <Workflow size={16} />
        <span>Pipeline</span>
      </button>
      {mobile && open && (
        <button
          type="button"
          tabIndex={-1}
          className="pipeline-backdrop"
          aria-label="Dismiss pipeline backdrop"
          onClick={() => dismiss()}
        />
      )}
      <motion.aside
        id={id}
        ref={panel}
        className="pipeline-panel"
        data-modal={mobile}
        data-open={open}
        role={mobile ? 'dialog' : 'region'}
        aria-modal={mobile && open ? true : undefined}
        aria-label="Pipeline panel"
        aria-hidden={!open}
        inert={!open}
        initial={false}
        animate={{ x: open ? 0 : '110%', opacity: open ? 1 : 0 }}
        transition={{ duration: animate ? 0.2 : 0, ease: 'easeOut' }}
        onPointerEnter={enter}
        onPointerLeave={leave}
        onFocusCapture={() => setFocused(true)}
        onBlurCapture={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false)
        }}
        onKeyDown={trapFocus}
      >
        <div className="pipeline-panel-toolbar">
          <span>
            {pinned ? (
              <>
                <Pin size={13} />
                Pinned open
              </>
            ) : (
              'Pipeline preview'
            )}
          </span>
          <button
            type="button"
            ref={closeButton}
            onClick={() => dismiss()}
            className="pipeline-close"
            aria-label="Close pipeline"
          >
            <X size={17} />
            Close
          </button>
        </div>
        <div className="pipeline-panel-scroll">
          {selectedId && (
            <button type="button" className="pipeline-follow" onClick={() => setSelectedId(null)}>
              Follow latest request
            </button>
          )}
          {selected ? (
            <>
              <p className="pipeline-selection">
                {selectedId ? 'Selected' : 'Latest'} · Message {selected.messageNumber}
              </p>
              {historical && (
                <p className="pipeline-selection">
                  Earlier attempt. The chat may show a newer result.
                </p>
              )}
              <ProcessingPipeline
                preserveFocus
                attempt={selected.attempt}
                hasPreviousResult={!historical && selected.hasPreviousResult}
              />
              {selected.error && <p role="alert">{selected.error}</p>}
            </>
          ) : (
            <div className="pipeline-empty">
              <Workflow size={26} />
              <h2>Privacy processing pipeline</h2>
              <p>
                {selectedId
                  ? 'This request is no longer available. Choose the latest request or select another message.'
                  : 'No processing request is available. Send a message to inspect its pipeline.'}
              </p>
            </div>
          )}
        </div>
      </motion.aside>
    </div>
  )
}
