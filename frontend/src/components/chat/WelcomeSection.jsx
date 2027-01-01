import { memo } from 'react'
import PrivacyShieldLogo from '../common/PrivacyShieldLogo'
import useAuth from '../../hooks/useAuth'

export default memo(function WelcomeSection() {
  const { user } = useAuth()
  return (
    <section className="chat-greeting" aria-labelledby="chat-title">
      <PrivacyShieldLogo animated size="var(--chat-shield)" />
      <h1 id="chat-title">
        <span>Hello{user.first_name ? ', ' + user.first_name : ''}.</span> What can I help you with
        today?
      </h1>
      <p>
        Your sensitive information is detected and masked before your message is shared with AI.
      </p>
    </section>
  )
})
