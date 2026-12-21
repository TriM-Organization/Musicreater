# -*- coding: utf-8 -*-

"""
音·创 v3 内置的 红石中继器延迟结构生成插件的红石链计算与铺设功能
"""

"""
版权所有 © 2026 金羿
Copyright © 2026 Eilles

开源相关声明请见 仓库根目录下的 License.md
Terms & Conditions: License.md in the root directory
"""

# 睿乐组织 开发交流群 861684859
# Email TriM-Organization@hotmail.com
# 若需转载或借鉴 许可声明请查看仓库根目录下的 License.md

from dataclasses import dataclass
from typing import List, Tuple

from TrimMCStruct import Block, Structure

from Musicreater.builtin_plugins.to_commands import MineCommand

from Musicreater.builtin_plugins.mcstructure_common.blocks import (
    form_command_block_in_NBT_struct,
    form_repeater_in_NBT_struct,
)
from Musicreater.builtin_plugins.mcstructure_common.constants import (
    COMPABILITY_VERSION_121,
)


@dataclass
class ChainAxisFrame:
    """
    红石链的轴向框架

    以逻辑坐标 (左, 上, 前) 描述链的铺设，再映射到结构的 (x, y, z) 绝对轴：
    - 「前」为链的延伸方向（信号前进、时间推进），由 ``expand_axis`` 决定；
    - 「上」恒为结构 +Y；
    - 「左」由「前」按《我的世界》坐标习惯确定（左 = 上 × 前），
      即面向 +Z（南）时左为 +X（东）。
    """

    front_axis: int
    """「前」对应的结构轴索引（0 为 x，2 为 z）"""

    front_sign: int
    """「前」的方向符号（+1 或 -1）"""

    left_axis: int
    """「左」对应的结构轴索引（0 为 x，2 为 z）"""

    left_sign: int
    """「左」的方向符号（+1 或 -1）"""

    repeater_facing: int
    """中继器朝向特殊值（输出朝「前」）"""

    command_facing: int
    """命令方块朝向特殊值（正面朝「前」）"""

    def front_coord(
        self, anchor: Tuple[int, int, int], front: int
    ) -> Tuple[int, int, int]:
        """自锚点沿「前」推进 front 格后的结构坐标"""
        coord = list(anchor)
        coord[self.front_axis] += front * self.front_sign
        return tuple(coord)  # type: ignore[return-value]

    def left_coord(
        self, anchor: Tuple[int, int, int], aside: int
    ) -> Tuple[int, int, int]:
        """自锚点沿「左」推进 aside 格后的结构坐标"""
        coord = list(anchor)
        coord[self.left_axis] += aside * self.left_sign
        return tuple(coord)  # type: ignore[return-value]


def make_axis_frame(expand_axis: str) -> ChainAxisFrame:
    """
    由 ``expand_axis`` 构造轴向框架

    Parameters
    ------------
    expand_axis: str
        向前延展的轴方向，取值 z+/z-/x+/x-（大小写不敏感）

    Returns
    ---------
    ChainAxisFrame
        对应的轴向框架
    """

    axis_ = expand_axis.lower()
    if axis_ == "z+":
        front_axis, front_sign = 2, 1
    elif axis_ == "z-":
        front_axis, front_sign = 2, -1
    elif axis_ == "x+":
        front_axis, front_sign = 0, 1
    elif axis_ == "x-":
        front_axis, front_sign = 0, -1
    else:
        raise ValueError(
            "expand_axis({}) 参数错误，须为 z+/z-/x+/x-。".format(expand_axis)
        )

    # 左 = 上 × 前，其中 上 = (0, 1, 0)；前向量仅 front_axis 分量非零
    # 叉积 (0,1,0) × (fx,0,fz) = (fz, 0, -fx)；面向 +Z 时得 +X（东），即左
    front_vector = [0, 0, 0]
    front_vector[front_axis] = front_sign
    left_vector = (front_vector[2], 0, -front_vector[0])
    left_axis = 0 if left_vector[0] != 0 else 2
    left_sign = left_vector[left_axis]

    repeater_facing = {(2, 1): 2, (2, -1): 0, (0, 1): 3, (0, -1): 1}[
        (front_axis, front_sign)
    ]
    command_facing = {(2, 1): 3, (2, -1): 2, (0, 1): 5, (0, -1): 4}[
        (front_axis, front_sign)
    ]

    return ChainAxisFrame(
        front_axis=front_axis,
        front_sign=front_sign,
        left_axis=left_axis,
        left_sign=left_sign,
        repeater_facing=repeater_facing,
        command_facing=command_facing,
    )


def adjust_delay(delay: int, odd_complement: bool = True) -> int:
    """
    计算一条指令实际可用的延迟

    红石中继器的延迟单位为红石刻（合 2 游戏刻），故其本身仅能实现偶数游戏刻的延迟。
    若 ``odd_complement`` 为是，则奇数游戏刻交由命令方块自带的延迟刻数补足，
    指令将保持原延迟执行；若为否，则就近（半向上）取整至偶数游戏刻，
    全部延迟均由红石中继器实现。

    Parameters
    ------------
    delay: int
        指令的原始延迟，单位为游戏刻
    odd_complement: bool
        奇数游戏刻是否用命令方块自带的延迟刻数补足

    Returns
    ---------
    int
        实际可用的延迟，单位为游戏刻
    """

    if odd_complement or delay % 2 == 0:
        return delay

    return ((delay + 1) // 2) * 2


def measure_chain(
    commands: List[MineCommand],
    odd_complement: bool = True,
) -> Tuple[int, int]:
    """
    预先测量一条红石链的空间占用（时间栅格）

    链按红石刻栅格化：每个红石刻（合 2 游戏刻）占 2 格，
    前格放置 1 档中继器，后格放置命令方块（该刻有音）或分隔块（该刻无音）。
    链铺设至本音轨最后一个音符所在的红石刻即止，其后不再补齐。

    此函数与 :func:`lay_chain` 使用同一套栅格状态机，故其测量结果与实际铺设完全一致。

    Parameters
    ------------
    commands: List[MineCommand]
        指令序列，须按时间顺序排列，其 ``delay`` 为各指令与前一指令的相对延迟
    odd_complement: bool
        奇数游戏刻是否用命令方块自带的延迟刻数补足

    Returns
    ---------
    tuple[int, int]
        ( 链在延伸方向上的长度（格数）, 链在侧向上的最大宽度 )
    """

    absolute_tick = 0
    """当前指令累计的绝对游戏刻"""

    last_cell_tick = -1
    """最后一个音符所在的红石刻索引，-1 表示尚无音符"""

    current_cell_tick = -1
    """当前和弦组所在的红石刻索引"""

    chord_count = 0
    """当前和弦组（同一红石刻）内的指令数"""

    chain_width = 1
    """链在侧向（「左」方向）上的最大宽度，即最大和弦数"""

    for cmd in commands:

        absolute_tick += cmd.delay
        # 对绝对时刻作奇偶调整：开启补足时原样，关闭时半向上取整至偶数刻
        effective_tick = adjust_delay(absolute_tick, odd_complement)
        cell_tick = effective_tick // 2

        if cell_tick == current_cell_tick:
            chord_count += 1
        else:
            current_cell_tick = cell_tick
            chord_count = 1

        chain_width = max(chain_width, chord_count)
        last_cell_tick = cell_tick

    # 每个红石刻占 2 格（中继器格 + 命令方块/分隔块格），铺至本轨末音即止，不补齐
    chain_length = (last_cell_tick + 1) * 2 if last_cell_tick >= 0 else 0

    return chain_length, chain_width


def lay_chain(
    structure: Structure,
    commands: List[MineCommand],
    origin: Tuple[int, int, int],
    axis: ChainAxisFrame,
    lead_in: int = 0,
    odd_complement: bool = True,
    base_block: str = "concrete",
    seperator_block: str = "redstone_lamp",
    compability_version_: int = COMPABILITY_VERSION_121,
) -> None:
    """
    在结构中铺设一条时间栅格化的红石中继器指令链

    链沿 ``axis`` 之「前」向延伸，自入口平面（逻辑前=0）起算，其空间结构为三层：
    底层（origin 的 y 坐标层）为垫起中继器/红石线的基底方块；
    中层（y+1 层）为红石中继器、命令方块/分隔块与引线红石线；
    顶层（y+2 层）为命令方块/分隔块上传导信号的红石粉。

    前方引线（任务：入口对齐）：
    链网格起点之前有 ``lead_in`` 格的前方空白，自入口平面起以红石线补齐，
    使各链入口对齐于同一平面。红石线信号至多延伸 15 格：
    - 若 ``lead_in`` ≤ 15，引线纯铺红石线，网格首个中继器仍置于网格首格（命令块之前）；
    - 若 ``lead_in`` > 15，则首个中继器移入引线内第 15 格作信号中继，
      原网格首格改铺红石线，首个命令块仍在其后一格、其后网格不变；
      引线每满 15 格再增设一个中继器续接信号。

    链按红石刻栅格化，每个红石刻（合 2 游戏刻）占 2 格：
    - 前格放置一个 1 档（1 红石刻）中继器，下垫基底方块；
    - 后格为该红石刻的“命令方块位”：该刻有音则放命令方块，无音则放分隔块
      （``seperator_block``，默认红石灯，被信号充能即点亮，可作前进之视觉指示），
      其上铺红石粉。
    于是信号每前进 2 格便推进 1 红石刻，格与时刻一一对应，可跟随信号同步前进。

    同一红石刻的多个音符（和弦）向「左」侧并排摆放命令方块、其上红石粉相连，
    同时被激活；此处忠实按位置摆放，链与链之间是否重叠由使用者自行考量。
    奇数游戏刻：若 ``odd_complement`` 为是，则音符落于对应红石刻格、由命令方块延迟刻数补足；
    若为否，则音符绝对时刻就近取整至偶数刻再落格。

    链铺设至本音轨最后一个音符所在的红石刻即止，其后不再补齐。
    结构之中不含任何触发器，链的起始端即信号入口，由使用者自行接入红石信号。

    Parameters
    ------------
    structure: Structure
        待铺设的结构
    commands: List[MineCommand]
        指令序列，须按时间顺序排列，其 ``delay`` 为各指令与前一指令的相对延迟
    origin: tuple[int, int, int]
        入口平面锚点的 (x, y, z) 结构坐标，即本链逻辑 (左偏移, 上偏移, 前=0) 之处，
        此 y 为链的底层所在之高度
    axis: ChainAxisFrame
        轴向框架，决定延伸方向、侧向与各方块朝向
    lead_in: int
        前方引线长度（网格起点相对入口平面的逻辑前向偏移格数）
    odd_complement: bool
        奇数游戏刻是否用命令方块自带的延迟刻数补足
    base_block: str
        红石中继器/红石线下垫的基底方块
    seperator_block: str
        无音红石刻处替代命令方块的分隔方块
    compability_version_: int
        结构的兼容版本代号
    """

    # origin 为入口平面锚点（本链逻辑 左偏移/上偏移/前=0 的结构坐标）
    y0 = origin[1]

    base_block_obj = Block(
        "minecraft", base_block, compability_version=compability_version_
    )
    redstone_wire_block = Block(
        "minecraft", "redstone_wire", compability_version=compability_version_
    )
    seperator_block_obj = Block(
        "minecraft", seperator_block, compability_version=compability_version_
    )

    # ---- 前方引线：自入口平面（逻辑前=0）以红石线补齐至网格起点（逻辑前=lead_in） ----
    # 红石线信号至多延伸 15 格。lead_in>15 时，首个中继器移入引线第 15 格作中继，
    # 网格首格（lead_in 处）改铺红石线，首个命令块仍在 lead_in+1；引线每满 15 格再设一继。
    lead_in_end = lead_in if lead_in <= 15 else lead_in + 1
    for p in range(lead_in_end):
        pos = axis.front_coord(origin, p)
        structure.set_block((pos[0], y0, pos[2]), base_block_obj)
        if lead_in > 15 and p > 0 and p % 15 == 0:
            # 引线中继器（续接信号，首个即第 15 格者）
            structure.set_block(
                (pos[0], y0 + 1, pos[2]),
                form_repeater_in_NBT_struct(
                    delay=0,
                    facing=axis.repeater_facing,
                    compability_version_number=compability_version_,
                ),
            )
        else:
            structure.set_block((pos[0], y0 + 1, pos[2]), redstone_wire_block)

    # ---- 时间栅格 ----
    absolute_tick = 0
    """当前指令累计的绝对游戏刻"""

    current_cell_tick = -1
    """最近一个已铺设音符的红石刻索引，-1 表示尚未铺设任何音符"""

    aside_now = 0
    """当前和弦组内下一个命令方块的侧向（左）偏移"""

    for cmd in commands:

        absolute_tick += cmd.delay
        # 对绝对时刻作奇偶调整：开启补足时原样，关闭时半向上取整至偶数刻
        effective_tick = adjust_delay(absolute_tick, odd_complement)
        cell_tick = effective_tick // 2
        tick_delay = effective_tick % 2

        # 上一音符刻与当前音符刻之间的无音红石刻：铺设中继器格 + 分隔块格
        for empty_tick in range(current_cell_tick + 1, cell_tick):
            repeater_front = lead_in + empty_tick * 2
            seperator_front = repeater_front + 1
            rp = axis.front_coord(origin, repeater_front)
            sp = axis.front_coord(origin, seperator_front)
            # lead_in>15 时网格首格之中继器已移入引线，此处不再重复铺设
            if not (lead_in > 15 and empty_tick == 0):
                structure.set_block((rp[0], y0, rp[2]), base_block_obj)
                structure.set_block(
                    (rp[0], y0 + 1, rp[2]),
                    form_repeater_in_NBT_struct(
                        delay=0,
                        facing=axis.repeater_facing,
                        compability_version_number=compability_version_,
                    ),
                )
            structure.set_block((sp[0], y0 + 1, sp[2]), seperator_block_obj)
            structure.set_block((sp[0], y0 + 2, sp[2]), redstone_wire_block)

        repeater_front = lead_in + cell_tick * 2
        command_front = repeater_front + 1

        if cell_tick != current_cell_tick:
            # 新的红石刻：铺设其中继器格（lead_in>15 时首格中继器已移入引线，跳过）
            if not (lead_in > 15 and cell_tick == 0):
                rp = axis.front_coord(origin, repeater_front)
                structure.set_block((rp[0], y0, rp[2]), base_block_obj)
                structure.set_block(
                    (rp[0], y0 + 1, rp[2]),
                    form_repeater_in_NBT_struct(
                        delay=0,
                        facing=axis.repeater_facing,
                        compability_version_number=compability_version_,
                    ),
                )
            current_cell_tick = cell_tick
            aside_now = 0

        # 命令方块（和弦向「左」并排）与其上的红石粉
        cp = axis.left_coord(axis.front_coord(origin, command_front), aside_now)
        structure.set_block(
            (cp[0], y0 + 1, cp[2]),
            form_command_block_in_NBT_struct(
                command=cmd.command,
                coordinate=(cp[0], y0 + 1, cp[2]),
                particularValue=axis.command_facing,
                impluse=0,
                condition=False,
                alwaysRun=False,
                tickDelay=tick_delay,
                customName=cmd.annotation,
                compability_version_number=compability_version_,
            ),
        )
        structure.set_block((cp[0], y0 + 2, cp[2]), redstone_wire_block)

        aside_now += 1
