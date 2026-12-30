export default function LoadingSpinner({ label = 'Loading' }) {
  return (
    <span role="status" className="spinner">
      <span className="sr-only">{label}</span>
    </span>
  )
}
