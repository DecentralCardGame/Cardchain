import argparse
import hashlib
import json
from pathlib import Path

DENOM = 'ubpf'
MICRO = 1_000_000
REVIEWED_SHA256 = 'e961738fa02a3dd9813b0ef3a79c3495671c1ac8611d029266150873799c7980'
UNTOUCHED_MODULES = ('cardchain', 'staking', 'slashing', 'distribution', 'gov', 'ibc', 'mint', 'authz', 'feegrant')


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def read_delta(path):
    credits = {}
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip():
            continue
        address, amount = line.split('\t')
        if not (address.startswith('cc1') and len(address) == 41 and amount.isdigit() and int(amount) > 0):
            raise ValueError(f'Invalid delta line {number}')
        if address in credits:
            raise ValueError(f'Duplicate delta address {address}')
        credits[address] = int(amount) * MICRO
    return credits


def credit_balances(bank, credits):
    balances = {entry['address']: entry for entry in bank['balances']}
    for address, amount in credits.items():
        entry = balances.setdefault(address, {'address': address, 'coins': []})
        coins = {coin['denom']: int(coin['amount']) for coin in entry['coins']}
        coins[DENOM] = coins.get(DENOM, 0) + amount
        entry['coins'] = [{'denom': denom, 'amount': str(value)} for denom, value in sorted(coins.items())]
    bank['balances'] = sorted(balances.values(), key=lambda entry: entry['address'])
    supply = {coin['denom']: int(coin['amount']) for coin in bank['supply']}
    supply[DENOM] += sum(credits.values())
    bank['supply'] = [{'denom': denom, 'amount': str(value)} for denom, value in sorted(supply.items())]


def account_address(account):
    return account.get('address') or account.get('base_account', {}).get('address')


def account_number(account):
    return int(account.get('account_number') or account.get('base_account', {}).get('account_number'))


def add_missing_accounts(auth, credits):
    existing = {account_address(account) for account in auth['accounts']}
    next_number = max(account_number(account) for account in auth['accounts']) + 1
    created = []
    for address in sorted(credits):
        if address in existing:
            continue
        auth['accounts'].append({'@type': '/cosmos.auth.v1beta1.BaseAccount', 'address': address, 'pub_key': None, 'account_number': str(next_number), 'sequence': '0'})
        created.append([address, next_number])
        next_number += 1
    return created


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('delta', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--expected-total-bpf', type=int, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.report.exists():
        raise SystemExit('Refusing to overwrite output')
    if sha256_file(args.source) != REVIEWED_SHA256:
        raise SystemExit('Source is not the reviewed genesis')
    credits = read_delta(args.delta)
    if sum(credits.values()) != args.expected_total_bpf * MICRO:
        raise SystemExit('Delta total mismatch')
    genesis = json.loads(args.source.read_text())
    state = genesis['app_state']
    before_modules = {name: canonical_hash(state[name]) for name in UNTOUCHED_MODULES}
    before_balances = {entry['address']: {coin['denom']: int(coin['amount']) for coin in entry['coins']} for entry in state['bank']['balances']}
    before_supply = {coin['denom']: int(coin['amount']) for coin in state['bank']['supply']}
    before_accounts = len(state['auth']['accounts'])
    credit_balances(state['bank'], credits)
    created = add_missing_accounts(state['auth'], credits)
    after_balances = {entry['address']: {coin['denom']: int(coin['amount']) for coin in entry['coins']} for entry in state['bank']['balances']}
    for address in set(before_balances) | set(after_balances):
        for denom in set(before_balances.get(address, {})) | set(after_balances.get(address, {})):
            change = after_balances.get(address, {}).get(denom, 0) - before_balances.get(address, {}).get(denom, 0)
            expected = credits.get(address, 0) if denom == DENOM else 0
            if change != expected:
                raise SystemExit(f'Unexpected balance change {address} {denom}')
    after_supply = {coin['denom']: int(coin['amount']) for coin in state['bank']['supply']}
    if after_supply[DENOM] - before_supply[DENOM] != sum(credits.values()) or any(after_supply[d] != before_supply[d] for d in before_supply if d != DENOM):
        raise SystemExit('Supply mismatch')
    if sum(int(c['amount']) for e in state['bank']['balances'] for c in e['coins'] if c['denom'] == DENOM) != after_supply[DENOM]:
        raise SystemExit('Balances do not sum to supply')
    if {name: canonical_hash(state[name]) for name in UNTOUCHED_MODULES} != before_modules:
        raise SystemExit('Untouched module changed')
    cards = state['cardchain']['cardRecords']
    with args.output.open('x') as stream:
        json.dump(genesis, stream, separators=(',', ':'))
    report = {
        'source_sha256': REVIEWED_SHA256,
        'delta_sha256': sha256_file(args.delta),
        'output_sha256': sha256_file(args.output),
        'chain_id_unchanged': genesis['chain_id'],
        'credited_wallets': len(credits),
        'credited_bpf': args.expected_total_bpf,
        'ubpf_supply_before': before_supply[DENOM],
        'ubpf_supply_after': after_supply[DENOM],
        'accounts_before': before_accounts,
        'accounts_created': created,
        'card_slots': len(cards),
        'active_cards': sum(bool(card['content']) for card in cards),
        'untouched_module_hashes': before_modules,
        'note': 'Intermediate credited genesis. Not rekeyed, chain ID not yet cardtestnet-15, not deployed.'
    }
    args.report.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'untouched_module_hashes'}, indent=2))


if __name__ == '__main__':
    main()
