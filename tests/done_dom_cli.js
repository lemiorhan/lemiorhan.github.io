'use strict';

// Driver for tests/test_done_dom.py, which documents the request and the answer.
// storage: null is a browser that refuses access to localStorage.
var fs = require('fs');
var vm = require('vm');
var path = require('path');
var dom = require(path.join(__dirname, 'fake_dom.js'));

var input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', function (chunk) { input += chunk; });
process.stdin.on('end', function () {
  var request = JSON.parse(input);
  var doc = dom.createDocument();
  request.tree.forEach(function (node) { dom.build(doc, doc.body, node); });
  var map = request.storage;
  var w = dom.createWindow({ storage: map && dom.createStorage(map), location: { origin: 'https://example.test', pathname: '/' } });
  var context = vm.createContext({
    window: w.window, document: doc, navigator: { clipboard: undefined },
    requestAnimationFrame: w.window.requestAnimationFrame, cancelAnimationFrame: w.window.cancelAnimationFrame
  });
  vm.runInContext(fs.readFileSync(request.script, 'utf8'), context, { filename: request.script });
  var buttons = doc.querySelectorAll('button.lesson-done');
  request.clicks.forEach(function (n) { dom.fire(buttons[n], 'click', {}); });
  process.stdout.write(JSON.stringify({
    buttons: buttons.map(function (b) { return { hidden: b.hidden, pressed: b.getAttribute('aria-pressed') }; }),
    items: doc.querySelectorAll('li[data-done]').map(function (li) { return li.classList.contains('is-done'); }),
    storage: map
  }));
});
