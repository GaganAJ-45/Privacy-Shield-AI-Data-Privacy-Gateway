export default function GlassCard({ className = '', ...props }) {
  return <section {...props} className={'glass ' + className} />
}
