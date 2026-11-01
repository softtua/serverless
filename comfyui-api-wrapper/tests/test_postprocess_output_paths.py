"""No-GPU regression for GPUHub AddImgWatermark history and normal outputs."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from workers.postprocess_worker import PostprocessWorker

class OutputPathTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.real = self.root / "data" / "ComfyUI" / "output"
        self.real.mkdir(parents=True)
        self.alias = self.root / "output"
        self.alias.symlink_to(self.real, target_is_directory=True)
        self.worker = PostprocessWorker.__new__(PostprocessWorker)
        self.worker.output_dir = self.alias

    def test_resolved_paths_and_boundaries(self):
        self.assertTrue(self.worker._is_output_path(str(self.real / "movie.mp4")))
        self.assertTrue(self.worker._is_output_path(str(self.alias / "movie.mp4")))
        for value in [str(self.real) + "-other/movie.mp4", "/opt/ComfyUI/output-evil/a.mp4", str(self.real / ".." / "outside.mp4"), "ordinary caption"]:
            self.assertFalse(self.worker._is_output_path(value), value)
        outside = self.root / "outside.mp4"
        outside.write_bytes(b"x")
        (self.real / "escape.mp4").symlink_to(outside)
        self.assertFalse(self.worker._is_output_path(str(self.real / "escape.mp4")))

    async def test_actual_gpu_history_shape_recovers_watermarked_video(self):
        source = self.real / "20261101183347.mp4"
        source.write_bytes(b"already rendered video")
        # Exact production output keys/types; only the private disk prefix changes.
        history = {"6d41dc56-a669-479c-beef-95d07512c3d1": {"outputs": {
            "20": {"gifs": [{"filename": "proxima_00001-audio.mp4", "subfolder": "", "type": "temp", "format": "video/h264-mp4"}]},
            "output:video": {"text": [str(source)]},
        }}}
        result = SimpleNamespace(comfyui_response=history, output=[])
        await self.worker.move_assets("request", result, False)
        self.assertEqual(len(result.output), 1)
        self.assertEqual(result.output[0]["type"], "video")
        self.assertEqual(result.output[0]["node_id"], "output:video")
        self.assertEqual(Path(result.output[0]["local_path"]).read_bytes(), b"already rendered video")
        self.assertTrue(source.is_symlink())

    async def test_images_dynamic_video_and_metadata_unchanged(self):
        for name in ["image.png", "dynamic.mp4"]:
            (self.real / name).write_bytes(b"fixture")
        result = SimpleNamespace(comfyui_response={"prompt": {"outputs": {
            "output:frames": {"text": ["243"]},
            "image-node": {"images": [{"filename": "image.png", "subfolder": "", "type": "output"}]},
            "output:video": {"videos": [{"filename": "dynamic.mp4", "type": "output", "subfolder": ""}]},
            "output:pose_frames": {"text": ["241"]},
            "caption": {"text": ["normal non-file caption"]},
        }}}, output=[])
        await self.worker.move_assets("mixed", result, False)
        self.assertEqual(len(result.output), 2)
        video = next(o for o in result.output if o["type"] == "video")
        self.assertEqual(video["frames"], "243")
        self.assertEqual(video["pose_frames"], "241")

if __name__ == "__main__":
    unittest.main()
