import { useState } from 'react'
import { api } from '../api.js'
import { ErrorBox } from './StatusMessage.jsx'

// Add an item to the store: POST /admin/items. Only accounts listed in the
// API's ADMIN_EMAILS setting may do this; the others get 403.
export default function AdminModal({ filterOptions, onOpen, onAdded, onClose }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [added, setAdded] = useState(null)

  async function submit(event) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const item = { title: String(form.get('title')).trim() }
    for (const field of ['category', 'brand', 'description']) {
      const value = String(form.get(field) || '').trim()
      if (value) item[field] = value
    }
    const price = String(form.get('price') || '').trim()
    if (price !== '') item.price = Number(price)

    if (!item.title) {
      setError({ message: 'Please enter the product name.' })
      return
    }

    setBusy(true)
    setError(null)
    setAdded(null)
    try {
      const created = await api.addItem(item)
      setAdded(created)
      formElement.reset()
      onAdded()
    } catch (failure) {
      if (failure.status === 403) setError({ message: 'This account is not an admin, so it cannot add products.' })
      else setError(failure)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div
        className="login-modal admin-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Add new product"
        onClick={event => event.stopPropagation()}
      >
        <button type="button" className="close-btn" aria-label="Close" onClick={onClose}>×</button>

        <p className="eyebrow">ADMIN PANEL</p>
        <h2>Add New Product</h2>
        <p>Enter product information to add it to the store. Only admin accounts can do this.</p>

        <form onSubmit={submit}>
          <label htmlFor="admin-title">Product Name</label>
          <input id="admin-title" name="title" type="text" maxLength={300} placeholder="Product name" required />

          <label htmlFor="admin-category">Category</label>
          <input
            id="admin-category"
            name="category"
            type="text"
            list="admin-categories"
            maxLength={200}
            placeholder="For example Grocery & Gourmet Food > Beverages > Coffee"
          />
          <datalist id="admin-categories">
            {(filterOptions?.categories || []).map(category => <option key={category.name} value={category.name} />)}
          </datalist>

          <label htmlFor="admin-brand">Brand</label>
          <input id="admin-brand" name="brand" type="text" maxLength={200} placeholder="Brand name" />

          <label htmlFor="admin-price">Price ($)</label>
          <input id="admin-price" name="price" type="number" min="0" step="0.01" placeholder="Product price" />

          <label htmlFor="admin-description">Description</label>
          <textarea id="admin-description" name="description" maxLength={5000} placeholder="Product description" />

          <button type="submit" className="submit-btn" disabled={busy}>{busy ? 'Adding…' : 'Add Product'}</button>
        </form>

        <ErrorBox error={error} />
        {added && (
          <p className="notice success">
            Added “{added.title}” (item {added.item_id}).{' '}
            <button type="button" className="signup-link" onClick={() => onOpen(added)}>Open it</button>
          </p>
        )}
      </div>
    </div>
  )
}
