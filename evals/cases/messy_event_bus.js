var listeners = {};

var EVENTS = {
  save: "save",
  load: "load",
  save: "saved",
};

function on(name, fn) {
  if (listeners[name] == undefined) {
    listeners[name] = [];
  }
  listeners[name].push(fn);
}

function off(name, fn) {
  var list = listeners[name];
  if (!list) return;
  var index = list.indexOf(fn);
  list.splice(index, 1);
}

function emit(name, data) {
  var list = listeners[name] || [];
  for (var i = 0; i < list.length; i++) {
    var result = list[i](data);
  }
}

function logEvent(type) {
  var label;
  switch (type) {
    case "save":
      label = "Saved";
    case "load":
      label = "Loaded";
      break;
    default:
      label = "Unknown";
  }
  return label;
}
