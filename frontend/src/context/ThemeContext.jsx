import { createContext, useLayoutEffect, useState } from 'react'

export const ThemeContext = createContext(null)

export default function ThemeProvider({ children }) {
  const [mode, setMode] = useState(document.documentElement.dataset.mode || 'dark')
  useLayoutEffect(() => {
    const system = window.matchMedia('(prefers-color-scheme: dark)')
    const root = document.documentElement
    function update() {
      root.dataset.theme = mode === 'system' ? (system.matches ? 'dark' : 'light') : mode
    }
    root.dataset.mode = mode
    update()
    try {
      localStorage.setItem('privacy-shield-theme', mode)
    } catch {
      /* Keep the in-memory selection. */
    }
    if (mode === 'system') {
      system.addEventListener('change', update)
      return () => system.removeEventListener('change', update)
    }
  }, [mode])
  return <ThemeContext.Provider value={{ mode, setMode }}>{children}</ThemeContext.Provider>
}
