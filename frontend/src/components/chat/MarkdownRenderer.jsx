import { memo } from 'react'
import Markdown from 'react-markdown'
import gfm from 'remark-gfm'
import highlight from 'rehype-highlight'
import CodeBlock from './CodeBlock'

function safeLink(value, key) {
  if (key !== 'href' || !/^https?:\/\//i.test(value)) return null
  try {
    const url = new URL(value)
    if (!url.username && !url.password) return url.href
  } catch {
    /* Malformed links remain plain text. */
  }
  return null
}
const components = {
  pre: CodeBlock,
  a: ({ href, children }) =>
    href ? (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer nofollow"
        referrerPolicy="no-referrer"
      >
        {children}
      </a>
    ) : (
      <span>{children}</span>
    ),
  img: ({ alt }) => (alt ? <span>[Image omitted: {alt}]</span> : null),
  table: ({ children }) => (
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Scrollable table">
      <table>{children}</table>
    </div>
  ),
}
export default memo(function MarkdownRenderer({ content }) {
  return (
    <div className="markdown">
      <Markdown
        skipHtml
        urlTransform={safeLink}
        remarkPlugins={[gfm]}
        rehypePlugins={[highlight]}
        components={components}
      >
        {content}
      </Markdown>
    </div>
  )
})
