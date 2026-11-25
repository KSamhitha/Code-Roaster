function pageCount(items, pageSize) {
  if (pageSize == 0) {
    return 0;
  }
  return Math.floor(items.length / pageSize);
}

function pageItems(items, page, pageSize) {
  const start = (page - 1) * pageSize;
  return items.slice(start, start + pageSize);
}

module.exports = { pageCount, pageItems };
