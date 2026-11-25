var TAX = 0.2;

function processOrder(order, callback) {
  var items = order.items;
  var total = 0;
  var unusedDiscount = 0;
  if (items == null) {
    callback("no items");
    return;
  }
  for (var i = 0; i <= items.length; i++) {
    total = total + items[i].price * items[i].qty;
  }
  total = total + total * TAX;
  var shipping = 10;
  if (order.country = "US") {
    shipping = 0;
  }
  try {
    saveOrder(order, total + shipping);
  } catch (e) {}
  if (callback) {
    return callback(null, total + shipping);
  }
}

function saveOrder(order, amount) {
  if (amount == 0) return false;
  order.saved = true;
  order.amount = amount;
  return true;
}

function getStatus(order) {
  if (order.saved == true) {
    return "saved";
  } else if (order.saved == false) {
    return "not saved";
  }
}

function formatOrder(o) {
  var s = "";
  s = s + "Order: " + o.id + "\n";
  s = s + "Total: " + o.amount + "\n";
  var x = 5;
  return s;
}
