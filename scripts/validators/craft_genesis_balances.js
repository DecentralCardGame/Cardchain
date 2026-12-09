const fs = require('node:fs');
const path = require('node:path');

const ADDRESS = /^cc1[023456789acdefghjklmnpqrstuvwxyz]{38}$/;
const REQUIRED_GROUP = path.join('validators', 'snapshots');
const OPTIONAL_GROUPS = ['work_allocations', 'epoch_corrections'];

function tsvFiles(directory) {
  return fs.readdirSync(directory)
    .filter(name => name.endsWith('.tsv'))
    .sort()
    .map(name => path.join(directory, name));
}

function collectInputFiles(scriptsDirectory) {
  const optional = OPTIONAL_GROUPS
    .map(group => path.join(scriptsDirectory, group))
    .filter(directory => fs.existsSync(directory));
  const files = [path.join(scriptsDirectory, REQUIRED_GROUP), ...optional].flatMap(tsvFiles);
  const realPaths = files.map(file => fs.realpathSync(file));
  if (new Set(realPaths).size !== files.length) {
    throw new Error('An allocation file was included more than once.');
  }
  const names = files.map(file => path.basename(file));
  if (new Set(names).size !== files.length) {
    throw new Error('Allocation filenames must be unique across input groups.');
  }
  return files;
}

function mergeAllocations(files) {
  const balances = new Map();
  for (const file of files) {
    const lines = fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '').split(/\r?\n/);
    for (const [index, line] of lines.entries()) {
      if (!line.trim()) continue;
      const fields = line.split('\t');
      if (fields.length !== 2 || !ADDRESS.test(fields[0]) || !/^\d+$/.test(fields[1])) {
        throw new Error(`Invalid allocation at ${file}:${index + 1}`);
      }
      const [address, amount] = fields;
      balances.set(address, (balances.get(address) || 0n) + BigInt(amount));
    }
  }
  return balances;
}

function serializeBalances(balances) {
  return ['Address\tBalance', ...Array.from(balances.entries())
    .sort(([left], [right]) => left.localeCompare(right, 'en'))
    .map(([address, amount]) => `${address}\t${amount}`)].join('\n');
}

function main() {
  const scriptsDirectory = path.resolve(__dirname, '..');
  const output = process.argv[2] ? path.resolve(process.argv[2]) : path.join(scriptsDirectory, 'merged_genesis_balances.tsv');
  const files = collectInputFiles(scriptsDirectory);
  const balances = mergeAllocations(files);
  fs.writeFileSync(output, serializeBalances(balances), { flag: 'wx' });
  const total = Array.from(balances.values()).reduce((sum, amount) => sum + amount, 0n);
  console.log(`${files.length} input files; ${balances.size} wallets; ${total} BPF; ${output}`);
}

if (require.main === module) main();
module.exports = { collectInputFiles, mergeAllocations, serializeBalances };
