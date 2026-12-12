import { useState } from 'react'
import { api } from '../api.js'
import { formatPrice, itemIcon, ratingText } from '../format.js'
import { useRequest } from '../useRequest.js'
import ItemCard from './ItemCard.jsx'
import { ErrorBox, Loading } from './StatusMessage.jsx'

const SIMILAR_COUNT = 6

// The product page: GET /items/{id} (with my_rating when logged in), rating with
// PUT /items/{id}/rating, and "Similar items" from GET /similar/{id}.
export default function ItemModal({ item, userId, onOpen, onClose, onRated, onSignIn }) {
  const itemId = item.item_id
  const [version, setVersion] = useState(0)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [savedRating, setSavedRating] = useState(null)

  const details = useRequest(`${itemId}:${userId ?? 'guest'}:${version}`, () => api.item(itemId))
  const similar = useRequest(String(itemId), () => api.similar(itemId, SIMILAR_COUNT))

  // Until the details arrive, show what the list already had.
  const shown = details.data?.item_id === itemId ? details.data : item
  const myRating = savedRating?.itemId === itemId ? savedRating.rating : shown.my_rating

  async function rate(rating) {
    setSaving(true)
    setSaveError(null)
    try {
      await api.rate(itemId, rating)
      setSavedRating({ itemId, rating })
      setVersion(version + 1) // reload the average rating
      onRated()
    } catch (error) {
      setSaveError(error)
    } finally {
      setSaving(false)
    }
  }

  function openOther(other) {
    setSaveError(null)
    onOpen(other)
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div
        className="login-modal details-modal"
        role="dialog"
        aria-modal="true"
        aria-label={shown.title}
        onClick={event => event.stopPropagation()}
      >
        <button type="button" className="close-btn" aria-label="Close" onClick={onClose}>×</button>

        <div className="details-image">{itemIcon(shown)}</div>
        <p className="eyebrow">PRODUCT DETAILS</p>
        <h2>{shown.title}</h2>
        <p className="category">{shown.category || 'Uncategorized'}{shown.brand ? ` · ${shown.brand}` : ''}</p>
        <h3 className="details-price">{formatPrice(shown.price)}</h3>
        <p className="product-rating">{ratingText(shown)}</p>
        {item.reason && <p className="reason">{item.reason}</p>}

        {details.error && details.error.status === 404 ? (
          <ErrorBox error={{ message: 'This item is no longer in the store.' }} />
        ) : (
          <ErrorBox error={details.error} onRetry={() => setVersion(version + 1)} />
        )}
        {details.loading && shown === item && <Loading text="Loading details…" />}
        {shown.description && <p className="details-description">{shown.description}</p>}

        <div className="rating-section">
          <h3>Rate this product</h3>
          {userId ? (
            <>
              <div className="rating-stars" role="radiogroup" aria-label="Your rating">
                {[1, 2, 3, 4, 5].map(star => (
                  <button
                    type="button"
                    key={star}
                    role="radio"
                    aria-checked={myRating === star}
                    aria-label={`${star} star${star === 1 ? '' : 's'}`}
                    disabled={saving || Boolean(details.error)}
                    onClick={() => rate(star)}
                    className={myRating && star <= myRating ? 'on' : ''}
                  >
                    ★
                  </button>
                ))}
              </div>
              <p>
                {saving
                  ? 'Saving…'
                  : myRating
                    ? `Your rating: ${myRating} / 5. Your recommendations are updated.`
                    : 'Select your rating'}
              </p>
              <ErrorBox error={saveError} />
            </>
          ) : (
            <p>
              <button type="button" className="signup-link" onClick={onSignIn}>Sign in</button>
              {' '}to rate this product and get recommendations for your taste.
            </p>
          )}
        </div>

        <div className="similar-section">
          <h3>Similar items</h3>
          <ErrorBox error={similar.error} />
          {similar.loading && !similar.data && <Loading text="Finding similar items…" />}
          {similar.data && similar.data.items.length === 0 && (
            <p className="status-line">No similar items found.</p>
          )}
          {similar.data && similar.data.items.length > 0 && (
            <div className="similar-grid">
              {similar.data.items.map(other => (
                <ItemCard key={other.item_id} item={other} onOpen={openOther} compact />
              ))}
            </div>
          )}
        </div>

        <button type="button" className="submit-btn" onClick={onClose}>Back to Products</button>
      </div>
    </div>
  )
}
