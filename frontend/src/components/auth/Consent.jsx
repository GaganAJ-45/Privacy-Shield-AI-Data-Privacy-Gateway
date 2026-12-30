import { useState } from 'react'
import Modal from '../common/Modal'

const drafts = {
  'Terms of Use':
    'Only process information you have permission to use. Review redactions and AI replies for mistakes before relying on them.',
  'Privacy Policy':
    'Registration and sign-in details are sent to the Privacy Shield server. The server stores your account and profile and uses a cookie for your session. Your browser saves your theme preference locally.',
}

export default function Consent({ error, ...field }) {
  const [documentName, setDocumentName] = useState('')
  const close = () => setDocumentName('')
  return (
    <div className="consent">
      <div className="consent-row">
        <label htmlFor="terms">
          <input
            id="terms"
            type="checkbox"
            {...field}
            aria-invalid={!!error}
            aria-describedby={error ? 'terms-error' : undefined}
            aria-labelledby="terms-text"
          />
        </label>
        <span id="terms-text">
          I agree to the{' '}
          <button type="button" onClick={() => setDocumentName('Terms of Use')}>
            Terms of Use
          </button>{' '}
          and{' '}
          <button type="button" onClick={() => setDocumentName('Privacy Policy')}>
            Privacy Policy
          </button>
          .
        </span>
      </div>
      {error && (
        <small role="alert" id="terms-error">
          {error}
        </small>
      )}
      <Modal open={!!documentName} title={documentName} onClose={close}>
        <p className="draft">
          <strong>Draft for review only</strong>
          {drafts[documentName]}
        </p>
      </Modal>
    </div>
  )
}
