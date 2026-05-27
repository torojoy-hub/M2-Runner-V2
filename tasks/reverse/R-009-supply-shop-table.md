# R-009 Supply NPC And Shop Table

Owner: Cursor-Reverse Agent

Do not modify runtime code.

## Goal

Build the memory/function data needed for automatic supply.

## Scope

- NPC dialogue reply IDs for buy/sell.
- Shop item config IDs and prices.
- Buy function/RVA and parameters.
- Sell function/RVA and parameters.
- Inventory item instance/config/count offsets.
- Confirm thread requirement for buy/sell/NPC reply.

Known supply item names:

- 红药丸
- 蓝香丸
- 木箭
- 铁箭
- 火枪弹
- 木制弩箭
- 铁质弩箭
- 火炮巨弹
- 神仙水
- 太阳能电池

## Output

Create or update:

- `reverse/evidence/supply_shop_contract.md`

Each action/item must include:

- name
- config id
- function/RVA if action
- parameters
- pointer chain
- evidence
- thread requirement
- status: `READY`, `PARTIAL`, `NOT_READY`
