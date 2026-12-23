"""Planted bugs for the app side of dish ratings (v1.1 feature 2B, D-117). Uses the runner of mutants_photo_zoom: one change at a
time, the related Jest files must fail, the file is put back byte for byte. From the repo root:
.venv\\Scripts\\python mobile\\scripts\\mutants_ratings.py"""
import mutants_photo_zoom as base

L = 'mobile/src/lib/ratings.ts'
P = 'mobile/src/components/RatingParts.tsx'
O = 'mobile/src/app/orders/[orderNo].tsx'
R = 'mobile/src/app/restaurant/[branchId].tsx'
M = 'mobile/src/components/MenuParts.tsx'
V = 'mobile/src/lib/privacy.ts'

RATINGS = [
    ('label reworded', L, 'Rated by Dawat testers; dishes and deliveries are simulated', 'Rated by Dawat users'),
    ('an impossible average is shown', L, "typeof r.average !== 'number' || !(r.average >= 1 && r.average <= 5)", "typeof r.average !== 'number'"),
    ('no ratings shown as a number', L, 'text: NO_RATINGS, spoken: NO_RATINGS, rated: false', "text: '0.0 (0)', spoken: NO_RATINGS, rated: false"),
    ('people read out as ratings', L, "? 'person' : 'people'", "? 'rating' : 'ratings'"),
    ('5 shown instead of 5.0', L, 'r.average.toFixed(1)', 'String(r.average)'),
    ('a change is sent as a first rating', L, "method: change ? 'PUT' : 'POST'", "method: 'POST'"),
    ('the price of a slip: extra data sent', L, 'body: { item_id: itemId, stars },', 'body: { item_id: itemId, stars, order_id: orderId },'),
    ('a bad answer counts as saved', L, "Number.isInteger(r.stars) && r.stars >= 1 && r.stars <= 5 && ", ''),
    ('switched off meanwhile: raw message', L, 'if (r.status === 404 || r.status === 503)', 'if (r.status === 418)'),
    ('locked answer not understood', L, "b.status === 'rating_locked'", "b.status === 'locked'"),
    ('already-rated answer not understood', L, "b.status === 'already_rated'", "b.status === 'rated'"),
    ('a star tap saves at once', P, 'onPress={() => setPicked(n)}', 'onPress={() => { setPicked(n); void send(item.item_id, n, mine !== null); }}'),
    ('double tap sends twice', P, 'if (picked === null || inFlight.current) return;', 'if (picked === null) return;'),
    ('stars stay live while saving', P, '              disabled={saving}\n              onPress={() => setPicked(n)}', '              onPress={() => setPicked(n)}'),
    ('the tap is shown, not the server answer', P, 'if (r.rating) onRated(item.item_id, r.rating);', 'if (r.rating) onRated(item.item_id, { ...r.rating, stars: picked });'),
    ('picked stars lost after no connection', P, "    if (r.kind === 'error') return; // the picked stars stay, so Save can be pressed again\n", "    if (r.kind === 'error') return setPicked(null);\n"),
    ('a locked rating can be opened', P, '(changing && mine.can_edit)', 'changing'),
    ('Change offered on a locked rating', P, ') : mine?.can_edit ? (', ') : mine ? ('),
    ('Save offered for the same stars', P, 'picked !== null && picked !== mine?.stars ?', 'picked !== null ?'),
    ('Keep my rating saves', P, 'onPress={() => { setPicked(null); setChanging(false); }}', 'onPress={() => void save()}'),
    ('errors not shown', P, '      {note ? (', '      {note && saving ? ('),
    ('card without the label', P, '      <AppText variant="caption" color={colors.muted}>{RATINGS_LABEL}</AppText>\n', ''),
    ('spoken score left out', P, 'accessible accessibilityLabel={r.spoken}', 'accessible'),
    ('card shown whatever the server says', O, "order.can_rate === true && order.order_status === 'delivered'", "order.order_status === 'delivered'"),
    ('card shown before delivery', O, "order.can_rate === true && order.order_status === 'delivered'", 'order.can_rate === true'),
    ('the new rating lands on every dish', O, 'i.item_id === itemId ? { ...i, my_rating: rating } : i', 'itemId ? { ...i, my_rating: rating } : i'),
    ('menu row without the score', M, '        <RatingLine rating={item.rating} />\n', ''),
    ('menu without the label', R, '                <AppText variant="caption" color={colors.muted}>{RATINGS_LABEL}</AppText>\n', ''),
    ("menu does not say whose score it is", R, '                <AppText variant="caption" color={colors.muted}>{RATINGS_SCOPE}</AppText>\n', ''),
    ('label shown with the feature off', R, 'items.length > 0 && menu.data.ratings_on === true', 'items.length > 0'),
    ('privacy: stars not named', V, ", and the stars you give dishes. Others see only a dish\\'s average and count.", '.'),
    ('privacy: deletion does not name ratings', V, 'orders, dish ratings, payment', 'orders, payment'),
]
base.GROUPS = {'ratings': (RATINGS, ['__tests__/ratings.test.tsx', '__tests__/privacy.test.tsx'])}

if __name__ == '__main__':
    base.main()
