import unittest
import os
import tempfile
import shutil
from unittest import mock
from wubi.backends import backend
from wubi.backends.utils import registry
from wubi.backends.utils.utils import hash_password, unix_path
from version import application_name, version, revision
from wubi import application


class BackendTests(unittest.TestCase):

    def setUp(self):
        root_dir = os.getcwd()
        self.app = application.Wubi(application_name, version, str(revision), root_dir)
        self.back = backend.Backend(self.app)
        self.back.info.iso_extractor = os.path.join(root_dir, 'build', 'bin', '7z.exe')
        self.app.info.original_exe = os.path.join(root_dir, 'build', 'wubi.exe')
        self.temp_target_dir = tempfile.mkdtemp(prefix='wubi-test-')

        self.uninstall_keys = [
            ('HKEY_LOCAL_MACHINE', 'registry-key', 'UninstallString',
            '"%s" --uninstall' % os.path.join(self.temp_target_dir, 'uninstall-wubi.exe')),
            ('HKEY_LOCAL_MACHINE', 'registry-key', 'InstallationDir',
             self.temp_target_dir),
            ('HKEY_LOCAL_MACHINE', 'registry-key', 'DisplayName', 'Ubuntu'),
            ('HKEY_LOCAL_MACHINE', 'registry-key', 'DisplayIcon',
             os.path.join(root_dir, 'data', 'images', 'Wubi.ico')),
            ('HKEY_LOCAL_MACHINE', 'registry-key', 'DisplayVersion',
             self.back.info.version_revision),
            ('HKEY_LOCAL_MACHINE', 'registry-key', 'Publisher', 'Ubuntu'),
            ('HKEY_LOCAL_MACHINE', 'registry-key', 'URLInfoAbout',
             'https://www.ubuntu.com'),
            ('HKEY_LOCAL_MACHINE', 'registry-key', 'HelpLink',
             'https://www.ubuntu.com/support'),
        ]

        self._registry_patcher = mock.patch.object(registry, 'set_value')
        self.mock_set_value = self._registry_patcher.start()

    def tearDown(self):
        self._registry_patcher.stop()
        shutil.rmtree(self.temp_target_dir, ignore_errors=True)

    def test_uninstall_registry(self):
        self.back.info.target_dir = self.temp_target_dir
        self.back.info.registry_key = 'registry-key'

        mock_distro = mock.Mock()
        mock_distro.name = 'Ubuntu'
        mock_distro.version = '26.10'
        mock_distro.website = 'https://www.ubuntu.com'
        mock_distro.support = 'https://www.ubuntu.com/support'
        self.back.info.distro = mock_distro

        fake_exe = os.path.join(self.temp_target_dir, 'wubi.exe')
        open(fake_exe, 'wb').close()
        self.app.info.original_exe = fake_exe

        self.back.create_uninstaller(None)

        calls = [c[0] for c in self.mock_set_value.call_args_list]
        for key in self.uninstall_keys:
            self.assertIn(key, calls,
                'Expected registry key not set: %s' % str(key))
        for call in calls:
            self.assertIn(call, self.uninstall_keys,
                'Unexpected registry key set: %s' % str(call))

        uninstaller = os.path.join(self.temp_target_dir, 'uninstall-wubi.exe')
        self.assertTrue(os.path.exists(uninstaller),
            'Uninstaller binary not created.')

    def test_iso_file_order(self):
        expected = ['%02d' % x for x in range(1, 51)]
        self.assertEqual(expected,
            self.back.get_iso_file_names('tests/data/small.iso'))

    def test_source_id_pycdlib_failure(self):
        with mock.patch('pycdlib.PyCdlib', side_effect=Exception("no pycdlib")):
            source_id = self.back._get_source_id()
        self.assertEqual(source_id, 'ubuntu-desktop')

    def test_unknown_source_id(self):
        with mock.patch('pycdlib.PyCdlib', side_effect=Exception):
            source_id = self.back._get_source_id()
        self.assertEqual(source_id, 'ubuntu-desktop')

    def test_tasklist_iso_only(self):
        mock_distro = mock.Mock()
        mock_distro.name = 'ubuntu'
        mock_distro.diskimage = None

        self.back.info.distro = mock_distro
        self.back.info.target_drive = mock.Mock()
        self.back.info.target_drive.is_fat.return_value = False

        fake_iso = os.path.join(self.temp_target_dir, 'fake.iso')
        open(fake_iso, 'wb').close()
        self.back.info.iso_path = fake_iso
        self.back.info.iso_distro = mock_distro

        tasklist = self.back.get_installation_tasklist()
        self.assertIsNotNone(tasklist)
        self.assertTrue(tasklist.subtasks, 'Expected installation tasks to be created')

    def test_password_hash(self):
        from passlib.handlers.sha2_crypt import sha512_crypt
        hashed = hash_password('testpassword')
        self.assertTrue(hashed.startswith('$6$'),
            'Password hash should start with $6$')
        self.assertTrue(sha512_crypt.verify('testpassword', hashed))

    def test_efi_arch_amd64(self):
        self.back.info.arch = 'AMD64'
        arch = self.back.get_efi_arch(None, None)
        self.assertEqual(arch, 'x64')

    def test_efi_arch_arm64(self):
        self.back.info.arch = 'ARM64'
        arch = self.back.get_efi_arch(None, None)
        self.assertEqual(arch, 'arm64')

    def test_efi_arch_x86(self):
        self.back.info.arch = 'x86'
        arch = self.back.get_efi_arch(None, None)
        self.assertEqual(arch, 'ia32')

    def test_subiquity_autoinstall(self):
        import yaml
        mock_distro = mock.Mock()
        mock_distro.name = 'ubuntu'
        mock_distro.installer = 'subiquity'
        self.back.info.custom_install = self.temp_target_dir
        self.back.info.locale = 'fr_FR.UTF-8'
        self.back.info.keyboard_layout = 'fr'
        self.back.info.keyboard_variant = ''
        self.back.info.timezone = 'Europe/Paris'
        self.back.info.user_full_name = 'Test User'
        self.back.info.hostname = 'test-host'
        self.back.info.host_username = 'testuser'
        self.back.info.password = 'testpassword'
        self.back.info.iso_path = '/fake/ubuntu.iso'
        self.back.info.distro = mock_distro
        self.back.info.disks_dir = os.path.join(self.temp_target_dir, 'disks')
        self.back.info.root_size_mb = 8000
        self.back.info.home_size_mb = 0
        self.back.info.usr_size_mb = 4000
        self.back.info.swap_size_mb = 256

        with mock.patch.object(self.back, '_get_source_id', return_value='ubuntu-desktop'):
            self.back.create_preseed()

        yaml_path = os.path.join(self.temp_target_dir, 'autoinstall', 'autoinstall.yaml')
        user_data_path = os.path.join(self.temp_target_dir, 'autoinstall', 'user-data')
        meta_data_path = os.path.join(self.temp_target_dir, 'autoinstall', 'meta-data')
        self.assertTrue(os.path.exists(yaml_path), 'autoinstall.yaml not created')
        self.assertTrue(os.path.exists(user_data_path), 'NoCloud user-data not created')
        self.assertTrue(os.path.exists(meta_data_path), 'NoCloud meta-data not created')

        with open(yaml_path, 'r', encoding='utf-8') as f:
            content = yaml.safe_load(f)

        ai = content['autoinstall']
        self.assertEqual(ai['locale'], 'fr_FR.UTF-8')
        self.assertEqual(ai['keyboard']['layout'], 'fr')
        self.assertEqual(ai['keyboard']['variant'], '')
        self.assertEqual(ai['updates'], 'security')
        self.assertNotIn('storage', ai)
        self.assertIn('storage', ai['interactive-sections'])
        self.assertEqual(ai['identity']['username'], 'testuser')
        self.assertEqual(ai['source']['id'], 'ubuntu-desktop')
        self.assertTrue(ai['identity']['password'].startswith('$6$'))
        disk_command = ai['early-commands'][0]
        self.assertEqual(disk_command[0:2], [
            '/bin/sh',
            '/isodevice' + unix_path(self.temp_target_dir) + '/hooks/prepare-disks.sh',
        ])
        self.assertEqual(disk_command[2:], [
            '/isodevice' + unix_path(self.back.info.disks_dir) + '/root.disk',
            '/isodevice' + unix_path(self.back.info.disks_dir) + '/usr.disk',
            '/isodevice' + unix_path(self.back.info.disks_dir) + '/swap.disk',
        ])
        late = ai['late-commands'][0]
        self.assertEqual(late[0], '/bin/sh')
        self.assertTrue(late[1].startswith('/isodevice/'))
        self.assertNotIn('$(', late[1])
        self.assertEqual(late[2], '/isodevice' + unix_path(self.temp_target_dir))

    def test_autoinstall_yaml_escaping(self):
        import yaml
        mock_distro = mock.Mock()
        mock_distro.name = 'Ubuntu'
        mock_distro.installer = 'subiquity'
        self.back.info.custom_install = self.temp_target_dir
        self.back.info.locale = 'en_US.UTF-8'
        self.back.info.keyboard_layout = 'us'
        self.back.info.keyboard_variant = ''
        self.back.info.timezone = 'UTC'
        self.back.info.user_full_name = 'Jane: "O\'Connor" #1'
        self.back.info.hostname = 'test-host'
        self.back.info.host_username = 'jane'
        self.back.info.password = 'p@ss:word"1'
        self.back.info.iso_path = '/fake/ubuntu.iso'
        self.back.info.distro = mock_distro

        with mock.patch.object(self.back, '_get_source_id', return_value='ubuntu-desktop'):
            self.back.create_preseed()

        with open(os.path.join(self.temp_target_dir, 'autoinstall', 'user-data'), 'r', encoding='utf-8') as f:
            ai = yaml.safe_load(f)['autoinstall']
        self.assertEqual(ai['identity']['realname'], 'Jane: "O\'Connor" #1')
        self.assertEqual(ai['keyboard']['variant'], '')

    def test_autoinstall_placeholders(self):
        import yaml

        self.back.info.custom_install = self.temp_target_dir
        self.back.info.distro = mock.Mock(name='Ubuntu')
        self.back.info.user_full_name = 'Élodie $(username) $(locale) "雪" \\'
        self.back.info.username = 'elodie'
        self.back.info.hostname = 'test-host'
        self.back.info.locale = 'fr_FR.UTF-8'
        self.back.info.keyboard_layout = 'fr'
        self.back.info.keyboard_variant = ''
        self.back.info.timezone = 'Europe/Paris'
        self.back.info.password = 'test'
        template = (
            '#cloud-config\n'
            'name: $(realname)\n'
            'again: $(realname)\n'
            'variant: $(keyboard_variant)\n'
            'unknown: "$(unknown)"\n'
            'path: "/isodevice$(custom_installation_dir)"\n'
        )
        with mock.patch('wubi.backends.mixins.preseed.read_file', return_value=template), \
             mock.patch('wubi.backends.mixins.preseed.hash_password', return_value='hash'), \
             mock.patch.object(self.back, '_get_source_id', return_value='ubuntu-desktop'):
            self.back.create_preseed()

        with open(os.path.join(self.temp_target_dir, 'autoinstall', 'user-data'),
                  encoding='utf-8') as f:
            data = yaml.safe_load(f)
        self.assertEqual(data['name'], self.back.info.user_full_name)
        self.assertEqual(data['again'], self.back.info.user_full_name)
        self.assertEqual(data['variant'], '')
        self.assertEqual(data['unknown'], '$(unknown)')
        self.assertEqual(data['path'], '/isodevice' + unix_path(self.temp_target_dir))

    def test_grub_isodevice_seed(self):
        mock_distro = mock.Mock()
        mock_distro.installer = 'subiquity'
        self.back.info.distro = mock_distro
        self.back.info.install_boot_dir = os.path.join(self.temp_target_dir, 'install', 'boot')
        self.back.info.custom_install = os.path.join(self.temp_target_dir, 'install', 'custom-installation')
        self.back.info.iso_path = os.path.join(self.temp_target_dir, 'ubuntu.iso')
        self.back.info.kernel = os.path.join(self.temp_target_dir, 'install', 'boot', 'vmlinuz')
        self.back.info.initrd = os.path.join(self.temp_target_dir, 'install', 'boot', 'initrd')
        self.back.info.keyboard_layout = 'fr'
        self.back.info.keyboard_variant = ''
        self.back.info.locale = 'fr_FR.UTF-8'
        self.back.info.accessibility = ''

        os.makedirs(os.path.join(self.back.info.install_boot_dir, 'grub'), exist_ok=True)
        self.back.modify_grub_configuration()

        grub_cfg = os.path.join(self.back.info.install_boot_dir, 'grub', 'grub.cfg')
        self.assertTrue(os.path.exists(grub_cfg))
        with open(grub_cfg, 'r') as f:
            content = f.read()

        self.assertIn('ds=nocloud\\;s=file:///isodevice/', content)
        self.assertIn('/autoinstall/', content)
        self.assertNotIn('$(custom_installation_dir)', content)

    def test_france_timezone(self):
        self.back.info.country = 33  # France
        self.back.info.gmt = 1
        self.assertEqual(self.back.get_timezone(), 'Europe/Paris')

    def test_flavor_installer_type(self):
        self.back.info.distro = None
        for name, expected in [
            ('Ubuntu', 'subiquity'),
            ('Edubuntu', 'subiquity'),
            ('Xubuntu', 'subiquity'),
            ('Ubuntu Studio', 'subiquity'),
            ('Kubuntu', 'calamares'),
            ('Lubuntu', 'calamares'),
        ]:
            with self.subTest(name=name):
                self.back.info.distro_name = name
                self.assertEqual(self.back.get_installer_type(), expected)

    def test_copy_iso_source(self):
        install_dir = os.path.join(self.temp_target_dir, 'install')
        os.makedirs(install_dir)
        self.back.info.install_dir = install_dir
        src = os.path.join(install_dir, 'ubuntu.iso')
        with open(src, 'wb') as f:
            f.write(b'ISO')
        with mock.patch.object(self.back, 'check_iso', return_value=True):
            self.assertTrue(self.back.copy_iso(src, None))
        with open(src, 'rb') as f:
            self.assertEqual(f.read(), b'ISO')

    def test_cd_iso_copy(self):
        src_dir = os.path.join(self.temp_target_dir, 'cd')
        install_dir = os.path.join(self.temp_target_dir, 'install')
        os.makedirs(src_dir)
        os.makedirs(install_dir)
        src = os.path.join(src_dir, 'ubuntu.iso')
        with open(src, 'wb') as f:
            f.write(b'CDDATA')
        self.back.iso_path = src
        self.back.info.install_dir = install_dir
        with mock.patch.object(self.back, 'check_iso', return_value=True):
            self.assertTrue(self.back.use_cd(None))
        with open(src, 'rb') as f:
            self.assertEqual(f.read(), b'CDDATA')
        with open(self.back.info.iso_path, 'rb') as f:
            self.assertEqual(f.read(), b'CDDATA')

    def test_iso_verifier_rejects(self):
        import hashlib
        from wubi.backends.utils import iso_verifier
        iso_path = os.path.join(self.temp_target_dir, 'ubuntu.iso')
        with open(iso_path, 'wb') as f:
            f.write(b'data')
        digest = hashlib.sha256(b'data').hexdigest()
        sums = f'{digest} *ubuntu.iso\n'

        rejected = (
            ('missing checksum', 'deadbeef *other.iso\n', b'sig', True),
            ('bad signature', sums, b'sig', False),
            ('missing result', sums, b'sig', None),
            ('download failure', sums, RuntimeError('404'), True),
            ('verification exception', sums, b'sig', RuntimeError('boom')),
        )
        with self.assertLogs('iso_verifier', level='WARNING'):
            for label, checksum_list, signature, gpg_result in rejected:
                with self.subTest(label=label):
                    if isinstance(signature, BaseException):
                        with mock.patch.object(iso_verifier, 'fetch_text', return_value=checksum_list), \
                             mock.patch.object(iso_verifier, 'fetch_binary', side_effect=signature):
                            self.assertFalse(iso_verifier.verify_iso(
                                'https://example.invalid', iso_path, self.temp_target_dir))
                    elif isinstance(gpg_result, BaseException):
                        with mock.patch.object(iso_verifier, 'fetch_text', return_value=checksum_list), \
                             mock.patch.object(iso_verifier, 'fetch_binary', return_value=signature), \
                             mock.patch.object(iso_verifier, 'verify_gpg', side_effect=gpg_result):
                            self.assertFalse(iso_verifier.verify_iso(
                                'https://example.invalid', iso_path, self.temp_target_dir))
                    else:
                        with mock.patch.object(iso_verifier, 'fetch_text', return_value=checksum_list), \
                             mock.patch.object(iso_verifier, 'fetch_binary', return_value=signature), \
                             mock.patch.object(iso_verifier, 'verify_gpg', return_value=gpg_result):
                            self.assertFalse(iso_verifier.verify_iso(
                                'https://example.invalid', iso_path, self.temp_target_dir))

    def test_iso_verifier_accepts(self):
        import hashlib
        from wubi.backends.utils import iso_verifier
        iso_path = os.path.join(self.temp_target_dir, 'ubuntu.iso')
        with open(iso_path, 'wb') as f:
            f.write(b'data')
        digest = hashlib.sha256(b'data').hexdigest()
        sums = f'{digest} *ubuntu.iso\n'

        with mock.patch.object(iso_verifier, 'fetch_text', return_value=sums), \
             mock.patch.object(iso_verifier, 'fetch_binary', return_value=b'sig'), \
             mock.patch.object(iso_verifier, 'verify_gpg', return_value=True):
            self.assertTrue(iso_verifier.verify_iso(
                'https://example.invalid', iso_path, self.temp_target_dir))

        with mock.patch.object(iso_verifier, 'fetch_text', return_value=sums), \
             mock.patch.object(iso_verifier, 'fetch_binary') as mock_bin:
            self.assertTrue(iso_verifier.verify_iso('https://example.invalid', iso_path, self.temp_target_dir, skip_gpg=True))
            mock_bin.assert_not_called()

    def test_cross_volume_isodevice(self):
        mock_distro = mock.Mock()
        mock_distro.installer = 'subiquity'
        self.back.info.distro = mock_distro
        self.back.info.install_boot_dir = os.path.join(self.temp_target_dir, 'install', 'boot')
        self.back.info.custom_install = 'C:\\ubuntu\\install\\custom-installation'
        self.back.info.iso_path = 'D:\\ubuntu.iso'
        self.back.info.kernel = 'C:\\ubuntu\\install\\boot\\vmlinuz'
        self.back.info.initrd = 'C:\\ubuntu\\install\\boot\\initrd'
        with self.assertRaises(ValueError):
            self.back.modify_grub_configuration()

    def test_nuitka_efi_packaging(self):
        with open('tools/nuitka_build.py', 'r', encoding='utf-8') as f:
            nuitka_cfg = f.read()
        self.assertIn('os.path.join(ROOT, "build", "winboot")', nuitka_cfg)
        self.assertIn('--include-data-dir={WINBOOT}=winboot', nuitka_cfg)
        for rel in ('EFI/shimx64.efi', 'EFI/grubx64.efi', 'wubildr.cfg'):
            with self.subTest(rel=rel):
                self.assertTrue(os.path.isfile(os.path.join('build', 'winboot', rel)))

    def test_efi_setup_guards(self):
        fake_esp = os.path.join(self.temp_target_dir, 'esp')
        self.back.info.target_dir = 'C:\\ubuntu'
        self.back.info.root_dir = self.temp_target_dir
        self.back.info.arch = 'ARM64'
        with mock.patch.object(self.back, '_get_or_mount_esp', return_value=(fake_esp, False)), \
             mock.patch('subprocess.run') as mock_run:
            with self.assertRaises(NotImplementedError):
                self.back.modify_EFI_folder(None, 'bcdedit.exe')
            mock_run.assert_not_called()

        self.back.info.arch = 'AMD64'
        with mock.patch.object(self.back, '_get_or_mount_esp', return_value=(fake_esp, False)), \
             mock.patch('subprocess.run') as mock_run:
            with self.assertRaises(FileNotFoundError):
                self.back.modify_EFI_folder(None, 'bcdedit.exe')
            mock_run.assert_not_called()

    def test_signed_checksum_tampering(self):
        import warnings
        import pgpy
        from pgpy.constants import (CompressionAlgorithm, HashAlgorithm, KeyFlags,
                                    PubKeyAlgorithm, SymmetricKeyAlgorithm)
        from wubi.backends.utils import iso_verifier

        with warnings.catch_warnings():
            warnings.filterwarnings(
                'ignore',
                message='TODO:',
                category=UserWarning,
                module=r'pgpy',
            )
            key = pgpy.PGPKey.new(PubKeyAlgorithm.RSAEncryptOrSign, 2048)
            key.add_uid(
                pgpy.PGPUID.new('test'),
                usage={KeyFlags.Sign},
                hashes=[HashAlgorithm.SHA256],
                ciphers=[SymmetricKeyAlgorithm.AES256],
                compression=[CompressionAlgorithm.ZLIB],
            )
            message = b'checksum list\n'
            signature = key.sign(message, detached=True)

            signature_path = os.path.join(self.temp_target_dir, 'SHA256SUMS.gpg')
            message_path = os.path.join(self.temp_target_dir, 'SHA256SUMS')
            keys_path = os.path.join(self.temp_target_dir, 'trustedkeys.gpg')
            with open(signature_path, 'wb') as f:
                f.write(bytes(signature))
            with open(message_path, 'wb') as f:
                f.write(message)
            public_key = key.pubkey
            assert public_key is not None
            with open(keys_path, 'wb') as f:
                f.write(bytes(public_key))

            self.assertTrue(iso_verifier.verify_gpg(signature_path, message_path, keys_path))
            with open(message_path, 'wb') as f:
                f.write(b'tampered checksum list\n')
            with self.assertLogs('iso_verifier', level='WARNING') as logs:
                self.assertFalse(iso_verifier.verify_gpg(signature_path, message_path, keys_path))
            self.assertIn('verification failed for trusted signer', logs.output[0])

    def test_empty_efi_target(self):
        self.back.info.previous_target_dir = 'C:\\'
        with mock.patch.object(self.back, '_get_or_mount_esp', return_value=('Z:', False)), \
             mock.patch('shutil.rmtree') as mock_rmtree:
            with self.assertLogs('Backend.bootloader', level='WARNING'):
                self.back.undo_EFI_folder()
            mock_rmtree.assert_not_called()

    def test_find_line_without_newline(self):
        from wubi.backends.utils.utils import find_line_in_file, write_file
        p = os.path.join(self.temp_target_dir, 'sums.txt')
        write_file(p, 'abc123 *./casper/vmlinuz')
        self.assertEqual(find_line_in_file(p, './casper/vmlinuz', endswith=True), 'abc123 *./casper/vmlinuz')

    def test_failure_hook_repr(self):
        self.back.info.target_dir = self.temp_target_dir
        self.back.info.install_dir = os.path.join(self.temp_target_dir, 'install')
        self.back.info.icon = os.path.join(self.temp_target_dir, 'Edubuntu.ico')
        mock_distro = mock.Mock()
        mock_distro.name = 'Edubuntu'  # tests Wubi.ico fallback too
        self.back.info.distro = mock_distro
        os.makedirs(self.back.info.install_dir, exist_ok=True)
        self.back.copy_installation_files()
        hook = os.path.join(self.back.info.custom_install, 'hooks', 'failure-command.sh')
        with open(hook, 'r', encoding='utf-8') as f:
            content = f.read()
        self.assertNotIn('msg="b\'', content)
        self.assertTrue(os.path.isfile(self.back.info.icon))

    def test_tkinter_pages_import(self):
        import importlib
        for mod in (
            'wubi.frontends.tkinter.frontend',
            'wubi.frontends.tkinter.installation_page',
            'wubi.frontends.tkinter.progress_page',
            'wubi.frontends.tkinter.cd_menu_page',
        ):
            importlib.import_module(mod)

    def test_installer_selection(self):
        distros = {d.name: d for d in self.back.get_distros()}
        for name in ('Ubuntu', 'Edubuntu', 'Xubuntu', 'Ubuntu Cinnamon',
                     'Ubuntu Budgie', 'Ubuntu Studio', 'Ubuntu MATE', 'Ubuntu Kylin'):
            self.assertEqual(distros[name].installer, 'subiquity', name)
        for name in ('Kubuntu', 'Lubuntu'):
            self.assertEqual(distros[name].installer, 'calamares', name)


if __name__ == '__main__':
    unittest.main()
