import base64
import os
import unittest
import uuid

import yaml

from network import compile_config, verify, HYBRID


class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.node = {'name': 'fixture', 'type': 'vless', 'server': 'example.invalid', 'port': 443,
                     'network': 'tcp', 'tls': True, 'udp': True, 'flow': 'xtls-rprx-vision',
                     'servername': 'example.invalid', 'uuid': str(uuid.uuid4()),
                     'client-fingerprint': 'chrome', 'reality-opts': {'short-id': '00001234',
                     'public-key': base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('='), HYBRID: True}}

    def test_shapes(self):
        for shape in (self.node, [self.node], {'proxies': [self.node]}):
            raw = yaml.safe_dump(shape).replace("'00001234'", '00001234')
            data = verify(yaml.safe_dump(compile_config(raw)))
            self.assertEqual(data['proxies'], [self.node])
            self.assertIs(compile_config(raw, 'false')['proxies'][0]['reality-opts'][HYBRID], False)

    def test_reject(self):
        for raw in ('', 'a: [', 'name: x\nname: y', 'proxies: []', 'null',
                    yaml.safe_dump([self.node, self.node]), yaml.safe_dump(dict(self.node, udp=False))):
            with self.assertRaises((SystemExit, yaml.YAMLError)):
                compile_config(raw)
        for key in ('rules', 'proxy-groups'):
            data = compile_config(yaml.safe_dump(self.node))
            data[key] = []
            with self.assertRaises(SystemExit):
                verify(yaml.safe_dump(data))


if __name__ == '__main__':
    unittest.main()
