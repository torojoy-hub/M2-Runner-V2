# -*- coding: utf-8 -*-
"""M2 rebuild core — constants and gateways (see docs/MODULE_PLAN_P1.md)."""

from .team_manager import (
    TeamCommand,
    TeamManagerShell,
    TeamPolicy,
    TeamTickResult,
    team_policy_from_config,
)
from .role_strategy import (
    RoleStrategyShell,
    RoleStrategyTickResult,
    profiles_from_config,
)
from .route_manager import (
    NullRouteGateway,
    RouteFsmState,
    RouteManagerShell,
    RoutePolicy,
    RouteTickResult,
    goal_from_config_preset,
)
from .trade_manager import (
    NullTradeGateway,
    TradeManagerShell,
    TradePolicy,
    TradeTickResult,
    policy_from_config as trade_policy_from_config,
)
from .potion_manager import (
    NullPotionGateway,
    PotionManagerShell,
    PotionPolicy,
    PotionTickResult,
    policy_from_config,
)
from .combat_gateway import RpmAttackGateway, RecordingAttackGateway, create_attack_gateway
from .combat_fsm import CombatFsm, CombatFsmContext, CombatTickResult, NullAttackGateway
from .targeting import (
    AttackTierPolicy,
    TargetingPolicy,
    pick_by_priority_tiers,
    pick_nearest,
    pick_shared_or_nearest,
    pick_target,
    targeting_policy_from_config,
)
from .monsters import (
    MonsterScanFramework,
    MonsterScanResult,
    MonsterScanner,
    StubMonsterScanner,
    create_monster_scanner,
)
from .offsets import (
    AttackCall,
    InventoryLayout,
    ItemFilterIds,
    MonsterObject,
    MonsterTree,
    PlayerLayout,
    StageChild,
    StaticRVA,
    TradeCall,
    UseItemCall,
)

__all__ = [
    "PotionManagerShell",
    "PotionPolicy",
    "PotionTickResult",
    "NullPotionGateway",
    "policy_from_config",
    "TradeManagerShell",
    "TradePolicy",
    "TradeTickResult",
    "NullTradeGateway",
    "trade_policy_from_config",
    "RouteManagerShell",
    "RoutePolicy",
    "RouteTickResult",
    "RouteFsmState",
    "NullRouteGateway",
    "goal_from_config_preset",
    "RoleStrategyShell",
    "RoleStrategyTickResult",
    "profiles_from_config",
    "TeamManagerShell",
    "TeamPolicy",
    "TeamTickResult",
    "TeamCommand",
    "team_policy_from_config",
    "RpmAttackGateway",
    "RecordingAttackGateway",
    "create_attack_gateway",
    "CombatFsm",
    "CombatFsmContext",
    "CombatTickResult",
    "NullAttackGateway",
    "AttackTierPolicy",
    "TargetingPolicy",
    "pick_nearest",
    "pick_target",
    "pick_by_priority_tiers",
    "pick_shared_or_nearest",
    "targeting_policy_from_config",
    "MonsterScanFramework",
    "MonsterScanResult",
    "MonsterScanner",
    "StubMonsterScanner",
    "create_monster_scanner",
    "StaticRVA",
    "StageChild",
    "PlayerLayout",
    "MonsterTree",
    "MonsterObject",
    "InventoryLayout",
    "ItemFilterIds",
    "AttackCall",
    "UseItemCall",
    "TradeCall",
]
