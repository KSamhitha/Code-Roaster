function cartTotal(items, discountPercent) {
  var total = 0;
  for (const item of items) {
    total += item.price * item.qty;
  }
  return total - discountPercent / 100;
}
