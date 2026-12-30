import { ArrowRight } from 'lucide-react'
import PrivacyShieldLogo from '../components/common/PrivacyShieldLogo'
import Button from '../components/common/Button'
import useAuth from '../hooks/useAuth'

export default function Welcome() {
  const { isAuthenticated } = useAuth()
  return (
    <section className="welcome text-center" aria-labelledby="title">
      <PrivacyShieldLogo animated size="var(--hero-size)" />
      <h1 id="title">
        Ask anything. <span>Stay private.</span>
      </h1>
      <p>Protect your sensitive information before sharing it with AI.</p>
      <div className="actions flex flex-wrap justify-center gap-4">
        {isAuthenticated ? (
          <Button to="/chat">
            Open workspace <ArrowRight size={20} aria-hidden="true" />
          </Button>
        ) : (
          <>
            <Button to="/register">
              Get Started <ArrowRight size={20} aria-hidden="true" />
            </Button>
            <Button variant="secondary" to="/login">
              Sign In
            </Button>
          </>
        )}
      </div>
    </section>
  )
}
