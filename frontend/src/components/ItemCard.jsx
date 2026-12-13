import { formatPrice, itemIcon, ratingText, shortCategory } from '../format.js'

// One item in a grid or a recommendation row. `reason` is shown when the API
// gives one (recommendation lists, similar items, help me choose).
export default function ItemCard({ item, onOpen, compact = false }) {
  return (
    <div className={compact ? 'product-card compact' : 'product-card'}>
      <div className="product-image">{itemIcon(item)}</div>
      <p className="category" title={item.category || ''}>
        {shortCategory(item.category)}{item.brand ? ` · ${item.brand}` : ''}
      </p>
      <h3 title={item.title}>{item.title}</h3>
      {item.reason && <p className="reason">{item.reason}</p>}
      <p className="product-rating">{ratingText(item)}</p>
      <div className="product-bottom">
        <strong>{formatPrice(item.price)}</strong>
        <button type="button" onClick={() => onOpen(item)}>View Item</button>
      </div>
    </div>
  )
}
