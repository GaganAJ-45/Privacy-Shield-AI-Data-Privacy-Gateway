import MessageActions from './MessageActions'
export default function UserMessage({ message, onEdit, onRetry }) {
  return (
    <article className="user-message" aria-label="Your message">
      <p>{message.content}</p>
      <MessageActions message={message} onEdit={onEdit} onRetry={onRetry} />
    </article>
  )
}
