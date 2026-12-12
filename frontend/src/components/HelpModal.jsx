import { useState } from 'react'
import { api } from '../api.js'
import { formatPrice, itemIcon, shortCategory } from '../format.js'
import { ErrorBox } from './StatusMessage.jsx'

const RESULT_COUNT = 10

// "Help me choose": POST /help-me-choose with a category, brand and price range.
export default function HelpModal({ filterOptions, onOpen, onClose }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [answer, setAnswer] = useState(null)

  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const choice = { n: RESULT_COUNT }
    for (const field of ['category', 'brand']) {
      const value = String(form.get(field) || '').trim()
      if (value) choice[field] = value
    }
    for (const field of ['min_price', 'max_price']) {
      const value = String(form.get(field) || '').trim()
      if (value !== '') choice[field] = Number(value)
    }
    if (choice.min_price !== undefined && choice.max_price !== undefined && choice.min_price > choice.max_price) {
      setError({ message: 'The minimum price must not be more than the maximum price.' })
      setAnswer(null)
      return
    }

    setBusy(true)
    setError(null)
    try {
      setAnswer(await api.helpMeChoose(choice))
    } catch (failure) {
      setAnswer(null)
      setError(failure)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div
        className="login-modal help-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Help me choose"
        onClick={event => event.stopPropagation()}
      >
        <button type="button" className="close-btn" aria-label="Close" onClick={onClose}>×</button>

        <p className="eyebrow">PERSONAL SHOPPING ASSISTANT</p>
        <h2>Help Me Choose</h2>
        <p>Tell us what you are looking for and we will find the best matching products.</p>

        <form onSubmit={submit}>
          <label htmlFor="help-category">Category</label>
          <select id="help-category" name="category" defaultValue="">
            <option value="">Any category</option>
            {(filterOptions?.categories || []).map(category => (
              <option key={category.name} value={category.name}>{category.name}</option>
            ))}
          </select>

          <label htmlFor="help-brand">Brand</label>
          <select id="help-brand" name="brand" defaultValue="">
            <option value="">Any brand</option>
            {(filterOptions?.brands || []).map(brand => (
              <option key={brand.name} value={brand.name}>{brand.name}</option>
            ))}
          </select>

          <div className="price-pair">
            <div>
              <label htmlFor="help-min">Minimum price ($)</label>
              <input id="help-min" name="min_price" type="number" min="0" step="any" placeholder="Any" />
            </div>
            <div>
              <label htmlFor="help-max">Maximum price ($)</label>
              <input id="help-max" name="max_price" type="number" min="0" step="any" placeholder="Any" />
            </div>
          </div>

          <button className="submit-btn" type="submit" disabled={busy}>
            {busy ? 'Finding…' : 'Find Products'}
          </button>
        </form>

        <ErrorBox error={error} />

        {answer && answer.items.length > 0 && (
          <div className="help-results">
            <h3>Best matches</h3>
            {answer.items.map(item => (
              <button type="button" className="help-result-item" key={item.item_id} onClick={() => onOpen(item)}>
                <span>{itemIcon(item)}</span>
                <span>
                  {item.title}
                  <small>{shortCategory(item.category)}{item.reason ? ` · ${item.reason}` : ''}</small>
                </span>
                <strong>{formatPrice(item.price)}</strong>
              </button>
            ))}
          </div>
        )}

        {answer && answer.items.length === 0 && (
          <p className="notice">Nothing matches these choices. Try another brand, a wider price range or any category.</p>
        )}
      </div>
    </div>
  )
}
