import { ArrowDown } from 'lucide-react'
export default function ScrollToBottom({ onClick }) {
  return (
    <button
      type="button"
      className="scroll-bottom"
      onClick={onClick}
      aria-label="Scroll to bottom"
      title="Scroll to bottom"
    >
      <ArrowDown size={20} />
    </button>
  )
}
