import { useEffect, useState } from 'react'
import { Moon, Sun } from 'lucide-react'
export type Theme = { dark: boolean; toggle: () => void }
export function stored(k: string) {
  try {
    return localStorage.getItem(k) === '1'
  } catch {
    return false
  }
}
export function store(k: string, v: boolean) {
  try {
    localStorage.setItem(k, v ? '1' : '0')
  } catch {}
}

export function useTheme(): Theme {
  const [dark, setDark] = useState(() => stored('pt-theme'))
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    store('pt-theme', dark)
  }, [dark])
  useEffect(() => {
    const sync = (e: StorageEvent) => {
      if (e.key === 'pt-theme') setDark(e.newValue === '1')
    }
    window.addEventListener('storage', sync)
    return () => window.removeEventListener('storage', sync)
  }, [])
  return { dark, toggle: () => setDark((d) => !d) }
}
export function ThemeButton({ dark, toggle }: Theme) {
  return (
    <button
      type="button"
      className="icon outline theme-btn"
      title={dark ? 'Use light theme' : 'Use dark theme'}
      aria-label={dark ? 'Use light theme' : 'Use dark theme'}
      onClick={toggle}
    >
      {dark ? <Sun /> : <Moon />}
    </button>
  )
}
