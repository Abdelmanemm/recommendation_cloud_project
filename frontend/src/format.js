// Small display helpers shared by the screens.

export function formatPrice(price) {
  return price === null || price === undefined ? 'Price not listed' : `$${Number(price).toFixed(2)}`
}

// "Grocery & Gourmet Food > Beverages > Coffee" -> "Coffee"
export function shortCategory(category) {
  if (!category) return 'Uncategorized'
  const parts = category.split('>').map(part => part.trim()).filter(Boolean)
  return parts[parts.length - 1] || category
}

export function ratingText(item) {
  if (item.avg_rating === null || item.avg_rating === undefined || !item.rating_count) return 'No ratings yet'
  const count = item.rating_count === 1 ? '1 rating' : `${item.rating_count.toLocaleString()} ratings`
  return `★ ${Number(item.avg_rating).toFixed(1)} · ${count}`
}

// The dataset has no pictures, so each item gets an emoji from its title and category.
const ICONS = [
  [/coffee|espresso|latte/, '☕'],
  [/\btea\b|matcha|chai/, '🍵'],
  [/chocolate|cocoa/, '🍫'],
  [/honey/, '🍯'],
  [/candy|gum|sweet|lollipop/, '🍬'],
  [/cookie|biscuit|cracker/, '🍪'],
  [/nut|almond|peanut|cashew|seed/, '🥜'],
  [/pasta|noodle|spaghetti/, '🍝'],
  [/rice|grain|quinoa/, '🍚'],
  [/oil|olive|vinegar/, '🫒'],
  [/spice|pepper|salt|season|herb|sauce/, '🌶️'],
  [/fruit|apple|berry|banana|mango/, '🍎'],
  [/bread|bak|flour|cereal|oat/, '🍞'],
  [/cheese|dairy|milk/, '🧀'],
  [/meat|jerky|beef|chicken/, '🥩'],
  [/soup|broth/, '🍲'],
  [/juice|soda|water|drink|beverage/, '🥤'],
  [/baby|infant/, '🍼'],
  [/dog|cat|pet/, '🐾'],
  [/snack|chip|popcorn|bar\b/, '🍿'],
]

export function itemIcon(item) {
  const text = `${item.title || ''} ${item.category || ''}`.toLowerCase()
  for (const [pattern, icon] of ICONS) {
    if (pattern.test(text)) return icon
  }
  return '🛍️'
}

// docs/api.md: a new user can get two rows with the same items. Show the rows
// in the order given, but skip a row whose items match the row shown before it.
export function rowsToShow(rows) {
  const shown = []
  let previous = null
  for (const row of rows || []) {
    const ids = row.items.map(item => item.item_id).join(',')
    if (ids === previous) continue
    shown.push(row)
    previous = ids
  }
  return shown
}
