import { ArrowLeft } from 'lucide-react'
import GlassCard from '../components/common/GlassCard'
import Button from '../components/common/Button'
export default function Placeholder({ title, missing }) {
  return (
    <GlassCard className="placeholder text-center" aria-labelledby="title">
      <h1 id="title">{title}</h1>
      <p>{missing ? 'This address doesn’t match a page.' : 'This page is still in development.'}</p>
      <Button to={missing ? '/' : '/chat'} variant="secondary">
        <ArrowLeft size={18} aria-hidden="true" />
        {missing ? 'Back to welcome' : 'Back to AI Chat'}
      </Button>
    </GlassCard>
  )
}
