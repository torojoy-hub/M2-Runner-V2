# Trade / Supply Memory Contract

Date: 2026-05-24

This file is the current handoff for NPC supply: open shop/sell menu, sell junk,
and buy supplies. It is intentionally small so Cursor/VS Code can consume it
without reading the whole reverse log.

## Status

```text
NPC dialog reply open sell menu : READY for captured 原石店 梁玉 layout
Trade session check             : READY
Sell item                       : READY
Buy item function               : READY, arg1 is item_config_id
Shop item list                  : STATIC_READY from NPC_SALELIST_TABLE.csv
```

Important correction:

```text
Do not block auto-sell on 0x00C78880.
The confirmed practical path for the captured sell menu is npc_reply(3), then wait
for trade_handle != 0, then SellItem.
```

## Pointers

```text
base         = game_m2.exe
stage        = DWORD[base + 0x00E3DEB4]
trade        = DWORD[stage + 0x6C]
trade_handle = DWORD[base + 0x00E429FC]
client_ptr   = DWORD[base + 0x00E438DC]
player_id    = DWORD[client_ptr + 0xA4]
```

Current CE live read while no shop window is open:

```text
base=00400000 stage=12CCD84A trade=115D1912 itemSys=1144184A
trade_handle=00000000 client=035FB392 player_id=000107A3
```

## Open NPC Sell Menu

Confirmed old DLL pipe command:

```text
npc_reply(reply_index)
CMD_NPC_REPLY = 22
```

Confirmed captured menu:

```text
npc_reply(3)
message = TAtsMsgReplyAns
message id = 12551 / 0x3107
reply_index stored at msg + 0x14
```

Expected result:

```text
0x00C79760 TCtTradeSystem::_OnAcceptNpcTrade receives server accept
dword_12429FC / [base+0x00E429FC] becomes non-zero
```

Runtime proof already seen in old log:

```text
[V2_SUPPLY] DLL npc_reply(3)
[V2_SUPPLY] TRADE OPEN handle=0x00000C1C
```

Notes:

```text
reply_index=3 is confirmed for captured 原石店 梁玉 dialog layout.
Other NPC dialog layouts may need their own reply_index.
```

## Sell Item

Function:

```text
0x00C78D60 TCtTradeSystem::SellItem(this, item_addr, count)
calling convention = thiscall
ECX = trade = DWORD[stage + 0x6C]
arg1 = item_addr
arg2 = count
requires trade_handle != 0
```

Old DLL pipe:

```text
trade_sell(slot_index, count)
CMD_TRADE_SELL = 19
```

DLL implementation converts vector slot to item address:

```text
itemSys   = DWORD[stage + 0x48]
vec       = itemSys + 0xA4
begin     = DWORD[vec + 0x0C]
item_addr = begin + slot_index * 0xA8
```

Inventory fields:

```text
config_id   = DWORD[item_addr + 0x08]
instance_id = DWORD[item_addr + 0x04]
count       = WORD [item_addr + 0x12]
if count == 0 and config_id != 0: count = 1
```

Sell rule:

```text
if config_id in keep_list: skip
sell_count = max(1, count)
trade_sell(slot_index, sell_count)       # old DLL pipe path
SellItem(trade, item_addr, sell_count)   # direct remote-call path
```

Do not pass these to SellItem:

```text
instance_id
config_id
UI pixel slot
compressed/enumerated index after filtering
```

## Buy Item

Function:

```text
0x00C78B00 TCtTradeSystem::BuyItem(this, item_config_id, count)
calling convention = thiscall
ECX = trade = DWORD[stage + 0x6C]
arg1 = item_config_id
arg2 = count
requires trade_handle != 0
message = TTdMsgBuyItem
message id = 13067 / 0x330B
```

IDA serializer proof:

```text
msg + 0x14 serialized type 12 = trade_handle
msg + 0x18 serialized type 32 = item_config_id
msg + 0x1C serialized type 14 = count
```

Old DLL pipe:

```text
trade_buy(item_config_id, count)
CMD_TRADE_BUY = 20
```

Static selector evidence:

```text
0x00C79760 _OnAcceptNpcTrade loads sale-list id from accept message.
For type=1 sale list, it loops each DWORD item config from the sale-list table.
Each config_id is passed to 0x00C78170(config_id).
0x00C78170 builds the client shop item and stores the same config_id in the item record.
0x00C78B00 BuyItem then sends arg1 as serialized type 32 item_config_id.
```

Runtime proof:

```text
User confirmed real buy succeeded after testing.
Therefore arg1 is item_config_id for supplies.
```

Development recommendation:

```text
Use as normal guarded supply API:
  if trade_handle == 0: do not call
  red potion:  trade_buy(20158, count)
  blue potion: trade_buy(20162, count)
  log TRADE_BUY item_config_id/count/result
```

## Static Shop Lists

Useful NPCs in 大梁商店街 scene 28:

```text
道具店 帶佗 local=30 npc_id=2023 x=4129.45 y=1105.18 z=65.95
原石店 梁玉 local=33 npc_id=2053 x=4036.74 y=2229.55 z=73.16
原石店 梁玉 local=141 npc_id=2053 x=4048.13 y=1734.19 z=78.20
```

Supply sale-list candidates from `NPC_SALELIST_TABLE.csv`:

```text
sale_list 2  contains 20157,20158,20161,20162,...,9500,9501
sale_list 9  contains 20157,20158,20161,20162,...,9500,9501
sale_list 17 contains 20157,20158,20161,20162,...,9500,9501
sale_list 25 contains 20157,20158,20159,20161,20162,20163,...,9500,9501
sale_list 32 contains 20704,20102,20103,20112,...,20157,20158,20161,20162
```

Supply item ids:

```text
红药丸 / 紅藥丸 = 20158 / 0x4EBE
蓝香丸 / 藍香丸 = 20162 / 0x4EC2
红药粉 / 紅藥粉 = 20157 / 0x4EBD
蓝香粉 / 藍香粉 = 20161 / 0x4EC1
```

Ammo sale-list candidates:

```text
sale_list 6  contains 5001,5501,6001,6501,7501,5009,5509,6009,6509,7509,...
sale_list 13 contains 5001,5501,6001,6501,7501,5013,5513,6013,6513,7513,...
sale_list 21 contains 5001,5501,6001,6501,7501,5005,5505,6005,6505,7505,...
```

## Cursor Task

```text
Trade/supply integration task:

1. Treat open sell menu as READY through existing mem.npc_reply(3) / pipe CMD_NPC_REPLY.
2. After npc_reply(3), poll mem.trade_check() or read trade_handle until non-zero.
3. Sell junk using preserved vector slot_index + count=max(1, WORD[item+0x12]).
4. Keep config ids: 20158,20162,21481 plus user config keep list.
5. Implement buy as READY guarded API:
   - require trade_handle != 0
   - call existing pipe/memory method trade_buy(item_config_id,count), not pipe_client.buy_item()
   - buy red with 20158, blue with 20162
   - log before/after inventory count and money
6. Do not call SellItem with instance_id/config_id.
7. Do not wait for 0x00C78880 for the sell flow; it was not the observed practical path.
```

Known current runtime bug:

```text
runner_v2/supply.py currently checks hasattr(self.mem.pipe_client, 'buy_item')
and calls pipe_client.buy_item(slot, 50).

But runner_v2/m2_pipe_client.py exposes trade_buy(item_config_id, count), not buy_item.
Also the first argument must be item_config_id, not hardcoded UI slot 1/2.

Fix:
  self.mem.trade_buy(20158, target_count)   # red potion
  self.mem.trade_buy(20162, target_count)   # blue potion
or:
  self.mem.pipe_client.trade_buy(20158, target_count)
```
