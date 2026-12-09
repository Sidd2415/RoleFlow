import { useState } from 'react'
import { Check, Copy } from 'lucide-react'

// Shared copy control gives generated text consistent feedback across all three views.
export default function CopyButton({ text, className = '' }) {
  const [copied, setCopied] = useState(false)

  async function copyText() {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      window.alert('Unable to access the clipboard. Please copy the text manually.')
    }
  }

  return (
    <button
      type="button"
      onClick={copyText}
      className={`copy-button ${className}`}
      aria-label={copied ? 'Copied to clipboard' : 'Copy to clipboard'}
    >
      {copied ? <Check size={14} /> : <Copy size={14} />}
      {copied ? 'Copied!' : 'Copy'}
    </button>
  )
}
