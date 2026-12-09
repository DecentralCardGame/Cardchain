#!/usr/bin/env python3
"""Verify a final cardtestnet-15 genesis against the credited release genesis.

Recomputes the final genesis from credited-genesis.json with the validator public key
found in the candidate, using prepare-deployment-genesis.py, and requires the candidate
to be identical except for genesis_time. Reads files only.
"""
import argparse
import copy
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path

CHAIN_ID = 'cardtestnet-15'
EXPECTED_CARDS = 552
CREDITED_SHA256 = '25dc5c59870c5cb3bbae7bcfe1b82416e6ab77c0d891a4328be3d212ee803f2a'


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def load_preparer(directory):
    spec = importlib.util.spec_from_file_location('prepare', directory / 'prepare-deployment-genesis.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def first_difference(left, right, path='$'):
    if type(left) is not type(right):
        return path
    if isinstance(left, dict):
        for key in sorted(set(left) | set(right)):
            if key not in left or key not in right:
                return f'{path}.{key}'
            found = first_difference(left[key], right[key], f'{path}.{key}')
            if found:
                return found
        return None
    if isinstance(left, list):
        if len(left) != len(right):
            return f'{path}[len]'
        for index, (a, b) in enumerate(zip(left, right)):
            found = first_difference(a, b, f'{path}[{index}]')
            if found:
                return found
        return None
    return None if left == right else path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('credited', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    if sha256(args.credited) != CREDITED_SHA256:
        raise SystemExit('credited-genesis.json does not match the release checksum')
    candidate = json.loads(args.candidate.read_text())
    if candidate['chain_id'] != CHAIN_ID:
        raise SystemExit(f'Wrong chain ID: {candidate["chain_id"]}')
    validators = candidate['consensus']['validators']
    if len(validators) != 1:
        raise SystemExit('Expected exactly one consensus validator')
    public_key = validators[0]['pub_key']
    datetime.datetime.fromisoformat(candidate['genesis_time'].replace('Z', '+00:00'))
    preparer = load_preparer(Path(__file__).resolve().parent)
    expected = preparer.prepare(json.loads(args.credited.read_text()), EXPECTED_CARDS, CHAIN_ID, copy.deepcopy(public_key))
    expected['genesis_time'] = candidate['genesis_time']
    difference = first_difference(expected, candidate)
    if difference:
        raise SystemExit(f'Candidate differs from expected genesis at {difference}')
    print(json.dumps({
        'result': 'OK',
        'chain_id': CHAIN_ID,
        'genesis_time': candidate['genesis_time'],
        'validator_consensus_address': validators[0]['address'],
        'validator_pub_key': public_key['value'],
        'active_cards': EXPECTED_CARDS,
        'candidate_sha256': sha256(args.candidate),
    }, indent=2))


if __name__ == '__main__':
    main()
