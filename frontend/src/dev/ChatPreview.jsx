import WorkspaceLayout from '../layouts/WorkspaceLayout'

// This module is reachable only through Vite's development route. No
// prompt text is passed to the fixture and no network request is made.
const example = [
  ['user', 'Can you compare the formats in this sample export?'],
  [
    'assistant',
    [
      '## Export options',
      'Use **JSON** for nested records and *CSV* for a spreadsheet.',
      '',
      '| Format | Structure | Example field | Typical use | Supported values |',
      '| --- | --- | --- | --- | --- |',
      '| CSV | Rows and columns | project_name | Spreadsheet | Text and numbers |',
      '| JSON | Objects and arrays | task_summary | Web applications | Nested objects |',
      '',
      '> Check which fields you need before sharing the file.',
      '',
      '1. Select the columns.',
      '2. Review the preview.',
      '3. Export a copy.',
      '',
      '```javascript',
      'const tasks = ["Plan", "Review", "Publish"];',
      'const summary = tasks.map((title, index) => ({ id: index + 1, title, complete: false }));',
      '```',
      '',
      'Unicode sample — こんにちは · नमस्ते · 🌿',
      '',
      'https://example.org/' + 'example-report-section/'.repeat(14),
      '',
      'A short summary makes it easier for a reviewer to see what changed. '.repeat(9),
      '',
      '<script>alert("blocked")</script>',
      '',
      '![remote image](https://example.invalid/preview.png) [Unsafe link](javascript:alert%281%29) [Documentation](https://example.org/)',
    ].join('\n'),
  ],
  ['user', 'Remove duplicates in Python.\nKeep the original order.'],
  [
    'assistant',
    [
      '## Remove duplicates in Python',
      'Use `dict.fromkeys()` to keep the **first occurrence** of each item.',
      '',
      '```python',
      'def unique_items(items):',
      '    return list(dict.fromkeys(items))',
      '',
      'print(unique_items(["a", "b", "a"]))',
      '```',
      '',
      '- The result is `["a", "b"]`.',
      '- This works for hashable values such as strings and numbers.',
    ].join('\n'),
  ],
]
const preview = {
  example,
  reply(signal) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => resolve(example.at(-1)[1]), 1400)
      signal.addEventListener(
        'abort',
        () => {
          clearTimeout(timer)
          reject(new Error('Preview cancelled'))
        },
        { once: true },
      )
    })
  },
}

export default function ChatPreview() {
  return <WorkspaceLayout preview={preview} />
}
