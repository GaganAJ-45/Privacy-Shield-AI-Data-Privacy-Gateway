export default function Skeleton({ width = '100%', height = '1em' }) {
  return <div aria-hidden="true" className="skeleton" style={{ width, height }} />
}
