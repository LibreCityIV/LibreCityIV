import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "android/src/iv/librecity"


class HandoffTests(unittest.TestCase):
    def test_package_scope(self):
        manifest = ET.parse(ROOT / "android/AndroidManifest.xml")
        name = "{http://schemas.android.com/apk/res/android}name"
        packages = {p.get(name) for p in manifest.findall("./queries/package")}
        self.assertIn("com.winlator.vanilla", packages)
        for package in packages:
            self.assertIn('"' + package + '"', (JAVA / "Winlator.java").read_text())
        permissions = {item.get(name) for item in manifest.findall("./uses-permission")}
        self.assertEqual(permissions, {"android.permission." + p for p in (
            "INTERNET", "REQUEST_DELETE_PACKAGES", "REQUEST_INSTALL_PACKAGES")})
        self.assertEqual(manifest.find("./application/receiver").get(
            "{http://schemas.android.com/apk/res/android}exported"), "false")

    def test_apk_pin_and_phone_link(self):
        source = (JAVA / "WinlatorInstaller.java").read_text()
        self.assertIn("https://github.com/StevenMXZ/Winlator-Ludashi/releases/download/v5-0-h/bionic-vanilla.apk", source)
        self.assertRegex(source, r'SHA256="[0-9a-f]{64}"')
        self.assertIn('USER_ACTION_REQUIRED', source)
        ui = (ROOT / 'site/index.html').read_text()
        apk = re.search(r'\[Android\]\((https://[^)]+\.apk)\)', (ROOT/'README.md').read_text())[1]
        self.assertIn('id="androidLink" href="' + apk + '"', ui)
        self.assertIn('data:image/png;base64,', ui)
        self.assertNotIn('/*WINLATOR*/', ui)

    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "requires JDK")
    def test_shortcut_contract(self):
        with tempfile.TemporaryDirectory() as output:
            subprocess.run(["javac", "-encoding", "UTF-8", "-d", output,
                            JAVA / "LaunchSpec.java", ROOT / "tests/java/iv/librecity/LaunchTest.java"], check=True)
            subprocess.run(["java", "-cp", output, "iv.librecity.LaunchTest"], check=True)
