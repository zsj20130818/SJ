# -*- coding: utf-8 -*-
# ============================================================================
# GhjdsServerSystem.py  ——  高能爆破扩展服务端系统
# ----------------------------------------------------------------------------
# 引擎版本：网易我的世界 ModSDK 3.10
# 运行环境：Python 2.7
# ============================================================================

import mod.server.extraServerApi as serverApi

ServerSystem = serverApi.GetServerSystemCls()

# ============================================================================
# 常量配置
# ============================================================================

# 自定义物品：强化火药块（放置后转化为高能爆破核心）
MAGIC_DIRT_ITEM = "ghjds:magic_dirt"
# 自定义方块：高能爆破核心
SANCTION_BOX_BLOCK = "ghjds:sanction_box"

# 点燃爆炸方块的工具：原版打火石
FLINT_AND_STEEL = "minecraft:flint_and_steel"

# 爆炸方块配置（高能爆破方块 / 终极爆破核心）
EXPLOSIVE_BLOCKS = {
    "ghjds:tnt_max": {
        "power": 20,
        "fuse": 4,
        "label": "高能爆破方块",
    },
    "ghjds:nuke": {
        "power": 50,
        "fuse": 8,
        "label": "终极爆破核心",
    },
}

# 方块字典模板：aux 值 0 表示默认状态
AIR_BLOCK = {"name": "minecraft:air", "aux": 0}


class GhjdsServerSystem(ServerSystem):
    """高能爆破扩展服务端系统。"""

    def __init__(self, namespace, systemName):
        super(GhjdsServerSystem, self).__init__(namespace, systemName)

        engineNs = serverApi.GetEngineNamespace()
        engineSys = serverApi.GetEngineSystemName()

        self.ListenForEvent(engineNs, engineSys,
                            "ServerEntityTryPlaceBlockEvent", self, self.OnTryPlaceBlock)
        self.ListenForEvent(engineNs, engineSys,
                            "EntityPlaceBlockAfterServerEvent", self, self.OnPlaceBlockAfter)
        self.ListenForEvent(engineNs, engineSys,
                            "ServerItemUseOnEvent", self, self.OnItemUseOn)

        self.levelId = serverApi.GetLevelId()
        self.factory = serverApi.GetEngineCompFactory()
        self.blockComp = self.factory.CreateBlockInfo(self.levelId)
        self.gameComp = self.factory.CreateGame(self.levelId)

        self.current_igniter_id = ""
        self.fuse_timers = []

        self.Log("ServerSystem Ready! 高能爆破扩展加载成功")

    # ========================================================================
    # 一、方块放置相关
    # ========================================================================

    def OnTryPlaceBlock(self, args):
        blockName = args.get("fullName", "")
        playerId = args.get("entityId", "")
        x = args.get("x", 0)
        y = args.get("y", 0)
        z = args.get("z", 0)
        dimId = args.get("dimensionId", 0)

        self.Log("[TryPlace] fullName=%s pos=(%s,%s,%s) dim=%s entityId=%s" % (
            blockName, x, y, z, dimId, playerId))

    def OnPlaceBlockAfter(self, args):
        blockName = args.get("fullName", "")
        playerId = args.get("entityId", "")
        x = args.get("x", 0)
        y = args.get("y", 0)
        z = args.get("z", 0)
        dimId = args.get("dimensionId", 0)

        self.Log("[PlaceAfter] fullName=%s pos=(%s,%s,%s) dim=%s entityId=%s" % (
            blockName, x, y, z, dimId, playerId))

        if blockName != MAGIC_DIRT_ITEM:
            return

        self.Log("[PlaceAfter] 强化火药块已放置，替换为高能爆破核心")

        boxDict = {"name": SANCTION_BOX_BLOCK, "aux": 0}
        changed = self.blockComp.SetBlockNew((x, y, z), boxDict, 0, dimId, True, False)
        self.Log("[PlaceAfter] SetBlockNew -> %s (changed=%s)" % (SANCTION_BOX_BLOCK, changed))

        self.ShowTipToAll("§a[提示] 高能爆破核心已生成！")

        # 只保留指令召唤 32K 剑
        swordSpawnPos = (x + 0.7, y + 1.5, z + 0.7)
        self.Summon32KSword(swordSpawnPos, playerId, dimId)
        self.Log("[PlaceAfter] 指令召唤 32K 剑结束")

    def Summon32KSword(self, pos, playerId, dimId):
        sx = pos[0]
        sy = pos[1]
        sz = pos[2]

        cmd = (
            "/summon item %s %s %s "
            "{Item:{id:\"minecraft:diamond_sword\",Count:1b,"
            "tag:{display:{Name:\"§c§l高能裂空刃\",Lore:[\"§e来自高能核心的馈赠\"]},"
            "ench:[{id:9s,lvl:32767s},{id:12s,lvl:32767s}]}}}"
        ) % (sx, sy, sz)

        try:
            commandComp = self.factory.CreateCommand(self.levelId)
            if not commandComp:
                return False
            ok = commandComp.SetCommand(cmd, playerId, False)
            return ok
        except Exception as e:
            self.Log("[Summon] SetCommand 异常: %s" % (e,))
            return False

    # ========================================================================
    # 二、物品使用（打火石点燃）
    # ========================================================================

    def OnItemUseOn(self, args):
        itemDict = args.get("itemDict", {}) or {}
        itemName = itemDict.get("newItemName", None)
        if not itemName:
            itemName = itemDict.get("itemName", "")
        playerId = args.get("entityId", "")
        blockName = args.get("blockName", "")

        self.Log("[ItemUseOn] item=%s block=%s playerId=%s" % (
            itemName, blockName, playerId))

        # 只有原版打火石点击爆炸方块时触发
        if itemName == FLINT_AND_STEEL and blockName in EXPLOSIVE_BLOCKS:
            args["ret"] = True
            self.IgniteExplosiveBlock(blockName, playerId, args)
            return

    def IgniteExplosiveBlock(self, blockName, playerId, args):
        cfg = EXPLOSIVE_BLOCKS[blockName]
        power = cfg["power"]
        fuse = cfg["fuse"]

        bx = args.get("x", 0)
        by = args.get("y", 0)
        bz = args.get("z", 0)
        dimId = args.get("dimensionId", 0)

        self.Log("[Ignite] %s 被点燃 playerId=%s pos=(%s,%s,%s) dim=%s power=%s" % (
            blockName, playerId, bx, by, bz, dimId, power))

        self.blockComp.SetBlockNew((bx, by, bz), AIR_BLOCK, 0, dimId, True, False)

        tntEntityId = None
        try:
            tntEntityId = self.CreateEngineEntityByTypeStr(
                "minecraft:tnt", (bx + 0.5, by + 0.5, bz + 0.5), (0, 0), dimId)
        except Exception as e:
            self.Log("[Ignite] 生成 TNT 实体异常: %s" % (e,))
        
        explodePos = (bx + 0.5, by + 0.5, bz + 0.5)
        self.current_igniter_id = playerId
        self.CleanupFuseTimers()
        try:
            timer = self.gameComp.AddTimer(
                fuse, self.OnFuseExpired, blockName, power, tntEntityId,
                explodePos, dimId, playerId)
            if timer is not None:
                self.fuse_timers.append(timer)
                self.Log("[Ignite] 引信定时器已启动 fuse=%s 秒" % (fuse,))
            else:
                self.DetonateExplosive(blockName, power, tntEntityId, explodePos, dimId, playerId)
        except Exception as e:
            self.Log("[Ignite] AddTimer 异常: %s" % (e,))
            self.DetonateExplosive(blockName, power, tntEntityId, explodePos, dimId, playerId)

    def OnFuseExpired(self, blockName, power, tntEntityId, explodePos, dimId, playerId):
        self.Log("[Fuse] %s 引信结束，开始爆炸 power=%s pos=%s igniter=%s" % (
            blockName, power, explodePos, playerId))

        if tntEntityId:
            try:
                self.DestroyEntity(tntEntityId)
            except Exception as e:
                self.Log("[Fuse] 销毁 TNT 实体异常: %s" % (e,))

        self.DetonateExplosive(blockName, power, None, explodePos, dimId, playerId)

    def DetonateExplosive(self, blockName, power, tntEntityId, explodePos, dimId, playerId):
        if tntEntityId:
            try:
                self.DestroyEntity(tntEntityId)
            except Exception:
                pass

        igniterId = playerId
        if not igniterId:
            igniterId = self.current_igniter_id

        try:
            explosionComp = self.factory.CreateExplosion(self.levelId)
            if not explosionComp:
                return
            ok = explosionComp.CreateExplosion(
                explodePos, power, True, True, igniterId, igniterId)
            self.Log("[Explosive] %s CreateExplosion 返回 %s pos=%s igniter=%s" % (
                blockName, ok, explodePos, igniterId))
        except Exception as e:
            self.Log("[Explosive] CreateExplosion 异常: %s" % (e,))

    def CleanupFuseTimers(self):
        if not self.fuse_timers:
            return
        alive = []
        for t in self.fuse_timers:
            try:
                if t is not None and hasattr(t, "isAlive") and t.isAlive():
                    alive.append(t)
                    continue
            except Exception:
                pass
        self.fuse_timers = alive

    # ========================================================================
    # 三、辅助方法
    # ========================================================================

    def Log(self, msg):
        print "[GhjdsMod] %s" % (msg,)

    def ShowTipToAll(self, msg):
        try:
            ok = self.gameComp.SetTipMessage(msg)
            if not ok:
                self.gameComp.SetNotifyMsg(msg, serverApi.GenerateColor("GREEN"))
        except Exception:
            pass

    def Destroy(self):
        self.Log("Destroy called")
        if self.fuse_timers:
            for t in list(self.fuse_timers):
                try:
                    self.gameComp.CancelTimer(t)
                except Exception:
                    pass
            self.fuse_timers = []