const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { collectInputFiles, mergeAllocations, serializeBalances } = require('./craft_genesis_balances.js');

const wallet = 'cc1awpflkaj937pkn6ws5f048hhf7jwjg8f23z2g7';
const other = 'cc1t85dynyfwx4xw48hr2y495jrhf0md8sd9nl52z';
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'craft-genesis-balances-'));

function write(relative, text) {
  const file = path.join(root, relative);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text, { flag: 'wx' });
  return file;
}

test('sums allocations per wallet and ignores blank records', () => {
  const result = mergeAllocations([write('a.tsv', `${wallet}\t100\r\n\r\n${other}\t5\n`), write('b.tsv', `${wallet}\t300\n`)]);
  assert.equal(result.get(wallet), 400n);
  assert.equal(serializeBalances(result), `Address\tBalance\n${wallet}\t400\n${other}\t5`);
});

test('rejects invalid addresses and amounts instead of writing NaN', () => {
  for (const [index, row] of [`\tNaN`, `${wallet}\t1.5`, `${wallet}\t-1`, `${wallet}\t300oops`, `not-a-wallet\t300`].entries()) {
    assert.throws(() => mergeAllocations([write(`invalid-${index}.tsv`, row)]), /Invalid allocation/);
  }
});

test('keeps integer precision beyond JavaScript numbers', () => {
  const result = mergeAllocations([write('big.tsv', `${wallet}\t9007199254740993\n${wallet}\t1`)]);
  assert.equal(result.get(wallet), 9007199254740994n);
});

test('reads snapshots plus optional work and correction groups', () => {
  const scripts = path.join(root, 'groups');
  fs.mkdirSync(path.join(scripts, 'validators', 'snapshots'), { recursive: true });
  write('groups/validators/snapshots/airdrop.tsv', `${wallet}\t300`);
  assert.equal(collectInputFiles(scripts).length, 1);
  write('groups/work_allocations/work_2025.tsv', `${wallet}\t100`);
  write('groups/epoch_corrections/epoch6.tsv', `${other}\t7`);
  const files = collectInputFiles(scripts);
  assert.deepEqual(files.map(file => path.basename(file)), ['airdrop.tsv', 'work_2025.tsv', 'epoch6.tsv']);
  assert.equal(mergeAllocations(files).get(wallet), 400n);
});

test('rejects the same allocation filename in two groups', () => {
  write('duplicate/validators/snapshots/work_2025.tsv', `${wallet}\t300`);
  write('duplicate/work_allocations/work_2025.tsv', `${wallet}\t300`);
  assert.throws(() => collectInputFiles(path.join(root, 'duplicate')), /filenames must be unique/);
});

test('repository snapshots merge without errors', () => {
  const files = collectInputFiles(path.resolve(__dirname, '..'));
  assert.ok(files.length > 0);
  assert.ok(mergeAllocations(files).size > 0);
});
