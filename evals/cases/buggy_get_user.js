function getUser(users, id) {
  var result;
  for (var i = 0; i <= users.length; i++) {
    if (users[i].id == id) result = users[i];
  }
}
