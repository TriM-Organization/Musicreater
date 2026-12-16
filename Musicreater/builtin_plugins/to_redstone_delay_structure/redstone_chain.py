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

CHAIN_TRACK_GAP = 1
"""
相邻两条链之间保留的空隙格数，用以避免红石信号在链与链之间串扰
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
    预先测量一条红石链的空间占用

    此函数与 :func:`lay_chain` 使用同一套铺设状态机，故其测量结果与实际铺设完全一致。

    Parameters
    ------------
    commands: List[MineCommand]
        指令序列，须按时间顺序排列，其 ``delay`` 为各指令与前一指令的相对延迟
    odd_complement: bool
        奇数游戏刻是否用命令方块自带的延迟刻数补足

    Returns
    ---------
    tuple[int, int]
        ( 链在延伸方向上的长度, 链在侧向上的最大宽度 )
    """

    chain_length = 0
    """链在延伸方向（Z 正方向）上占用的格数"""

    chain_width = 1
    """链在侧向（X 正方向）上占用的最大格数"""

    has_main_block = False
    """链上是否已有方块，用以确定和弦组是否占用延伸方向上的新格"""

    aside_now = 0
    """当前和弦组内下一个指令方块的侧向偏移"""

    for cmd in commands:

        effective_delay = adjust_delay(cmd.delay, odd_complement)

        if effective_delay > 1:
            # 中继器组：满档中继器、余档中继器与命令方块依次向“前”占格
            repeater_count = (effective_delay // 2 + 3) // 4
            chain_length += repeater_count + 1
            has_main_block = True
            # 中继器组的命令方块已占用了主线位置，故其后的和弦须从旁一格开始
            aside_now = 1

        else:
            # 和弦组：同一时刻的指令方块与上一个主方块同格、向侧向排开，不新增长度
            if not has_main_block:
                chain_length += 1
                has_main_block = True
                aside_now = 0

            chain_width = max(chain_width, aside_now + 1)
            aside_now += 1

    return chain_length, chain_width


def lay_chain(
    structure: Structure,
    commands: List[MineCommand],
    origin: Tuple[int, int],
    odd_complement: bool = True,
    base_block: str = "concrete",
    compability_version_: int = COMPABILITY_VERSION_121,
) -> None:
    """
    在结构中铺设一条由红石中继器实现延迟的指令链

    链沿 Z 轴正方向延伸，自结构的入口边缘开始，其空间结构为三层：
    底层（origin 的 y 坐标层）为垫起中继器的基底方块；
    中层（y+1 层）为命令方块与红石中继器；
    顶层（y+2 层）为传导信号的红石粉，信号每至一格便触发其下的命令方块。

    音符间的延迟依下法铺设：
    - 延迟为 2 游戏刻以上者，先行铺设若干 4 红石刻的满档中继器与一个余档（1~3 红石刻）中继器；
    - 若 ``odd_complement`` 为是，则奇数游戏刻的余 1 刻由命令方块自带的延迟刻数补足；
    - 延迟为 1 游戏刻以下者（即与前音同时之音符），作为和弦与上一个主方块同格、
      向侧向（X 正方向）排开，其上的红石粉相互连接以同时激活。
      注意：同时激活的方块数以红石粉信号可及之 15 格为限，超出者无法被激活。

    结构之中不含任何触发器，链的起始端即信号入口，由使用者自行接入红石信号。

    Parameters
    ------------
    structure: Structure
        待铺设的结构
    commands: List[MineCommand]
        指令序列，须按时间顺序排列，其 ``delay`` 为各指令与前一指令的相对延迟
    origin: tuple[int, int]
        链主线起点的 (x, y) 相对坐标，此 y 为链的底层所在之高度
    odd_complement: bool
        奇数游戏刻是否用命令方块自带的延迟刻数补足
    base_block: str
        红石中继器下垫的基底方块
    compability_version_: int
        结构的兼容版本代号
    """

    x0, y0 = origin

    # 链沿 Z 轴正方向延伸，故中继器的输出与命令方块的正面均朝向 Z 轴正方向
    repeater_facing = 2
    command_block_facing = 3

    base_block_obj = Block(
        "minecraft", base_block, compability_version=compability_version_
    )
    redstone_wire_block = Block(
        "minecraft", "redstone_wire", compability_version=compability_version_
    )

    cursor_z = 0
    """延伸方向上下一可用格之索引"""

    last_main_z = -1
    """最近一个主方块所在格之索引，-1 表示链上尚无方块"""

    aside_now = 0
    """当前和弦组内下一个指令方块的侧向偏移"""

    for cmd in commands:

        effective_delay = adjust_delay(cmd.delay, odd_complement)

        if effective_delay > 1:
            # 中继器组

            # 中继器组的命令方块已占用了主线位置，故其后的和弦须从旁一格开始
            aside_now = 1

            redstone_ticks = effective_delay // 2

            # 满档（4 红石刻）中继器，背靠背依次排开
            for _ in range(redstone_ticks // 4):
                structure.set_block((x0, y0, cursor_z), base_block_obj)
                structure.set_block(
                    (x0, y0 + 1, cursor_z),
                    form_repeater_in_NBT_struct(
                        delay=3,
                        facing=repeater_facing,
                        compability_version_number=compability_version_,
                    ),
                )
                cursor_z += 1

            # 余档（1~3 红石刻）中继器
            if (repeater_delay := redstone_ticks % 4) > 0:
                structure.set_block((x0, y0, cursor_z), base_block_obj)
                structure.set_block(
                    (x0, y0 + 1, cursor_z),
                    form_repeater_in_NBT_struct(
                        delay=repeater_delay - 1,
                        facing=repeater_facing,
                        compability_version_number=compability_version_,
                    ),
                )
                cursor_z += 1

            # 指令方块与其上的红石粉
            structure.set_block(
                (x0, y0 + 1, cursor_z),
                form_command_block_in_NBT_struct(
                    command=cmd.command,
                    coordinate=(x0, y0 + 1, cursor_z),
                    particularValue=command_block_facing,
                    impluse=0,
                    condition=False,
                    alwaysRun=False,
                    tickDelay=effective_delay % 2,
                    customName=cmd.annotation,
                    compability_version_number=compability_version_,
                ),
            )
            structure.set_block((x0, y0 + 2, cursor_z), redstone_wire_block)

            last_main_z = cursor_z
            cursor_z += 1

        else:
            # 和弦组：与上一个主方块同格、向侧向排开，其上的红石粉相互连接以同时激活

            if last_main_z < 0:
                last_main_z = 0
                cursor_z = 1

            structure.set_block(
                (x0 + aside_now, y0 + 1, last_main_z),
                form_command_block_in_NBT_struct(
                    command=cmd.command,
                    coordinate=(x0 + aside_now, y0 + 1, last_main_z),
                    particularValue=command_block_facing,
                    impluse=0,
                    condition=False,
                    alwaysRun=False,
                    tickDelay=effective_delay,
                    customName=cmd.annotation,
                    compability_version_number=compability_version_,
                ),
            )
            structure.set_block(
                (x0 + aside_now, y0 + 2, last_main_z), redstone_wire_block
            )

            aside_now += 1
