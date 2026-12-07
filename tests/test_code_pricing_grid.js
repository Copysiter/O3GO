// Run with: node tests/test_code_pricing_grid.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

let grid;
const services = [
    {id: 1, name: 'Click', cost_1: 1.25, cost_2: 0.4,
     columns: ['code_cost', 'code_profit', 'sent_avg', 'delivered_pct', 'message_profit']},
    {id: 2, name: 'Hidden', cost_1: 100, columns: ['code']},
];
const $ = () => ({kendoGrid(options) { grid = options; }, on() {}, keydown() {}});
$.fn = {};
$.ajax = () => ({done(callback) { callback({data: services}); return {fail() {}}; }});
const context = {
    window: {isAuth: {access_token: 'test', token_type: 'Bearer'}, optimize_grid() {}},
    $, jQuery: $, document: {}, api_base_url: '',
    console: {...console, warn(error) { throw error; }},
    kendo: {data: {DataSource: function () {}}},
};
Object.defineProperty(context, 'servicesData', {get: () => context.window.servicesData});
vm.createContext(context);
vm.runInContext(fs.readFileSync('html/report/js/grid.js', 'utf8'), context);
context.window.initGrid();
assert.ok(grid, 'Grid must initialize');
const columns = grid.columns.find(column => column.service_id === 1).columns;
const row = {code_count_1: 2, account_count_1: 3, sent_count_1: 5,
             delivered_count_1: 4, code_count_2: 200};
const render = key => columns.find(column => column.field === key + '_count_1').template(row);
assert.equal(render('code_cost'), 1.25);
assert.equal(render('code_profit'), '2.50');
assert.equal(render('sent_avg'), '1.7');
assert.equal(render('delivered_pct'), '80.0');
assert.equal(render('message_profit'), '2.00');
const totals = grid.columns.find(column => column.service_id === 'total_cost').columns;
assert.equal(totals.find(column => column.field === 'code_profit').template(row), '2.50');
assert.equal(totals.find(column => column.field === 'message_profit').template(row), '2.00');
assert.equal(columns.find(column => column.field === 'code_profit_count_1').template({}), 0);
console.log('Code pricing grid: OK');
