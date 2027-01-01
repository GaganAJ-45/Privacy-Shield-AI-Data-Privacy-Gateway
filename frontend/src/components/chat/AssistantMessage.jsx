import { lazy, Suspense } from 'react'
import PrivacyShieldLogo from '../common/PrivacyShieldLogo'
import MessageActions from './MessageActions'
const MarkdownRenderer = lazy(() => import('./MarkdownRenderer'))
export default function AssistantMessage({ message, onRegenerate }) {
  return (
    <article className="assistant-message" aria-label="Privacy Shield response">
      <header>
        <PrivacyShieldLogo size={30} />
        Privacy Shield AI
      </header>
      <Suspense fallback={<p>Formatting response…</p>}>
        <MarkdownRenderer content={message.content} />
      </Suspense>
      <MessageActions message={message} onRegenerate={onRegenerate} />
    </article>
  )
}
