# -*- coding: utf-8 -*-

"""
音·创 v3 内置的 Minecraft 结构生成插件中，生成红石中继器延迟结构的部分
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

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Iterator, List, Optional

from TrimMCStruct import Block, Structure

from Musicreater import SingleMusic, SingleTrack, SoundAtmos
from Musicreater.plugins import (
    PluginConfig,
    PluginMetaInformation,
    PluginTypes,
    music_output_plugin,
    MusicOutputPluginBase,
)
from Musicreater.exceptions import EmptyExportError

from Musicreater.builtin_plugins.to_commands import MineCommand
from Musicreater.builtin_plugins.to_commands.progressbar import mctick2timestr
from Musicreater.builtin_plugins.to_commands.utils import get_accurate_deviation

from Musicreater.builtin_plugins.mcstructure_common.constants import (
    COMPABILITY_VERSION_121,
)

from .redstone_chain import (
    CHAIN_LAYER_COUNT,
    lay_chain,
    measure_chain,
)


@dataclass
class RedstoneRepeaterChainExportConfig(PluginConfig):
    """
    导出红石中继器延迟结构插件的配置类
    """

    music_deviation: float = 0
    """
    全曲音调偏移调整，单位为 Midi Pitch
    """

    minimum_volume: float = 0.01
    """
    指令参数：最小音量
    """

    player_selector: str = "@a"
    """
    播放对象选择器
    """

    base_block: str = "concrete"
    """
    红石中继器下垫的基底方块
    """

    seperator_block: str = "redstone_lamp"
    """
    红石中继器之间的分隔方块
    """

    odd_tick_complement_via_command_block: bool = True
    """
    奇数游戏刻的延迟是否用命令方块自带的延迟刻数补足
    若为否，则就近取整至偶数游戏刻，全部延迟均由红石中继器实现
    """


@dataclass
class TrackChainLayout:
    """单个音轨红石链的布局信息"""

    commands: List[MineCommand]
    """该音轨的指令序列"""

    raw_offset_left: int
    """依音轨位置数据计算所得的 X 向原始偏移"""

    raw_offset_up: int
    """依音轨位置数据计算所得的 Y 向原始偏移"""

    starter_front: int
    """链的起点 Z 坐标（Z 轴正方向）"""

    length: int
    """链在延伸方向（Z 正方向）上的长度"""

    width: int
    """链在侧向（X 正方向）上的最大宽度，即最大和弦数"""

    offset_left: int = 0
    """归一化后的 X 向起点偏移"""

    offset_up: int = 0
    """归一化后的 Y 向偏移"""

    # name: str = ""


# TODO 该函数可以转移至 Musicreater.builtin_plugins.to_commands 插件内
def _to_track_command_list(
    track: SingleTrack,
    config: RedstoneRepeaterChainExportConfig,
) -> List[MineCommand]:
    """
    将单个音轨转换为直接播放的指令序列

    指令不携带声像位移，声音直接从命令方块所在位置发出——
    命令方块所在的红石链，其位置已依音轨位置数据确定，
    故各音轨的声像方位在结构的空间布局之中即已体现，
    命令方块便如同一个音域更广、音调更精的音符盒。

    Parameters
    ------------
    track: SingleTrack
        待转换的单个音轨
    config: RedstoneDelayExportConfig
        插件配置

    Returns
    ---------
    List[MineCommand]
        指令序列，其 ``delay`` 为各指令与前一指令的相对延迟
    """

    deviation = get_accurate_deviation(
        track.instrument.name,
        pitch_deviation=config.music_deviation,
    )

    commands: List[MineCommand] = []
    previous_tick = 0

    for note in track.minenotes:

        mc_pitch = note.minecraft_pitch(deviation)

        commands.append(
            MineCommand(
                command="playsound {} {} ~ ~ ~ 3.0 {:.6f} {}".format(
                    note.instrument,
                    config.player_selector,
                    mc_pitch,
                    config.minimum_volume,
                ),
                annotation=(
                    "[{}|{}] 打击乐音符{}".format(
                        track.name, mctick2timestr(note.start_tick), note.instrument
                    )
                    if note.percussive
                    else "[{}|{}] 音符{}:{:.2f}".format(
                        track.name,
                        mctick2timestr(note.start_tick),
                        note.instrument,
                        mc_pitch,
                    )
                ),
                delay=note.start_tick - previous_tick,
            )
        )

        previous_tick = note.start_tick

    return commands


@music_output_plugin("music_to_mcstructure_in_redstone_delay_plugin")
class MusicExportToMcstructureWithRedstoneDelayPlugin(MusicOutputPluginBase):
    """
    导出全曲至结构（mcstructure结构、红石中继器播放器）
    """

    metainfo = PluginMetaInformation(
        name="导出全曲至结构（mcstructure结构、红石中继器播放器）",
        author="金羿",
        description="将音·创 v3 的整首音乐数据，以红石中继器延迟的播放形式，导出为基岩版 MCSTRUCTURE 结构；每个音轨各铺设一条沿 Z 轴正向平行延伸的红石链，链的起点依音轨位置数据在横轴与竖轴上偏移，音符之间的延迟均由红石中继器实现",
        version=(0, 0, 1),
        type=PluginTypes.FUNCTION_MUSIC_EXPORT,
        license="Same as Musicreater",
        dependencies=("notedata_to_command_plugin", "mcstructure_common_lib"),
    )

    supported_formats = ("MCSTRUCTURE",)

    @staticmethod
    def _go_convertion(
        data: SingleMusic, config: RedstoneRepeaterChainExportConfig
    ) -> Structure:
        """
        将整首音乐转换为由红石中继器实现延迟的结构

        Parameters
        ------------
        data: SingleMusic
            待转换的整首音乐
        config: RedstoneDelayExportConfig
            插件配置

        Returns
        ---------
        Structure
            转换所得的结构
        """

        # 1. 生成各音轨的指令序列，并依音轨位置数据计算各链的原始偏移
        chain_layouts: List[TrackChainLayout] = []

        for track in data.music_tracks:

            # 如果当前轨道为空 则跳过
            if not track:
                continue

            commands = _to_track_command_list(track, config)

            chain_length, chain_width = measure_chain(
                commands,
                odd_complement=config.odd_tick_complement_via_command_block,
            )
            if chain_length == 0:
                continue

            # 音轨位置数据（声像方位）依此半径投影于空间，即得链的起点偏移
            displacement_left, displacement_up, displacement_front = SoundAtmos(
                distance=track.sound_distance,
                azimuth=track.sound_position,
            ).integer_position_displacement

            chain_layouts.append(
                TrackChainLayout(
                    commands=commands,
                    raw_offset_left=displacement_left,
                    raw_offset_up=displacement_up,
                    starter_front=displacement_front,
                    length=chain_length,
                    width=chain_width,
                    # name=track.name,
                )
            )

        if not chain_layouts:
            raise EmptyExportError(
                "所需导出的`{}`乐曲（共`{}`个音轨）中没有可以用来生成红石中继器链的有效音轨。".format(
                    data.music_name, data.track_amount
                )
            )

        # 最小的纵向位置
        # 位置计算为相对位置
        minimal_raw_offset_up = min(layout.raw_offset_up for layout in chain_layouts)
        minimal_raw_offset_left = min(
            layout.raw_offset_left for layout in chain_layouts
        )
        for layout in chain_layouts:
            # 纵向位置直接变为相对位置
            layout.offset_up = layout.raw_offset_up - minimal_raw_offset_up
            # 为什么不把横向位置也直接变呢？？？
            layout.offset_left = layout.raw_offset_left - minimal_raw_offset_left

        # 4. 计算结构尺寸，构建结构并铺设各链
        structure = Structure(
            size=(
                # X 向须计入和弦侧向宽度，以容纳全部方块（非链间防重叠）
                max(layout.offset_left + layout.width for layout in chain_layouts),
                max(layout.offset_up for layout in chain_layouts) + CHAIN_LAYER_COUNT,
                max(layout.length + layout.starter_front for layout in chain_layouts),
            ),
            fill=Block("minecraft", "air", compability_version=COMPABILITY_VERSION_121),
            compability_version=COMPABILITY_VERSION_121,
        )

        for layout in chain_layouts:
            # print(
            #     "正在铺设链：{}[{}, {}]".format(
            #         layout.name, layout.offset_left, layout.offset_up
            #     ),
            #     flush=True,
            # )
            lay_chain(
                structure,
                layout.commands,
                origin=(layout.offset_left, layout.offset_up, layout.starter_front),
                odd_complement=config.odd_tick_complement_via_command_block,
                base_block=config.base_block,
                seperator_block=config.seperator_block,
                compability_version_=COMPABILITY_VERSION_121,
            )
        print("结构大小：{}".format(structure.size), flush=True)
        return structure

    def dump(
        self,
        data: SingleMusic,
        file_path: Path,
        config: RedstoneRepeaterChainExportConfig,
    ) -> None:
        """
        将整首音乐导出为红石中继器延迟的 MCSTRUCTURE 结构文件

        Parameters
        ------------
        data: SingleMusic
            待导出的整首音乐
        file_path: Path
            输出文件路径
        config: RedstoneDelayExportConfig
            插件配置
        """

        structure = self._go_convertion(data, config)

        file_path.parent.mkdir(parents=True, exist_ok=True)

        with file_path.open("wb") as f:
            structure.dump(f)

    def stream_dump(
        self,
        data: SingleMusic,
        config: RedstoneRepeaterChainExportConfig,
    ) -> Iterator[bytes]:
        """
        将整首音乐导出为红石中继器延迟的 MCSTRUCTURE 结构字节流

        Parameters
        ------------
        data: SingleMusic
            待导出的整首音乐
        config: RedstoneDelayExportConfig
            插件配置

        迭代
        ----
        bytes
            分块导出的二进制字节串
        """

        structure = self._go_convertion(data, config)

        b_out = BytesIO()
        structure.dump(b_out)
        b_out.seek(0)

        while _bytes := b_out.read(65536):
            yield _bytes
