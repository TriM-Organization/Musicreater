# -*- coding: utf-8 -*-

"""
音·创 v3 内置的 红石中继器延迟结构生成插件的红石链计算与铺设功能
"""

"""
版权所有 © 2026 金羿、玉衡Alioth
Copyright © 2026 Eilles, YuhengAlioth

开源相关声明请见 仓库根目录下的 License.md
Terms & Conditions: License.md in the root directory
"""

# 睿乐组织 开发交流群 861684859
# Email TriM-Organization@hotmail.com
# 若需转载或借鉴 许可声明请查看仓库根目录下的 License.md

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

CHAIN_LAYER_COUNT = 3
"""
一条红石链在竖直方向上占用的层数：
底层为垫起中继器的基底方块，中层为命令方块与红石中继器，顶层为传导信号的红石粉
"""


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
    """链在侧向（X 正方向）上的最大宽度，即最大和弦数"""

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
    odd_complement: bool = True,
    base_block: str = "concrete",
    seperator_block: str = "redstone_lamp",
    compability_version_: int = COMPABILITY_VERSION_121,
) -> None:
    """
    在结构中铺设一条时间栅格化的红石中继器指令链

    链沿 Z 轴正方向延伸，自 origin 的 z 坐标开始，其空间结构为三层：
    底层（origin 的 y 坐标层）为垫起中继器的基底方块；
    中层（y+1 层）为红石中继器与命令方块/分隔块；
    顶层（y+2 层）为传导信号的红石粉。

    链按红石刻栅格化，每个红石刻（合 2 游戏刻）占 2 格：
    - 前格放置一个 1 档（1 红石刻）中继器，下垫基底方块；
    - 后格为该红石刻的“命令方块位”：该刻有音则放命令方块，无音则放分隔块
      （``seperator_block``，默认红石灯，被信号充能即点亮，可作前进之视觉指示），
      其上铺红石粉。
    于是信号每前进 2 格便推进 1 红石刻，格与时刻一一对应，可跟随信号同步前进。

    同一红石刻的多个音符（和弦）向侧向（X 正方向）并排摆放命令方块、其上红石粉相连，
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
        链主线起点的 (x, y, z) 相对坐标，此 y 为链的底层所在之高度
    odd_complement: bool
        奇数游戏刻是否用命令方块自带的延迟刻数补足
    base_block: str
        红石中继器下垫的基底方块
    seperator_block: str
        无音红石刻处替代命令方块的分隔方块
    compability_version_: int
        结构的兼容版本代号
    """

    x0, y0, z_start = origin

    # 链沿 Z 轴正方向延伸，故中继器的输出与命令方块的正面均朝向 Z 轴正方向
    repeater_facing = 2
    command_block_facing = 3

    base_block_obj = Block(
        "minecraft", base_block, compability_version=compability_version_
    )
    redstone_wire_block = Block(
        "minecraft", "redstone_wire", compability_version=compability_version_
    )
    seperator_block_obj = Block(
        "minecraft", seperator_block, compability_version=compability_version_
    )

    absolute_tick = 0
    """当前指令累计的绝对游戏刻"""

    current_cell_tick = -1
    """最近一个已铺设音符的红石刻索引，-1 表示尚未铺设任何音符"""

    aside_now = 0
    """当前和弦组内下一个命令方块的侧向偏移"""

    for cmd in commands:

        absolute_tick += cmd.delay
        # 对绝对时刻作奇偶调整：开启补足时原样，关闭时半向上取整至偶数刻
        effective_tick = adjust_delay(absolute_tick, odd_complement)
        cell_tick = effective_tick // 2
        tick_delay = effective_tick % 2

        # 上一音符刻与当前音符刻之间的无音红石刻：铺设中继器格 + 分隔块格
        for empty_tick in range(current_cell_tick + 1, cell_tick):
            repeater_z = z_start + empty_tick * 2
            seperator_z = repeater_z + 1
            # 中继器格（1 档，1 红石刻）
            structure.set_block((x0, y0, repeater_z), base_block_obj)
            structure.set_block(
                (x0, y0 + 1, repeater_z),
                form_repeater_in_NBT_struct(
                    delay=0,
                    facing=repeater_facing,
                    compability_version_number=compability_version_,
                ),
            )
            # 分隔块格（该刻无音）
            structure.set_block((x0, y0 + 1, seperator_z), seperator_block_obj)
            structure.set_block((x0, y0 + 2, seperator_z), redstone_wire_block)

        repeater_z = z_start + cell_tick * 2
        command_z = repeater_z + 1

        if cell_tick != current_cell_tick:
            # 新的红石刻：铺设其中继器格（1 档，1 红石刻）
            structure.set_block((x0, y0, repeater_z), base_block_obj)
            structure.set_block(
                (x0, y0 + 1, repeater_z),
                form_repeater_in_NBT_struct(
                    delay=0,
                    facing=repeater_facing,
                    compability_version_number=compability_version_,
                ),
            )
            current_cell_tick = cell_tick
            aside_now = 0

        # 命令方块（和弦向侧向并排）与其上的红石粉
        structure.set_block(
            (x0 + aside_now, y0 + 1, command_z),
            form_command_block_in_NBT_struct(
                command=cmd.command,
                coordinate=(x0 + aside_now, y0 + 1, command_z),
                particularValue=command_block_facing,
                impluse=0,
                condition=False,
                alwaysRun=False,
                tickDelay=tick_delay,
                customName=cmd.annotation,
                compability_version_number=compability_version_,
            ),
        )
        structure.set_block((x0 + aside_now, y0 + 2, command_z), redstone_wire_block)

        aside_now += 1
