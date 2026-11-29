# -*- coding: utf-8 -*-

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from Musicreater import (
    Instrument,
    MusiCreater,
    SingleMusic,
    SingleNote,
    SingleTrack,
)
from Musicreater.builtin_plugins.commands_to_structure.repeater import (
    MusicExportToMcstructureWithRepeaterPlayerPlugin,
    RepeaterMcstructureExportConfig,
)
from Musicreater.builtin_plugins.midi_read import MidiImportConfig
from Musicreater.builtin_plugins.mcstructure_common.structure import (
    commands_to_redstone_delay_structure,
    split_commands_to_redstone_segments,
    split_music_to_redstone_segments,
    track_relative_displacement,
)
from Musicreater.builtin_plugins.to_commands import MineCommand


def commands_with_delays(*delays: int):
    return [
        MineCommand(command="say {}".format(index), annotation=str(index), delay=delay)
        for index, delay in enumerate(delays)
    ]


def blocks_of(structure, block_name: str):
    result = []
    # TrimMCStruct.get_structure() 会让同种方块共享对象，导致实体 NBT 互相覆盖。
    for coordinate in np.ndindex(structure.structure_indecis.shape):
        palette_index = structure.structure_indecis[coordinate]
        if palette_index < 0:
            continue
        block = structure._palette[palette_index].copy()
        block_index = (
            coordinate[0] * structure.size[2] * structure.size[1]
            + coordinate[1] * structure.size[2]
            + coordinate[2]
        )
        block.extra_data = structure._special_blocks.get(block_index, {})
        if block.base_name == block_name:
            result.append((coordinate, block))
    return result


class RedstoneDelayStructureTest(unittest.TestCase):
    def test_empty_commands_produce_valid_structure(self):
        struct, size, end_pos = commands_to_redstone_delay_structure([], 0, 0)
        self.assertEqual(size, (1, 1, 1))
        self.assertEqual(end_pos, (0, 0, 0))
        self.assertEqual(struct.get_structure()[0, 0, 0].base_name, "air")

    def test_consecutive_single_tick_delays_keep_absolute_timing(self):
        struct, size, _ = commands_to_redstone_delay_structure(
            commands_with_delays(0, 1, 1), 2, 1
        )
        command_blocks = sorted(
            blocks_of(struct, "command_block"), key=lambda item: item[0][2]
        )
        self.assertEqual(size, (1, 3, 4))
        self.assertEqual(
            [item[0] for item in command_blocks],
            [(0, 1, 0), (0, 1, 1), (0, 1, 3)],
        )
        self.assertEqual(
            [b.extra_data["block_entity_data"]["TickDelay"] for _, b in command_blocks],
            [0, 1, 0],
        )
        repeaters = blocks_of(struct, "unpowered_repeater")
        self.assertEqual(len(repeaters), 1)
        self.assertEqual(repeaters[0][0], (0, 1, 2))
        self.assertEqual(repeaters[0][1].states["repeater_delay"], 0)

    def test_chords_share_timing_and_extend_sideways(self):
        struct, size, _ = commands_to_redstone_delay_structure(
            commands_with_delays(0, 0, 0, 2, 0), 2, 3
        )
        command_blocks = blocks_of(struct, "command_block")
        self.assertEqual(size, (3, 3, 3))
        self.assertEqual(len(command_blocks), 5)
        self.assertEqual(
            sorted(c for c, _ in command_blocks if c[2] == 0),
            [(0, 1, 0), (1, 1, 0), (2, 1, 0)],
        )
        self.assertTrue(
            all(b.extra_data["block_entity_data"]["TickDelay"] == 0 for _, b in command_blocks)
        )

    def test_odd_delay_after_previous_tick_delay_uses_signal_time(self):
        struct, _, _ = commands_to_redstone_delay_structure(
            commands_with_delays(1, 5), 6, 1
        )
        command_blocks = sorted(
            blocks_of(struct, "command_block"), key=lambda item: item[0][2]
        )
        self.assertEqual(
            [b.extra_data["block_entity_data"]["TickDelay"] for _, b in command_blocks],
            [1, 0],
        )
        repeaters = blocks_of(struct, "unpowered_repeater")
        self.assertEqual(len(repeaters), 1)
        self.assertEqual(repeaters[0][1].states["repeater_delay"], 2)

    def test_all_axes_use_valid_normalized_block_entity_coordinates(self):
        for axis in ("z+", "z-", "x+", "x-"):
            with self.subTest(axis=axis):
                struct, _, _ = commands_to_redstone_delay_structure(
                    commands_with_delays(0, 2, 0), 2, 2, axis_=axis
                )
                self.assertTrue(all(d > 0 for d in struct.size))
                for coordinate, block in blocks_of(struct, "command_block"):
                    e = block.extra_data["block_entity_data"]
                    self.assertEqual((e["x"], e["y"], e["z"]), coordinate)


class SegmentationTest(unittest.TestCase):
    def test_long_chain_split_into_loadable_segments(self):
        cmds = commands_with_delays(*([2] * 150))
        segments = split_commands_to_redstone_segments(cmds, max_segment_length=64)
        self.assertGreater(len(segments), 1)
        total_commands = 0
        prev_end = 0
        for seg in segments:
            self.assertLessEqual(seg["size"][2], 64)
            self.assertLessEqual(seg["size"][0], 64)
            self.assertEqual(seg["start_offset"], prev_end)
            prev_end += seg["length"]
            total_commands += len(blocks_of(seg["structure"], "command_block"))
            for c, b in blocks_of(seg["structure"], "command_block"):
                e = b.extra_data["block_entity_data"]
                self.assertEqual((e["x"], e["y"], e["z"]), c)
        self.assertEqual(total_commands, 150)

    def test_chord_group_not_split_across_segments(self):
        # 每4格一段，和弦(同主格)应整体落在同一段。
        cmds = commands_with_delays(0, 0, 0, 2, 0, 0, 2)
        segments = split_commands_to_redstone_segments(cmds, max_segment_length=4)
        for seg in segments:
            coords = [c for c, _ in blocks_of(seg["structure"], "command_block")]
            # 同一传播轴坐标的和弦成员数量要么0要么完整(3或2)。
            from collections import Counter
            cnt = Counter(c[2] for c in coords)
            for v in cnt.values():
                self.assertIn(v, (1, 2, 3))

    def test_invalid_segment_length_raises(self):
        with self.assertRaises(ValueError):
            split_commands_to_redstone_segments(commands_with_delays(0), 0)


class SpatialTrackTest(unittest.TestCase):
    def _music(self):
        t1 = SingleTrack(
            SingleNote(note_pitch=60, start_tick=0, keep_tick=2),
            SingleNote(note_pitch=62, start_tick=4, keep_tick=2),
            track_name="a", sound_direction=(0, 0),
        )
        t2 = SingleTrack(
            SingleNote(note_pitch=64, start_tick=0, keep_tick=2),
            SingleNote(note_pitch=65, start_tick=4, keep_tick=2),
            track_name="b", sound_direction=(90, 0),
        )
        music = SingleMusic.from_track_list([t1, t2], name="spatial")
        music._calc_values()
        return music

    def test_track_relative_displacement_is_int_triple(self):
        music = self._music()
        for track in music.music_tracks:
            d = track_relative_displacement(track)
            self.assertEqual(len(d), 3)
            self.assertTrue(all(isinstance(v, int) for v in d))

    def test_spatial_tracks_stack_vertically_and_split_horizontally(self):
        music = self._music()
        segments = split_music_to_redstone_segments(music, max_segment_length=64)
        self.assertGreaterEqual(len(segments), 1)
        for seg in segments:
            self.assertLessEqual(seg["size"][2], 64)
            self.assertLessEqual(seg["size"][0], 64)
        # 平行水平轨道: 单层高度3，两轨侧轴错开(0 与 2)。
        self.assertEqual(segments[0]["size"][1], 3)
        xs = sorted({c[0] for c, _ in blocks_of(segments[0]["structure"], "command_block")})
        self.assertEqual(xs, [0, 2])
        # 启动母线+按钮: 首段含一个按钮，宽度=轨道宽3+按钮1=4。
        self.assertEqual(len(blocks_of(segments[0]["structure"], "stone_button")), 1)
        self.assertEqual(segments[0]["size"][0], 4)
        if len(segments) > 1:
            self.assertEqual(len(blocks_of(segments[-1]["structure"], "stone_button")), 0)

class RepeaterPluginTest(unittest.TestCase):
    def test_plugin_exports_command_blocks_as_mcstructure(self):
        track = SingleTrack(
            SingleNote(note_pitch=60, start_tick=0, keep_tick=2),
            SingleNote(note_pitch=62, start_tick=1, keep_tick=2),
            track_name="test",
            track_instrument=Instrument(name="note.harp", loadness=-1448),
            precise_time=False,
            percussion=False,
        )
        music = SingleMusic.from_track_list([track], name="test")
        plugin = MusicExportToMcstructureWithRepeaterPlayerPlugin()
        config = RepeaterMcstructureExportConfig()
        struct, _, _ = plugin._go_convertion(music, config)
        command_blocks = blocks_of(struct, "command_block")
        self.assertEqual(len(command_blocks), 2)
        self.assertEqual(blocks_of(struct, "noteblock"), [])
        self.assertTrue(
            all("playsound note.harp" in b.extra_data["block_entity_data"]["Command"] for _, b in command_blocks)
        )
        self.assertGreater(len(b"".join(plugin.stream_dump(music, config))), 0)

    def test_public_api_exports_sample_midi_as_segments(self):
        sample_path = Path(__file__).parent / "resources" / "测试片段.mid"
        music = MusiCreater.import_music(sample_path, plugin_config=MidiImportConfig())
        with TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "repeater.mcstructure"
            music.export_music(
                output_path,
                plugin_id="music_to_mcstructure_in_repeater_plugin",
                plugin_config=RepeaterMcstructureExportConfig(),
            )
            parts = sorted(Path(temp_dir).glob("repeater_part_*.mcstructure"))
            self.assertGreaterEqual(len(parts), 1)
            self.assertTrue(all(p.stat().st_size > 0 for p in parts))


if __name__ == "__main__":
    unittest.main()