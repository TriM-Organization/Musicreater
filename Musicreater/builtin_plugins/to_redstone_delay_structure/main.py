# -*- coding: utf-8 -*-

"""
音·创 v3 内置的 Minecraft 结构生成插件中，生成红石中继器延迟结构的部分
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
from io import BytesIO
from pathlib import Path
from typing import BinaryIO, Iterator, List, Literal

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

from .redstone_chain import lay_chain, measure_chain, make_axis_frame
from .addon import write_addon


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

    expand_axis: Literal["Z+", "z+", "X+", "x+", "Z-", "z-", "x-", "X-"] = "z+"
    """
    向前延展的轴方向
    """

    reverse_left_to_right: bool = False
    """
    是否反转左右方向
    """

    segment_length: int = 64
    """
    打包为行为包时，沿「前」轴切分每一段的长度（格）
    默认 64 格，可使每段结构落在玩家周围的加载区域内
    """

    behaviour_pack_name: str = ""
    """
    行为包名称；留空则使用乐曲名称
    """

    function_namespace: str = "mscr"
    """
    行为包中自动加载函数所在的命名空间（functions/<命名空间>/）
    """


@dataclass
class TrackChainLayout:
    """单个音轨红石链的布局信息"""

    commands: List[MineCommand]
    """该音轨的指令序列"""

    length: int
    """链在延伸方向（Z 正方向）上的长度"""

    width: int
    """链在侧向（X 正方向）上的最大宽度，即最大和弦数"""

    offset_left: int
    """左侧坐标偏移量"""

    offset_up: int
    """向上坐标偏移量"""

    offset_front: int
    """向前坐标偏移量"""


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

        # 生成各音轨的指令序列，并依音轨位置数据计算各链的原始偏移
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
            __displacement_left, __displacement_up, __displacement_front = SoundAtmos(
                distance=track.sound_distance,
                azimuth=track.sound_position,
            ).integer_position_displacement

            chain_layouts.append(
                TrackChainLayout(
                    commands=commands,
                    offset_left=__displacement_left,
                    offset_up=__displacement_up,
                    offset_front=__displacement_front,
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

        # 轴向框架：由 expand_axis 决定「前」（延伸方向）与「左」，「上」恒为 +Y
        axis = make_axis_frame(config.expand_axis)
        reverse = config.reverse_left_to_right

        # 声像原始偏移归一化（left/up/front 各自减去最小值，使皆非负）
        minimal_offset_up = min(layout.offset_up for layout in chain_layouts)
        minimal_offset_left = min(layout.offset_left for layout in chain_layouts)
        minimal_offset_front = min(layout.offset_front for layout in chain_layouts)
        for layout in chain_layouts:
            layout.offset_up -= minimal_offset_up
            layout.offset_left -= minimal_offset_left
            layout.offset_front -= minimal_offset_front - 1

        # 声像「左」映射到逻辑「左」：正常同向，reverse_left_to_right 时翻转为右
        def logical_left(layout: TrackChainLayout) -> int:
            return -layout.offset_left if reverse else layout.offset_left

        # 逻辑包围盒：左（含和弦侧向宽度）、上（含三层）、前（含引线与网格长度）
        min_left = min(logical_left(layout) for layout in chain_layouts)
        max_left = max(
            logical_left(layout) + layout.width - 1 for layout in chain_layouts
        )
        max_up = max(layout.offset_up for layout in chain_layouts)
        max_front = max(
            layout.offset_front + layout.length - 1 for layout in chain_layouts
        )

        size = [0, 0, 0]
        size[axis.left_axis] = max_left - min_left + 1
        size[1] = max_up + 3
        size[axis.front_axis] = max_front + 1

        structure = Structure(
            size=tuple(size),  # type: ignore[arg-type]
            fill=Block("minecraft", "air", compability_version=COMPABILITY_VERSION_121),
            compability_version=COMPABILITY_VERSION_121,
        )

        for layout in chain_layouts:
            # 入口平面锚点：本链逻辑 (左偏移, 上偏移, 前=0) 的结构坐标
            left_norm = logical_left(layout) - min_left
            anchor = [0, 0, 0]
            anchor[axis.left_axis] = left_norm * axis.left_sign + (
                size[axis.left_axis] - 1 if axis.left_sign < 0 else 0
            )
            anchor[1] = layout.offset_up
            anchor[axis.front_axis] = (
                size[axis.front_axis] - 1 if axis.front_sign < 0 else 0
            )
            lay_chain(
                structure,
                layout.commands,
                origin=tuple(anchor),  # type: ignore[arg-type]
                axis=axis,
                lead_in=layout.offset_front,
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
        config: RedstoneRepeaterChainExportConfig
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


@music_output_plugin("music_to_mcpack_in_redstone_delay_plugin")
class MusicExportToMcpackWithRedstoneDelayPlugin(MusicOutputPluginBase):
    """
    导出全曲至行为包（附加包文件、红石中继器播放器）
    """

    metainfo = PluginMetaInformation(
        name="导出全曲至行为包（附加包文件、红石中继器播放器）",
        author="金羿",
        description="将音·创 v3 的整首音乐数据，以红石中继器延迟的播放形式，导出为基岩版 MCPACK 行为包：将结构沿「前」轴切片为多段并通过自动加载函数逐段载入；导入时站在基准点执行 /function <命名空间>/load",
        version=(0, 0, 1),
        type=PluginTypes.FUNCTION_MUSIC_EXPORT,
        license="Same as Musicreater",
        dependencies=("notedata_to_command_plugin", "mcstructure_common_lib"),
    )

    supported_formats = ("MCPACK",)

    @staticmethod
    def _export_addon(
        data: SingleMusic,
        config: RedstoneRepeaterChainExportConfig,
        target: BinaryIO,
    ) -> None:
        """
        生成行为包并流式写入目标流

        复用 mcstructure 导出插件的转换逻辑得到整块结构，再沿「前」轴切片、
        生成自动加载函数并直接写入 zip 流。
        """

        structure = MusicExportToMcstructureWithRedstoneDelayPlugin._go_convertion(
            data, config
        )
        axis = make_axis_frame(config.expand_axis)
        write_addon(
            target,
            structure,
            axis=axis,
            segment_length=config.segment_length,
            music_name=data.music_name,
            pack_name=config.behaviour_pack_name,
            namespace=config.function_namespace,
        )

    def dump(
        self,
        data: SingleMusic,
        file_path: Path,
        config: RedstoneRepeaterChainExportConfig,
    ) -> None:
        """
        将整首音乐导出为行为包（.mcpack）

        Parameters
        ------------
        data: SingleMusic
            待导出的整首音乐
        file_path: Path
            输出文件路径（.mcpack）
        config: RedstoneRepeaterChainExportConfig
            插件配置
        """

        file_path.parent.mkdir(parents=True, exist_ok=True)

        with file_path.open("wb") as f:
            self._export_addon(data, config, f)

    def stream_dump(
        self,
        data: SingleMusic,
        config: RedstoneRepeaterChainExportConfig,
    ) -> Iterator[bytes]:
        """
        将整首音乐导出为行为包（.mcpack）字节流

        Parameters
        ------------
        data: SingleMusic
            待导出的整首音乐
        config: RedstoneRepeaterChainExportConfig
            插件配置

        迭代
        ----
        bytes
            分块导出的二进制字节串
        """

        b_out = BytesIO()
        self._export_addon(data, config, b_out)
        b_out.seek(0)

        while _bytes := b_out.read(65536):
            yield _bytes
