# SPDX-License-Identifier: Apache-2.0
"""Keep Malmo's configuration and optional sensor drivers isolated."""
import argparse
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_kernel import Build
from modules import malmo


class MalmoBuildTest(unittest.TestCase):
    def build(self, board):
        args = argparse.Namespace(board=board, workspace=Path('/workspace'),
                                  jobs=8, llvm=Path('/llvm'), out=Path('/existing/out'),
                                  prebuilt=None, android_tree=None)
        b = Build(args)
        b.run, b.make, b.collect = Mock(), Mock(), Mock()
        return b

    def test_legacy_configuration_is_preserved(self):
        for board in ('FOGOS', 'RHODEP', 'BANGKK'):
            with self.subTest(board=board):
                b = self.build(board)
                b.configure_and_build_kernel()
                self.assertTrue(str(b.run.call_args.args[0][-1]).endswith('moto-blair-fogos.config'))
                self.assertIn('vendor/qcom/blair-moto-fogos-base.dtb', b.make.call_args.args)
                self.assertEqual(b.out, Path('/existing/out'))

    def test_malmo_uses_its_own_configuration_and_dt(self):
        b = self.build('MALMO')
        b.configure_and_build_kernel()
        self.assertTrue(str(b.run.call_args.args[0][-1]).endswith('moto-blair-malmo.config'))
        self.assertIn('vendor/qcom/blair-malmo-base.dtb', b.make.call_args.args)
        self.assertNotIn('vendor/qcom/blair-moto-fogos-base.dtb', b.make.call_args.args)

    def test_native_audio_and_both_optical_drivers_are_built(self):
        b = self.build('MALMO')
        b.module = Mock()
        malmo(b, '/common/Module.symvers', Path('/top'))
        calls = {str(c.args[0].relative_to(b.tech)): c.kwargs for c in b.module.call_args_list}
        self.assertIn('audio', calls)
        self.assertEqual(calls['audio']['CONFIG_ARCH_BLAIR'], 'y')
        self.assertEqual(calls['audio']['CONFIG_MALMO_MIC_20K'], 'y')
        self.assertIn('-DCONFIG_MALMO_MIC_20K=1', calls['audio']['flags'])
        for sensor in ('goodix_fod_mmi', 'anc_fps_mmi'):
            path = 'motorola-kernel-modules/drivers/input/misc/' + sensor
            self.assertEqual(calls[path]['CONFIG_MMI_RELAY'], 'y')
        self.assertIn('motorola-kernel-modules/drivers/input/touchscreen/focaltech_touch_v3_4', calls)
        self.assertIn('motorola-kernel-modules/drivers/watchdogtest', calls)
        self.assertNotIn('motorola-kernel-modules/drivers/moto_sched', calls)

    def test_sensor_modules_are_packaged_without_preloading(self):
        profile_dir = Path(__file__).resolve().parents[1] / 'profiles/MALMO'
        profile = json.loads((profile_dir / 'profile.json').read_text())
        sensors = {'goodix_fod_mmi.ko', 'anc_fps_mmi.ko'}
        self.assertEqual(set(profile['modules_optional']), sensors)
        for name in ('modules.load.vendor', 'modules.load.recovery'):
            modules = (profile_dir / name).read_text().splitlines()
            self.assertEqual(len(modules), len(set(modules)))
            self.assertFalse(sensors.intersection(modules))

    def test_malmo_inherits_the_common_scheduler(self):
        root = Path(__file__).resolve().parents[2]
        config = root / 'development/kernel/arch/arm64/configs'
        shared = (config / 'vendor/blair_GKI.config').read_text()
        malmo = (config / 'vendor/ext_config/moto-blair-malmo.config').read_text()
        self.assertIn('# CONFIG_SCHED_WALT is not set', shared)
        self.assertIn('CONFIG_SCHED_CASS=y', shared)
        self.assertFalse(any(line.startswith('CONFIG_SCHED_') for line in malmo.splitlines()))
        profile = root / 'build/profiles/MALMO'
        for name in ('modules.load.vendor', 'modules.load.recovery'):
            modules = (profile / name).read_text().splitlines()
            self.assertFalse({'sched-walt.ko', 'moto_sched.ko', 'moto_binder.ko'}.intersection(modules))


if __name__ == '__main__':
    unittest.main()
