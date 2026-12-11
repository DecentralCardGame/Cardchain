# cardtestnet-15 operations

`cardtestnet-15` is an independent chain started on 2026-12-08 18:48:07 UTC from the reviewed
552-card state (`release-snapshot.json`) plus one-time balance credits. It is not an upgrade of
cardtestnet-14. Join instructions for validators live in
[DecentralCardGame/Testnet](https://github.com/DecentralCardGame/Testnet).

| | |
|---|---|
| Chain ID | `cardtestnet-15` |
| Release | [v0.19.0-rc2](https://github.com/DecentralCardGame/Cardchain/releases/tag/v0.19.0-rc2), commit `88d1f939f1b7f0dcede09b58393e288b8d67f893`, Go 1.24.5 |
| Genesis | release asset `genesis.json.gz`, SHA-256 `45ee3da72e1c1b256ef1dc821587acdb8e88e159f6e927ebc52ab064f4cedfaf`, initial height 4302316 |
| Bootstrap validator | yesyoulikeCC, peer `6755d28bfae049f260da2c390063736953f4af83@152.53.103.89:32056` |
| CrowdControl full node | megasrv, peer `c828613196178f13c80f56502b126f52c3ac92d7@45.136.28.158:26656` |
| Minimum gas price | `0ubpf` on every node (website, faucet and game send zero-fee transactions) |

## Public endpoints

| Use | Endpoint |
|---|---|
| REST (website) | `https://cardchain.crowdcontrol.network/cosmos/` |
| RPC / websocket | `https://cardchain.crowdcontrol.network/tendermint/` |
| Faucet (website sign-up, sends `MsgUserCreate`) | `https://cardchain.crowdcontrol.network/faucet/claimTokens` |
| gRPC-web (game client and servers, `ChainIP`) | `http://v2202008103543124756.megasrv.de:1317` |
| Genesis download | `https://cardchain.crowdcontrol.network/files/genesis.json` (cardtestnet-14: `genesis-cardtestnet-14.json`) |
| Uptime check | `https://cardchain.crowdcontrol.network/cosmos/DecentralCardGame/cardchain/cardchain/cardchain_info` |

The 0.19 API renamed the module path: the 0.18 route `/DecentralCardGame/Cardchain/cardchain/q_cardchain_info`
answers `501 Not Implemented`.

## megasrv layout

The node no longer runs from this repository's `docker-compose.yml`/`docker-run.sh`
(those describe the retired cardtestnet-14 node built with ignite). Everything lives in
`/srv/cardchain15`:

| Path | Content |
|---|---|
| `bin/cardchaind` | release binary, SHA-256 `23b52152b7f2645d774263d485b517eeedb7e828beaa612cc4d5545184cb1d25` |
| `home/` | node home (`config/`, `data/`); `minimum-gas-prices = "0ubpf"`, pruning custom 100/10, API on `0.0.0.0:1317`, gRPC on `0.0.0.0:9090` |
| `faucet/` | `go-faucet` binary, `.env`, faucet keyring in `faucet/home` (key `alice`, `cc164axafcd2pxeuumu9zm72nmdyfa65qpx4hdh52`) |
| `upload/` | verified release binary and genesis used for the setup |

Containers (image `golang:1.23-bookworm`, `json-file` logging with rotation, restart `unless-stopped`):

| Container | Network | Ports |
|---|---|---|
| `cardchain15_node` | `cardchain_default`, alias `blockchain` | 26656 (p2p), 26657, 1317, 9090 |
| `cardchain15_faucet` | `cardchain_default`, alias `faucet` | none (nginx only) |

```sh
docker run -d --name cardchain15_node --restart unless-stopped \
  --network cardchain_default --network-alias blockchain \
  --log-driver json-file --log-opt max-size=50m --log-opt max-file=3 \
  -p 26656:26656 -p 26657:26657 -p 1317:1317 -p 9090:9090 \
  -v /srv/cardchain15:/node golang:1.23-bookworm \
  /node/bin/cardchaind start --home /node/home

docker run -d --name cardchain15_faucet --restart unless-stopped \
  --network cardchain_default --network-alias faucet \
  --log-driver json-file --log-opt max-size=20m --log-opt max-file=3 \
  -v /srv/cardchain15/faucet:/faucet -w /faucet golang:1.23-bookworm /faucet/go-faucet
```

The nginx container `herd` resolves `blockchain` and `faucet` per request (`resolver 127.0.0.11`):
`/cosmos` → `blockchain:1317`, `/tendermint` → `blockchain:26657`, `/faucet` → `faucet:4500`.
Never run a second container with the alias `blockchain`; Docker would round-robin between them.

The first start of a fresh node home loads the ~390 MB genesis and briefly needs ~4.5 GB RAM;
afterwards the node settles around 2.5 GB.

### Faucet

`go-faucet` master `77384f16af59af72c411fa590da40d9baaf7462c` (cosmos-sdk 0.53 client, sends
`MsgUserCreate`), built with `CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -mod=readonly -trimpath`.
Its `.env` contains `SECRET_KEY` (hCaptcha), `RPC_NODE=tcp://blockchain:26657`,
`BLOCKCHAIN_USER=alice` and `CHAIN_HOME=/faucet/home`. The faucet account only needs to exist;
with zero gas prices it spends nothing. The pre-0.19 faucet binary (`MsgCreateuser`) does not work.

### nginx configuration changes

`config/nginx.conf` is bind-mounted into `herd` as a single file. Editors that replace the file
(`sed -i`) leave the container on the old inode; restart `herd` afterwards. Test first with a
throwaway container using the same mounts:

```sh
M=$(docker inspect herd --format '{{range .Mounts}} -v {{.Source}}:{{.Destination}}:ro{{end}}')
docker run --rm --network cardchain_default $M nginx:latest nginx -t
```

### Logging and monitoring

- Most containers log through the Docker Loki driver to `logs_loki_1`. Loki keeps 30 days
  (`compactor.retention_enabled`, `limits_config.retention_period: 720h`). Restarting Loki blocks
  `docker` commands for several minutes while Loki's own log driver retries; logs of other
  containers are delivered afterwards.
- Journald is limited to 500 MB (`/etc/systemd/journald.conf.d/cc-size-limit.conf`).
- `/etc/cron.d/cc-gameserver-memory` appends hourly memory/disk samples of both game servers and
  the node to `/var/log/cc-gameserver-memory.log`.

### Retired cardtestnet-14 node

Config, node and validator keys, keyring and signing state of the old node are backed up in
`/var/backups/cardtestnet14-node-20261208T194113Z` (root only). Do not start the old
`blockchain` compose service again: it would take the `blockchain` alias.

## Game

`settings/ptr.settings` and `settings/live.settings` in the gameclient repository point
`ChainIP` to the gRPC-web endpoint above and `CredentialsURL` to
`https://crowdcontrol.network/#/gameclientAuthz/`; the *deploy settings* workflow distributes them
and restarts both game servers. The game server accounts `gameserver` (PTR) and `gameserverlive`
exist on cardtestnet-15 with `reportMatches=true`.

## Genesis balances

`scripts/validators/craft_genesis_balances.js` merges allocation files into
`scripts/merged_genesis_balances.tsv` (input for `migrate_with_data.py`):

- `scripts/validators/snapshots/*.tsv` (required): `genesis_balances.tsv` and validator airdrops,
- `scripts/work_allocations/*.tsv` (optional): yearly work/meeting shares,
- `scripts/epoch_corrections/*.tsv` (optional): corrections of earlier epochs.

Each line is `<cc1 address>\t<integer BPF>`. Blank lines are ignored; any other malformed line
aborts the merge (the previous script silently produced `NaN`). Amounts are summed per address
with exact integers, filenames must be unique across groups and the output is never overwritten.
Work allocations and corrections come from internal accounting and are not committed.

```sh
node scripts/validators/craft_genesis_balances.js [output.tsv]
node --test scripts/validators/craft_genesis_balances.test.cjs
```

### How cardtestnet-15 was credited

The reviewed snapshot already contained all balances up to Epoch 6, so only the new allocations
were applied once, as a delta, with `scripts/apply-genesis-delta.py` (refuses any other input
genesis, updates bank balances and supply, creates missing base accounts, and verifies that no
other module or balance changed):

| Allocation | BPF |
|---|---:|
| 2025 work and meeting shares | 143,000 |
| Validator airdrop 2026-12-04 (`airdrop04.12.26.tsv`, 18 × 300) | 5,400 |
| Epoch 6 corrections (wallets missing from earlier genesis) | 37,350 |
| **Total, 27 wallets, 4 new accounts** | **185,750** |

`scripts/prepare-deployment-genesis.py` then set chain ID, genesis time and the bootstrap
validator key; `scripts/verify-final-genesis.py credited-genesis.json genesis.json` proves the
final genesis differs only in those fields. Do not re-run `migrate_with_data.py` on curated
genesis files: it applies historical card cleanups.
