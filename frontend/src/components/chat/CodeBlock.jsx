import { CopyButton } from './MessageActions'

// Reassemble just the text, without syntax highlighting spans or the final
// line ending added by the Markdown renderer.
function plainText(node) {
  return node.value ?? node.children?.map(plainText).join('') ?? ''
}
export default function CodeBlock({ node, children }) {
  const classes = node.children[0]?.properties?.className ?? []
  const language = classes.find((name) => name.startsWith('language-'))?.slice(9) || 'text'
  return (
    <div className="code-block">
      <div className="code-bar">
        <span>{language}</span>
        <CopyButton label="code" text={plainText(node).replace(/\n$/, '')} />
      </div>
      <pre tabIndex={0} aria-label={language + ' code'}>
        {children}
      </pre>
    </div>
  )
}
