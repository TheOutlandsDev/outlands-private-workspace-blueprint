#!/usr/bin/env python3
"""Read-only bounded screening of this guide checkout; no services or network."""
import hashlib
import ipaddress
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MAX_FILES = 1068
MAX_TOTAL_BYTES = 8_600_000
ALLOWED_EMAIL_DOMAINS = {'example.com', 'example.invalid', 'example.org'}
# Visually reviewed fictional fixture captures and original blueprint artwork.
# Any changed/new image requires a fresh review; arbitrary binaries stay blocked.
REVIEWED_PUBLIC_IMAGES = {
    'assets/workload-engineering-lifecycle-branded.jpg': '3c40260baea9a8e54d7ae0ad07d279ca342d13f7caf22e9857b3dfff3c0b11b1',
    'assets/production-planning-report-handoff-branded.jpg': 'c0dee4f6ee7e1e86f9b17a9105384928a2aaf3800a29b493803ceabcfdb04150',
    'assets/service-reliability-incident-workbench-branded.jpg': '9d9a444cc84c59a5f965445fe27370cb462d12cec5e51e44681b5829a7c05c41',
    'assets/backup-recovery-workbench-branded.jpg': 'da91fd4441bc45024f75a4cbd2ca7f860cb0c3ac92c764da49be3e51896d1692',
    'assets/process-performance-cycle-time-branded.jpg': '8aa7a59be731c6138ea7137633427028234ef2116f4d6975f66fcbdfb47ee6ee',
    'assets/inventory-reorder-planning-branded.jpg': '67cb7ef97daebacd525fe6781f7500e3380e66a7d56fbae87720bda92e3ce8cf',
    'assets/import-migration-workbench-branded.jpg': 'e0e035b00ad73e03b82ed28ddf1c79eaff0bc479382a73dc5d84f808ebd639cc',
    'assets/sql-report-workbench-branded.jpg': 'b646975f64dc7b2bf552ed6926e0cb41546d53d5ba6b154c0cc9e62d14aea821',
    'assets/release-update-workbench-branded.jpg': 'd755724ecdb246b24700526fdd906fc233425fe9ecf6b2895965c73d8a435576',
    'assets/document-template-workbench-branded.jpg': 'bc2c7fc99a001b72d260a41390ffc4665dccb039402bac5caada78c722f0fa17',
    'assets/forecast-baseline-comparison-branded.jpg': '9c448db7a5ac3938281efb78b909e4d4438875fdc779d15143349e05ee369930',
    'assets/verified-transfers-results-branded.jpg': '99bbdae7448242a984bdadf2001a412396f3d451eea2aa88fda9cfdc5d6561d8',
    'assets/telemetry-chart-mixed-readings-branded.jpg': '52299c2261919c26e74dfc208da475ed7d08de357adc2e36fb1f00475b40e888',
    'assets/test-evidence-results-branded.jpg': '6071e2d469d037af591f1d7e131bb776ba9f99f1423029ee81fd7fcfaaaed5c2',
    'assets/operations-analytics-dispatch-branded.jpg': '17776111e24bde8617b7c1d30a870d1d469e5ae8b90dcafba9700674a9d56e09',
    'assets/program-data-hub-calibration-branded.jpg': '1b32384f79ef4d51011f252996d230cd5d6aec6f10a7563d966640ae0a9c6653',
    'assets/game-server-checkpoint-37-to-42-branded.jpg': 'f3f1b7f3ceddcb5aa5541654245b3d840c952f9ca458012bb975149bfab1e4aa',
    'assets/order-revision-50-to-60-branded.jpg': '7ca7db5f340ebe43ab4beb07eb016f17e8863cd31c0fec89d3bcb6336d39ba97',
    'assets/system-atlas-generation-42-branded.jpg': '0c47ee67ffd6aadd570a711fc4e66d6e306c991e2d5b73500d12dd9f00a238d9',
    'assets/node-command-low-disk-branded.jpg': '49a0c301bbc4bd714ebd3a7defd3bbac7f82c8507b5d5248592ffdd6bbffedbf',
    'assets/identity-administration-revoked-branded.jpg': '1f14129a3499bdf5c25a42e33690ab1ed6278e05c084c6e7d1c4465b13c9b269',
    'assets/account-portal-paper-finch-branded.jpg': 'b265af626f3c64a76457ca6b25f5db575bab33fbff17e736041addcfb644aac6',
    'assets/homepage-directory-branded.jpg': '42b3d1ae4989b733e16185e267767e72f9c4294342f70e963679d0df73cdfe00',
    'assets/out-engineering-stale-branded.jpg': '3baf0af0c1b4831ab3973df6bfef87df95887a24eb97b7eedf3eba69e29f1365',
    'assets/mobile-command-sorrel-branded.jpg': 'd0ee9622efe4a016e4e6526c76433960729950aa911961d5ca1c61143369d35b',
    'assets/hosted-systems-blocked-branded.jpg': '25d3499c91e583e5f811196d56387bbeb54bbc41c46e26ac9ac1cb6394ec2411',
    'assets/resource-capacity-branded.jpg': '67524171cab7050ebab05510568305f5be6f218e6645a732bcaea8c2afadde6e',
    'assets/compute-pool-branded.jpg': 'ce8f91cccfce88699e949c0b180cff047acc8a3a6adf7567c40d4d7e3289d32e',
    'assets/incident-triage-branded.jpg': '9870602331516676849f20ff8e0537a72530ee26493fe08ddb7d71537ea3c7a4',
    'assets/fleet-inventory-branded.jpg': '9b3a3396a103bf752d66e856a6168f8dc1f55ff389251e9c7c0ccccd2df6ef8c',
    'assets/daily-cockpit-0810.jpg': '7d89a4d71ab3afcc718c86c79d4eade5ebd0a466318cf8773905aad497baf375',
    'assets/storage-recovery-copper-orchard.jpg': 'd66f5d6b39c69391622b1229f14e74a37378ac7723765778736bc390237977b8',
    'assets/coding-jobs-copper-finch.jpg': '152ec62307264a5ac4962f0ce16e59c35b555e92fa246da4bdd8f693041264fd',
    'assets/open-webui-seeded-workbench.jpg': 'a0f37f606e3af9cc1f5d7e1108cb4e7270749c547e00ebc440499aba4d15c437',
    'assets/outlands-beyond-the-wall-banner.jpg': 'd9ab08f1ac34e5fa1063368554c0295dfc5cf9b659e1fdc9bfc051d7591155ed', 'assets/ai-workbench-demo.jpg': '141f70171f442482b1b7c00a9e1f8e7179c71786ba099b85f9d6ccd656de43d1', 'assets/alertmanager-demo.jpg': 'cd815e308f5a03b0eaec8cf59738b99fa52b209b07f9ad6d941b2787fb5afb75', 'assets/cadvisor-demo.jpg': 'e5daedf21f0221bc74dd7e6e1b2c0bf3c9c99c7af826c25f69f03ec3df854cb1', 'assets/dockhand-demo-desktop.jpg': 'b9f9ac0cb9d163d5ab04b37e5856a362a6778fda78457a2a04646eb7015a17f2', 'assets/dockhand-demo-portrait.jpg': 'cd6ba476237dc009b45997f7e701e6a0cdd48a9b27d8bf4b0dfaec3633a52535', 'assets/fleet-demo.jpg': '286d7bfb79530385716575a7c3a65043ec0386ab34d8a4b5aaea87b4d31dcbb6', 'assets/game-connections-demo.jpg': 'be0c329396657e71ed07cc0b5514055ff1bea650f017167faa86d78633362abc', 'assets/git-manager-demo.jpg': '8ca3fe58539e73a2f3af52aec6f02df80d5b75457deec6c69d15c46a9d3f896f', 'assets/grafana-demo.jpg': 'c17fd6f792810c224daf794f28c4f480883668911f33e42500bdec87422f6e50', 'assets/homepage-demo.jpg': '11aac8641d24b36448560eba6447ad3925618a197abf7db63acfc26c9a60ee15', 'assets/identity-demo.jpg': '77c89434a40723cb1821854d44853137dfc79418b869fb026f4fa70f49fd3a83', 'assets/learning-demo.jpg': 'e6d54c22b12e0b8b1fb84e0693f50e0dcfab0152e39b60543798705444cc6b91', 'assets/local-tools-demo.jpg': 'f42876c1698129aad4d8c7ff21465ec777234b9304f052921e4b97f2a7633907', 'assets/portals-demo.jpg': '630be7f0b473d73e19123700a8add164a712ddd7c5f16ce4552a2ba57c6173ee', 'assets/prometheus-demo.jpg': '4b3149c1f9842af50ce3fc26fb10211ac21db9fcd2e3ad36bc8e03b54cdb9454'}


def main():
    findings = []
    total = 0
    count = 0
    for path in sorted(ROOT.rglob('*')):
        relative = path.relative_to(ROOT)
        if '.git' in relative.parts or '__pycache__' in relative.parts:
            continue
        if path.is_symlink():
            findings.append({'file': str(relative), 'check': 'symlink'})
            continue
        if not path.is_file():
            continue
        count += 1
        size = path.stat().st_size
        total += size
        if count > MAX_FILES or total > MAX_TOTAL_BYTES or size > 2_000_000:
            findings.append({'check': 'bounded_source_limit'})
            break
        if ((path.name.startswith('.env') and path.name != '.env.example')
                or '.secrets' in relative.parts
                or path.suffix.lower() in ('.key', '.pem', '.db', '.sqlite', '.sqlite3')):
            findings.append({'file': str(relative), 'check': 'private_file_type'})
        if relative.as_posix() in REVIEWED_PUBLIC_IMAGES:
            data = path.read_bytes()
            if (not data.startswith(b'\xff\xd8\xff') or not data.endswith(b'\xff\xd9')
                    or hashlib.sha256(data).hexdigest() != REVIEWED_PUBLIC_IMAGES[relative.as_posix()]):
                findings.append({'file': str(relative), 'check': 'reviewed_public_image_changed'})
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except UnicodeError:
            findings.append({'file': str(relative), 'check': 'unreviewed_binary'})
            continue
        patterns = {
            'private_home_or_service_path': r'/(?:home|srv)/[A-Za-z0-9_-]+',
            'private_tailnet_fingerprint': r'\btail[a-f0-9]{6}\.ts\.net\b',
            'private_key_header': r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
            'github_token_shape': r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b',
            'cloud_key_shape': r'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
        }
        for check, pattern in patterns.items():
            if re.search(pattern, text):
                findings.append({'file': str(relative), 'check': check})
        for address in re.findall(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', text):
            try:
                ip = ipaddress.ip_address(address)
            except ValueError:
                continue
            if any(ip in ipaddress.ip_network((base, width)) for base, width in
                   ((0x0A000000, 8), (0xAC100000, 12),
                    (0xC0A80000, 16), (0x64400000, 10))):
                findings.append({'file': str(relative), 'check': 'private_network_address'})
        for email in re.findall(r'\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b', text):
            if email not in ALLOWED_EMAIL_DOMAINS:
                findings.append({'file': str(relative), 'check': 'nonexample_email'})
        if path.suffix.lower() == '.md':
            for target in re.findall(r'\]\(([^)\s]+)(?:\s+[^)]*)?\)', text):
                if target.startswith(('https://', 'http://', '#', 'mailto:')):
                    continue
                destination = (path.parent / target.split('#', 1)[0]).resolve()
                if not destination.is_relative_to(ROOT) or not destination.exists():
                    findings.append({'file': str(relative), 'check': 'local_link'})
    compose = (ROOT / 'examples/homepage/compose.yaml').read_text()
    if '127.0.0.1:3000:3000' not in compose or 'docker.sock' in compose:
        findings.append({'check': 'homepage_loopback_and_no_socket'})
    if '${HOMEPAGE_IMAGE:?' not in compose:
        findings.append({'check': 'explicit_image_selection'})
    print(json.dumps({'result': 'PASS' if not findings else 'REVIEW',
                      'files_checked': count, 'bytes_checked': total,
                      'findings': findings, 'services_started': 0,
                      'network_requests': 0}, sort_keys=True))
    return 0 if not findings else 1


if __name__ == '__main__':
    sys.exit(main())
