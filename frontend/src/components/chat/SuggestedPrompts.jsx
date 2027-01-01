import { Mail, FileText, PenTool, ShieldCheck, ArrowUpRight } from 'lucide-react'
const prompts = [
  ['Draft an Email', Mail, 'Write a professional email requesting a meeting.'],
  ['Summarize Text', FileText, 'Summarize the following message in simple terms.'],
  ['Rewrite Professionally', PenTool, 'Rewrite the following message professionally.'],
  ['Privacy Review', ShieldCheck, 'Help me identify sensitive information in this text.'],
]
export default function SuggestedPrompts({ onSelect }) {
  return (
    <div className="suggestions" role="group" aria-label="Suggested prompts">
      {prompts.map(([label, Icon, prompt]) => (
        <button key={label} type="button" title={prompt} onClick={() => onSelect(prompt)}>
          <Icon size={22} aria-hidden="true" />
          <ArrowUpRight size={16} aria-hidden="true" />
          <span>{label}</span>
        </button>
      ))}
    </div>
  )
}
